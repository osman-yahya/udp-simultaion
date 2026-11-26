/* receiver.c - reliable file receiver (Stop-and-Wait / Go-Back-N / Selective Repeat).
 *
 * Validates every datagram (size, len, CRC-32, type, num < 2^k), handles duplicates,
 * delayed old packets and (SR) out-of-order packets, sends ACKs and reconstructs the file.
 * After completion it lingers (like TCP TIME_WAIT) so a lost final ACK can be repaired.
 */
#include "common/proto.h"
#include "common/util.h"

#include <errno.h>
#include <getopt.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

typedef struct {
    const char *out, *log, *run_id;
    long port, window, k, payload, linger_ms, idle_ms;
    int arq;
} cfg_t;

static cfg_t C;
static logger_t L;
static int fd;
static uint32_t M, W, total;
static uint64_t fsize;
static uint8_t *fbuf, *have;
static int started, done;
static uint32_t rcv_base;          /* SR/SW: lowest not-yet-delivered packet */
static uint32_t expected;          /* GBN: next in-order packet */
static uint64_t n_new, n_dup, n_discard, n_corrupt, n_malformed, n_acks;
static uint8_t rbuf[MAX_DGRAM], abuf[HDR_LEN + START_PLEN];

static void usage(void)
{
    printf(
"usage: receiver --out PATH --log PATH [options]\n"
"  --port N             UDP port to listen on             [7000]\n"
"  --out PATH           where to write the received file (required)\n"
"  --arq sw|gbn|sr      ARQ protocol (must match sender)  [sr]\n"
"  --window W           window size (must match sender)   [16]\n"
"  --k K                sequence-number bits, 3..8        [7]\n"
"  --payload N          max payload bytes                 [1024]\n"
"  --linger-ms MS       stay after completion until idle  [3000]\n"
"  --idle-timeout-ms MS give up if idle before completion [150000]\n"
"                       (keep it above the sender's --rto-max)\n"
"  --log PATH           event log (required)\n"
"  --run-id STR         id written to the log header      []\n"
"exit codes: 0 success, 1 usage/config error, 2 transfer failed\n");
}

static void parse_args(int argc, char **argv)
{
    C.port = 7000; C.arq = ARQ_SR; C.window = 16; C.k = 7; C.payload = 1024;
    C.linger_ms = 3000; C.idle_ms = 150000; C.run_id = "";
    static struct option opts[] = {
        {"port", 1, 0, 'P'}, {"out", 1, 0, 'o'}, {"arq", 1, 0, 'a'}, {"window", 1, 0, 'w'},
        {"k", 1, 0, 'k'}, {"payload", 1, 0, 'p'}, {"linger-ms", 1, 0, 'L'},
        {"idle-timeout-ms", 1, 0, 'T'}, {"log", 1, 0, 'l'}, {"run-id", 1, 0, 'i'},
        {"help", 0, 0, 'h'}, {0, 0, 0, 0}};
    int c;
    while ((c = getopt_long(argc, argv, "", opts, NULL)) != -1) {
        switch (c) {
        case 'P': if (parse_long(optarg, 1, 65535, &C.port)) die_usage("receiver", "bad --port"); break;
        case 'o': C.out = optarg; break;
        case 'a': if ((C.arq = arq_parse(optarg)) < 0) die_usage("receiver", "bad --arq"); break;
        case 'w': if (parse_long(optarg, 1, 256, &C.window)) die_usage("receiver", "bad --window"); break;
        case 'k': if (parse_long(optarg, 3, 8, &C.k)) die_usage("receiver", "--k must be 3..8"); break;
        case 'p': if (parse_long(optarg, 1, MAX_PAYLOAD, &C.payload)) die_usage("receiver", "bad --payload"); break;
        case 'L': if (parse_long(optarg, 0, 3600000, &C.linger_ms)) die_usage("receiver", "bad --linger-ms"); break;
        case 'T': if (parse_long(optarg, 1, 36000000, &C.idle_ms)) die_usage("receiver", "bad --idle-timeout-ms"); break;
        case 'l': C.log = optarg; break;
        case 'i': C.run_id = optarg; break;
        case 'h': usage(); exit(0);
        default:  usage(); exit(1);
        }
    }
    if (!C.out || !C.log) die_usage("receiver", "--out and --log are required");
    if (C.arq == ARQ_SW) C.window = 1;
    if (C.window > (1L << C.k)) die_usage("receiver", "--window must be <= 2^k");
}

static void write_file(void)
{
    FILE *f = fopen(C.out, "wb");
    if (!f) { perror(C.out); return; }
    if (fsize) fwrite(fbuf, 1, fsize, f);
    fclose(f);
}

