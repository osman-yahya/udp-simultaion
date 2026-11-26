/* sender.c - reliable file sender (Stop-and-Wait / Go-Back-N / Selective Repeat) over UDP.
 *
 * Single-threaded event loop on pselect():
 *   1. send new packets while the window allows,
 *   2. process every ACK that is ready,
 *   3. retransmit every packet whose deadline has expired.
 * Stop-and-Wait is the SR code path with W forced to 1.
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
    const char *file, *log, *run_id;
    struct sockaddr_in emu;
    long bind_port, window, k, payload, rto_init, rto_min, rto_max, max_retries, backoff_reset;
    int arq;
} cfg_t;

/* ------------------------------------------------------------------ state */
static cfg_t C;
static logger_t L;
static int fd;
static uint8_t *data;
static uint64_t fsize;
static uint32_t total, M, W;
static uint32_t base, nextseq;
static int64_t *send_t, *deadline;      /* per packet */
static uint8_t *retx, *acked;
static uint32_t *tocount;               /* consecutive timeouts per packet (SR) */
static int64_t gbn_deadline = -1;       /* single GBN timer for base, -1 = stopped */
static uint32_t gbn_tocount;
static rto_t R;
static uint64_t n_tx, n_send, n_retx, n_timeouts, n_ack_corrupt, n_ack_ignored;
static uint8_t pkt[MAX_DGRAM], rbuf[MAX_DGRAM];

static void usage(void)
{
    printf(
"usage: sender --file PATH --log PATH [options]\n"
"  --file PATH          file to send (required)\n"
"  --emu HOST:PORT      emulator address                 [127.0.0.1:6000]\n"
"  --bind-port N        local UDP port (0 = ephemeral)    [0]\n"
"  --arq sw|gbn|sr      ARQ protocol                      [sr]\n"
"  --window W           window size, 1..2^k (sw forces 1) [16]\n"
"  --k K                sequence-number bits, 3..8        [7]\n"
"  --payload N          max payload bytes                 [1024]\n"
"  --rto-init MS        initial RTO                       [1000]\n"
"  --rto-min MS         RTO lower bound                   [200]\n"
"  --rto-max MS         RTO upper bound                   [60000]\n"
"  --max-retries N      consecutive timeouts before FAIL  [50]\n"
"  --backoff-reset 0|1  1: an ACK that advances base cancels the timeout backoff\n"
"                       (RTO recomputed from SRTT/RTTVAR; Karn sampling unchanged);\n"
"                       0: pure RFC 6298 (backoff kept until a valid sample)   [1]\n"
"  --log PATH           event log (required)\n"
"  --run-id STR         id written to the log header      []\n"
"exit codes: 0 success, 1 usage/config error, 2 transfer failed\n");
}

static void parse_args(int argc, char **argv)
{
    C.arq = ARQ_SR; C.window = 16; C.k = 7; C.payload = 1024;
    C.rto_init = 1000; C.rto_min = 200; C.rto_max = 60000; C.max_retries = 50;
    C.backoff_reset = 1;
    C.run_id = "";
    parse_hostport("127.0.0.1:6000", &C.emu);

    static struct option opts[] = {
        {"file", 1, 0, 'f'}, {"emu", 1, 0, 'e'}, {"bind-port", 1, 0, 'b'},
        {"arq", 1, 0, 'a'}, {"window", 1, 0, 'w'}, {"k", 1, 0, 'k'},
        {"payload", 1, 0, 'p'}, {"rto-init", 1, 0, 'I'}, {"rto-min", 1, 0, 'm'},
        {"rto-max", 1, 0, 'X'}, {"max-retries", 1, 0, 'r'}, {"log", 1, 0, 'l'},
        {"backoff-reset", 1, 0, 'B'},
        {"run-id", 1, 0, 'i'}, {"help", 0, 0, 'h'}, {0, 0, 0, 0}};
    int c;
    while ((c = getopt_long(argc, argv, "", opts, NULL)) != -1) {
        switch (c) {
        case 'f': C.file = optarg; break;
        case 'e': if (parse_hostport(optarg, &C.emu)) die_usage("sender", "bad --emu"); break;
        case 'b': if (parse_long(optarg, 0, 65535, &C.bind_port)) die_usage("sender", "bad --bind-port"); break;
        case 'a': if ((C.arq = arq_parse(optarg)) < 0) die_usage("sender", "bad --arq"); break;
        case 'w': if (parse_long(optarg, 1, 256, &C.window)) die_usage("sender", "bad --window"); break;
        case 'k': if (parse_long(optarg, 3, 8, &C.k)) die_usage("sender", "--k must be 3..8"); break;
        case 'p': if (parse_long(optarg, 1, MAX_PAYLOAD, &C.payload)) die_usage("sender", "bad --payload"); break;
        case 'I': if (parse_long(optarg, 1, 3600000, &C.rto_init)) die_usage("sender", "bad --rto-init"); break;
        case 'm': if (parse_long(optarg, 1, 3600000, &C.rto_min)) die_usage("sender", "bad --rto-min"); break;
        case 'X': if (parse_long(optarg, 1, 3600000, &C.rto_max)) die_usage("sender", "bad --rto-max"); break;
        case 'r': if (parse_long(optarg, 1, 1000000, &C.max_retries)) die_usage("sender", "bad --max-retries"); break;
        case 'B': if (parse_long(optarg, 0, 1, &C.backoff_reset)) die_usage("sender", "bad --backoff-reset"); break;
        case 'l': C.log = optarg; break;
        case 'i': C.run_id = optarg; break;
        case 'h': usage(); exit(0);
        default:  usage(); exit(1);
        }
    }
    if (!C.file || !C.log) die_usage("sender", "--file and --log are required");
    if (C.rto_min > C.rto_max) die_usage("sender", "--rto-min > --rto-max");
    if (C.arq == ARQ_SW) C.window = 1;
    if (C.window > (1L << C.k)) die_usage("sender", "--window must be <= 2^k");
    if (C.arq == ARQ_GBN && C.window > (1L << C.k) - 1)
        fprintf(stderr, "sender: WARNING: GBN needs W <= 2^k-1 = %ld; W=%ld may fail\n", (1L << C.k) - 1, C.window);
    if (C.arq == ARQ_SR && C.window > (1L << (C.k - 1)))
        fprintf(stderr, "sender: WARNING: SR needs W <= 2^(k-1) = %ld; W=%ld may fail\n", 1L << (C.k - 1), C.window);
}

