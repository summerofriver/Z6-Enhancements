#include "v5_worker.h"
#include "v5_page.h"

/* C3.80 V5 event task, matching task_loop.py's private APPLV-style profile.
 * No replacement of an existing task, task descriptor or getter. */
typedef void (*Construct)(uint32_t *, V5Action, uint32_t, uint32_t *);
typedef int32_t (*Launch)(uint32_t *);
typedef void (*Signal)(uint32_t *, uint32_t);
enum { NEW=0, CLAIMED, RUNNING };

bool v5_worker_start(V5Worker *w,V5Action action)
{
    if (!w || w->state!=NEW || !action || !v5_page_eligible()) return false;
    const volatile uint32_t *p=(const volatile uint32_t *)(uintptr_t)0xc18fe988u;
    if (p[0]!=1 || p[1]!=28 || p[2]!=8192 || p[3]!=0 ||
        p[4]!=0x4c505041u || p[5]!=86) return false;
    w->state=CLAIMED;
    w->profile[0]=1; w->profile[1]=28; w->profile[2]=8192; w->profile[3]=0;
    w->profile[4]=0x6857464du; w->profile[5]=0x006c6565u; w->profile[6]=0;
    ((Construct)(uintptr_t)0x10170d0bu)(w->task,action,1,w->profile);
    const uint32_t task=w->task[0], flag=w->task[8];
    const uint16_t id=(uint16_t)task;
    if (!id || task>=0x80000000u || !flag || flag>=0x80000000u ||
        id!=(w->profile[6]>>16) || id==(p[6]>>16) ||
        w->task[11]!=(uintptr_t)action || w->task[12]!=1) return false;
    if (((Launch)(uintptr_t)0x10170d33u)(w->task)!=0) return false;
    w->state=RUNNING;
    return true;
}

void v5_worker_wake(void *ctx)
{
    V5Worker *w=ctx;
    if (w && w->state==RUNNING)
        ((Signal)(uintptr_t)0x10170d39u)(w->task,1);
}
