// happlay: play a burst schedule (from analyze.py on stdin) on the trackpad
#include "synth.h"
#include <stdlib.h>
typedef struct { double t; CFTypeRef b; } Ev;
int main(void){
    int cap = 4096, n = 0; Ev *ev = malloc(sizeof(Ev) * cap); double t, click; int k;
    while (scanf("%lf %lf %d", &t, &click, &k) == 3) {
        Tone tn[16]; if (k > 16) return 1;
        for (int i = 0; i < k; i++) if (scanf("%d %lf %lf %lf %lf", &tn[i].square, &tn[i].amp, &tn[i].delay_ms, &tn[i].dur_ms, &tn[i].hz) != 5) return 1;
        if (n == cap) ev = realloc(ev, sizeof(Ev) * (cap *= 2));
        ev[n++] = (Ev){ t, burst(click, tn, k) };
    }
    MTActuatorRef a = open_actuator(); if (!a) return 1;
    uint64_t start = mach_absolute_time() + ms2abs(100); int late = 0;
    for (int i = 0; i < n; i++) {
        uint64_t due = start + ms2abs(ev[i].t);
        if (mach_absolute_time() > due + ms2abs(15)) { late++; continue; }
        mach_wait_until(due); MTActuationActuate(ev[i].b, a, 0, 1, 1);
    }
    fprintf(stderr, "%d bursts, %d late\n", n, late); MTActuatorClose(a);
}
