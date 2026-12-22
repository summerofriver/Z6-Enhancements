#include "v6_wheel.h"

#define NO_TOUCH  0u
#define STOCK     1u
#define TAB       2u
#define BAND      3u
#define DROP      4u

static void set_rect(V6WheelRect *r,uint16_t l,uint16_t t,uint16_t x,uint16_t b)
{ r->left=l; r->top=t; r->right=x; r->bottom=b; }

static void copy_rect(V6WheelRect *dst,const V6WheelRect *src)
{ set_rect(dst,src->left,src->top,src->right,src->bottom); }

void v6_wheel_default_config(V6WheelConfig *c)
{
    if (!c) return;
    set_rect(&c->tab,165u,365u,218u,417u);
    set_rect(&c->band,227u,365u,493u,417u);
    c->units_per_raw_step=4u;
    c->maximum_step=8u;
    c->tab_tap_slop=12u;
}

static bool rect_ok(const V6WheelRect *r)
{
    return r->right<=720u && r->bottom<=480u && r->right>r->left &&
        r->bottom>r->top && r->right-r->left>=24 && r->bottom-r->top>=24;
}

V6Result v6_wheel_init(V6Wheel *w,const V6WheelConfig *c,const V6WheelHost *h)
{
    if (!w || !c || !h || w->initialized || !h->now_ms || !h->snapshot || !h->present ||
        (!!h->acquire != !!h->retire) || !rect_ok(&c->tab) || !rect_ok(&c->band) ||
        c->tab.right>c->band.left || c->tab.top!=c->band.top || c->tab.bottom!=c->band.bottom ||
        !c->maximum_step || c->maximum_step>8u ||
        !c->units_per_raw_step || c->units_per_raw_step>32u ||
        !c->tab_tap_slop || c->tab_tap_slop>64u)
        return V6_INVALID;
    copy_rect(&w->cfg.tab,&c->tab);
    copy_rect(&w->cfg.band,&c->band);
    w->cfg.units_per_raw_step=c->units_per_raw_step;
    w->cfg.maximum_step=c->maximum_step;
    w->cfg.tab_tap_slop=c->tab_tap_slop;
    w->host.ctx=h->ctx;
    w->host.now_ms=h->now_ms;
    w->host.snapshot=h->snapshot;
    w->host.present=h->present;
    w->host.relative=h->relative;
    w->host.acquire=h->acquire;
    w->host.retire=h->retire;
    w->initialized=true;
    return V6_OK;
}

static bool captured(const V6Wheel *w)
{ return w->touch_owner==TAB || w->touch_owner==BAND || w->touch_owner==DROP; }

static void drop(V6Wheel *w)
{
    if (captured(w)) w->touch_owner=DROP;
    w->delta=0;
    w->packet_ready=false;
    w->phase=0;
}

static void quiet(V6Wheel *w)
{
    drop(w);
    w->admitted=false;
    w->expanded=false;
    w->dirty=false;
    w->erase=false;
    w->drawn=false;
    w->page=0;
    w->surface=0;
}

static void acquire(V6Wheel *w,V6Resource k,V6WheelLease *l)
{
    if (!w->host.acquire) return;
    l->state=V6_UNCERTAIN;
    l->token=0;
    w->host.acquire(w->host.ctx,k,w->generation,l);
    if ((l->state==V6_NONE && !l->token) ||
        ((l->state==V6_OWNED || l->state==V6_PARTIAL) && l->token)) return;
    l->state=V6_UNCERTAIN;
    l->token=0;
}

static bool release(V6Wheel *w,V6Resource k,V6WheelLease *l)
{
    if (l->state==V6_NONE) return true;
    if (l->state==V6_UNCERTAIN || !w->host.retire(w->host.ctx,k,w->generation,l->token))
        return false;
    l->state=V6_NONE;
    l->token=0;
    return true;
}

static V6Result drain(V6Wheel *w,V6Result clean)
{
    w->life=V6_DRAINING;
    if (!release(w,V6_PUBLICATION,&w->publication) || w->in_flight ||
        !release(w,V6_WORKER,&w->worker))
        return V6_PINNED;
    w->life=V6_IDLE;
    w->fault=false;
    w->blocked=false;
    w->cancelled=false;
    w->touch_owner=NO_TOUCH; /* Caller has retired the entire input stream. */
    w->new_down_after_cancel=false;
    return clean;
}

