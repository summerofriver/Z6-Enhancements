#ifndef PHOTO_RELATIVE_H
#define PHOTO_RELATIVE_H
#include "photo_entry.h"
#if TOUCH_MF_STAGE_LEVEL != 3
#error "Relative backend requires Stage 3"
#endif

typedef struct { uint8_t far, reserved; uint16_t amount; } RelativeStep;
typedef void (*RelativeCallback)(uint32_t event, const uint8_t *status);
typedef uint32_t (*RelativeGate)(const RelativeStep *, RelativeCallback);
typedef struct {
    RelativeStep input;
    TouchMfShellReceipt receipt;
    TouchMfShellDone done;
    void *ctx;
    bool pending, blocked, received, retired;
} Relative;

/* Serialized replay. Bind one persistent callback per service. A real RTOS
 * must serialize publication and completion, and prove callback retirement. */
uint16_t relative_send(Relative *, RelativeGate, RelativeCallback,
                       const TouchMfShellSubmit *);
void relative_receive(Relative *, uint32_t event, const uint8_t *status);
bool relative_drain(Relative *, bool native_retired);
bool relative_recover(Relative *, const TouchMfShellU64 *abandoned);
bool relative_owns(const Relative *, RelativeCallback expected, RelativeCallback slot);
#endif
