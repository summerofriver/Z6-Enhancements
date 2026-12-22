/* RC4_MOTOR adds single-step drive on the worker, never the touch thread. */
#include "v6_wheel.h"
#include "v5_worker.h"
#include "v5_page.h"

typedef uint32_t U;
typedef U (*Batch)(const U *,U,U,U *);
static V6Wheel dial;
static V5Worker worker;
static Batch gpu;
static U frames,clock_ms,draw_error,offset;
static bool band;
typedef struct { uint16_t x,y,w; uint8_t h,moves; U rgba; } Mark;
#include "original_panel.h"
#define COUNT(a) (sizeof(a)/sizeof((a)[0]))
_Static_assert(COUNT(open_tab)==COUNT(closed_tab),"grip records");
static bool contact,bypass;
static _Atomic bool show,suspended;
static _Atomic bool rendering,visible_band,panel_failed;
static _Atomic U epoch;
/* C3.80 LensInfo: 1015eb86 updates the 64-byte 1c24 field. 10160874
 * copies it into the EXIF lens record. Do not infer identity from focal length. */
U ui_target_lens(void) {
    static const char model[]=LENS_MODEL;
    const volatile uint8_t *kind=(const volatile uint8_t *)0xc18d4096u;
    const volatile uint8_t *name=(const volatile uint8_t *)0xc280804cu;
    U before=*kind;
    if (before!=1 && before!=2) return 0;
    U i=0;
    for (;i<sizeof(model)-1;i++) if (name[i]!=(uint8_t)model[i]) return 0;
    for (;i<64;i++) {
        uint8_t ch=name[i];
        if (!ch) break;
        if (ch!=' ') return 0;
    }
    return before==*kind;
}
static _Atomic bool cleanup;
static bool clearing;
bool v5_panel_active(void) {
    return clearing ? cleanup : !suspended && !panel_failed && ui_target_lens();
}
static U input_epoch;
static bool captured,discard_gesture;
/* One V5 input dispatcher, one display worker. Keep one slot for CANCEL. */
static V6WheelTouch pending[16];
static U page_id[16];
static _Atomic U head,tail;
static bool attempted;
static bool inside(const V6WheelRect *r,U x,U y) {
    return x>=r->left && x<r->right && y>=r->top && y<r->bottom;
}
static void drain_input(void) {
    U stop=head;
    while (tail!=stop && !suspended) {
        const V6WheelTouch *e=&pending[tail%16];
        if (page_id[tail%16]==epoch) {
            if (e->phase==V6_TOUCH_DOWN) attempted=false;
            clock_ms+=40;
            (void)v6_wheel_post_touch(&dial,e);
        }
        ++tail;
    }
}
static bool eligible(void) {
    if (!ui_target_lens()) return false;
    /* Same active-error observation as the simulator's capture_health. */
    /* Stock V5 in the no-lens guest raises 0x10 on warm return even
     * while the active word is zero and the panel still reports photo. */
    return !(*(const volatile U *)0xc18b7240u & 0x10u) &&
           !*(const volatile U *)0xc18b7244u && v5_page_eligible();
}
static uint16_t last_x,last_y;
#include "motor.h"
#include "focus8.h"

