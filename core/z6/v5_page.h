#ifndef V5_PHOTO_PAGE_H
#define V5_PHOTO_PAGE_H
#include <stdbool.h>
bool v5_photo_selected(void);
/* V5 only. Extra veto inside an active photo worker, not an activation
 * source or a substitute for the host's page/HUD lifetime and lock. */
bool v5_page_eligible(void);
#endif
