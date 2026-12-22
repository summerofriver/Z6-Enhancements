#ifndef TOUCH_MF_ADAPTER_TEMPLATE_H
#define TOUCH_MF_ADAPTER_TEMPLATE_H

#include "touch_mf_shell.h"

#ifndef TOUCH_MF_ENABLE_DIAG
#define TOUCH_MF_ENABLE_DIAG 0
#endif
#if TOUCH_MF_ENABLE_DIAG != 0 && TOUCH_MF_ENABLE_DIAG != 1
#error "TOUCH_MF_ENABLE_DIAG must be 0 or 1"
#endif
#ifndef TOUCH_MF_ADAPTER_STAGE_LEVEL
#define TOUCH_MF_ADAPTER_STAGE_LEVEL TOUCH_MF_STAGE_LEVEL
#endif
#if TOUCH_MF_ADAPTER_STAGE_LEVEL != TOUCH_MF_STAGE_LEVEL
#error "adapter and shell stage must match"
#endif

typedef enum {
    TOUCH_MF_ADAPTER_OK, TOUCH_MF_ADAPTER_NULL_INPUT, TOUCH_MF_ADAPTER_ALIGN,
    TOUCH_MF_ADAPTER_STAGE, TOUCH_MF_ADAPTER_CALLBACK, TOUCH_MF_ADAPTER_RECT,
    TOUCH_MF_ADAPTER_OVERLAP, TOUCH_MF_ADAPTER_STEP, TOUCH_MF_ADAPTER_COUNTERS,
    TOUCH_MF_ADAPTER_CONFIGURE, TOUCH_MF_ADAPTER_START
} TouchMfAdapterResult;

/* Observations that are not exposed by the 11 public shell functions.
 * Report these only when a separate authorized observer has actual evidence.
 * Do not infer them from elapsed time, a notification or silence. */
typedef enum {
    TOUCH_MF_DIAG_ASPECT_UNSTABLE,
    TOUCH_MF_DIAG_SNAPSHOT_SKIPPED_QUIESCE,
    TOUCH_MF_DIAG_DEBOUNCE_RESET,
    TOUCH_MF_DIAG_DEBOUNCE_READY,
    TOUCH_MF_DIAG_EPOCH_SKIP,
    TOUCH_MF_DIAG_ERASE_SKIPPED_QUIESCE,
    TOUCH_MF_DIAG_LATCH_CONFIRMED_0X1E
} TouchMfDiagEvent;

/* Caller-owned, pre-zeroed, retained until all callbacks retire. Counters are
 * modulo uint32_t; use the platform's injected atomic_load if read live. */
typedef struct {
    uint32_t snapshot_rejected, snapshot_not_photo, snapshot_not_af_s;
    uint32_t snapshot_not_lcd, snapshot_service_not_ready;
    uint32_t reported_aspect_unstable, reported_snapshot_quiesce;
    uint32_t reported_debounce_reset, reported_debounce_ready;
    uint32_t present_draw, present_erase;
    uint32_t reported_epoch_skip, reported_quiesce_erase_skip;
    uint32_t touch_intercept, touch_stock, touch_gap_down;
    uint32_t submit_calls, submit_not_ready, reported_0x1e_latched;
    uint32_t completion_normal, completion_endpoint, completion_stale, completion_busy;
} TouchMfDiagCounters;

typedef struct {
    TouchMfShell *shell;
#if TOUCH_MF_ENABLE_DIAG
    TouchMfDiagCounters *counters;
    TouchMfShellHost forward;
    void *rtos_ctx;
    uint32_t (*add)(void *ctx, uint32_t *cell, uint32_t value);
#if TOUCH_MF_STAGE_LEVEL >= 2
    touch_mf_rect near, far;
#endif
#endif
} TouchMfAdapter;

/* Pass raw storage: reject an unaligned address before any typed shell cast.
 * Caller must independently ensure enough storage and link the same stage;
 * none of the 11 functions reports the linked object's sizeof/stage. */
TouchMfAdapterResult touch_mf_adapter_preflight(const void *shell_storage,
    const touch_mf_config *config, const TouchMfRtosOps *ops, unsigned stage);

/* Before publication only. All original host/RTOS callbacks and objects must
 * outlive their use. Error leaves the adapter detached, with no worker started.
 * Counters are required only in DIAG=1; adapter never clears them. */
TouchMfAdapterResult touch_mf_adapter_start(TouchMfAdapter *adapter, void *shell_storage,
    const touch_mf_config *config, const TouchMfRtosOps *ops, unsigned stage,
    TouchMfDiagCounters *counters, const touch_mf_init_stage *stages, size_t count);
void touch_mf_adapter_request_redraw(TouchMfAdapter *adapter);
TouchMfShellStatus touch_mf_adapter_post_touch(TouchMfAdapter *adapter,
    const touch_mf_touch *touch);
TouchMfShellStatus touch_mf_adapter_post_complete(TouchMfAdapter *adapter,
    const TouchMfShellReceipt *receipt);
void touch_mf_adapter_notify_quiesce(TouchMfAdapter *adapter);
void touch_mf_adapter_notify_leave(TouchMfAdapter *adapter);
bool touch_mf_adapter_notify_resume(TouchMfAdapter *adapter);
uint32_t touch_mf_adapter_epoch(const TouchMfAdapter *adapter);
bool touch_mf_adapter_is_quiesced(const TouchMfAdapter *adapter);
bool touch_mf_adapter_worker_step(TouchMfAdapter *adapter);
void touch_mf_adapter_observe(TouchMfAdapter *adapter, TouchMfDiagEvent event);

#endif