static U now(void *ctx) { (void)ctx; return clock_ms; }
static bool scene(void *ctx,V6WheelSnapshot *s) {
    (void)ctx;
    if (!eligible()) return false;
    *s=(V6WheelSnapshot){1,1,true,true,false};
    return true;
}
static bool draw(void *ctx,const V6WheelFrame *f) {
    (void)ctx;
    U data[(COUNT(open_tab)+COUNT(scale))*5],progress[2]={0,0};
    if (suspended || !gpu || !eligible() || !f->count || f->count>V6_WHEEL_MAX_RECTS)
        return false;
    const Mark *tab=f->expanded?open_tab:closed_tab;
    const U count=COUNT(open_tab)+((band || f->expanded)?COUNT(scale):0);
    const U shift=((U)(int)dial.phase*4u)&63u;
    U cue=ui_confirm8(f->expanded && !f->erase && !dial.phase && head==tail && visible_band);
    for (U i=0;i<count;i++) {
        const bool on_scale=i>=COUNT(open_tab);
        const Mark *a=on_scale ? &scale[i-COUNT(open_tab)] : &tab[i];
        U *p=data+5*i;
        U x=a->x;
        if (a->moves) { x+=shift; if (x>=672) x-=320; }
        p[0]=(45*x+32)/64;p[1]=480u-a->y-a->h;
        p[2]=p[0]+a->w;p[3]=p[1]+a->h;
        if (p[0]>=p[2] || p[1]>=p[3] || p[2]>720 || p[3]>480) return false;
        p[4]=(f->erase || (on_scale && !f->expanded))?0xffffff00u:a->rgba;
        if (on_scale && p[4]==0xffbb47ffu) p[4]=cue;
    }
    /* The batch returns 1 before drawing when its lock is held.
     * Yield only the display worker, never the touch or UI caller. */
    for (U retry=0;retry<10;retry++) {
        if (retry) {
            ((void (*)(U))0x10170ccbu)(10);
            if (suspended || !eligible()) return false;
        }
        draw_error=gpu(data,count,0,progress);
        if (draw_error!=1 || progress[0]) break;
    }
    if (draw_error || progress[0]!=count || progress[1]) {
        show=visible_band=false;
        if ((draw_error!=1 || progress[0]) && !suspended && ui_target_lens()) panel_failed=true;
        return false;
    }
    ++frames;
    band=f->expanded;
    visible_band=band;
    offset=shift;
    show=!suspended && !f->erase;
    return true;
}
static _Atomic bool repaint;
static void render(U events) {
    if (!(events&1)) return;
    if (panel_failed) return;
    if (__c11_atomic_exchange(&rendering,true,__ATOMIC_ACQUIRE)) return;
    if (suspended) {
        if (cleanup && v5_page_eligible()) {
            U progress[2];
            const U bounds[]={165,365,493,417,0xffffff00u};
            clearing=true;
            if (gpu(bounds,1,1,progress)!=1) cleanup=false;
            clearing=false;
        }
        rendering=false;
        return;
    }
    drain_input();
    if (__c11_atomic_exchange(&repaint,false,__ATOMIC_ACQUIRE)) {
        (void)v6_wheel_notify(&dial,V6_REFRESH);
    }
    (void)v6_wheel_worker_step(&dial);
    drive_once();
    rendering=false;
}
U ui_start(Batch batch) {
    if (bypass || dial.initialized || !batch) return V6_INVALID;
    if (!v5_photo_selected()) { bypass=true;return V6_STALE; }
    if (!eligible()) return V6_STALE;
    V6WheelConfig c;
    V6WheelHost h;
    h.ctx=0; h.now_ms=now; h.snapshot=scene; h.present=draw;
    h.relative=0; h.acquire=0; h.retire=0;
    v6_wheel_default_config(&c);
    gpu=batch;
    if (v6_wheel_init(&dial,&c,&h)!=V6_OK || v6_wheel_start(&dial)!=V6_OK)
        return V6_INVALID;
    if (!v5_worker_start(&worker,render)) {
        (void)v6_wheel_retire(&dial);
        return V6_FAILED_CLEAN;
    }
    v5_worker_wake(&worker);
    return V6_OK;
}
/* Input from guest_wheel.sensor_adapter after V5 decoding. */
U ui_touch(const uint8_t *f) {
    U current=epoch;
    if (input_epoch!=current) {
        input_epoch=current;
        discard_gesture=captured=contact=false;
    }
    if ((!show && !captured) || !eligible()) return V6_PASS;
    const bool down=f[8]!=0;
    V6TouchPhase phase=f[9]==10 ? V6_TOUCH_CANCEL :
        !down ? V6_TOUCH_UP : contact ? V6_TOUCH_MOVE : V6_TOUCH_DOWN;
    if (down && phase!=V6_TOUCH_CANCEL) {
        last_x=(uint16_t)(f[18]+256u*f[19]);
        last_y=(uint16_t)(f[20]+256u*f[21]);
    }
    const V6WheelTouch e={1,last_x,last_y,f[11],phase};
    U pos=head, used=pos-tail;
    contact=down && phase!=V6_TOUCH_CANCEL;
    if (phase==V6_TOUCH_DOWN) {
        U x=(720u*last_x+512)/1024,y=(480u*last_y+341)/682;
        captured=f[11]==1 && (inside(&dial.cfg.tab,x,y) ||
                  (visible_band && inside(&dial.cfg.band,x,y)));
        discard_gesture=used>=15;
    }
    if (!captured) return V6_PASS;
    if (!contact) captured=false;
    if (discard_gesture) return V6_CONSUME;
    if (used<16 && input_epoch==epoch && !suspended) {
        V6WheelTouch *p=&pending[pos%16];
        page_id[pos%16]=input_epoch;
        *p=e;
        if (used==15) {
            p->phase=V6_TOUCH_CANCEL; p->contacts=0;
            discard_gesture=true;
        }
        head=pos+1;
        v5_worker_wake(&worker);
    }
    return V6_CONSUME;
}
U ui_status(U *out) {
    V6WheelState s;
    if (v6_wheel_get_state(&dial,&s)!=V6_OK) return V6_BUSY;
    out[0]=frames;out[1]=show;out[2]=s.expanded;out[3]=(U)(int)s.phase;
    out[4]=s.in_flight;out[5]=s.fault;out[6]=draw_error;out[7]=worker.task[0];
    out[8]=offset;
    return V6_OK;
}
U ui_leave(void) {
    V6Result r=v6_wheel_notify(&dial,V6_LEAVE);
    if (r==V6_OK) v5_worker_wake(&worker);
    return r;
}