static void load_file(void)
{
    FILE *f = fopen(C.file, "rb");
    if (!f) { perror(C.file); exit(1); }
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (sz < 0) { perror("ftell"); exit(1); }
    fsize = (uint64_t)sz;
    data = malloc(fsize ? fsize : 1);
    if (fsize && fread(data, 1, fsize, f) != fsize) { perror("fread"); exit(1); }
    fclose(f);
    total = (uint32_t)((fsize + (uint64_t)C.payload - 1) / (uint64_t)C.payload);
}

static void finish(int code, const char *reason)
{
    int64_t t = now_us();
    if (code == 0)
        log_ev(&L, t, "DONE", 0, 0, -1, -1, -1, -1,
               "total_pkts=%u;file_bytes=%llu;tx=%llu;sends=%llu;retx=%llu;timeouts=%llu;ack_corrupt=%llu;ack_ignored=%llu",
               total, (unsigned long long)fsize, (unsigned long long)n_tx, (unsigned long long)n_send,
               (unsigned long long)n_retx, (unsigned long long)n_timeouts,
               (unsigned long long)n_ack_corrupt, (unsigned long long)n_ack_ignored);
    else
        log_ev(&L, t, "FAIL", 0, 0, -1, -1, -1, -1, "reason=%s;base=%u;total=%u", reason, base, total);
    log_close(&L);
    close(fd);
    exit(code);
}

static void xsend(size_t n)
{
    if (sendto(fd, pkt, n, 0, (struct sockaddr *)&C.emu, sizeof C.emu) < 0 && errno != EAGAIN)
        perror("sendto");
}

static void send_data(uint32_t n, int is_retx)
{
    uint64_t off = (uint64_t)n * (uint64_t)C.payload;
    uint16_t len = (uint16_t)((fsize - off) < (uint64_t)C.payload ? fsize - off : (uint64_t)C.payload);
    size_t sz = pkt_encode(pkt, T_DATA, is_retx ? FLAG_RETX : 0, (uint16_t)(n % M), data + off, len);
    int64_t t = now_us();
    xsend(sz);
    send_t[n] = t;
    if (is_retx) { retx[n] = 1; n_retx++; } else n_send++;
    log_ev(&L, t, is_retx ? "RETX" : "SEND", 0, "DATA", n % M, n, len, (long)sz,
           "tx=%llu;rto=%lld", (unsigned long long)n_tx, (long long)R.rto);
    n_tx++;
    if (C.arq != ARQ_GBN) deadline[n] = t + R.rto;
}

static void take_sample(uint32_t n, int64_t t)
{
    int64_t r = t - send_t[n];
    rto_sample(&R, r);
    log_ev(&L, t, "RTT", 0, 0, n % M, n, -1, -1,
           "r=%lld;srtt=%.1f;rttvar=%.1f;rto_raw=%lld;rto=%lld",
           (long long)r, R.srtt, R.rttvar, (long long)R.rto_raw, (long long)R.rto);
}

