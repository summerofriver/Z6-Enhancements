#ifndef TOUCH_MF_PHOTO_ENTRY_H
#define TOUCH_MF_PHOTO_ENTRY_H
#include "touch_mf_adapter_template.h"

#if TOUCH_MF_ENABLE_DIAG != 0
#error "Photo entry requires DIAG=0"
#endif

/* Serialized photo worker only. Keep this zero-initialized control object
 * separate from the private (possibly dirty) shell. Do not move either.
 * Wake callbacks schedule a later turn; never dispatch inline. */
typedef struct {
    TouchMfAdapter adapter;
    TouchMfShellHost host;
    uint64_t page;
#if TOUCH_MF_STAGE_LEVEL >= 2
    uint32_t visible_epoch;
#endif
    bool ready, executing, leaving;
} PhotoEntry;

typedef struct {
    TouchMfShell *storage;
    const touch_mf_config *config;
    const TouchMfRtosOps *ops;
    const touch_mf_init_stage *stages;
    size_t count;
} PhotoBoot;

typedef enum {
    PHOTO_ENTER, PHOTO_TICK, PHOTO_LEAVE, PHOTO_QUIESCE
} PhotoEvent;

/* ENTER is only for a confirmed photo page. Supply boot on first entry.
 * LEAVE while the old LCD is still owned, QUIESCE without graphics for
 * sleep/EVF takeover/shutdown. True = event processed, not pixels drawn. */
bool photo_event(PhotoEntry *entry, PhotoEvent event, const PhotoBoot *boot);
#if TOUCH_MF_STAGE_LEVEL >= 2
/* Publish only after ENTER succeeds. BUSY requires retry at the source. */
TouchMfShellStatus photo_touch(PhotoEntry *entry, const touch_mf_touch *report);
#endif
#endif
