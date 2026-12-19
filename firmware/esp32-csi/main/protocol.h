#pragma once

#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#define CSI_BYTES 128
#define ROW_CAPACITY 896
#define CONFIG_CAPACITY 208

typedef struct {
    uint32_t sequence, timestamp;
    int rssi, rate, mode, mcs, bw, smoothing, sounding, aggregation, stbc, fec;
    int sgi, noise, ampdu, channel, secondary, ant, sig_len, invalid;
    int8_t data[CSI_BYTES];
} sample_t;

// The MAC column stays in place for compatibility, with a fixed placeholder.
static inline int format_row(char *out, size_t capacity, const sample_t *s) {
    int n = snprintf(out, capacity,
        "CSI_DATA,%lu,00:00:00:00:00:00,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%lu,%d,%d,%d,128,%d,\"[",
        (unsigned long)s->sequence, s->rssi, s->rate, s->mode, s->mcs, s->bw,
        s->smoothing, s->sounding, s->aggregation, s->stbc, s->fec, s->sgi, s->noise,
        s->ampdu, s->channel, s->secondary, (unsigned long)s->timestamp,
        s->ant, s->sig_len, s->mode, s->invalid);
    if (n < 0 || (size_t)n >= capacity) return -1;
    for (size_t i=0; i<CSI_BYTES; i++) {
        int k = snprintf(out+n, capacity-n, "%s%d", i ? "," : "", (int)s->data[i]);
        if (k < 0 || (size_t)k >= capacity-n) return -1;
        n += k;
    }
    if (capacity-n < 4) return -1;
    memcpy(out+n, "]\"\n", 4);
    return n+3;
}

static inline int nibble(char c) {
    if (c >= '0' && c <= '9') return c-'0';
    if (c >= 'a' && c <= 'f') return c-'a'+10;
    return -1;
}

static inline bool unpack(const char *hex, size_t len, uint8_t *out, size_t min, size_t max) {
    if (len%2 || len/2 < min || len/2 > max) return false;
    for (size_t i=0; i<len; i+=2) {
        int hi=nibble(hex[i]), lo=nibble(hex[i+1]);
        if (hi < 0 || lo < 0 || !(hi || lo)) return false;
        out[i/2]=(uint8_t)(hi*16+lo);
    }
    return true;
}

// Only accept a complete command addressed to this receiver. No echo.
static inline bool parse_setup(const char *line, uint8_t ssid[32], uint8_t pass[64]) {
    if (strncmp(line, "CDPR1 ", 6)) return false;
    const char *sep=strchr(line+6, ' ');
    if (!sep) return false;
    return unpack(line+6, sep-line-6, ssid, 1, 32)
        && unpack(sep+1, strlen(sep+1), pass, 8, 63);
}