V6Result v6_wheel_start(V6Wheel *w)
{
    if (!w || !w->initialized) return V6_INVALID;
    if (w->busy || w->life==V6_RUNNING) return V6_BUSY;
    if (w->life!=V6_IDLE || w->generation==UINT32_MAX || w->sequence==UINT32_MAX)
        return V6_PINNED;
    w->busy=true;
    ++w->generation;
    w->life=V6_STARTING;
    acquire(w,V6_WORKER,&w->worker);
    if ((!w->host.acquire || w->worker.state==V6_OWNED) && !w->cancelled) {
        acquire(w,V6_PUBLICATION,&w->publication);
        if ((!w->host.acquire || w->publication.state==V6_OWNED) && !w->cancelled) {
            w->life=V6_RUNNING;
            w->admitted=true;
            w->dirty=true;
            w->busy=false;
            return V6_OK;
        }
    }
    quiet(w);
    const V6Result r=drain(w,V6_FAILED_CLEAN);
    w->busy=false;
    return r;
}

V6Result v6_wheel_notify(V6Wheel *w,V6Notification event)
{
    if (!w || !w->initialized) return V6_INVALID;
    if (w->life==V6_STARTING && event==V6_QUIESCE) {
        w->cancelled=true;
        return V6_OK;
    }
    if (w->busy) return V6_BUSY;
    if (w->life!=V6_RUNNING) return V6_STALE;
    switch (event) {
    case V6_LEAVE:
        drop(w);
        w->admitted=false;
        w->expanded=false;
        w->dirty=false;
        w->erase=w->drawn;
        break;
    case V6_QUIESCE:
        quiet(w);
        break;
    case V6_RESUME:
        if (w->erase) return V6_BUSY;
        w->admitted=true;
        w->dirty=true;
        break;
    case V6_REFRESH:
        if (w->admitted) w->dirty=true;
        break;
    default:
        return V6_INVALID;
    }
    return V6_OK;
}

static bool fresh(V6Wheel *w,V6WheelSnapshot *s)
{
    s->page=0;
    s->surface=0;
    s->lcd_live=false;
    s->photo_live=false;
    s->controls_blocked=true;
    return w->host.snapshot(w->host.ctx,s) && s->page && s->surface && s->lcd_live;
}

static bool check_scene(V6Wheel *w,const V6WheelSnapshot *s)
{
    if (s->page!=w->page || s->surface!=w->surface) {
        drop(w);
        w->expanded=false;
        w->drawn=false;
        w->page=s->page;
        w->surface=s->surface;
        w->dirty=true;
    }
    w->blocked=s->controls_blocked;
    if (!s->photo_live || w->blocked) {
        if (w->phase) w->dirty=true;
        drop(w);
    }
    return s->photo_live && !w->blocked;
}

static bool hit(const V6WheelRect *r,uint16_t x,uint16_t y)
{ return x>=r->left && x<r->right && y>=r->top && y<r->bottom; }

__attribute__((noinline)) bool ui_band11(const V6Wheel *w,const V6WheelTouch *e)
{
    return hit(&w->cfg.band,(720u*(uint32_t)e->raw_x+512u)/1024u,
               (480u*(uint32_t)e->raw_y+341u)/682u);
}

static int distance(uint16_t a,uint16_t b)
{ return a>=b?(int)a-(int)b:(int)b-(int)a; }

static int16_t limit(int n,int bound)
{ return (int16_t)(n>bound?bound:n<-bound?-bound:n); }

