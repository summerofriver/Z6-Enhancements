/* Private to the permanent V5 guest. Never borrow a UI stack for a request.
 * The callback can run before the native submit returns. No OS calls here. */
#include "v5_transport.h"
enum { READY, WAITING, DONE, LIMIT, FAILED };
static _Atomic U receipt;
static U indicator;
static RelativeStep command;
static V5Transport transport;
static void motor_done(U event,const uint8_t *status) {
    if (event!=0x0410003au) return;
    U expected=WAITING;
    U result=!status || *status>1 ? FAILED : (*status ? LIMIT : DONE);
    __c11_atomic_compare_exchange_strong(&receipt,&expected,result,
                                __ATOMIC_RELEASE,__ATOMIC_RELAXED);
}
static bool controls_free(void) {
    U sw[12];
    ((void (*)(U *))0x101b640du)(sw);
    return !(sw[0]&0xfc343000u) && !(sw[1]&0x1000a49eu) &&
        ((U (*)(void))0x1012a8abu)()==1 &&
        *(volatile U *)0xc2376ca8u<40 &&
        !((U (*)(void))0x101efcb3u)();
}
static U stamp;
static U native_step(const RelativeStep *unit,RelativeCallback cb) {
    if (!unit || unit->amount!=1 || !v5_wheel_service_ready() ||
        suspended || !eligible() || stamp!=epoch || tail!=head || !show ||
        !visible_band || !v5_wheel_retired()) return 0x1c;
    command=(RelativeStep){unit->far,0,LENS_STEP};
    return ((RelativeGate)0x101ef3fbu)(&command,cb);
}
U ui_motor_status(void) { return indicator; }
static void drive_once(void) {
    V6WheelPacket packet;
    U state=receipt;
    if (state==DONE) indicator=0x32df85ffu;
    if (state==LIMIT) indicator=0xffffffffu;
    if (state==FAILED) indicator=0xff5050ffu;
    if ((state==DONE || state==LIMIT) && v5_wheel_retired()) receipt=READY;
    if (!dial.expanded && receipt==READY) indicator=0;
    if (v6_wheel_take_packet(&dial,&packet)!=V6_OK || attempted ||
        (dial.phase>-4 && dial.phase<4)) return;
    if (tail!=head) return;
    attempted=true;
    stamp=epoch;
    if (receipt!=READY || suspended || !show || !visible_band ||
        !eligible() || tail!=head) return;
    /* No changing camera mode, no remote session, no synthetic service state. */
    if (*(volatile U *)0xc24cc7d0u!=1) { indicator=0x46cfffffu;return; }
    if (!v5_wheel_service_ready()) {
        indicator=*(volatile uint16_t *)0xc18b84e2u==0 ? 0xd47affffu : 0xff78acffu;
        return;
    }
    transport.gate=native_step;
    transport.reservation=(const volatile U *)(0xc23765c8u+4u*0x1du);
    indicator=0xff5050ffu;
    if (!controls_free() || !v5_wheel_available(&transport)) return;
    RelativeStep unit={dial.phase>0,0,1};
    receipt=WAITING;
    if (v5_wheel_step(&transport,&unit,motor_done)) receipt=FAILED;
    else indicator=0x94a1afffu;
}
