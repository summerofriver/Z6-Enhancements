/* C3.80 RC5. Read only; never substitute a value in the property store. */
#include <stdint.h>
typedef uint32_t U;
#define W(p) (*(volatile const U *)(p))
#define B(p) (*(volatile const uint8_t *)(p))
/* Entry points replace a single getter each, not the switch handler.
 * Preserve the caller's r1/r2 arguments on fallback. Both native callers
 * already saved LR. Aligned literal loads leave the native flags intact. */
__attribute__((naked,section(".half"))) void half(void) {
    __asm__ volatile(
        "push {r1,r2}\n bl active\n pop {r1,r2}\n"
        "cbnz r0, 1f\n movw r0,#0x1006\n ldr r3,=0x1015bebf\n blx r3\n"
        "uxtb r0,r0\n b 2f\n 1: movs r0,#0\n"
        "2: ldr pc,=0x100906c5\n .ltorg");
}
__attribute__((naked,section(".release"))) void release(void) {
    __asm__ volatile(
        "push {r1,r2}\n bl active\n pop {r1,r2}\n"
        "cbnz r0, 1f\n movw r0,#0x1007\n ldr r3,=0x1017039f\n blx r3\n"
        "1: ldr pc,=0x10060e51\n .ltorg");
}
__attribute__((used,noinline)) U active(void) {
    const U page=0xc1829b24u;
    U base=W(page+12)-UI_ENTER-1;
    /* No indirect execution from RAM. Check all three callbacks before
       reading the private allocation and never depend on a fixed heap base. */
    if (base<0xc0000000u || base>0xc3ffb000u || (base&63) ||
        W(page+16)!=base+UI_EXIT+1 || W(page+28)!=base+UI_UPDATE+1 ||
        W(0xc2020a98u)!=page || B(page-4) || B(0xc1815c64u)!=3 ||
        W(0xc18213b4u)!=1 || W(0xc24cc980u) || W(0xc24cc7d0u)!=1 ||
        W(0xc18b7244u) || (W(0xc18b7240u)&16) ||
        B(base+SUSPENDED) || B(base+STOPPED) || B(base+PANEL_FAILED) ||
        !B(base+SHOW) || !B(base+VISIBLE_BAND)) return 0;
    U slot=W(base+SLOT);
    if (slot<0xc000000cu || slot>=0xc4000000u || (slot&3) ||
        W(0xc181987cu)+12!=slot || W(slot)!=base+ROUTE+1) return 0;
    U kind=B(0xc18d4096u);
    if (kind!=1 && kind!=2) return 0;
    static const char model[]=LENS_MODEL;
    for (U i=0;i<64;i++) {
        U ch=B(0xc280804cu+i);
        if (i<sizeof(model)-1) { if (ch!=(U)model[i]) return 0; }
        else if (!ch) break;
        else if (ch!=' ') return 0;
    }
    return B(0xc18d4096u)==kind && !B(base+SUSPENDED) && B(base+VISIBLE_BAND);
}
