/* proto.c - see proto.h */
#include "proto.h"

#include <math.h>
#include <string.h>

/* ------------------------------------------------------------------ CRC-32 */
static uint32_t crc_table[256];
static int crc_ready = 0;

static void crc_init(void)
{
    for (uint32_t i = 0; i < 256; i++) {
        uint32_t c = i;
        for (int j = 0; j < 8; j++)
            c = (c & 1) ? (0xEDB88320u ^ (c >> 1)) : (c >> 1);
        crc_table[i] = c;
    }
    crc_ready = 1;
}

uint32_t crc32_ieee(const uint8_t *buf, size_t n)
{
    if (!crc_ready) crc_init();
    uint32_t c = 0xFFFFFFFFu;
    for (size_t i = 0; i < n; i++)
        c = crc_table[(c ^ buf[i]) & 0xFF] ^ (c >> 8);
    return c ^ 0xFFFFFFFFu;
}

/* --------------------------------------------------------------- byte order */
static void put16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)(v >> 8); p[1] = (uint8_t)v; }
static void put32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16);
    p[2] = (uint8_t)(v >> 8);  p[3] = (uint8_t)v;
}
static uint16_t get16(const uint8_t *p) { return (uint16_t)((p[0] << 8) | p[1]); }
static uint32_t get32(const uint8_t *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

/* ------------------------------------------------------------------ packets */
size_t pkt_encode(uint8_t *buf, uint8_t type, uint8_t flags, uint16_t num,
                  const uint8_t *payload, uint16_t len)
{
    buf[0] = type;
    buf[1] = flags;
    put16(buf + 2, num);
    put16(buf + 4, len);
    put32(buf + 6, 0);
    if (len && payload != buf + HDR_LEN) memcpy(buf + HDR_LEN, payload, len);
    put32(buf + 6, crc32_ieee(buf, HDR_LEN + (size_t)len));
    return HDR_LEN + (size_t)len;
}

int pkt_decode(const uint8_t *buf, size_t n, int k, pkt_t *out)
{
    if (n < HDR_LEN) return PKT_SHORT;
    out->type  = buf[0];
    out->flags = buf[1];
    out->num   = get16(buf + 2);
    out->len   = get16(buf + 4);
    out->crc   = get32(buf + 6);
    out->payload = buf + HDR_LEN;
    if ((size_t)out->len != n - HDR_LEN) return PKT_BADLEN;

    /* CRC over header with crc field zeroed, then payload */
    uint8_t hdr[HDR_LEN];
    memcpy(hdr, buf, HDR_LEN);
    put32(hdr + 6, 0);
    uint32_t c;
    {
        /* incremental CRC: header copy then payload */
        if (!crc_ready) crc_init();
        c = 0xFFFFFFFFu;
        for (size_t i = 0; i < HDR_LEN; i++) c = crc_table[(c ^ hdr[i]) & 0xFF] ^ (c >> 8);
        for (size_t i = HDR_LEN; i < n; i++) c = crc_table[(c ^ buf[i]) & 0xFF] ^ (c >> 8);
        c ^= 0xFFFFFFFFu;
    }
    if (c != out->crc) return PKT_BADCRC;

    if (out->type < T_DATA || out->type > T_START_ACK) return PKT_BADTYPE;
    if (out->num >= (1u << k)) return PKT_BADNUM;
    return PKT_OK;
}

const char *pkt_err_str(int err)
{
    switch (err) {
    case PKT_OK:      return "ok";
    case PKT_SHORT:   return "short";
    case PKT_BADLEN:  return "len";
    case PKT_BADCRC:  return "crc";
    case PKT_BADTYPE: return "type";
    case PKT_BADNUM:  return "num";
    }
    return "?";
}

const char *type_str(int type)
{
    switch (type) {
    case T_DATA:      return "DATA";
    case T_ACK:       return "ACK";
    case T_START:     return "START";
    case T_START_ACK: return "START_ACK";
    }
    return "UNK";
}

void start_encode(uint8_t out[START_PLEN], const start_info_t *si)
{
    put32(out, (uint32_t)(si->file_size >> 32));
    put32(out + 4, (uint32_t)si->file_size);
    out[8] = si->arq;
    out[9] = si->k;
    put16(out + 10, si->window);
    put16(out + 12, si->max_payload);
}

void start_decode(const uint8_t in[START_PLEN], start_info_t *si)
{
    si->file_size   = ((uint64_t)get32(in) << 32) | get32(in + 4);
    si->arq         = in[8];
    si->k           = in[9];
    si->window      = get16(in + 10);
    si->max_payload = get16(in + 12);
}

const char *arq_str(int arq)
{
    return arq == ARQ_SW ? "sw" : arq == ARQ_GBN ? "gbn" : arq == ARQ_SR ? "sr" : "?";
}

int arq_parse(const char *s)
{
    if (!strcmp(s, "sw"))  return ARQ_SW;
    if (!strcmp(s, "gbn")) return ARQ_GBN;
    if (!strcmp(s, "sr"))  return ARQ_SR;
    return -1;
}

/* --------------------------------------------------------- mapping rules */
int sr_sender_map(uint32_t a, uint32_t base, uint32_t nextseq, uint32_t M, uint32_t *n)
{
    uint32_t off = fwd(a, base, M);
    if (off < nextseq - base) { *n = base + off; return 1; }
    return 0;
}

int gbn_sender_map(uint32_t a, uint32_t base, uint32_t nextseq, uint32_t M, uint32_t *n)
{
    /* identical arithmetic; the caller treats n as cumulative */
    return sr_sender_map(a, base, nextseq, M, n);
}

int sr_receiver_classify(uint32_t s, uint32_t rcv_base, uint32_t W, uint32_t total,
                         uint32_t M, uint32_t *abs)
{
    /* the current-window check MUST come first */
    uint32_t off = fwd(s, rcv_base, M);
    if (off < W && rcv_base + off < total) { *abs = rcv_base + off; return RX_IN_WINDOW; }
    uint32_t back = fwd(rcv_base, s, M);
    if (back >= 1 && back <= W && back <= rcv_base) { *abs = rcv_base - back; return RX_OLD; }
    return RX_IGNORE;
}

/* ------------------------------------------------------------ RFC 6298 RTO */
#define RTO_ALPHA 0.125
#define RTO_BETA  0.25
#define RTO_K     4.0
#define RTO_G     1.0      /* clock granularity: 1 us */

static int64_t clamp64(int64_t v, int64_t lo, int64_t hi) { return v < lo ? lo : v > hi ? hi : v; }

void rto_init(rto_t *r, int64_t init_us, int64_t min_us, int64_t max_us)
{
    memset(r, 0, sizeof *r);
    r->rto_min = min_us;
    r->rto_max = max_us;
    r->rto_raw = init_us;
    r->rto = clamp64(init_us, min_us, max_us);
}

void rto_sample(rto_t *r, int64_t rtt_us)
{
    double R = (double)rtt_us;
    if (!r->have_sample) {
        r->srtt = R;
        r->rttvar = R / 2.0;
        r->have_sample = 1;
    } else {
        r->rttvar = (1.0 - RTO_BETA) * r->rttvar + RTO_BETA * fabs(r->srtt - R);
        r->srtt   = (1.0 - RTO_ALPHA) * r->srtt + RTO_ALPHA * R;
    }
    double var = RTO_K * r->rttvar;
    r->rto_raw = (int64_t)llround(r->srtt + (var > RTO_G ? var : RTO_G));
    r->rto = clamp64(r->rto_raw, r->rto_min, r->rto_max);
}

void rto_backoff(rto_t *r)
{
    int64_t d = r->rto * 2;
    r->rto = d > r->rto_max ? r->rto_max : d;
}

void rto_reset_backoff(rto_t *r)
{
    if (!r->have_sample) return;
    double var = RTO_K * r->rttvar;
    r->rto_raw = (int64_t)llround(r->srtt + (var > RTO_G ? var : RTO_G));
    r->rto = clamp64(r->rto_raw, r->rto_min, r->rto_max);
}
