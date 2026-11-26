/* emulator.c - deterministic full-duplex link impairment emulator.
 *
 *   sender  <-->  [socket A : sender-port]  EMULATOR  [socket B : receiver-port]  <-->  receiver
 *   fwd = sender -> receiver (in on A, out on B)     rev = receiver -> sender (in on B, out on A)
 *
 * Per-datagram pipeline (per direction):
 *   rules -> loss -> corruption -> duplication -> reordering -> FIFO link queue (rate)
 *   -> propagation delay + jitter (order preserving) -> [rule extra delay] -> deliver
 *
 * Determinism: the i-th datagram of direction d draws its random decisions from a generator
 * seeded with splitmix64(seed ^ (d << 56) ^ i), always in the order
 *   loss, corrupt, corrupt-bit, duplicate, reorder, jitter.
 * Delivery times are computed from arrival times, never from when the loop woke up.
 */
#include "common/proto.h"
#include "common/util.h"

#include <ctype.h>
#include <stdarg.h>
#include <errno.h>
#include <getopt.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

enum { FWD = 0, REV = 1 };
static const char *DIRS[2] = {"fwd", "rev"};

/* ------------------------------------------------------------- scenario */
enum { A_DROP, A_DELAY, A_CORRUPT, A_DUP };
static const char *ACT[] = {"drop", "delay", "corrupt", "duplicate"};
enum { TY_ANY = 0 };   /* else T_DATA..T_START_ACK */
static const char *TYN[] = {"any", "data", "ack", "start", "start_ack"};

typedef struct {
    int action, type;
    int by_seq;            /* 0: idx range, 1: seq + occurrence */
    long lo, hi;           /* idx range */
    long seq, occ;         /* seq selector (occ is 1-based) */
    double ms;             /* extra delay for A_DELAY */
} rule_t;

typedef struct {
    double rate[2], delay[2], jitter[2];    /* bit/s, ms, ms */
    long   queue_cap;
    double loss_data, loss_ack, corrupt, duplicate, reorder, reorder_hold_max_ms;
    uint64_t seed;
    rule_t *rules;
    int nrules, caprules;
} scen_t;

static scen_t S;

static void scen_defaults(void)
{
    for (int d = 0; d < 2; d++) { S.rate[d] = 1e6; S.delay[d] = 20; S.jitter[d] = 0; }
    S.queue_cap = 128;
    S.reorder_hold_max_ms = 100;
    S.seed = 1;
}

static char *trim(char *s)
{
    while (isspace((unsigned char)*s)) s++;
    char *e = s + strlen(s);
    while (e > s && isspace((unsigned char)e[-1])) *--e = '\0';
    return s;
}

static int prob(const char *v, double *out) { return parse_double(v, 0.0, 1.0, out); }
static int nonneg(const char *v, double *out) { return parse_double(v, 0.0, 1e12, out); }

/* returns 0 on success */
static int set_key(const char *k, const char *v)
{
    double x;
    long l;
    if (!strcmp(k, "rate_bps"))      { if (nonneg(v, &x)) return -1; S.rate[FWD] = S.rate[REV] = x; }
    else if (!strcmp(k, "rate_fwd_bps"))  { if (nonneg(v, &x)) return -1; S.rate[FWD] = x; }
    else if (!strcmp(k, "rate_rev_bps"))  { if (nonneg(v, &x)) return -1; S.rate[REV] = x; }
    else if (!strcmp(k, "delay_ms"))      { if (nonneg(v, &x)) return -1; S.delay[FWD] = S.delay[REV] = x; }
    else if (!strcmp(k, "delay_fwd_ms"))  { if (nonneg(v, &x)) return -1; S.delay[FWD] = x; }
    else if (!strcmp(k, "delay_rev_ms"))  { if (nonneg(v, &x)) return -1; S.delay[REV] = x; }
    else if (!strcmp(k, "jitter_ms"))     { if (nonneg(v, &x)) return -1; S.jitter[FWD] = S.jitter[REV] = x; }
    else if (!strcmp(k, "jitter_fwd_ms")) { if (nonneg(v, &x)) return -1; S.jitter[FWD] = x; }
    else if (!strcmp(k, "jitter_rev_ms")) { if (nonneg(v, &x)) return -1; S.jitter[REV] = x; }
    else if (!strcmp(k, "queue_cap"))     { if (parse_long(v, 1, 10000000, &l)) return -1; S.queue_cap = l; }
    else if (!strcmp(k, "loss_data"))     { if (prob(v, &S.loss_data)) return -1; }
    else if (!strcmp(k, "loss_ack"))      { if (prob(v, &S.loss_ack)) return -1; }
    else if (!strcmp(k, "corrupt"))       { if (prob(v, &S.corrupt)) return -1; }
    else if (!strcmp(k, "duplicate"))     { if (prob(v, &S.duplicate)) return -1; }
    else if (!strcmp(k, "reorder"))       { if (prob(v, &S.reorder)) return -1; }
    else if (!strcmp(k, "reorder_hold_max_ms")) { if (nonneg(v, &S.reorder_hold_max_ms)) return -1; }
    else if (!strcmp(k, "seed")) {
        char *end; errno = 0;
        unsigned long long u = strtoull(v, &end, 10);
        if (errno || end == v || *end) return -1;
        S.seed = u;
    } else return -2;
    return 0;
}

