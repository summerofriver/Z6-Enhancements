#ifndef V6_WHEEL_H
#define V6_WHEEL_H
#include <stdbool.h>
#include <stdint.h>

#define V6_WHEEL_ABI 1u
#define V6_WHEEL_MAX_RECTS 32u

typedef enum { V6_OK,V6_BUSY,V6_INVALID,V6_STALE,V6_PINNED,V6_FAILED_CLEAN } V6Result;
typedef enum { V6_TOUCH_DOWN,V6_TOUCH_MOVE,V6_TOUCH_UP,V6_TOUCH_CANCEL } V6TouchPhase;
typedef enum { V6_PASS,V6_CONSUME,V6_BACKPRESSURE } V6Route;
typedef enum { V6_LEAVE,V6_QUIESCE,V6_RESUME,V6_REFRESH } V6Notification;
typedef enum { V6_NONE,V6_PARTIAL,V6_OWNED,V6_UNCERTAIN } V6Ownership;
typedef enum { V6_WORKER,V6_PUBLICATION } V6Resource;
typedef enum { V6_DISPATCH_ACCEPTED,V6_DISPATCH_REJECTED,V6_DISPATCH_FAULT } V6Dispatch;
typedef enum { V6_DONE,V6_END,V6_FOCUS_FAULT } V6Completion;
typedef enum { V6_IDLE,V6_STARTING,V6_RUNNING,V6_DRAINING } V6Lifecycle;

typedef struct { uint16_t left, top, right, bottom; } V6WheelRect; /* half-open, 720×480 */
typedef struct {
    V6WheelRect tab, band;
    uint8_t units_per_raw_step, maximum_step, tab_tap_slop;
} V6WheelConfig;
typedef struct {
    uint32_t contact;
    uint16_t raw_x, raw_y;   /* 1024×682 top-origin; out-of-range is invalid */
    uint8_t contacts;        /* active contacts remaining after this report */
    V6TouchPhase phase;
} V6WheelTouch;
typedef struct {
    uint32_t page, surface;  /* nonzero generations, unique during borrow; not addresses */
    bool photo_live, lcd_live, controls_blocked;
} V6WheelSnapshot;
typedef struct { V6WheelRect rect; uint32_t argb; } V6WheelFill;
typedef struct {
    uint32_t page, surface, generation;
    uint8_t count;
    bool expanded, erase;
    V6WheelFill fill[V6_WHEEL_MAX_RECTS];
} V6WheelFrame;
typedef struct {
    uint32_t generation, sequence, timestamp_ms;
    int8_t steps;           /* abstract lens units, negative/positive; not calibrated */
} V6WheelPacket;
typedef struct { uint32_t generation, sequence; V6Completion code; } V6WheelReceipt;
typedef struct { V6Ownership state; uint32_t token; } V6WheelLease;
typedef struct {
    void *ctx;
    uint32_t (*now_ms)(void *);
    bool (*snapshot)(void *,V6WheelSnapshot *);
    bool (*present)(void *,const V6WheelFrame *);
    /* NULL = packet-only. REJECTED guarantees no eventual completion;
     * FAULT is ambiguous and pins the exact receipt like ACCEPTED. */
    V6Dispatch (*relative)(void *,const V6WheelPacket *);
    void (*acquire)(void *,V6Resource,uint32_t generation,V6WheelLease *);
    bool (*retire)(void *,V6Resource,uint32_t generation,uint32_t token);
} V6WheelHost;
typedef struct {
    V6Lifecycle life;
    uint32_t generation;
    int16_t phase;
    bool admitted, expanded, owns_touch, fault, packet_ready, in_flight;
} V6WheelState;

/* Static work memory. Zero-initialize first; don't write fields from the host.
 * All APIs, including completion, use a single serialized owner. Callback
 * arguments are borrowed only for the call. Reentry gets BUSY/BACKPRESSURE,
 * except QUIESCE can cancel startup. No device, thread, or clock is created. */
typedef struct {
    V6WheelConfig cfg;
    V6WheelHost host;
    V6WheelLease worker, publication;
    V6WheelFrame frame;
    V6WheelPacket packet;
    uint32_t generation, sequence, inflight_sequence, inflight_generation;
    uint32_t page, surface, drawn_page, drawn_surface, touch_id;
    uint16_t start_raw_x, start_raw_y, last_raw_x;
    int16_t phase, delta;
    uint8_t touch_owner;
    V6Lifecycle life;
    bool initialized, busy, cancelled, admitted, expanded, dirty, drawn, erase;
    bool fault, packet_ready, in_flight, blocked, new_down_after_cancel, drawn_expanded;
} V6Wheel;

void v6_wheel_default_config(V6WheelConfig *);
V6Result v6_wheel_init(V6Wheel *,const V6WheelConfig *,const V6WheelHost *);
V6Result v6_wheel_start(V6Wheel *);
V6Route v6_wheel_post_touch(V6Wheel *,const V6WheelTouch *);
V6Result v6_wheel_worker_step(V6Wheel *);
V6Result v6_wheel_notify(V6Wheel *,V6Notification);
V6Result v6_wheel_retire(V6Wheel *);
V6Result v6_wheel_get_state(const V6Wheel *,V6WheelState *);
V6Result v6_wheel_take_packet(V6Wheel *,V6WheelPacket *);
V6Result v6_wheel_complete(V6Wheel *,const V6WheelReceipt *);
#endif
