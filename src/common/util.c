/* util.c - see util.h */
#include "util.h"

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

volatile sig_atomic_t g_stop = 0;

/* ------------------------------------------------------------------ clock */
int64_t now_us(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000000 + ts.tv_nsec / 1000;
}

/* -------------------------------------------------------------------- log */
#define LOG_BUF (4 << 20)

int log_open(logger_t *L, const char *path, char prog)
{
    L->prog = prog;
    L->f = fopen(path, "w");
    if (!L->f) return -1;
    setvbuf(L->f, NULL, _IOFBF, LOG_BUF);
    return 0;
}

void log_hdr(logger_t *L, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    fputs("# ", L->f);
    vfprintf(L->f, fmt, ap);
    fputc('\n', L->f);
    va_end(ap);
}

static void put_num(FILE *f, long v)
{
    if (v >= 0) fprintf(f, "%ld", v);
}

void log_ev(logger_t *L, int64_t t, const char *event, const char *dir, const char *type,
            long seq, long abs, long plen, long bytes, const char *info_fmt, ...)
{
    FILE *f = L->f;
    fprintf(f, "%lld,%c,%s,%s,%s,", (long long)t, L->prog, event, dir ? dir : "", type ? type : "");
    put_num(f, seq);  fputc(',', f);
    put_num(f, abs);  fputc(',', f);
    put_num(f, plen); fputc(',', f);
    put_num(f, bytes); fputc(',', f);
    if (info_fmt && *info_fmt) {
        va_list ap;
        va_start(ap, info_fmt);
        vfprintf(f, info_fmt, ap);
        va_end(ap);
    }
    fputc('\n', f);
}

void log_close(logger_t *L)
{
    if (L->f) { fflush(L->f); fclose(L->f); L->f = NULL; }
}

/* ------------------------------------------------------------------- PRNG */
uint64_t splitmix64(uint64_t *state)
{
    uint64_t z = (*state += 0x9E3779B97F4A7C15ull);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    return z ^ (z >> 31);
}

double rng_unit(uint64_t *state)
{
    return (double)(splitmix64(state) >> 11) * (1.0 / 9007199254740992.0);   /* 2^53 */
}

/* ---------------------------------------------------------------- sockets */
int parse_hostport(const char *s, struct sockaddr_in *out)
{
    char host[64];
    const char *colon = strrchr(s, ':');
    if (!colon || (size_t)(colon - s) >= sizeof host) return -1;
    memcpy(host, s, (size_t)(colon - s));
    host[colon - s] = '\0';
    long port;
    if (parse_long(colon + 1, 1, 65535, &port)) return -1;
    memset(out, 0, sizeof *out);
    out->sin_family = AF_INET;
    out->sin_port = htons((uint16_t)port);
    if (inet_pton(AF_INET, host, &out->sin_addr) != 1) return -1;
    return 0;
}

int udp_socket_bound(uint16_t port)
{
    int fd = socket(AF_INET, SOCK_DGRAM, 0);
    if (fd < 0) return -1;
    int sz = 4 << 20;   /* large buffers: loopback must never drop on its own */
    setsockopt(fd, SOL_SOCKET, SO_RCVBUF, &sz, sizeof sz);
    setsockopt(fd, SOL_SOCKET, SO_SNDBUF, &sz, sizeof sz);
    struct sockaddr_in a;
    memset(&a, 0, sizeof a);
    a.sin_family = AF_INET;
    a.sin_port = htons(port);
    a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (bind(fd, (struct sockaddr *)&a, sizeof a) < 0) { close(fd); return -1; }
    int fl = fcntl(fd, F_GETFL, 0);
    fcntl(fd, F_SETFL, fl | O_NONBLOCK);
    return fd;
}

void sockaddr_str(const struct sockaddr_in *a, char *buf, size_t n)
{
    char ip[INET_ADDRSTRLEN];
    inet_ntop(AF_INET, &a->sin_addr, ip, sizeof ip);
    snprintf(buf, n, "%s:%u", ip, ntohs(a->sin_port));
}

int wait_readable(int fd1, int fd2, int64_t deadline_us, int *r1, int *r2)
{
    fd_set rs;
    FD_ZERO(&rs);
    int mx = -1;
    if (fd1 >= 0) { FD_SET(fd1, &rs); mx = fd1; }
    if (fd2 >= 0) { FD_SET(fd2, &rs); if (fd2 > mx) mx = fd2; }
    struct timespec ts, *tp = NULL;
    if (deadline_us >= 0) {
        int64_t d = deadline_us - now_us();
        if (d < 0) d = 0;
        ts.tv_sec = (time_t)(d / 1000000);
        ts.tv_nsec = (long)(d % 1000000) * 1000;
        tp = &ts;
    }
    *r1 = *r2 = 0;
    int n = pselect(mx + 1, &rs, NULL, NULL, tp, NULL);
    if (n <= 0) return 0;      /* timeout or EINTR */
    if (fd1 >= 0 && FD_ISSET(fd1, &rs)) *r1 = 1;
    if (fd2 >= 0 && FD_ISSET(fd2, &rs)) *r2 = 1;
    return 1;
}

/* ---------------------------------------------------------------- signals */
static void on_sig(int s) { (void)s; g_stop = 1; }

void install_signals(void)
{
    struct sigaction sa;
    memset(&sa, 0, sizeof sa);
    sa.sa_handler = on_sig;
    sigemptyset(&sa.sa_mask);
    sigaction(SIGINT, &sa, NULL);
    sigaction(SIGTERM, &sa, NULL);
}

/* ------------------------------------------------------------------- misc */
int parse_long(const char *s, long lo, long hi, long *out)
{
    char *end;
    errno = 0;
    long v = strtol(s, &end, 10);
    if (errno || end == s || *end || v < lo || v > hi) return -1;
    *out = v;
    return 0;
}

int parse_double(const char *s, double lo, double hi, double *out)
{
    char *end;
    errno = 0;
    double v = strtod(s, &end);
    if (errno || end == s || *end || v < lo || v > hi) return -1;
    *out = v;
    return 0;
}

void die_usage(const char *prog, const char *msg)
{
    fprintf(stderr, "%s: %s (see --help)\n", prog, msg);
    exit(1);
}