static void finish(int code, const char *ev, const char *reason)
{
    log_ev(&L, now_us(), ev, 0, 0, -1, -1, -1, -1,
           "reason=%s;delivered=%u;total=%u;new=%llu;dup=%llu;discard=%llu;corrupt=%llu;malformed=%llu;acks=%llu",
           reason, C.arq == ARQ_GBN ? expected : rcv_base, total,
           (unsigned long long)n_new, (unsigned long long)n_dup, (unsigned long long)n_discard,
           (unsigned long long)n_corrupt, (unsigned long long)n_malformed, (unsigned long long)n_acks);
    log_close(&L);
    close(fd);
    exit(code);
}

static void reply(const struct sockaddr_in *to, uint8_t type, uint16_t num, long abs,
                  const uint8_t *pl, uint16_t plen)
{
    size_t sz = pkt_encode(abuf, type, 0, num, pl, plen);
    if (sendto(fd, abuf, sz, 0, (const struct sockaddr *)to, sizeof *to) < 0 && errno != EAGAIN)
        perror("sendto");
    int64_t t = now_us();
    if (type == T_ACK) {
        n_acks++;
        log_ev(&L, t, "ACK_SEND", 0, "ACK", num, abs, 0, (long)sz, "");
    } else {
        log_ev(&L, t, "START_ACK_SEND", 0, "START_ACK", num, -1, plen, (long)sz, "");
    }
}

static void store(uint32_t abs, const pkt_t *p)
{
    uint64_t off = (uint64_t)abs * (uint64_t)C.payload;
    if (abs >= total || off >= fsize) return;
    uint64_t n = p->len;
    if (n > fsize - off) n = fsize - off;
    memcpy(fbuf + off, p->payload, n);
}

static void on_start(const pkt_t *p, const struct sockaddr_in *src, size_t n, int64_t t)
{
    if (p->len != START_PLEN) {
        n_malformed++;
        log_ev(&L, t, "MALFORMED", 0, "START", p->num, -1, p->len, (long)n, "reason=start_len");
        return;
    }
    start_info_t si;
    start_decode(p->payload, &si);
    log_ev(&L, t, "START_RECV", 0, "START", p->num, -1, p->len, (long)n,
           "dup=%d;file_bytes=%llu;arq=%s;k=%u;window=%u;payload=%u", started,
           (unsigned long long)si.file_size, arq_str(si.arq), si.k, si.window, si.max_payload);
    if (!started) {
        if (si.arq != C.arq || si.k != C.k || si.window != C.window || si.max_payload != C.payload) {
            log_ev(&L, t, "CONFIG_MISMATCH", 0, 0, -1, -1, -1, -1,
                   "sender_arq=%s;sender_k=%u;sender_window=%u;sender_payload=%u",
                   arq_str(si.arq), si.k, si.window, si.max_payload);
            log_close(&L);
            fprintf(stderr, "receiver: config mismatch with sender\n");
            exit(1);
        }
        fsize = si.file_size;
        total = (uint32_t)((fsize + (uint64_t)C.payload - 1) / (uint64_t)C.payload);
        fbuf = calloc(fsize ? fsize : 1, 1);
        have = calloc(total + 1, 1);
        if (!fbuf || !have) { perror("calloc"); exit(1); }
        started = 1;
    }
    reply(src, T_START_ACK, 0, -1, NULL, 0);
}

static void on_data_sr(const pkt_t *p, const struct sockaddr_in *src, size_t n, int64_t t)
{
    uint32_t s = p->num, abs;
    int cls = sr_receiver_classify(s, rcv_base, W, total, M, &abs);
    if (cls == RX_IN_WINDOW) {
        if (!have[abs]) {
            have[abs] = 1;
            store(abs, p);
            n_new++;
            log_ev(&L, t, "RECV_NEW", 0, "DATA", s, abs, p->len, (long)n,
                   abs == rcv_base ? "mode=in-order;rcv_base=%u" : "mode=buffered;rcv_base=%u", rcv_base);
        } else {
            n_dup++;
            log_ev(&L, t, "RECV_DUP", 0, "DATA", s, abs, p->len, (long)n, "where=buffered;rcv_base=%u", rcv_base);
        }
        reply(src, T_ACK, (uint16_t)s, abs, NULL, 0);
        while (rcv_base < total && have[rcv_base]) {
            log_ev(&L, t, "DELIVER", 0, "DATA", rcv_base % M, rcv_base, -1, -1, "");
            rcv_base++;
        }
    } else if (cls == RX_OLD) {
        n_dup++;
        log_ev(&L, t, "RECV_DUP", 0, "DATA", s, abs, p->len, (long)n, "where=old;rcv_base=%u", rcv_base);
        reply(src, T_ACK, (uint16_t)s, abs, NULL, 0);
    } else {
        n_discard++;
        log_ev(&L, t, "DISCARD", 0, "DATA", s, -1, p->len, (long)n, "reason=out_of_window;rcv_base=%u", rcv_base);
    }
}

