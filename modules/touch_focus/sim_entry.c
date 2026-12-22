/* Single-use photo page entry. The original enter
 * callback must remain usable even if task storage cannot be obtained. */
#include <stdint.h>
typedef uint32_t U;
typedef U (*Page)(void);
extern const uint8_t payload[];
U first_photo(void) {
    volatile U *p=(volatile U *)0xc1829b24u;
    const Page stock=(Page)0x1030f82bu;
    if (p[3]!=(U)first_photo) return stock();
    p[3]=(U)stock;
    if (p[4]!=0x1030f923u || p[7]!=0x1030fdedu ||
        ((U (*)(U))0x10164bfbu)(0x138d)!=0) return stock();
    U block=((U (*)(U,U))0x10164a45u)(SPAN+63,0);
    if (!block) return stock();
    U base=(block+63u)&~63u;
    volatile uint8_t *dst=(volatile uint8_t *)base;
    for (U i=0;i<SPAN;++i) dst[i]=i<IMAGE_LEN ? payload[i] : 0;
    typedef void (*Sync)(U,U);
    ((Sync)0x100398b0u)(base,SPAN);
    __asm__ volatile("dsb sy" ::: "memory");
    ((Sync)0x10039890u)(base,SPAN);
    __asm__ volatile("dsb sy\n\tisb sy" ::: "memory");
    if (((U (*)(U))(base+ARM_UI))(base+GPU_UI)) return stock();
    p[4]=base+EXIT_UI;
    p[7]=base+UPDATE_UI;
    __atomic_thread_fence(__ATOMIC_RELEASE);
    p[3]=base+ENTER_UI;
    return ((Page)p[3])();
}
