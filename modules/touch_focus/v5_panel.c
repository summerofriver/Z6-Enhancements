/* C3.80 V5, display worker only. Native VG coordinates and surface
 * contract from z6-qemu tools/af_batch.c (GPL-2.0-or-later).
 * SPDX-License-Identifier: GPL-2.0-or-later */
#include <stdint.h>
#include <stdbool.h>
typedef uint32_t U;
typedef volatile U *Regs;

static bool panel_ready(Regs ctx) {
    if (!ctx || ctx[0]!=2 || ctx[65]!=0x1400 || ctx[31] ||
        ctx[181]!=0xc201 || ctx[187]!=0xc201 || ctx[194]!=0xc201 ||
        ctx[130]!=1) return false;
    Regs clip=(Regs)ctx[129], target=(Regs)0xc1f19248;
    return clip && !clip[0] && !clip[1] && clip[2]==720 && clip[3]==480 &&
           target[0]==0x01e002d0 && target[7]==0xd045f200 && !target[11];
}

extern bool v5_panel_active(void);
/* RC2 on the physical Z6: row 89 appeared at screen y=19%, not 81%.
 * The CPU surface is top-down, unlike QEMU's LCD composition. Never borrow
 * a command buffer or transfer a stack pointer to the graphics task. */
static bool current(Regs ctx) {
    return v5_panel_active() && !*(Regs)0xc1d36534 &&
        *(Regs volatile *)0xc1800c1c==ctx &&
        *(Regs)0xc18213b4==1 && *(Regs)0xc2020a98==0xc1829b24 &&
        *(volatile uint8_t *)0xc1815c64==3 &&
        *(Regs)0xc1f19248==0x01e002d0 && *(Regs)0xc1f19264==0xd045f200 &&
        !*(Regs)0xc1f19274;
}

static U paint(Regs ctx,const U *r,U count,U *progress,U clear) {
    Regs pixels=(Regs)0xd045f200;
    for (;*progress<count;r+=5,++*progress) {
        U color=__builtin_bswap32(r[4]);
        for (U y=r[1];y<r[3];++y) {
            if (!current(ctx)) return 2;
            Regs line=pixels+y*720;
            for (U x=r[0];x<r[2];++x) {
                if (clear) {
                    /* Leave unrelated stock graphics intact on lens removal. */
                    U v=__builtin_bswap32(line[x]);
                    if (v!=0x12171dff && v!=0x394551ff && v!=0x94a1afff &&
                        v!=0xf1f5f9ff && v!=0xffbb47ff
#ifdef RC4_MOTOR
                        && v!=0x32df85ff && v!=0xff5050ff && v!=0x46cfffff &&
                        v!=0xd47affff && v!=0xffffffff && v!=0xff78acff
#endif
                        ) continue;
                }
                line[x]=color;
            }
        }
    }
    return current(ctx) ? 0 : 2;
}

U v5_panel(const U *rect,U count,U clear,U *progress) {
    progress[0]=progress[1]=0;
    if (!count || count>66) return 2;
    U area=0;
    for (U i=0;i<count;i++) {
        const U *r=rect+5*i;
        if (r[0]<165 || r[2]>493 || r[1]<365 || r[3]>417 ||
            r[0]>=r[2] || r[1]>=r[3]) return 2;
        area+=(r[2]-r[0])*(r[3]-r[1]);
    }
    if (area>18000) return 2;
    /* V5 lock: idle counter -1, owned 0, positive values indicate waiters.
     * Never enter the blocking acquire path while a page is being retired. */
    Regs mutex=(Regs)0xc1d75f74;
    U idle=UINT32_MAX;
    if (!mutex[0] || !__atomic_compare_exchange_n(mutex+1,&idle,0,true,
            __ATOMIC_ACQUIRE,__ATOMIC_RELAXED)) return 1;
    Regs ctx=*(Regs volatile *)0xc1800c1c;
    U result=*(Regs)0xc1d36534 ? 1 :
             current(ctx) && panel_ready(ctx) ? paint(ctx,rect,count,progress,clear) : 2;
    /* Complete writes to the non-cacheable GUI surface before unlocking. */
    __asm__ volatile("dsb sy" ::: "memory");
    ((void (*)(Regs))0x10164645)(mutex);
    return result;
}