static void motion(V6Wheel *w,uint16_t x)
{
    const int change=(int)x-(int)w->last_raw_x;
    const unsigned unit=w->cfg.units_per_raw_step;
    unsigned left=(unsigned)(change<0?-change:change);
    unsigned magnitude=0;
    /* Raw x is 0..1023. Ten bounded iterations, no freestanding divide helper. */
    for (unsigned bit=512u;bit;bit>>=1) {
        const unsigned chunk=bit*unit;
        if (left>=chunk) {
            left-=chunk;
            magnitude+=bit;
        }
    }
    if (!magnitude) return;
    const int steps=change<0?-(int)magnitude:(int)magnitude;
    w->last_raw_x=(uint16_t)((int)w->last_raw_x + steps*(int)unit);
    w->phase=limit((int)w->phase+steps,32);
    if (!w->fault) w->delta=limit((int)w->delta-steps,32);
    w->dirty=true;
}

static V6Route route(V6Wheel *w,const V6WheelTouch *e)
{
    const bool end=e->phase==V6_TOUCH_UP || e->phase==V6_TOUCH_CANCEL;
    const bool valid=e->raw_x<1024u && e->raw_y<682u;
    if (w->touch_owner==STOCK) {
        if (end && !e->contacts) w->touch_owner=NO_TOUCH;
        return V6_PASS;
    }
    if (w->touch_owner==DROP && e->phase==V6_TOUCH_DOWN && w->new_down_after_cancel) {
        w->touch_owner=NO_TOUCH;
        w->new_down_after_cancel=false;
    }
    if (w->touch_owner==DROP) {
        if (e->phase==V6_TOUCH_CANCEL && !e->contacts) w->new_down_after_cancel=true;
        if (e->phase==V6_TOUCH_UP && !e->contacts) {
            w->touch_owner=NO_TOUCH;
            w->new_down_after_cancel=false;
        }
        return V6_CONSUME;
    }
    V6WheelSnapshot s;
    const bool good=w->admitted && fresh(w,&s) && check_scene(w,&s);
    if (w->touch_owner==NO_TOUCH) {
        if (e->phase!=V6_TOUCH_DOWN) return V6_PASS;
        w->touch_id=e->contact;
        w->touch_owner=STOCK;
        if (!good || !valid || e->contacts!=1u) return V6_PASS;
        const uint16_t x=(uint16_t)((720u*(uint32_t)e->raw_x+512u)/1024u);
        const uint16_t y=(uint16_t)((480u*(uint32_t)e->raw_y+341u)/682u);
        if (hit(&w->cfg.tab,x,y)) w->touch_owner=TAB;
        else if (w->expanded && hit(&w->cfg.band,x,y)) w->touch_owner=BAND;
        if (w->touch_owner==STOCK) return V6_PASS;
        w->start_raw_x=e->raw_x;
        w->start_raw_y=e->raw_y;
        w->last_raw_x=e->raw_x;
        return V6_CONSUME;
    }
    if (w->touch_owner==DROP || !good || !valid || e->phase==V6_TOUCH_CANCEL ||
        (e->phase!=V6_TOUCH_UP && (e->contacts!=1u || e->contact!=w->touch_id)) ||
        (e->phase==V6_TOUCH_UP && (e->contact!=w->touch_id || e->contacts!=0u))) {
        drop(w);
        w->dirty=true;
        if (e->phase==V6_TOUCH_CANCEL && !e->contacts) w->new_down_after_cancel=true;
        if (e->phase==V6_TOUCH_UP && !e->contacts) w->touch_owner=NO_TOUCH;
        return V6_CONSUME;
    }
    if (e->phase==V6_TOUCH_UP) {
        if (w->touch_owner==TAB &&
            distance(e->raw_x,w->start_raw_x)<=w->cfg.tab_tap_slop &&
            distance(e->raw_y,w->start_raw_y)<=w->cfg.tab_tap_slop) {
            w->expanded=!w->expanded;
        }
        drop(w);
        w->touch_owner=NO_TOUCH;
        w->dirty=true;
    } else if (e->phase==V6_TOUCH_MOVE && w->touch_owner==BAND) {
        /* Keep the tail consumed until UP: no re-entry and no orphan stock tap. */
        if (!ui_band11(w,e)) {
            drop(w);
            w->dirty=true;
            return V6_CONSUME;
        }
        motion(w,e->raw_x);
    } else if (e->phase==V6_TOUCH_MOVE &&
        (distance(e->raw_x,w->start_raw_x)>w->cfg.tab_tap_slop ||
         distance(e->raw_y,w->start_raw_y)>w->cfg.tab_tap_slop)) {
        w->touch_owner=DROP;
    }
    return V6_CONSUME;
}

