/* C3.80 V5, unzoomed photo LV. Snapshot coordinates use the frame
 * extent, not the JPEG output size. The LCD source is still 1024x682.
 * Restore centered crop origins from the V5 0x1152887c table exactly once. */
static U area10, marginal10;
#define PAIR10(w,h) ((w) | ((h)<<16))
__attribute__((noinline)) U ui_origin10(U size) {
    switch (size) {
        case PAIR10(6048,4024): return 0;
        case PAIR10(5376,4024): return 336;
        case PAIR10(6048,2520): return 752u<<16;
        case PAIR10(6048,3404): return 310u<<16;
        case PAIR10(4016,4016): return PAIR10(1016,4);
        default: return ~0u;
    }
}
static bool valid10(U s) {
    return !suspended && receipt==READY && ui_detail9() && !B8(s+0x28) &&
           W8(s+0x2c)==PAIR10(1024,682) && !W8(s+0x30) &&
           W8(s+0x34)==PAIR10(1024,682);
}
__attribute__((noinline)) U ui_confirm8(U idle) {
    U s=SNAP8,life=epoch;
    if (!idle || !valid10(s)) return clear8();
    U size=W8(s+0x90),origin=ui_origin10(size);
    U a=W8(s+0x94),b=W8(s+0x98);
    if (origin==~0u || (b&65535)>(size&65535) || (b>>16)>(size>>16) ||
        (a&65535)>=(b&65535) || (a>>16)>=(b>>16)) return clear8();
    U bank=bank8();
    if (!bank) return clear8();
    U q=detail8(bank,a+origin,b+origin);
    if (q<30 || bank!=bank8() || life!=epoch || !valid10(s) ||
        size!=W8(s+0x90) || a!=W8(s+0x94) || b!=W8(s+0x98)) return clear8();
    if (!lock8.count || lock8.page!=life || area10!=size ||
        lock8.left!=a || lock8.right!=b) {
        lock8.count=0;
        area10=size; lock8.page=life; lock8.left=a; lock8.right=b;
    } else if (lock8.bank==bank) {
        if (++lock8.repeats>=2) return clear8();
        return lock8.count>=3?GREEN8:WHITE8;
    }
    lock8.bank=bank; lock8.repeats=0;
    if (lock8.count<3) {
        if (q<36) return clear8();
        marginal10=0;
        ++lock8.count;
    } else if (q<34) {
        /* Tolerate one marginal buffer, never a missing or blurred one. */
        if (++marginal10>=2) return clear8();
    } else marginal10=0;
    return lock8.count>=3?GREEN8:WHITE8;
}