/* "rule <action> <type> <selector> [occ=N] [ms=X]" ; s points after "rule" */
static int parse_rule(char *s)
{
    rule_t r;
    memset(&r, 0, sizeof r);
    r.occ = 1;
    r.lo = r.hi = r.seq = -1;
    char *tok[8];
    int nt = 0;
    for (char *t = strtok(s, " \t"); t && nt < 8; t = strtok(NULL, " \t")) tok[nt++] = t;
    if (nt < 3) return -1;
    r.action = -1;
    for (int i = 0; i < 4; i++) if (!strcmp(tok[0], ACT[i])) r.action = i;
    r.type = -1;
    for (int i = 0; i < 5; i++) if (!strcmp(tok[1], TYN[i])) r.type = i;
    if (r.action < 0 || r.type < 0) return -1;
    for (int i = 2; i < nt; i++) {
        char *eq = strchr(tok[i], '=');
        if (!eq) return -1;
        *eq = '\0';
        char *k = tok[i], *v = eq + 1;
        if (!strcmp(k, "idx")) {
            char *dash = strchr(v, '-');
            if (dash) {
                *dash = '\0';
                if (parse_long(v, 0, 1L << 40, &r.lo) || parse_long(dash + 1, 0, 1L << 40, &r.hi) || r.hi < r.lo) return -1;
            } else {
                if (parse_long(v, 0, 1L << 40, &r.lo)) return -1;
                r.hi = r.lo;
            }
        } else if (!strcmp(k, "seq")) {
            if (parse_long(v, 0, 65535, &r.seq)) return -1;
            r.by_seq = 1;
        } else if (!strcmp(k, "occ")) {
            if (parse_long(v, 1, 1L << 40, &r.occ)) return -1;
        } else if (!strcmp(k, "ms")) {
            if (parse_double(v, 0, 1e9, &r.ms)) return -1;
        } else return -1;
    }
    if (!r.by_seq && r.lo < 0) return -1;
    if (S.nrules == S.caprules) {
        S.caprules = S.caprules ? S.caprules * 2 : 8;
        S.rules = realloc(S.rules, (size_t)S.caprules * sizeof *S.rules);
    }
    S.rules[S.nrules++] = r;
    return 0;
}

static void load_scenario(const char *path)
{
    FILE *f = fopen(path, "r");
    if (!f) { perror(path); exit(1); }
    char line[1024];
    int ln = 0;
    while (fgets(line, sizeof line, f)) {
        ln++;
        char *h = strchr(line, '#');
        if (h) *h = '\0';
        char *s = trim(line);
        if (!*s) continue;
        if (!strncmp(s, "rule", 4) && isspace((unsigned char)s[4])) {
            if (parse_rule(s + 5)) { fprintf(stderr, "%s:%d: bad rule\n", path, ln); exit(1); }
            continue;
        }
        char *eq = strchr(s, '=');
        if (!eq) { fprintf(stderr, "%s:%d: expected key = value\n", path, ln); exit(1); }
        *eq = '\0';
        int e = set_key(trim(s), trim(eq + 1));
        if (e == -2) { fprintf(stderr, "%s:%d: unknown key '%s'\n", path, ln, trim(s)); exit(1); }
        if (e)       { fprintf(stderr, "%s:%d: bad value for '%s'\n", path, ln, trim(s)); exit(1); }
    }
    fclose(f);
}