static void on_data_gbn(const pkt_t *p, const struct sockaddr_in *src, size_t n, int64_t t)
{
    uint32_t s = p->num;
    if (s == expected % M && expected < total) {
        store(expected, p);
        n_new++;
        log_ev(&L, t, "RECV_NEW", 0, "DATA", s, expected, p->len, (long)n, "mode=in-order;expected=%u", expected);
        log_ev(&L, t, "DELIVER", 0, "DATA", s, expected, -1, -1, "");
        expected++;
        reply(src, T_ACK, (uint16_t)((expected - 1) % M), expected - 1, NULL, 0);
        return;
    }
    /* logging only: an old duplicate lies at most W behind expected */
    uint32_t back = fwd(expected, s, M);
    if (back >= 1 && back <= W && back <= expected) {
        n_dup++;
        log_ev(&L, t, "RECV_DUP", 0, "DATA", s, expected - back, p->len, (long)n, "where=old;expected=%u", expected);
    } else {
        n_discard++;
        log_ev(&L, t, "DISCARD", 0, "DATA", s, -1, p->len, (long)n, "reason=out_of_order;expected=%u", expected);
    }
    if (expected > 0) reply(src, T_ACK, (uint16_t)((expected - 1) % M), expected - 1, NULL, 0);
}

int main(int argc, char **argv)
{
    parse_args(argc, argv);
    M = 1u << C.k;
    W = (uint32_t)C.window;

    if (log_open(&L, C.log, 'R')) { perror(C.log); return 1; }
    log_hdr(&L, "prog=receiver run_id=%s start_us=%lld", C.run_id, (long long)now_us());
    log_hdr(&L, "config port=%ld out=%s arq=%s window=%ld k=%ld payload=%ld linger_ms=%ld idle_timeout_ms=%ld",
            C.port, C.out, arq_str(C.arq), C.window, C.k, C.payload, C.linger_ms, C.idle_ms);
    log_hdr(&L, "t_us,prog,event,dir,type,seq,abs,plen,bytes,info");

    install_signals();
    fd = udp_socket_bound((uint16_t)C.port);
    if (fd < 0) { perror("socket/bind"); return 1; }

    int64_t last_rx = now_us();
    while (!g_stop) {
        int64_t dl = last_rx + (done ? C.linger_ms : C.idle_ms) * 1000;
        int r1, r2;
        wait_readable(fd, -1, dl, &r1, &r2);
        if (r1) {
            struct sockaddr_in src;
            socklen_t sl = sizeof src;
            ssize_t n;
            while ((n = recvfrom(fd, rbuf, sizeof rbuf, 0, (struct sockaddr *)&src, &sl)) > 0) {
                int64_t t = now_us();
                last_rx = t;
                pkt_t p;
                int e = pkt_decode(rbuf, (size_t)n, (int)C.k, &p);
                if (e == PKT_BADCRC) {
                    n_corrupt++;
                    log_ev(&L, t, "CORRUPT", 0, 0, -1, -1, -1, n, "reason=crc");
                } else if (e != PKT_OK) {
                    n_malformed++;
                    log_ev(&L, t, "MALFORMED", 0, 0, -1, -1, -1, n, "reason=%s", pkt_err_str(e));
                } else if (p.type == T_START) {
                    on_start(&p, &src, (size_t)n, t);
                } else if (p.type != T_DATA) {
                    n_discard++;
                    log_ev(&L, t, "DISCARD", 0, type_str(p.type), p.num, -1, p.len, n, "reason=type");
                } else if (!started) {
                    n_discard++;
                    log_ev(&L, t, "DISCARD", 0, "DATA", p.num, -1, p.len, n, "reason=no_start");
                } else if (p.len > C.payload) {
                    n_malformed++;
                    log_ev(&L, t, "MALFORMED", 0, "DATA", p.num, -1, p.len, n, "reason=plen");
                } else if (C.arq == ARQ_GBN) {
                    on_data_gbn(&p, &src, (size_t)n, t);
                } else {
                    on_data_sr(&p, &src, (size_t)n, t);
                }
                sl = sizeof src;
            }
        }
        if (started && !done && (C.arq == ARQ_GBN ? expected : rcv_base) == total) {
            write_file();
            done = 1;
            log_ev(&L, now_us(), "DONE", 0, 0, -1, -1, -1, -1, "total_pkts=%u;file_bytes=%llu",
                   total, (unsigned long long)fsize);
            fflush(L.f);
        }
        if (now_us() >= last_rx + (done ? C.linger_ms : C.idle_ms) * 1000) {
            if (done) finish(0, "LINGER_END", "idle");
            if (started) write_file();
            finish(2, "FAIL", "idle_timeout");
        }
    }
    if (done) finish(0, "LINGER_END", "signal");
    if (started) write_file();
    finish(2, "FAIL", "signal");
    return 2;
}
