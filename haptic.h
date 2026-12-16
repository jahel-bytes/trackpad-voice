#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOKitLib.h>
#include <stdio.h>
#include <stdint.h>

typedef CFTypeRef MTActuatorRef;
extern MTActuatorRef MTActuatorCreateFromDeviceID(uint64_t deviceID);
extern IOReturn MTActuatorOpen(MTActuatorRef a);
extern IOReturn MTActuatorClose(MTActuatorRef a);
extern IOReturn MTActuatorActuate(MTActuatorRef a, int32_t actuationID, uint32_t unk1, float unk2, float unk3);

static uint64_t find_multitouch_id(void) {
    io_iterator_t it;
    if (IOServiceGetMatchingServices(kIOMainPortDefault, IOServiceMatching("AppleMultitouchDevice"), &it) != KERN_SUCCESS) return 0;
    io_object_t svc; uint64_t id = 0;
    while ((svc = IOIteratorNext(it))) {
        CFTypeRef p = IORegistryEntryCreateCFProperty(svc, CFSTR("Multitouch ID"), kCFAllocatorDefault, 0);
        CFTypeRef act = IORegistryEntryCreateCFProperty(svc, CFSTR("ActuationSupported"), kCFAllocatorDefault, 0);
        if (p && act == kCFBooleanTrue) CFNumberGetValue(p, kCFNumberSInt64Type, &id);
        if (p) CFRelease(p);
        if (act) CFRelease(act);
        IOObjectRelease(svc);
        if (id) break;
    }
    IOObjectRelease(it);
    return id;
}

static MTActuatorRef open_actuator(void) {
    uint64_t id = find_multitouch_id();
    if (!id) { fprintf(stderr, "no haptic trackpad found\n"); return NULL; }
    MTActuatorRef a = MTActuatorCreateFromDeviceID(id);
    if (!a) { fprintf(stderr, "MTActuatorCreateFromDeviceID failed\n"); return NULL; }
    IOReturn r = MTActuatorOpen(a);
    if (r != kIOReturnSuccess) { fprintf(stderr, "MTActuatorOpen failed: 0x%x\n", r); return NULL; }
    return a;
}
