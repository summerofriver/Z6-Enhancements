#ifndef V5_PHOTO_WORKER_H
#define V5_PHOTO_WORKER_H
#include <stdbool.h>
#include <stdint.h>
typedef void (*V5Action)(uint32_t events);
typedef struct {
    uint32_t task[16];
    uint32_t profile[7];
    uint32_t state;
} V5Worker;
/* Only a serialized photo startup owner can create a worker; zeroed, private,
 * permanent 96-byte context. Never free or retry partial construction. */
bool v5_worker_start(V5Worker *, V5Action);
void v5_worker_wake(void *ctx);
#endif