static void dump_scenario(FILE *f, const char *pfx)
{
    fprintf(f, "%srate_fwd_bps = %.0f\n%srate_rev_bps = %.0f\n", pfx, S.rate[FWD], pfx, S.rate[REV]);
    fprintf(f, "%sdelay_fwd_ms = %g\n%sdelay_rev_ms = %g\n", pfx, S.delay[FWD], pfx, S.delay[REV]);
    fprintf(f, "%sjitter_fwd_ms = %g\n%sjitter_rev_ms = %g\n", pfx, S.jitter[FWD], pfx, S.jitter[REV]);
    fprintf(f, "%squeue_cap = %ld\n", pfx, S.queue_cap);
    fprintf(f, "%sloss_data = %g\n%sloss_ack = %g\n%scorrupt = %g\n%sduplicate = %g\n%sreorder = %g\n",
            pfx, S.loss_data, pfx, S.loss_ack, pfx, S.corrupt, pfx, S.duplicate, pfx, S.reorder);
    fprintf(f, "%sreorder_hold_max_ms = %g\n%sseed = %llu\n", pfx, S.reorder_hold_max_ms, pfx,
            (unsigned long long)S.seed);
    for (int i = 0; i < S.nrules; i++) {
        rule_t *r = &S.rules[i];
        fprintf(f, "%srule %s %s ", pfx, ACT[r->action], TYN[r->type]);
        if (r->by_seq) fprintf(f, "seq=%ld occ=%ld", r->seq, r->occ);
        else if (r->lo == r->hi) fprintf(f, "idx=%ld", r->lo);
        else fprintf(f, "idx=%ld-%ld", r->lo, r->hi);
        if (r->action == A_DELAY) fprintf(f, " ms=%g", r->ms);
        fputc('\n', f);
    }
}

/* --------------------------------------------------------- packets/heap */
typedef struct {
    int64_t at;            /* deliver_at (heap key) */
    uint64_t order;        /* insertion order: stable tie-break */
    int dir;
    uint64_t pid;
    int copy;
    size_t len;
    uint8_t *buf;
} pend_t;

static pend_t *heap;
static size_t hn, hcap;
static uint64_t horder;

static int hless(const pend_t *a, const pend_t *b)
{
    return a->at < b->at || (a->at == b->at && a->order < b->order);
}

static void hpush(pend_t p)
{
    if (hn == hcap) {
        hcap = hcap ? hcap * 2 : 256;
        heap = realloc(heap, hcap * sizeof *heap);
    }
    p.order = horder++;
    size_t i = hn++;
    heap[i] = p;
    while (i > 0) {
        size_t par = (i - 1) / 2;
        if (!hless(&heap[i], &heap[par])) break;
        pend_t t = heap[i]; heap[i] = heap[par]; heap[par] = t;
        i = par;
    }
}

static pend_t hpop(void)
{
    pend_t top = heap[0];
    heap[0] = heap[--hn];
    size_t i = 0;
    for (;;) {
        size_t l = 2 * i + 1, r = l + 1, m = i;
        if (l < hn && hless(&heap[l], &heap[m])) m = l;
        if (r < hn && hless(&heap[r], &heap[m])) m = r;
        if (m == i) break;
        pend_t t = heap[i]; heap[i] = heap[m]; heap[m] = t;
        i = m;
    }
    return top;
}

/* a datagram moving through the pipeline */
typedef struct {
    uint8_t *buf;
    size_t len;
    uint64_t pid;
    int type, retx, copies;
    long seq;
    int64_t jitter_us, extra_us;
} unit_t;

typedef struct {
    int64_t last_tx_end, last_deliver;
    int64_t *ring;            /* tx_end times of packets still in the queue */
    long rh, rn;              /* ring head / count */
    uint64_t count;           /* datagrams arrived in this direction */
    int has_held;
    unit_t held;
    int64_t hold_until;
} dir_t;

static dir_t D[2];
static logger_t L;
static int fdA, fdB;
static struct sockaddr_in rcv_addr, snd_addr;
static int have_snd;
static uint64_t type_cnt[5];            /* per-type arrival counters (0 = any) */
static uint32_t *seq_occ[5];            /* per-type, per-wire-number occurrence counters */

static long qlen(int d, int64_t now)
{
    dir_t *x = &D[d];
    while (x->rn > 0 && x->ring[x->rh] <= now) {
        x->rh = (x->rh + 1) % S.queue_cap;
        x->rn--;
    }
    return x->rn;
}

