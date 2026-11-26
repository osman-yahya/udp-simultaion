/* util.h - clock, event log, PRNG, sockets, signals. */
#ifndef UTIL_H
#define UTIL_H

#include <netinet/in.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>

/* ---- clock: CLOCK_MONOTONIC in microseconds (comparable across processes) ---- */
int64_t now_us(void);

/* ---- event log ----
 * Line format:  t_us,prog,event,dir,type,seq,abs,plen,bytes,info
 * Empty numeric columns are passed as -1.  info is "k=v;k=v" (never commas). */
typedef struct {
    FILE *f;
    char  prog;          /* 'S', 'R', 'E' */
} logger_t;

int  log_open(logger_t *L, const char *path, char prog);
void log_hdr(logger_t *L, const char *fmt, ...);     /* writes "# ...\n" */
void log_ev(logger_t *L, int64_t t, const char *event, const char *dir, const char *type,
            long seq, long abs, long plen, long bytes, const char *info_fmt, ...);
void log_close(logger_t *L);

/* ---- PRNG: splitmix64 (own implementation, no rand()) ---- */
uint64_t splitmix64(uint64_t *state);
double   rng_unit(uint64_t *state);            /* uniform in [0,1) */

/* ---- sockets ---- */
int  parse_hostport(const char *s, struct sockaddr_in *out);   /* "127.0.0.1:6000" */
int  udp_socket_bound(uint16_t port);                         /* bound to 127.0.0.1, nonblocking */
void sockaddr_str(const struct sockaddr_in *a, char *buf, size_t n);

/* wait until fd is readable or deadline (absolute, us; <0 = forever). 1 readable, 0 timeout */
int  wait_readable(int fd1, int fd2, int64_t deadline_us, int *r1, int *r2);

/* ---- signals: SIGINT/SIGTERM set g_stop ---- */
extern volatile sig_atomic_t g_stop;
void install_signals(void);

/* ---- misc ---- */
int    parse_long(const char *s, long lo, long hi, long *out);
int    parse_double(const char *s, double lo, double hi, double *out);
void   die_usage(const char *prog, const char *msg);

#endif
