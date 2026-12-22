#ifndef TOUCH_MF_SHELL_H
#define TOUCH_MF_SHELL_H

#include "touch_mf_core.h"

typedef enum {
    TOUCH_MF_SHELL_STOCK, TOUCH_MF_SHELL_INTERCEPT,
    TOUCH_MF_SHELL_POSTED, TOUCH_MF_SHELL_BUSY, TOUCH_MF_SHELL_STALE
} TouchMfShellStatus;

/* Caller/platform ABI: wide scalars use two named words in pointer-only
 * records. Request records and target/fills are borrowed until return;
 * asynchronous hosts may retain the copied done/ctx and generation words,
 * not pointers to these records. A typed snapshot pointer still requires
 * natural alignment from the unchanged P1 definition. */
typedef struct { uint32_t lo, hi; } TouchMfShellU64;

typedef struct {
    TouchMfShellU64 generation;
    uint16_t code;
} TouchMfShellReceipt;

typedef bool (*TouchMfShellDone)(void *ctx, const TouchMfShellReceipt *receipt);

typedef struct {
    const touch_mf_snapshot *target;
    TouchMfShellU64 local_epoch;
    uint32_t quiesce_epoch;
    const touch_mf_fill *fills; /* two fills */
} TouchMfShellPresent;

typedef struct {
    const touch_mf_snapshot *target;
    TouchMfShellU64 local_epoch;
    uint32_t quiesce_epoch;
    touch_mf_direction direction;
    uint16_t step;
    TouchMfShellU64 generation;
    TouchMfShellDone done;
    void *done_ctx;
} TouchMfShellSubmit;

typedef struct {
    void *ctx;
    bool (*snapshot)(void *ctx, touch_mf_snapshot *out);
    bool (*present)(void *ctx, const TouchMfShellPresent *request);
    uint16_t (*submit)(void *ctx, const TouchMfShellSubmit *request);
    bool (*retired)(void *ctx, const TouchMfShellU64 *generation);
} TouchMfShellHost;

/* All atomic operations are sequentially consistent, on aligned uint32_t.
 * atomic_cas is strong and takes expected by value. fetch_add/or, used by
 * revocation, must be wait-free in the eventual platform binding.
 * lock is worker-only, try_lock is producer-only, and neither lock callback
 * may call other shell or host operations. The shell owns the authorization
 * epoch and adapts it to the internal P1 Host contract. */
typedef struct {
    void *ctx;
    uint32_t (*millis)(void *ctx);
    void (*wake_worker)(void *ctx);
    void (*lock)(void *ctx);
    bool (*try_lock)(void *ctx);
    void (*unlock)(void *ctx);
    uint32_t (*atomic_load)(void *ctx, const uint32_t *cell);
    uint32_t (*atomic_fetch_add)(void *ctx, uint32_t *cell, uint32_t value);
    uint32_t (*atomic_fetch_or)(void *ctx, uint32_t *cell, uint32_t value);
    uint32_t (*atomic_fetch_and)(void *ctx, uint32_t *cell, uint32_t value);
    bool (*atomic_cas)(void *ctx, uint32_t *cell, uint32_t expected, uint32_t desired);
    TouchMfShellHost host;
} TouchMfRtosOps;

#if TOUCH_MF_STAGE_LEVEL >= 2
typedef struct {
    uint32_t ready_epoch, gesture_epoch;
    uint32_t first_id, ids[2], tail_ids[2];
    int32_t raw_x, raw_y;
    touch_mf_point start;
    touch_mf_direction direction;
    touch_mf_route route, tail_route;
    uint8_t seen, held, tail_count;
    bool open, valid, first_has_id, overflow;
#if TOUCH_MF_STAGE_LEVEL >= 3
    bool move_busy;
#endif
} TouchMfShellFront;
#endif

typedef struct {
#if TOUCH_MF_STAGE_LEVEL >= 3
    uint32_t move_epoch, receipt_epoch, request_epoch;
    int32_t move_x, move_y;
    uint64_t receipt_gen, request_gen;  /* ordinary leaf-owned payloads */
    uint16_t receipt_code;
#else
    uint8_t reserved;
#endif
} TouchMfShellMailbox;

typedef struct {
    /* Concurrent cells: use only the injected 32-bit atomic primitives. */
    uint32_t gate, authorized_epoch, exhausted, worker_claim, redraw_pending;
    TouchMfCtx core;           /* mutable only by the serialized worker */
    TouchMfRtosOps ops;
    TouchMfShellMailbox mailbox;
#if TOUCH_MF_STAGE_LEVEL >= 2
    TouchMfShellFront front;   /* front projection and gesture under the leaf */
    touch_mf_direction worker_pressed;
#endif
    uint32_t worker_epoch;    /* worker-only */
#if TOUCH_MF_STAGE_LEVEL >= 3
    uint64_t local_unsent_gen; /* proof no target call was admitted */
#endif
    bool configured, started; /* immutable after publishing the object */
} TouchMfShell;

/* Configure/start on unpublished storage. All producers/callbacks must be
 * retired before reinitializing. Failed partial startup rolls back in P1. */
bool touch_mf_shell_configure(TouchMfShell *shell, const touch_mf_config *config,
                              const TouchMfRtosOps *ops);
bool touch_mf_shell_start(TouchMfShell *shell, const touch_mf_init_stage *stages, size_t count);
void touch_mf_shell_request_redraw(TouchMfShell *shell);
/* Synchronous stock/intercept. BUSY is a rejected ingress attempt, never a
 * stock-routing decision; retain that edge for safe retry or cancel at source. */
TouchMfShellStatus touch_mf_shell_post_touch(TouchMfShell *shell, const touch_mf_touch *report);
TouchMfShellStatus touch_mf_shell_post_complete(TouchMfShell *shell,
                                               const TouchMfShellReceipt *receipt);
void touch_mf_shell_notify_quiesce(TouchMfShell *shell);
void touch_mf_shell_notify_leave(TouchMfShell *shell);
/* Explicit resume; false means this attempt lost a race or was unavailable. */
bool touch_mf_shell_notify_resume(TouchMfShell *shell);
uint32_t touch_mf_shell_epoch(const TouchMfShell *shell);
bool touch_mf_shell_is_quiesced(const TouchMfShell *shell);
bool touch_mf_shell_worker_step(TouchMfShell *shell);

#endif