static void ev(int64_t t, const char *e, int d, const unit_t *u, const char *fmt, ...)
{
    /* formatted wrapper so every emulator line carries pid and type index */
    char info[256];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(info, sizeof info, fmt, ap);
    va_end(ap);
    log_ev(&L, t, e, DIRS[d], type_str(u->type), u->seq, -1,
           u->len >= HDR_LEN ? (long)(u->len - HDR_LEN) : 0, (long)u->len,
           "pid=%llu%s%s", (unsigned long long)u->pid, *info ? ";" : "", info);
}

/* put one unit (with its duplicates) on the link at time `arr` */
static void enqueue(int d, unit_t *u, int64_t arr)
{
    dir_t *x = &D[d];
    for (int c = 0; c < u->copies; c++) {
        long q = qlen(d, arr);
        if (q >= S.queue_cap) {
            ev(arr, "DROP", d, u, "reason=qfull;copy=%d;qlen=%ld", c, q);
            continue;
        }
        int64_t tx_start = arr > x->last_tx_end ? arr : x->last_tx_end;
        int64_t ser = S.rate[d] > 0 ? (int64_t)llround((double)u->len * 8.0 * 1e6 / S.rate[d]) : 0;
        int64_t tx_end = tx_start + ser;
        x->last_tx_end = tx_end;
        x->ring[(x->rh + x->rn) % S.queue_cap] = tx_end;
        x->rn++;

        int64_t at = tx_end + (int64_t)llround(S.delay[d] * 1000.0) + u->jitter_us;
        if (at < tx_end) at = tx_end;
        if (at < x->last_deliver) at = x->last_deliver;   /* jitter never reorders */
        x->last_deliver = at;
        at += u->extra_us;                                 /* rule delay: exempt from ordering */

        ev(arr, "SCHED", d, u, "tx_start=%lld;tx_end=%lld;deliver_at=%lld;retx=%d;qlen=%ld;copy=%d;jitter_us=%lld",
           (long long)tx_start, (long long)tx_end, (long long)at, u->retx, x->rn, c, (long long)u->jitter_us);

        pend_t p;
        p.at = at; p.dir = d; p.pid = u->pid; p.copy = c; p.len = u->len;
        p.buf = malloc(u->len ? u->len : 1);
        memcpy(p.buf, u->buf, u->len);
        hpush(p);
    }
    free(u->buf);
    u->buf = NULL;
}

static const rule_t *match_rule(int type, long seq, uint64_t tidx, uint64_t anyidx, uint32_t occ_t, uint32_t occ_any)
{
    for (int i = 0; i < S.nrules; i++) {
        const rule_t *r = &S.rules[i];
        if (r->type != TY_ANY && r->type != type) continue;
        if (r->by_seq) {
            if (seq != r->seq) continue;
            if ((long)(r->type == TY_ANY ? occ_any : occ_t) != r->occ) continue;
        } else {
            long idx = (long)(r->type == TY_ANY ? anyidx : tidx);
            if (idx < r->lo || idx > r->hi) continue;
        }
        return r;
    }
    return NULL;
}

static void flip_bit(unit_t *u, uint64_t raw, int64_t t, int d)
{
    if (!u->len) return;
    uint64_t bit = raw % ((uint64_t)u->len * 8);
    u->buf[bit / 8] ^= (uint8_t)(1u << (bit % 8));
    ev(t, "CORRUPT", d, u, "bit=%llu", (unsigned long long)bit);
}

