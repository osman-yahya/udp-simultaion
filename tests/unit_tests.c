/* unit_tests.c - CRC-32, packet codec, sequence-number mapping rules, RFC 6298 arithmetic. */
#include "common/proto.h"
#include "common/util.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

static int fails = 0, checks = 0;
#define CHECK(c) do { checks++; if (!(c)) { fails++; fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)

static void test_crc(void)
{
    CHECK(crc32_ieee((const uint8_t *)"123456789", 9) == 0xCBF43926u);
    CHECK(crc32_ieee((const uint8_t *)"", 0) == 0x00000000u);
    CHECK(crc32_ieee((const uint8_t *)"The quick brown fox jumps over the lazy dog", 43) == 0x414FA339u);
}

static void test_packet(void)
{
    uint8_t buf[2048], pl[1024];
    for (int i = 0; i < 1024; i++) pl[i] = (uint8_t)(i * 7 + 3);
    size_t n = pkt_encode(buf, T_DATA, FLAG_RETX, 93, pl, 1024);
    CHECK(n == 1034);
    pkt_t p;
    CHECK(pkt_decode(buf, n, 7, &p) == PKT_OK);
    CHECK(p.type == T_DATA && p.flags == FLAG_RETX && p.num == 93 && p.len == 1024);
    CHECK(memcmp(p.payload, pl, 1024) == 0);

    /* every single-bit flip anywhere in the datagram must be rejected */
    int all_rejected = 1;
    for (size_t bit = 0; bit < n * 8; bit++) {
        buf[bit / 8] ^= (uint8_t)(1u << (bit % 8));
        if (pkt_decode(buf, n, 7, &p) == PKT_OK) all_rejected = 0;
        buf[bit / 8] ^= (uint8_t)(1u << (bit % 8));
    }
    CHECK(all_rejected);

    CHECK(pkt_decode(buf, 9, 7, &p) == PKT_SHORT);
    CHECK(pkt_decode(buf, n - 1, 7, &p) == PKT_BADLEN);
    buf[20] ^= 1;
    CHECK(pkt_decode(buf, n, 7, &p) == PKT_BADCRC);
    buf[20] ^= 1;

    n = pkt_encode(buf, 9, 0, 0, NULL, 0);
    CHECK(pkt_decode(buf, n, 7, &p) == PKT_BADTYPE);
    n = pkt_encode(buf, T_ACK, 0, 8, NULL, 0);
    CHECK(pkt_decode(buf, n, 3, &p) == PKT_BADNUM);
    CHECK(pkt_decode(buf, n, 4, &p) == PKT_OK);

    /* exact header bytes (network order) */
    n = pkt_encode(buf, T_ACK, 0, 0x0102, NULL, 0);
    CHECK(n == 10 && buf[0] == 2 && buf[1] == 0 && buf[2] == 1 && buf[3] == 2 && buf[4] == 0 && buf[5] == 0);

    start_info_t a = {262144ull + (5ull << 33), ARQ_GBN, 7, 16, 1024}, b;
    uint8_t sp[START_PLEN];
    start_encode(sp, &a);
    start_decode(sp, &b);
    CHECK(a.file_size == b.file_size && a.arq == b.arq && a.k == b.k && a.window == b.window && a.max_payload == b.max_payload);
}

static void test_seq(int k)
{
    uint32_t M = 1u << k, n, abs;
    CHECK(fwd(0, M - 1, M) == 1);
    CHECK(fwd(M - 1, 0, M) == M - 1);
    CHECK(fwd(5, 5, M) == 0);

    /* sweep base across several wraparounds */
    for (uint32_t base = 0; base < 3 * M; base++) {
        uint32_t W = M / 2;
        uint32_t nextseq = base + W;
        for (uint32_t i = 0; i < W; i++) {
            CHECK(sr_sender_map((base + i) % M, base, nextseq, M, &n) && n == base + i);
            CHECK(gbn_sender_map((base + i) % M, base, nextseq, M, &n) && n == base + i);
        }
        if (base > 0) CHECK(!sr_sender_map((base - 1) % M, base, nextseq, M, &n));   /* old ACK */
        CHECK(!sr_sender_map((base + W) % M, base, nextseq, M, &n));                    /* not sent */

        /* SR receiver with W = M/2 (the limit): window and old range never overlap */
        uint32_t total = 100000;
        for (uint32_t i = 0; i < W; i++) {
            CHECK(sr_receiver_classify((base + i) % M, base, W, total, M, &abs) == RX_IN_WINDOW && abs == base + i);
            if (base >= i + 1)
                CHECK(sr_receiver_classify((base - i - 1) % M, base, W, total, M, &abs) == RX_OLD && abs == base - i - 1);
        }
    }
    /* SR receiver: beyond total is not in window */
    CHECK(sr_receiver_classify(2 % M, 0, 2, 2, M, &abs) == RX_IGNORE);
    /* SR at W = M/2 + 1: an old packet aliases into the current window (Experiment 5) */
    uint32_t W = M / 2 + 1, rb = 10 * M + W;
    CHECK(sr_receiver_classify((rb - W) % M, rb, W, 1000000, M, &abs) == RX_IN_WINDOW && abs == rb - W + M);
    /* GBN at W = M: retransmitted base has the same wire number as expected */
    CHECK((10 * M) % M == (10 * M + M) % M);
}

static void test_rto(void)
{
    rto_t r;
    rto_init(&r, 1000000, 200000, 60000000);
    CHECK(r.rto == 1000000);
    rto_sample(&r, 100000);            /* SRTT=100ms, RTTVAR=50ms, RTO=100+200=300ms */
    CHECK(fabs(r.srtt - 100000) < 1e-6 && fabs(r.rttvar - 50000) < 1e-6 && r.rto == 300000);
    rto_sample(&r, 200000);            /* RTTVAR=.75*50+.25*100=62.5; SRTT=.875*100+.125*200=112.5; RTO=362.5 */
    CHECK(fabs(r.rttvar - 62500) < 1e-6 && fabs(r.srtt - 112500) < 1e-6 && r.rto == 362500);
    rto_sample(&r, 112500);            /* RTTVAR=46.875; SRTT=112.5; RTO=300 */
    CHECK(r.rto == 300000);
    rto_init(&r, 1000000, 200000, 60000000);
    rto_sample(&r, 10000);             /* raw 30ms -> clamped to rto_min */
    CHECK(r.rto_raw == 30000 && r.rto == 200000);
    rto_backoff(&r);
    CHECK(r.rto == 400000);
    rto_init(&r, 40000000, 200000, 60000000);
    rto_backoff(&r);
    CHECK(r.rto == 60000000);          /* clamped to rto_max */
}

static void test_rng(void)
{
    uint64_t a = 42, b = 42;
    int same = 1;
    for (int i = 0; i < 100; i++) if (splitmix64(&a) != splitmix64(&b)) same = 0;
    CHECK(same);
    uint64_t s = 7;
    double sum = 0;
    for (int i = 0; i < 100000; i++) { double u = rng_unit(&s); CHECK(u >= 0 && u < 1); sum += u; }
    CHECK(fabs(sum / 100000 - 0.5) < 0.01);
}

int main(void)
{
    test_crc();
    test_packet();
    test_seq(3);
    test_seq(4);
    test_seq(7);
    test_seq(8);
    test_rto();
    test_rng();
    printf("unit tests: %d checks, %d failures\n", checks, fails);
    return fails ? 1 : 0;
}
