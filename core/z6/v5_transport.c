#include "v5_transport.h"
#include "v5_page.h"

/* Same read-only fields as guest_check.focus_snapshot. No service setup,
 * no remote session, no writes to sequence state or callback slots. */
static uint32_t word(uintptr_t addr) { return *(const volatile uint32_t *)addr; }
static uint8_t byte(uintptr_t addr) { return *(const volatile uint8_t *)addr; }
static uintptr_t slot(void) { return word(0xc23765c8u + 4u * 0x3au); }
static bool busy(void) {
    return (word(0xc2376e0cu) & 0x10u) != 0 || byte(0xc18b8af5u) != 0;
}
static bool sequence_busy(void)
{
    const uintptr_t seq=0xc23763f8u;
    return word(0xc23765c8u + 4u*0x1du) || word(seq) || byte(seq+5) ||
           byte(seq+6) || word(seq+0x44);
}

/* Neither path waits for the other. Transfer exclusion to the native
 * service slot before releasing the short admission claim. */
static bool claim(V5Transport *v, uint32_t owner)
{
    uint32_t empty=0;
    return __atomic_compare_exchange_n(&v->admission,&empty,owner,false,
                                       __ATOMIC_ACQUIRE,__ATOMIC_RELAXED);
}
static void release(V5Transport *v)
{
    __atomic_store_n(&v->admission,0u,__ATOMIC_RELEASE);
}

bool v5_wheel_retired(void) { return !busy() && !slot(); }

bool v5_wheel_service_ready(void)
{
    const uintptr_t service=0xc18b84e0u;
    /* Match the observed V5 receiver. Lens property 1 is a replay
     * prerequisite, not proof of the physical lens model. */
    return byte(service+2)==2 && !byte(service+3) && word(service+36)==0x10058bf7u &&
        word(0xc24cc7d0u)==1 && word(0xc24cd198u)==1;
}

bool v5_wheel_available(const V5Transport *v)
{
    return v && v->gate && v->reservation && !*v->reservation &&
        !__atomic_load_n(&v->admission,__ATOMIC_ACQUIRE) &&
        v5_wheel_service_ready() && !sequence_busy() && v5_wheel_retired() &&
        v5_page_eligible();
}

uint32_t v5_wheel_step(V5Transport *v,const RelativeStep *step,RelativeCallback cb)
{
    if (!v || !v->gate || !step || !cb || step->far>1 || step->reserved ||
        !step->amount || step->amount>8 || !claim(v,1)) return 0x1c;
    uint32_t result=0x1c;
    if (!slot() && !busy() && !sequence_busy() && v5_page_eligible()) {
        v->wheel_owner=cb;
        result=v->gate(step,cb);
    }
    release(v);
    return result;
}
