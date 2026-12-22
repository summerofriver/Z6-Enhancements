#ifndef TOUCH_MF_CORE_H
#define TOUCH_MF_CORE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifndef TOUCH_MF_STAGE_LEVEL
#define TOUCH_MF_STAGE_LEVEL 1
#endif
#if TOUCH_MF_STAGE_LEVEL != 1 && TOUCH_MF_STAGE_LEVEL != 2 && TOUCH_MF_STAGE_LEVEL != 3
#error "TOUCH_MF_STAGE_LEVEL must be 1, 2, or 3"
#endif

enum { TOUCH_MF_HUD_W = 720, TOUCH_MF_HUD_H = 480,
       TOUCH_MF_RAW_W = 1024, TOUCH_MF_RAW_H = 682,
       TOUCH_MF_STABLE_MS = 150, TOUCH_MF_DEFAULT_STEP = 512 };
enum { TOUCH_MF_OK = 0x2001, TOUCH_MF_ENDPOINT = 0xA00C, TOUCH_MF_NOT_READY = 0x1E };

typedef struct { int16_t left, top, right, bottom; } touch_mf_rect;
typedef struct { uint16_t x, y, w, h; } touch_mf_gpu_rect;
typedef struct { uint16_t x, y; } touch_mf_point;
typedef struct { touch_mf_rect near, far; uint16_t step, slop; } touch_mf_config;

typedef enum { TOUCH_MF_STOCK, TOUCH_MF_INTERCEPT } touch_mf_route;
typedef enum { TOUCH_MF_NONE, TOUCH_MF_NEAR, TOUCH_MF_FAR } touch_mf_direction;
typedef enum { TOUCH_MF_DOWN, TOUCH_MF_MOVE, TOUCH_MF_UP, TOUCH_MF_CANCEL } touch_mf_phase;
typedef enum { TOUCH_MF_AREA_UNKNOWN, TOUCH_MF_AREA_FX, TOUCH_MF_AREA_DX,
               TOUCH_MF_AREA_4_3, TOUCH_MF_AREA_2_39_1,
               TOUCH_MF_AREA_OTHER } touch_mf_area;
typedef enum { TOUCH_MF_PAGE_LEAVE, TOUCH_MF_BACKEND_STOP, TOUCH_MF_SLEEP,
               TOUCH_MF_DISPLAY_CHANGE, TOUCH_MF_HIDE, TOUCH_MF_SHUTDOWN } touch_mf_event_kind;

typedef struct {
    touch_mf_phase phase;
    bool has_point, has_contacts, has_id;
    int32_t x, y, contacts;
    uint32_t id;
} touch_mf_touch;

typedef struct {
    /* Nonzero, opaque identities. Page and HUD generations change on replacement,
       even if canvas identity (e.g. a reusable buffer) remains the same. */
    uint64_t page_epoch, hud_epoch, canvas;
    touch_mf_area area;
    bool photo_live, aspect_3_2, lcd_selected, lcd_active;
    /* Set only when all overlay flags below have reliable current values. */
    bool overlays_known;
    bool lv_zoom, i_overlay, disp_transition, self_timer, bracketing, system_popup;
    bool af_s, lens_valid, receiver_valid, priority_input, focus_shift_busy;
    uint8_t service, remote_request;
} touch_mf_snapshot;

typedef struct { touch_mf_direction direction; touch_mf_gpu_rect rect;
                 uint8_t alpha; bool pressed; } touch_mf_fill;
typedef bool (*touch_mf_completion)(void *ctx, uint64_t generation, uint16_t code);

/*
 * Host/mock boundary: only the serialized owner may call the core, except
 * touch_mf_quiesce(). Host snapshot/present/retired must not reenter the core;
 * submit may call completion inline and deliver a serialized lifecycle event.
 * Initialization acquire may attempt reentry (it is rejected).
 *
 * publish_quiesce and quiesce_epoch are platform-provided nonblocking atomic
 * publication/load of a single monotonically increasing token, with no reuse
 * while any client can still hold an old token. They are the only concurrently
 * callable callbacks here. The core/host remain allocated and the configured
 * vtable immutable while any emitter can run. Plain or volatile loads do not
 * implement this contract in a multithreaded port. A single-thread mock may
 * use ordinary loads/stores because it has no concurrent accesses.
 *
 * present and submit must perform target/authorization validation at acceptance
 * in the same owner domain, rechecking the shared quiesce token and the current
 * target/guards. Returning false from present means the whole batch was rejected.
 * If the host defers accepted work, it must discard a stale token/owner at
 * execution or guarantee ownership through execution. Snapshot is not a lease.
 * Present is try-only: no lock wait, completion wait, or retry in shutdown paths.
 * No callback is a device operation in this standalone library.
 */