V6Route v6_wheel_post_touch(V6Wheel *w,const V6WheelTouch *e)
{
    if (!w || !w->initialized || !e || (unsigned)e->phase>(unsigned)V6_TOUCH_CANCEL)
        return V6_PASS;
    if (w->busy) return V6_BACKPRESSURE;
    if (w->life!=V6_RUNNING) return V6_PASS;
    w->busy=true;
    const V6Route r=route(w,e);
    w->busy=false;
    return r;
}

static void fill(V6WheelFrame *f,int l,int t,int r,int b,uint32_t argb)
{
    if (f->count>=V6_WHEEL_MAX_RECTS || l<0 || t<0 || r<=l || b<=t || r>720 || b>480)
        return;
    V6WheelFill *q=&f->fill[f->count++];
    set_rect(&q->rect,(uint16_t)l,(uint16_t)t,(uint16_t)r,(uint16_t)b);
    q->argb=argb;
}

static bool presentation(V6Wheel *w,const V6WheelSnapshot *s,bool erase)
{
    V6WheelFrame *f=&w->frame;
    const V6WheelRect *tab=&w->cfg.tab,*band=&w->cfg.band;
    const int cx=((int)tab->right+(int)tab->left)/2;
    const int cy=((int)tab->bottom+(int)tab->top)/2;
    f->page=s->page;
    f->surface=s->surface;
    f->generation=w->generation;
    f->count=0;
    f->expanded=w->expanded && !erase;
    f->erase=erase;
    fill(f,tab->left,tab->top,tab->right,tab->bottom,erase?0u:0xff25292du);
    if (!f->expanded) {
        if (w->drawn && w->drawn_expanded)
            fill(f,band->left,band->top,band->right,band->bottom,0u);
    } else {
        const int width=(int)band->right-(int)band->left;
        int shift=w->phase;
        const int max_shift=width/5;
        if (shift>max_shift) shift=max_shift;
        if (shift<-max_shift) shift=-max_shift;
        const int mid=((int)band->left+(int)band->right)/2;
        const int y=((int)band->top+(int)band->bottom)/2;
        fill(f,band->left,band->top,band->right,band->bottom,0xff161c21u);
        for (int i=1;i<=15;++i) {
            const int x=(int)band->left+(i*width)/16;
            const int arm=i%4==0?7:4;
            fill(f,x,y-arm,x+1,y+arm,0xffb6c1c9u);
        }
        fill(f,mid+shift-1,y-10,mid+shift+2,y+10,0xffffb34du);
    }
    if (!erase) {
        fill(f,cx-6,cy-7,cx-4,cy+7,0xfff2f2f1u);
        fill(f,cx-1,cy-4,cx+1,cy+4,0xffffb34du);
        fill(f,cx+4,cy-7,cx+6,cy+7,0xfff2f2f1u);
        const int dx=w->expanded?-1:1;
        fill(f,cx+7+dx,cy-2,cx+9+dx,cy+2,0xffffb34du);
    }
    return w->host.present(w->host.ctx,f);
}

static bool same_drawn(const V6Wheel *w,const V6WheelSnapshot *s)
{ return w->drawn && w->drawn_page==s->page && w->drawn_surface==s->surface; }

static void queue_packet(V6Wheel *w)
{
    if (w->packet_ready || w->fault || w->in_flight || !w->delta) return;
    if (w->sequence==UINT32_MAX) {
        w->fault=true;
        return;
    }
    const int16_t step=limit(w->delta,w->cfg.maximum_step);
    w->packet.generation=w->generation;
    w->packet.sequence=++w->sequence;
    w->packet.timestamp_ms=w->host.now_ms(w->host.ctx);
    w->packet.steps=(int8_t)step;
    w->delta=(int16_t)(w->delta-step);
    w->packet_ready=true;
}

