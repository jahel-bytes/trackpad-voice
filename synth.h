#include "haptic.h"
#include <mach/mach_time.h>
extern CFTypeRef MTActuationCreateFromDictionary(CFDictionaryRef d, CFTypeRef x);
extern IOReturn MTActuationActuate(CFTypeRef actuation, MTActuatorRef a, uint32_t u, float f1, float f2);
typedef struct { int square; double amp, delay_ms, dur_ms, hz; } Tone;
static void num_(CFMutableDictionaryRef d, CFStringRef k, double v){ CFNumberRef n = CFNumberCreate(0, kCFNumberDoubleType, &v); CFDictionarySetValue(d, k, n); CFRelease(n); }
static CFMutableDictionaryRef mdict_(void){ return CFDictionaryCreateMutable(0, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks); }
static CFTypeRef burst(double click_amp, const Tone *t, int n){
    CFMutableDictionaryRef bw = mdict_(); num_(bw, CFSTR("Amplitude"), click_amp); num_(bw, CFSTR("DurationMS"), 3.0); CFDictionarySetValue(bw, CFSTR("Type"), CFSTR("Gaussian"));
    CFMutableArrayRef tones = CFArrayCreateMutable(0, 0, &kCFTypeArrayCallBacks);
    for (int i = 0; i < n; i++) { CFMutableDictionaryRef d = mdict_(); num_(d, CFSTR("Amplitude"), t[i].amp > 1 ? 1 : t[i].amp); num_(d, CFSTR("DelayMS"), t[i].delay_ms);
        num_(d, CFSTR("DurationMS"), t[i].dur_ms); num_(d, CFSTR("FrequencykHz"), t[i].hz / 1000.0); CFDictionarySetValue(d, CFSTR("Type"), t[i].square ? CFSTR("Square") : CFSTR("Sine"));
        CFArrayAppendValue(tones, d); CFRelease(d); }
    CFMutableDictionaryRef m = mdict_(); num_(m, CFSTR("Light"), 1); num_(m, CFSTR("Medium"), 1); num_(m, CFSTR("Firm"), 1);
    CFMutableDictionaryRef d = mdict_(); CFDictionarySetValue(d, CFSTR("BaseWaveform"), bw); CFDictionarySetValue(d, CFSTR("Tones"), tones);
    CFDictionarySetValue(d, CFSTR("BaseMultipliers"), m); CFDictionarySetValue(d, CFSTR("ToneMultipliers"), m);
    CFTypeRef r = MTActuationCreateFromDictionary(d, NULL); CFRelease(d); CFRelease(bw); CFRelease(tones); CFRelease(m); return r;
}
static uint64_t ms2abs(double ms){ static mach_timebase_info_data_t tb; if(!tb.denom) mach_timebase_info(&tb); return (uint64_t)(ms * 1e6 * tb.denom / tb.numer); }