/* Replace only the expected mode handler. */
typedef U (*Touch)(U,const uint8_t *);
typedef U (*Page)(void);
static volatile U *slot;
static U routed,forwarded,entered,updates;
static _Atomic bool stopped;
static U route(U mode,const uint8_t *f) {
    routed=(stopped || suspended) ? V6_PASS : ui_touch(f);
    if (routed!=V6_PASS) return 0;
    ++forwarded;
    return ((Touch)0x100904c5u)(mode,f);
}
static void restore_handler(void) {
    U ours=(U)route;
    if (slot) (void)__atomic_compare_exchange_n(slot,&ours,0x100904c5u,false,
            __ATOMIC_RELEASE,__ATOMIC_RELAXED);
}
static void detach(void) {
    stopped=true;
    restore_handler();
}
static void pause_page(void) {
    cleanup=false;
    suspended=true;
    restore_handler();
    show=repaint=false;
    ++epoch;
}
U ui_enter(void);
U ui_exit(void);
U ui_update(void);
static void rollback(void) {
    pause_page();
    stopped=true;
    volatile U *p=(volatile U *)0xc1829b24u;
    if (p[3]==(U)ui_enter) p[3]=0x1030f82bu;
    if (p[4]==(U)ui_exit) p[4]=0x1030f923u;
    if (p[7]==(U)ui_update) p[7]=0x1030fdedu;
}
static void refresh(void) {
    if (stopped || !gpu) return;
    if (panel_failed) { rollback(); return; }
    if (!eligible()) {
        if (slot && !suspended) {
            pause_page();
            cleanup=!ui_target_lens() && v5_page_eligible();
        }
        if (cleanup) v5_worker_wake(&worker);
        return;
    }
    volatile U *obj=(volatile U *)0xc1819748u;
    U mode=obj[0x134/4];
    if (slot && !suspended) {
        if (mode+12!=(U)slot || *slot!=(U)route) rollback();
        else {
            /* Stock page refresh can replace even a successful first draw. */
            repaint=true;
            v5_worker_wake(&worker);
        }
        return;
    }
    for (U i=0;i<9;i++) {
        if (!mode || mode!=obj[0x350/4+i]) continue;
        volatile U *p=(volatile U *)(mode+12);
        if (*p!=0x100904c5u) return;
        if (dial.initialized) {
            if (__c11_atomic_exchange(&rendering,true,__ATOMIC_ACQUIRE)) return;
            cleanup=false;
            tail=head;
            show=visible_band=band=false;
            if (v6_wheel_notify(&dial,V6_QUIESCE)!=V6_OK ||
                v6_wheel_notify(&dial,V6_RESUME)!=V6_OK) {
                rendering=false;
                return;
            }
            suspended=false;
            rendering=false;
            v5_worker_wake(&worker);
        } else {
            suspended=false;
            if (ui_start(gpu)!=V6_OK) { rollback();return; }
        }
        slot=p;
        U expected=0x100904c5u;
        if (!__atomic_compare_exchange_n(p,&expected,(U)route,false,
                __ATOMIC_RELEASE,__ATOMIC_RELAXED)) rollback();
        return;
    }
}
U ui_arm(Batch batch) {
    if (!batch || gpu || stopped || !v5_photo_selected()) {
        stopped=true;
        return V6_STALE;
    }
    gpu=batch;
    return V6_OK;
}
U ui_enter(void) {
    ++entered;
    U rc=((Page)0x1030f82bu)();
    refresh();
    return rc;
}
U ui_update(void) {
    ++updates;
    U rc=((Page)0x1030fdedu)();
    refresh();
    return rc;
}
U ui_exit(void) {
    pause_page();
    return ((Page)0x1030f923u)();
}
U ui_dispatch(const uint8_t *f) {
    routed=99;
    ((Touch)0x1020e1cdu)(0,f);
    return routed;
}
U ui_probe(U *out) {
    out[0]=entered;out[1]=updates;out[2]=(U)slot;
    out[3]=slot ? *slot : 0;out[4]=forwarded;out[5]=stopped;
    return 0;
}
U ui_stop(void) {
    detach();
    return ui_leave();
}