/* ---------------------------------------------------------- handshake */
static void handshake(void)
{
    uint8_t sp[START_PLEN];
    start_info_t si = {fsize, (uint8_t)C.arq, (uint8_t)C.k, (uint16_t)C.window, (uint16_t)C.payload};
    start_encode(sp, &si);
    size_t sz = pkt_encode(pkt, T_START, 0, 0, sp, START_PLEN);

    long tries = 0;
    int64_t t = now_us();
    xsend(sz);
    log_ev(&L, t, "START_SEND", 0, "START", 0, -1, START_PLEN, (long)sz, "rto=%lld", (long long)R.rto);
    int64_t dl = t + R.rto;

    while (!g_stop) {
        int r1, r2;
        wait_readable(fd, -1, dl, &r1, &r2);
        if (r1) {
            ssize_t n;
            while ((n = recv(fd, rbuf, sizeof rbuf, 0)) > 0) {
                pkt_t p;
                int e = pkt_decode(rbuf, (size_t)n, (int)C.k, &p);
                t = now_us();
                if (e != PKT_OK) {
                    log_ev(&L, t, "ACK_CORRUPT", 0, 0, -1, -1, -1, n, "reason=%s", pkt_err_str(e));
                    continue;
                }
                if (p.type == T_START_ACK) {
                    log_ev(&L, t, "START_ACK_RECV", 0, "START_ACK", p.num, -1, p.len, n, "");
                    return;
                }
                log_ev(&L, t, "ACK_IGNORED", 0, type_str(p.type), p.num, -1, p.len, n, "reason=before_start");
            }
        }
        t = now_us();
        if (t >= dl) {
            if (++tries > C.max_retries) finish(2, "start_max_retries");
            int64_t old = R.rto;
            rto_backoff(&R);
            log_ev(&L, t, "TIMEOUT", 0, "START", 0, -1, -1, -1, "rto_old=%lld;rto_new=%lld", (long long)old, (long long)R.rto);
            sz = pkt_encode(pkt, T_START, 0, 0, sp, START_PLEN);
            xsend(sz);
            log_ev(&L, t, "START_RETX", 0, "START", 0, -1, START_PLEN, (long)sz, "rto=%lld", (long long)R.rto);
            dl = t + R.rto;
        }
    }
    finish(2, "signal");
}

/* --------------------------------------------------------- ACK handling */
static void on_ack(const pkt_t *p, size_t n, int64_t t)
{
    uint32_t a = p->num, k;
    if (C.arq == ARQ_GBN) {
        if (!gbn_sender_map(a, base, nextseq, M, &k)) {
            n_ack_ignored++;
            log_ev(&L, t, "ACK_IGNORED", 0, "ACK", a, -1, 0, (long)n, "reason=old;base=%u", base);
            return;
        }
        uint32_t newly = k - base + 1;
        if (!retx[k]) take_sample(k, t);
        else if (C.backoff_reset) rto_reset_backoff(&R);
        base = k + 1;
        gbn_tocount = 0;
        gbn_deadline = base < nextseq ? t + R.rto : -1;
        log_ev(&L, t, "ACK_RECV", 0, "ACK", a, k, 0, (long)n, "newly_acked=%u;base=%u", newly, base);
    } else {
        if (!sr_sender_map(a, base, nextseq, M, &k)) {
            n_ack_ignored++;
            log_ev(&L, t, "ACK_IGNORED", 0, "ACK", a, -1, 0, (long)n, "reason=old;base=%u", base);
            return;
        }
        uint32_t newly = 0;
        if (!acked[k]) {
            acked[k] = 1;
            newly = 1;
            uint32_t old_base = base;
            while (base < nextseq && acked[base]) base++;
            if (!retx[k]) take_sample(k, t);
            else if (C.backoff_reset && base != old_base) rto_reset_backoff(&R);
        }
        log_ev(&L, t, "ACK_RECV", 0, "ACK", a, k, 0, (long)n, "newly_acked=%u;base=%u", newly, base);
    }
}

static void drain_socket(void)
{
    ssize_t n;
    while ((n = recv(fd, rbuf, sizeof rbuf, 0)) > 0) {
        int64_t t = now_us();
        pkt_t p;
        int e = pkt_decode(rbuf, (size_t)n, (int)C.k, &p);
        if (e != PKT_OK) {
            n_ack_corrupt++;
            log_ev(&L, t, "ACK_CORRUPT", 0, 0, -1, -1, -1, n, "reason=%s", pkt_err_str(e));
            continue;
        }
        if (p.type == T_START_ACK) {  /* late duplicate, handshake already done */
            log_ev(&L, t, "ACK_IGNORED", 0, "START_ACK", p.num, -1, p.len, n, "reason=late_start_ack");
            continue;
        }
        if (p.type != T_ACK) {
            n_ack_ignored++;
            log_ev(&L, t, "ACK_IGNORED", 0, type_str(p.type), p.num, -1, p.len, n, "reason=type");
            continue;
        }
        on_ack(&p, (size_t)n, t);
        if (base == total) return;
    }
}

