/* C3.80 photo worker. Only RC8 uses native symbol selection.
 * Never infer a lock from a motor receipt. */
#define WHITE8 0xf1f5f9ffu
#define GREEN8 0x32df85ffu
#define W8(a) (*(volatile const U *)(a))
#define B8(a) (*(volatile const uint8_t *)(a))
#define SNAP8 0xc201de34u
#define HUD8 0xc201d7bcu
#define LCD8 0x20144000u
static struct { U left,right,bank,page,count,repeats; } lock8;

/* Local sharpness cue only. No dependency on retained AF display codes. */
__attribute__((noinline)) bool ui_detail9(void) {
    return W8(0xc24cc7d0u)==1 && !W8(SNAP8+0x48);
}
#define center8 ui_detail9
static U bank8(void) {
    if (W8(LCD8+0x200)!=0x300004 || W8(LCD8+0x204)!=0x02aa0400 ||
        W8(LCD8+0x240)!=1024 || ((W8(LCD8+0x260)>>8)&3)) return 0;
    U p=W8(LCD8+0x210);
    /* V5 0x11529438: four 0x1c4000 slots. Reject other sources. */
    for (U i=0;i<4;i++) if (p==0xeba5a800u+0x1c4000u*i) return p;
    return 0;
}

/* Local horizontal/vertical fine detail versus wider edges. No GUI pixels.
 * Diagnostic score only; reject weak texture rather than auto-exposing it. */
__attribute__((noinline)) static U detail8(U p,U xy,U end) {
    U x=xy&65535,y=xy>>16,r=end&65535,b=end>>16;
    if (r>6048 || b>4024 || r<x+144 || b<y+144 ||
        r>x+720 || b>y+720) return 0;
    U cx=(x+r)*512/6048,cy=(y+b)*341/4024;
    U fine=0,wide=0;
    int aligned=0;
    for (U j=0;j<10;j++) for (U i=0;i<10;i++) {
        U a=p+(cy+j*2-9)*1024+cx+i*2-9;
        int h=B8(a-1)-B8(a+1),v=B8(a-1024)-B8(a+1024);
        int H=B8(a-3)-B8(a+3),V=B8(a-3072)-B8(a+3072);
        fine+=h*h+v*v;
        wide+=H*H+V*V;
        aligned+=h*H+v*V;
    }
    /* Noise can have high fine energy without consistent edge direction. */
    return wide>=80000 && fine>=30000 && aligned>(int)((fine+wide)/5)
        ? (fine*128)/wide : 0;
}

static U clear8(void) { lock8.count=0; return WHITE8; }
#include "areas10.h"