static void on_datagram(int d, const uint8_t *buf, size_t len, int64_t now)
{
    dir_t *x = &D[d];
    unit_t u;
    memset(&u, 0, sizeof u);
    u.pid = x->count++;
    u.len = len;
    u.buf = malloc(len ? len : 1);
    memcpy(u.buf, buf, len);
    /* read type/seq/flags BEFORE any corruption */
    u.type = len >= 1 && buf[0] >= T_DATA && buf[0] <= T_START_ACK ? buf[0] : 0;
    u.seq  = len >= 4 ? (long)((buf[2] << 8) | buf[3]) : -1;
    u.retx = len >= 2 ? (buf[1] & FLAG_RETX) : 0;
    u.copies = 1;

    uint64_t tidx = type_cnt[u.type]++;
    uint64_t anyidx = u.type ? type_cnt[TY_ANY]++ : tidx;
    uint32_t occ_t = 0, occ_any = 0;
    if (u.seq >= 0) {
        occ_t = ++seq_occ[u.type][u.seq];
        occ_any = u.type ? ++seq_occ[TY_ANY][u.seq] : occ_t;
    }
    ev(now, "IN", d, &u, "tidx=%llu;retx=%d", (unsigned long long)tidx, u.retx);

    /* per-packet generator; fixed draw order */
    uint64_t st = S.seed ^ ((uint64_t)d << 56) ^ u.pid;
    st = splitmix64(&st);
    double r_loss = rng_unit(&st);
    double r_corrupt = rng_unit(&st);
    uint64_t r_bit = splitmix64(&st);
    double r_dup = rng_unit(&st);
    double r_reorder = rng_unit(&st);
    double r_jit = rng_unit(&st);
    u.jitter_us = (int64_t)llround((2.0 * r_jit - 1.0) * S.jitter[d] * 1000.0);

    const rule_t *r = match_rule(u.type, u.seq, tidx, anyidx, occ_t, occ_any);
    if (r) {
        switch (r->action) {
        case A_DROP:
            ev(now, "DROP", d, &u, "reason=rule");
            free(u.buf);
            return;
        case A_CORRUPT: flip_bit(&u, r_bit, now, d); break;
        case A_DUP:     u.copies = 2; ev(now, "DUP", d, &u, "reason=rule"); break;
        case A_DELAY:
            u.extra_us = (int64_t)llround(r->ms * 1000.0);
            ev(now, "DELAY_RULE", d, &u, "extra_us=%lld", (long long)u.extra_us);
            break;
        }
    } else {
        double pl = u.type == T_DATA ? S.loss_data : u.type == T_ACK ? S.loss_ack : 0.0;
        if (r_loss < pl) {
            ev(now, "DROP", d, &u, "reason=loss");
            free(u.buf);
            return;
        }
        if (r_corrupt < S.corrupt) flip_bit(&u, r_bit, now, d);
        if (r_dup < S.duplicate) { u.copies = 2; ev(now, "DUP", d, &u, "reason=prob"); }
        if (r_reorder < S.reorder && !x->has_held) {
            x->held = u;
            x->has_held = 1;
            x->hold_until = now + (int64_t)llround(S.reorder_hold_max_ms * 1000.0);
            ev(now, "HOLD", d, &u, "until=%lld", (long long)x->hold_until);
            return;
        }
    }
    enqueue(d, &u, now);
    if (x->has_held) {            /* held packet goes right after the one that followed it */
        x->has_held = 0;
        ev(now, "RELEASE", d, &x->held, "reason=next;after_pid=%llu", (unsigned long long)u.pid);
        enqueue(d, &x->held, now);
    }
}

static void release_expired(int64_t now)
{
    for (int d = 0; d < 2; d++) {
        dir_t *x = &D[d];
        if (x->has_held && now >= x->hold_until) {
            x->has_held = 0;
            ev(x->hold_until, "RELEASE", d, &x->held, "reason=timeout");
            enqueue(d, &x->held, x->hold_until);
        }
    }
}

static void deliver_due(int64_t now)
{
    while (hn > 0 && heap[0].at <= now) {
        pend_t p = hpop();
        int fd = p.dir == FWD ? fdB : fdA;
        struct sockaddr_in *to = p.dir == FWD ? &rcv_addr : &snd_addr;
        int64_t t = now_us();
        unit_t u;
        memset(&u, 0, sizeof u);
        u.pid = p.pid; u.len = p.len;
        u.type = p.len >= 1 && p.buf[0] >= T_DATA && p.buf[0] <= T_START_ACK ? p.buf[0] : 0;
        u.seq = p.len >= 4 ? (long)((p.buf[2] << 8) | p.buf[3]) : -1;
        if (p.dir == REV && !have_snd) {
            ev(t, "DROP", p.dir, &u, "reason=no_sender_addr");
        } else {
            if (sendto(fd, p.buf, p.len, 0, (struct sockaddr *)to, sizeof *to) < 0 && errno != EAGAIN)
                perror("sendto");
            ev(t, "OUT", p.dir, &u, "copy=%d;deliver_at=%lld;late_us=%lld", p.copy, (long long)p.at,
               (long long)(t - p.at));
        }
        free(p.buf);
    }
}

