#include "v5_page.h"
#include <stdint.h>

/* V5 C3.80 addresses from guest_check, fold.OWNER and the complete V5
 * photo/movie split. No lifecycle or display object is written here. */
static uint32_t word(uintptr_t p) { return *(const volatile uint32_t *)p; }
static uint16_t half(uintptr_t p) { return *(const volatile uint16_t *)p; }
static uint8_t byte(uintptr_t p) { return *(const volatile uint8_t *)p; }
typedef uint32_t (*Lookup)(uint32_t);
typedef uintptr_t (*Receiver)(void);

bool v5_photo_selected(void)
{
    const Lookup setting=(Lookup)(uintptr_t)0x10164bfbu;
    return setting(0x138du)==0;
}

bool v5_page_eligible(void)
{
    const uintptr_t live=0xc1822e90u;
    const Lookup active_display=(Lookup)(uintptr_t)0x10401c01u;
    const Receiver receiver=(Receiver)(uintptr_t)0x1008fc45u;
    if (!v5_photo_selected() || word(0xc180002cu)!=0xc18fe870u) return false;
    const uint32_t handle=word(live);
    const uint16_t id=(uint16_t)handle;
    if (!id || handle>=0x80000000u || id!=half(0xc18fe988u+26u) ||
        id!=half(0xc1ffd576u)) return false;
    if (!word(0xc1815c54u) || byte(0xc1815c64u)!=3u ||
        word(0xc1815c98u)!=live || receiver()!=live ||
        word(live+0x38u)!=0x10335861u || word(live+0x50u)!=0x10335e51u)
        return false;
    return word(0xc2020a98u)==0xc1829b24u && byte(0xc1829b20u)==0 &&
           active_display(1)==1 && word(0xc18213b4u)==1 &&
           word(0xc1f912b4u)==0x10058b23u && word(0xc1f912b8u)==0 &&
           word(0xc1f912bcu)==0;
}