typedef struct {
    void *ctx;
    bool (*snapshot)(void *ctx, touch_mf_snapshot *out);
    bool (*present)(void *ctx, const touch_mf_snapshot *target,
                    uint64_t local_epoch, uint64_t quiesce_epoch,
                    const touch_mf_fill fills[2]);
    uint16_t (*submit)(void *ctx, const touch_mf_snapshot *target,
                       uint64_t local_epoch, uint64_t quiesce_epoch,
                       touch_mf_direction direction, uint16_t step,
                       uint64_t generation, touch_mf_completion done, void *done_ctx);
    bool (*retired)(void *ctx, uint64_t generation);
    uint64_t (*quiesce_epoch)(void *ctx);
    void (*publish_quiesce)(void *ctx);
} touch_mf_host;

typedef struct {
    void *ctx;
    bool (*acquire)(void *ctx);
    void (*undo)(void *ctx); /* including the stage whose acquire failed */
} touch_mf_init_stage;

/* Zero-initialize once and configure before publication; storage stays fixed
 * until all callbacks and publishers have retired. Do not reconfigure live storage. */
typedef struct { uint64_t page, hud, canvas; } touch_mf_owner;
#if TOUCH_MF_STAGE_LEVEL >= 2
typedef struct {
    touch_mf_owner owner;
    touch_mf_point start;
    touch_mf_route route;
    touch_mf_direction direction;
    uint32_t id, seen_ids[2];
    uint8_t seen_count, held_mask;
    bool present, valid, has_id, overflow, erased_for_cancel;
} touch_mf_gesture;
#endif
typedef struct {
    touch_mf_host host;
    touch_mf_config config;
    touch_mf_rect shield;
    touch_mf_owner observed_owner, drawn_owner;
    uint64_t local_epoch, draw_epoch, quiesce_seen;
    uint32_t stable_since;
    touch_mf_area observed_area;
    bool configured, initialized, initializing, entered, active, quiesced;
    bool observed, observed_lcd, drawn, force_redraw, stable, exhausted;
#if TOUCH_MF_STAGE_LEVEL >= 2
    touch_mf_gesture gesture;
    uint32_t tail_ids[2];
    uint8_t tail_count;
    touch_mf_route tail_route;
#endif
#if TOUCH_MF_STAGE_LEVEL >= 3
    touch_mf_owner pending_owner;
    uint64_t serial, submitted_gen;
    uint16_t inline_code;
    touch_mf_direction pending;
    bool protected, abandoned, submitting, inline_ready, recovering;
#endif
} touch_mf_core;
typedef touch_mf_core TouchMfCtx;

touch_mf_config touch_mf_default_config(touch_mf_rect near, touch_mf_rect far);
bool touch_mf_rect_valid(touch_mf_rect rect);
bool touch_mf_rect_gpu(touch_mf_rect rect, touch_mf_gpu_rect *out);
bool touch_mf_normalize(int32_t x, int32_t y, touch_mf_point *out);
bool touch_mf_configure(touch_mf_core *core, const touch_mf_config *config,
                        const touch_mf_host *host);
bool touch_mf_initialize(touch_mf_core *core, const touch_mf_init_stage *stages, size_t count);
bool touch_mf_enter(touch_mf_core *core, uint32_t now_ms);
void touch_mf_event(touch_mf_core *core, touch_mf_event_kind event);
bool touch_mf_wake(touch_mf_core *core, uint32_t now_ms);
bool touch_mf_update(touch_mf_core *core, uint32_t now_ms);
void touch_mf_mark_redraw(touch_mf_core *core);
bool touch_mf_paint(touch_mf_core *core, uint32_t now_ms);
touch_mf_route touch_mf_on_touch(touch_mf_core *core, touch_mf_touch touch, uint32_t now_ms);
bool touch_mf_dispatch(touch_mf_core *core, uint32_t now_ms);
bool touch_mf_complete(touch_mf_core *core, uint64_t generation, uint16_t code);
bool touch_mf_recover(touch_mf_core *core);
void touch_mf_quiesce(const touch_mf_core *core);

#endif