/* ------------------------------------------------------------- timers */
static void check_timeouts(void)
{
    int64_t t = now_us();
    if (C.arq == ARQ_GBN) {
        if (gbn_deadline < 0 || t < gbn_deadline) return;
        n_timeouts++;
        if (++gbn_tocount > (uint32_t)C.max_retries) finish(2, "max_retries");
        int64_t old = R.rto;
        rto_backoff(&R);
        log_ev(&L, t, "TIMEOUT", 0, "DATA", base % M, base, -1, -1,
               "rto_old=%lld;rto_new=%lld;outstanding=%u", (long long)old, (long long)R.rto, nextseq - base);
        for (uint32_t n = base; n < nextseq; n++) send_data(n, 1);
        gbn_deadline = now_us() + R.rto;
        return;
    }
    for (uint32_t n = base; n < nextseq; n++) {
        if (acked[n] || deadline[n] > t) continue;
        n_timeouts++;
        if (++tocount[n] > (uint32_t)C.max_retries) finish(2, "max_retries");
        int64_t old = R.rto;
        if (n == base) rto_backoff(&R);   /* back off once per burst: only for the oldest packet */
        log_ev(&L, t, "TIMEOUT", 0, "DATA", n % M, n, -1, -1,
               "rto_old=%lld;rto_new=%lld", (long long)old, (long long)R.rto);
        send_data(n, 1);
    }
}

static int64_t next_deadline(void)
{
    if (C.arq == ARQ_GBN) return gbn_deadline;
    int64_t dl = -1;
    for (uint32_t n = base; n < nextseq; n++)
        if (!acked[n] && (dl < 0 || deadline[n] < dl)) dl = deadline[n];
    return dl;
}

/* --------------------------------------------------------------- main */
int main(int argc, char **argv)
{
    parse_args(argc, argv);
    load_file();
    M = 1u << C.k;
    W = (uint32_t)C.window;

    send_t   = calloc(total + 1, sizeof *send_t);
    deadline = calloc(total + 1, sizeof *deadline);
    retx     = calloc(total + 1, 1);
    acked    = calloc(total + 1, 1);
    tocount  = calloc(total + 1, sizeof *tocount);
    if (!send_t || !deadline || !retx || !acked || !tocount) { perror("calloc"); return 1; }

    if (log_open(&L, C.log, 'S')) { perror(C.log); return 1; }
    char emu[64];
    sockaddr_str(&C.emu, emu, sizeof emu);
    log_hdr(&L, "prog=sender run_id=%s start_us=%lld", C.run_id, (long long)now_us());
    log_hdr(&L, "config file=%s file_bytes=%llu total_pkts=%u emu=%s bind_port=%ld arq=%s window=%ld k=%ld payload=%ld "
                "rto_init_ms=%ld rto_min_ms=%ld rto_max_ms=%ld max_retries=%ld backoff_reset=%ld",
            C.file, (unsigned long long)fsize, total, emu, C.bind_port, arq_str(C.arq), C.window, C.k,
            C.payload, C.rto_init, C.rto_min, C.rto_max, C.max_retries, C.backoff_reset);
    log_hdr(&L, "t_us,prog,event,dir,type,seq,abs,plen,bytes,info");

    install_signals();
    fd = udp_socket_bound((uint16_t)C.bind_port);
    if (fd < 0) { perror("socket/bind"); return 1; }

    rto_init(&R, C.rto_init * 1000, C.rto_min * 1000, C.rto_max * 1000);
    handshake();
    /* no RTT sample from the handshake; first window starts from rto_init again */
    rto_init(&R, C.rto_init * 1000, C.rto_min * 1000, C.rto_max * 1000);

    while (!g_stop && base < total) {
        while (nextseq < base + W && nextseq < total) {
            send_data(nextseq, 0);
            if (C.arq == ARQ_GBN && gbn_deadline < 0) gbn_deadline = send_t[nextseq] + R.rto;
            nextseq++;
        }
        int r1, r2;
        wait_readable(fd, -1, next_deadline(), &r1, &r2);
        if (r1) drain_socket();
        if (base == total) break;
        check_timeouts();
    }
    if (base == total) finish(0, NULL);
    finish(2, "signal");
    return 2;
}