/* ----------------------------------------------------------------- main */
static void usage(void)
{
    printf(
"usage: emulator --scenario PATH --log PATH [options]\n"
"  --scenario PATH      scenario file (key = value, rule lines)        (required)\n"
"  --seed N             overrides 'seed' from the scenario\n"
"  --set key=value      override any scenario key (repeatable)\n"
"  --sender-port N      port the sender sends to (socket A)    [6000]\n"
"  --receiver-port N    port DATA is forwarded from (socket B) [6001]\n"
"  --receiver HOST:PORT receiver address                       [127.0.0.1:7000]\n"
"  --log PATH           event log (required)\n"
"  --run-dir DIR        also write DIR/effective_scenario.txt\n"
"  --idle-exit-ms N     exit after N ms with no traffic and nothing pending [0 = never]\n"
"  --run-id STR         id written to the log header\n"
"  --spin-us N          busy-wait the last N us before a delivery for timing accuracy\n"
"                       [200 on Linux, 1000 on macOS (+ sleeps sliced to 2 ms)]\n"
"Stops cleanly on SIGINT/SIGTERM. Scenario keys: rate_bps rate_fwd_bps rate_rev_bps delay_ms\n"
"delay_fwd_ms delay_rev_ms jitter_ms jitter_fwd_ms jitter_rev_ms queue_cap loss_data loss_ack\n"
"corrupt duplicate reorder reorder_hold_max_ms seed; rule <drop|delay|corrupt|duplicate>\n"
"<data|ack|start|start_ack|any> <idx=N|idx=A-B|seq=S [occ=N]> [ms=X]\n");
}

