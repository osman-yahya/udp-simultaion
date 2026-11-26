/* proto.h - wire format, CRC-32, sequence-number arithmetic and RTO estimator.
 *
 * Packet layout (network byte order, 10-byte fixed header):
 *   off 0  u8   type    1=DATA 2=ACK 3=START 4=START_ACK
 *   off 1  u8   flags   bit0 = RETX (measurement only, ignored by protocol logic)
 *   off 2  u16  num     seq (DATA) / ack number (ACK); only the low k bits used
 *   off 4  u16  len     payload length
 *   off 6  u32  crc32   CRC-32 over header (this field = 0) + payload
 *   off 10 ...  payload
 */
#ifndef PROTO_H
#define PROTO_H

#include <stddef.h>
#include <stdint.h>

#define HDR_LEN        10
#define MAX_DGRAM      65507              /* max UDP payload over IPv4 */
#define MAX_PAYLOAD    (MAX_DGRAM - HDR_LEN)
#define START_PLEN     14

enum { T_DATA = 1, T_ACK = 2, T_START = 3, T_START_ACK = 4 };
#define FLAG_RETX 0x01

enum { ARQ_SW = 0, ARQ_GBN = 1, ARQ_SR = 2 };

/* Decode results, in the order the checks are applied. */
enum {
    PKT_OK = 0,
    PKT_SHORT,    /* datagram < 10 bytes          -> MALFORMED */
    PKT_BADLEN,   /* len != size - 10             -> MALFORMED */
    PKT_BADCRC,   /* CRC mismatch                 -> CORRUPT   */
    PKT_BADTYPE,  /* unknown type                 -> MALFORMED */
    PKT_BADNUM    /* num >= 2^k                   -> MALFORMED */
};

typedef struct {
    uint8_t  type;
    uint8_t  flags;
    uint16_t num;
    uint16_t len;
    uint32_t crc;
    const uint8_t *payload;   /* points into the decoded buffer */
} pkt_t;

typedef struct {
    uint64_t file_size;
    uint8_t  arq;
    uint8_t  k;
    uint16_t window;
    uint16_t max_payload;
} start_info_t;

/* ---- CRC-32 (IEEE 802.3, reflected poly 0xEDB88320) ---- */
uint32_t crc32_ieee(const uint8_t *buf, size_t n);

/* ---- packets ---- */
size_t pkt_encode(uint8_t *buf, uint8_t type, uint8_t flags, uint16_t num,
                  const uint8_t *payload, uint16_t len);
int    pkt_decode(const uint8_t *buf, size_t n, int k, pkt_t *out);
const char *pkt_err_str(int err);
const char *type_str(int type);   /* "DATA", "ACK", ... or "UNK" */

void start_encode(uint8_t out[START_PLEN], const start_info_t *si);
void start_decode(const uint8_t in[START_PLEN], start_info_t *si);

const char *arq_str(int arq);
int         arq_parse(const char *s);   /* -1 on error */

/* ---- sequence numbers: absolute inside, mod M = 2^k on the wire ---- */
/* forward distance from b to a, both taken mod M */
static inline uint32_t fwd(uint32_t a, uint32_t b, uint32_t M)
{
    return (a % M + M - (b % M)) % M;
}

/* SR sender: map ACK a to absolute packet n in [base, nextseq). 1 = valid. */
int sr_sender_map(uint32_t a, uint32_t base, uint32_t nextseq, uint32_t M, uint32_t *n);
/* GBN sender: cumulative ACK a -> newest absolute packet n covered. 1 = valid. */
int gbn_sender_map(uint32_t a, uint32_t base, uint32_t nextseq, uint32_t M, uint32_t *n);

enum { RX_IN_WINDOW = 0, RX_OLD = 1, RX_IGNORE = 2 };
/* SR receiver: classify DATA s; *abs is set for RX_IN_WINDOW and RX_OLD. */
int sr_receiver_classify(uint32_t s, uint32_t rcv_base, uint32_t W, uint32_t total,
                         uint32_t M, uint32_t *abs);

/* ---- RTO estimator (RFC 6298), all times in microseconds ---- */
typedef struct {
    int     have_sample;
    double  srtt, rttvar;
    int64_t rto, rto_raw;          /* clamped / unclamped */
    int64_t rto_min, rto_max;
} rto_t;

void rto_init(rto_t *r, int64_t init_us, int64_t min_us, int64_t max_us);
void rto_sample(rto_t *r, int64_t rtt_us);
void rto_backoff(rto_t *r);
/* drop any backoff: RTO = clamp(SRTT + max(G, 4*RTTVAR)) (no-op before the first sample) */
void rto_reset_backoff(rto_t *r);

#endif