static V6Result work(V6Wheel *w)
{
    if (!w->admitted && !w->erase) return V6_STALE;
    V6WheelSnapshot s;
    const bool ready=fresh(w,&s);
    if (!ready) {
        drop(w);
        w->drawn=false;
        w->erase=false;
        w->dirty=true;
        w->page=0;
        w->surface=0;
        return V6_STALE;
    }
    if (w->erase || !s.photo_live) {
        drop(w);
        w->expanded=false;
        w->dirty=true;
        if (same_drawn(w,&s) && !presentation(w,&s,true)) return V6_BUSY;
        w->erase=false;
        w->drawn=false;
        return V6_OK;
    }
    const bool usable=check_scene(w,&s);
    if (w->dirty) {
        if (!presentation(w,&s,false)) return V6_BUSY;
        w->drawn=true;
        w->drawn_page=s.page;
        w->drawn_surface=s.surface;
        w->drawn_expanded=w->expanded;
        w->dirty=false;
    }
    if (usable) queue_packet(w);
    if (!w->host.relative || !w->packet_ready) return V6_OK;
    const V6Dispatch result=w->host.relative(w->host.ctx,&w->packet);
    w->packet_ready=false; /* No blind retransmission. */
    /* Only a definite rejection rules out a late reply. Uncertain effects
     * keep the exact receipt fence even though further dispatch is disabled. */
    if (result!=V6_DISPATCH_REJECTED) {
        w->in_flight=true;
        w->inflight_sequence=w->packet.sequence;
        w->inflight_generation=w->packet.generation;
    }
    if (result!=V6_DISPATCH_ACCEPTED && result!=V6_DISPATCH_REJECTED) {
        drop(w);
        w->fault=true;
        w->dirty=true;
    }
    return V6_OK;
}

V6Result v6_wheel_worker_step(V6Wheel *w)
{
    if (!w || !w->initialized) return V6_INVALID;
    if (w->busy) return V6_BUSY;
    if (w->life!=V6_RUNNING) return V6_STALE;
    w->busy=true;
    const V6Result r=work(w);
    w->busy=false;
    return r;
}

V6Result v6_wheel_take_packet(V6Wheel *w,V6WheelPacket *out)
{
    if (!w || !w->initialized || !out || w->host.relative) return V6_INVALID;
    if (w->busy) return V6_BUSY;
    if (w->life!=V6_RUNNING || !w->admitted || !w->packet_ready) return V6_STALE;
    w->busy=true;
    V6Result r=V6_STALE;
    V6WheelSnapshot s;
    if (fresh(w,&s) && check_scene(w,&s) && w->packet_ready) {
        out->generation=w->packet.generation;
        out->sequence=w->packet.sequence;
        out->timestamp_ms=w->packet.timestamp_ms;
        out->steps=w->packet.steps;
        w->packet_ready=false;
        r=V6_OK;
    } else {
        drop(w);
    }
    w->busy=false;
    return r;
}

V6Result v6_wheel_complete(V6Wheel *w,const V6WheelReceipt *receipt)
{
    if (!w || !w->initialized || !receipt) return V6_INVALID;
    if (w->busy) return V6_BUSY;
    if (!w->in_flight || receipt->sequence!=w->inflight_sequence ||
        receipt->generation!=w->inflight_generation) return V6_STALE;
    w->in_flight=false;
    if (receipt->code!=V6_DONE && receipt->code!=V6_END) {
        drop(w);
        w->fault=true;
    }
    return V6_OK;
}

V6Result v6_wheel_retire(V6Wheel *w)
{
    if (!w || !w->initialized) return V6_INVALID;
    if (w->busy) return V6_BUSY;
    if (w->life==V6_IDLE) return V6_STALE;
    w->busy=true;
    quiet(w);
    const V6Result r=drain(w,V6_OK);
    w->busy=false;
    return r;
}

V6Result v6_wheel_get_state(const V6Wheel *w,V6WheelState *out)
{
    if (!w || !w->initialized || !out) return V6_INVALID;
    out->life=w->life;
    out->generation=w->generation;
    out->phase=w->phase;
    out->admitted=w->admitted;
    out->expanded=w->expanded;
    out->owns_touch=captured(w);
    out->fault=w->fault;
    out->packet_ready=w->packet_ready;
    out->in_flight=w->in_flight;
    return V6_OK;
}