int main(int argc, char **argv)
{
    const char *scen = NULL, *logp = NULL, *run_dir = NULL, *run_id = "";
    long sport = 6000, rport = 6001, idle_ms = 0;
#ifdef __APPLE__
    /* macOS coalesces timers (more for longer sleeps): sleep in short slices, wake early, spin */
    long spin_us = 1000;
    const int64_t max_sleep_us = 2000;
#else
    long spin_us = 200;
    const int64_t max_sleep_us = 0;     /* no slicing needed on Linux */
#endif
    const char *seed_s = NULL;
    char **sets = calloc((size_t)argc, sizeof *sets);
    int nsets = 0;
    parse_hostport("127.0.0.1:7000", &rcv_addr);

    static struct option opts[] = {
        {"scenario", 1, 0, 's'}, {"seed", 1, 0, 'S'}, {"set", 1, 0, 'x'},
        {"sender-port", 1, 0, 'a'}, {"receiver-port", 1, 0, 'b'}, {"receiver", 1, 0, 'r'},
        {"log", 1, 0, 'l'}, {"run-dir", 1, 0, 'd'}, {"idle-exit-ms", 1, 0, 'I'},
        {"run-id", 1, 0, 'i'}, {"spin-us", 1, 0, 'P'}, {"help", 0, 0, 'h'}, {0, 0, 0, 0}};
    int c;
    while ((c = getopt_long(argc, argv, "", opts, NULL)) != -1) {
        switch (c) {
        case 'P': if (parse_long(optarg, 0, 1000000, &spin_us)) die_usage("emulator", "bad --spin-us"); break;
        case 's': scen = optarg; break;
        case 'S': seed_s = optarg; break;
        case 'x': sets[nsets++] = optarg; break;
        case 'a': if (parse_long(optarg, 1, 65535, &sport)) die_usage("emulator", "bad --sender-port"); break;
        case 'b': if (parse_long(optarg, 1, 65535, &rport)) die_usage("emulator", "bad --receiver-port"); break;
        case 'r': if (parse_hostport(optarg, &rcv_addr)) die_usage("emulator", "bad --receiver"); break;
        case 'l': logp = optarg; break;
        case 'd': run_dir = optarg; break;
        case 'I': if (parse_long(optarg, 0, 36000000, &idle_ms)) die_usage("emulator", "bad --idle-exit-ms"); break;
        case 'i': run_id = optarg; break;
        case 'h': usage(); return 0;
        default:  usage(); return 1;
        }
    }
    if (!scen || !logp) die_usage("emulator", "--scenario and --log are required");

    scen_defaults();
    load_scenario(scen);
    for (int i = 0; i < nsets; i++) {
        char kv[256];
        snprintf(kv, sizeof kv, "%s", sets[i]);
        char *eq = strchr(kv, '=');
        if (!eq) die_usage("emulator", "--set expects key=value");
        *eq = '\0';
        if (set_key(trim(kv), trim(eq + 1))) {
            fprintf(stderr, "emulator: bad --set %s\n", sets[i]);
            return 1;
        }
    }
    if (seed_s && set_key("seed", seed_s)) die_usage("emulator", "bad --seed");

    if (log_open(&L, logp, 'E')) { perror(logp); return 1; }
    char ra[64];
    sockaddr_str(&rcv_addr, ra, sizeof ra);
    log_hdr(&L, "prog=emulator run_id=%s start_us=%lld", run_id, (long long)now_us());
    log_hdr(&L, "config scenario=%s sender_port=%ld receiver_port=%ld receiver=%s idle_exit_ms=%ld spin_us=%ld",
            scen, sport, rport, ra, idle_ms, spin_us);
    dump_scenario(L.f, "# scenario ");
    log_hdr(&L, "t_us,prog,event,dir,type,seq,abs,plen,bytes,info");
    if (run_dir) {
        char p[1024];
        snprintf(p, sizeof p, "%s/effective_scenario.txt", run_dir);
        FILE *f = fopen(p, "w");
        if (f) { dump_scenario(f, ""); fclose(f); }
    }

    for (int t = 0; t < 5; t++) seq_occ[t] = calloc(65536, sizeof(uint32_t));
    for (int d = 0; d < 2; d++) D[d].ring = calloc((size_t)S.queue_cap, sizeof(int64_t));

    install_signals();
    fdA = udp_socket_bound((uint16_t)sport);
    fdB = udp_socket_bound((uint16_t)rport);
    if (fdA < 0 || fdB < 0) { perror("socket/bind"); return 1; }

    static uint8_t buf[MAX_DGRAM + 1];
    int64_t last_rx = now_us();
    while (!g_stop) {
        int64_t dl = -1;
        if (hn > 0) dl = heap[0].at;
        for (int d = 0; d < 2; d++)
            if (D[d].has_held && (dl < 0 || D[d].hold_until < dl)) dl = D[d].hold_until;
        int idle_check = idle_ms > 0 && hn == 0 && !D[0].has_held && !D[1].has_held;
        if (idle_check) {
            int64_t idl = last_rx + idle_ms * 1000;
            if (dl < 0 || idl < dl) dl = idl;
        }
        /* sleep until spin_us before the deadline, then poll with a zero timeout (spin) */
        if (dl >= 0) {
            dl -= spin_us;
            int64_t t = now_us();
            if (dl < t) dl = t;
            if (max_sleep_us > 0 && dl - t > max_sleep_us) dl = t + max_sleep_us;
        }
        int ra_, rb_;
        wait_readable(fdA, fdB, dl, &ra_, &rb_);

        if (ra_) {
            struct sockaddr_in src;
            socklen_t sl = sizeof src;
            ssize_t n;
            while ((n = recvfrom(fdA, buf, sizeof buf, 0, (struct sockaddr *)&src, &sl)) >= 0) {
                int64_t t = now_us();
                last_rx = t;
                if (!have_snd || src.sin_port != snd_addr.sin_port || src.sin_addr.s_addr != snd_addr.sin_addr.s_addr) {
                    snd_addr = src;
                    have_snd = 1;
                    char sa[64];
                    sockaddr_str(&src, sa, sizeof sa);
                    log_ev(&L, t, "PEER", "fwd", 0, -1, -1, -1, -1, "sender=%s", sa);
                }
                release_expired(t);
                on_datagram(FWD, buf, (size_t)n, t);
                sl = sizeof src;
            }
        }
        if (rb_) {
            ssize_t n;
            while ((n = recv(fdB, buf, sizeof buf, 0)) >= 0) {
                int64_t t = now_us();
                last_rx = t;
                release_expired(t);
                on_datagram(REV, buf, (size_t)n, t);
            }
        }
        int64_t now = now_us();
        release_expired(now);
        deliver_due(now);
        if (idle_ms > 0 && hn == 0 && !D[0].has_held && !D[1].has_held && now >= last_rx + idle_ms * 1000)
            break;
    }
    log_ev(&L, now_us(), "EXIT", 0, 0, -1, -1, -1, -1, "pending=%zu;reason=%s", hn, g_stop ? "signal" : "idle");
    log_close(&L);
    return 0;
}
