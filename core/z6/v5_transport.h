#ifndef PHOTO_V5_TRANSPORT_H
#define PHOTO_V5_TRANSPORT_H
#include "relative.h"

/* Complete C3.80 V5 replay only. Called by the serialized photo worker.
 * The V8 arbiter word is allocated by its owner, not a firmware constant. */
typedef struct {
    Relative request;
    RelativeGate gate;
    RelativeCallback callback;
    const volatile uint32_t *reservation;
    TouchMfShellHost display;
    uint32_t attempts;
    uint32_t admission;
    RelativeCallback wheel_owner;
} V5Transport;

/* Keep the pair alive together. The callback must forward into request. */
bool v5_photo_event(V5Transport *, PhotoEntry *, PhotoEvent, const PhotoBoot *);
bool v5_poll(V5Transport *);
bool v5_wheel_available(const V5Transport *);
bool v5_wheel_service_ready(void);
bool v5_wheel_retired(void);
/* Cooperative entry only. Stock callers must actually use the same binding. */
uint32_t v5_sequence_start(V5Transport *, uintptr_t callback);
uint32_t v5_wheel_step(V5Transport *,const RelativeStep *,RelativeCallback);
#endif
