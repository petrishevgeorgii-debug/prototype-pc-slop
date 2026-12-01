/* libScePad on SDL3 gamepads, with a keyboard fallback. SDL events are pumped
 * by the window thread (gpu/shim/window.cpp); here state is only sampled.
 *
 * Default keyboard layout (The Order; THEORDER_KEY_MAP changes it, see apply_button_map, and
 * the PROTOTYPE launcher sends its own, scripts/proto_controls.py):
 *   WASD left stick, arrow keys right stick, Space Cross, LShift Circle,
 *   E Square, Q Triangle, 1 L1, 3 R1, R L2, F R2, Z L3, C R3,
 *   Enter Options, Tab left touchpad (photo mode), Backspace right touchpad (pause menu),
 *   IJKL d-pad (I up, K down, J left, L right); mouse: left R2, right L2, middle R3, side L1/R1. */
#define _GNU_SOURCE
#include "runtime.h"
#include "gpu/theordergpu.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <time.h>
#include <SDL3/SDL.h>
#include <sys/stat.h>

#define ERR_INVALID_ARG ((int32_t)0x80920001)
#define ERR_INVALID_HANDLE ((int32_t)0x80920003)
#define ERR_ALREADY_OPENED ((int32_t)0x80920004)
#define ERR_NOT_INITIALIZED ((int32_t)0x80920005)
#define PAD_HANDLE 1

enum {
    BTN_L3=0x2, BTN_R3=0x4, BTN_OPTIONS=0x8, BTN_UP=0x10, BTN_RIGHT=0x20, BTN_DOWN=0x40, BTN_LEFT=0x80,
    BTN_L2=0x100, BTN_R2=0x200, BTN_L1=0x400, BTN_R1=0x800, BTN_TRIANGLE=0x1000, BTN_CIRCLE=0x2000,
    BTN_CROSS=0x4000, BTN_SQUARE=0x8000, BTN_TOUCHPAD=0x100000,
    /* Host-only sources, never shown to the game: a click on one side of the touchpad from a
     * button or key without a touch surface (play_click turns them into a touch and a click). */
    CLICK_LEFT=0x40000000, CLICK_RIGHT=0x80000000,
};
typedef struct { uint16_t x, y; uint8_t id, reserve[3]; } PadTouch;
typedef struct {
    uint32_t buttons;
    uint8_t left_x, left_y, right_x, right_y;
    uint8_t l2, r2, analog_padding[2];
    float orientation[4], acceleration[3], angular_velocity[3];
    uint8_t touch_count, touch_reserve[3];
    uint32_t touch_held_time;
    PadTouch touches[2];
    uint8_t connected, pad0[3];
    uint64_t timestamp;
    uint8_t extension[16];
    uint8_t connected_count, reserve[2], unique_length, unique[12];
} PadData;
typedef struct {
    float pixel_density; uint16_t resolution_x, resolution_y;
    uint8_t dead_zone_left, dead_zone_right, connection_type, connected_count;
    uint8_t connected, pad[3];
    int32_t device_class;
    uint8_t reserve[8];
} ControllerInfo;
_Static_assert(sizeof(PadData)==120,"OrbisPadData layout");
_Static_assert(sizeof(PadTouch)==8,"OrbisPadTouch layout");
_Static_assert(__builtin_offsetof(PadData,touches)==60,"OrbisPadData touch offset");
_Static_assert(__builtin_offsetof(PadData,timestamp)==80,"OrbisPadData timestamp offset");
_Static_assert(sizeof(ControllerInfo)==28,"OrbisPadControllerInformation layout");

static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
static int initialized, opened, sdl_ready;
static SDL_Gamepad *gamepad;
static size_t reads;
static uint8_t connected_count;

static uint64_t now_us(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t); return (uint64_t)t.tv_sec*1000000u+(uint64_t)t.tv_nsec/1000u; }
static uint8_t axis(int16_t v) { int x=(v+32768)>>8; return (uint8_t)(x<0 ? 0 : x>255 ? 255 : x); }
static uint8_t trigger(int16_t v) { int x=v>>7; return (uint8_t)(x<0 ? 0 : x>255 ? 255 : x); }
static uint16_t touch_axis(float v, int max) {
    return (uint16_t)(v<=0.0f ? 0 : v>=1.0f ? max : (int)(v*max+0.5f));
}

/* A click without a touch surface (Back/View, Tab, Backspace, the pad file) is played like a
 * finger: the touch is reported CLICK_LEAD_US before the button, the button stays at least
 * CLICK_HOLD_US, and the touch lingers CLICK_TAIL_US after the release: games read a click
 * on its release with the finger still down, and ignore a touch that comes and goes with the
 * button. The side is chosen when the click starts and kept: the right source with L1 held is
 * a left click (for pads without a touchpad). */
enum { CLICK_LEAD_US=50000, CLICK_HOLD_US=50000, CLICK_TAIL_US=100000 };
static struct { int side; uint64_t pressed, released; } click={-1,0,0};
static void play_click(PadData *d) {
    const uint64_t now=d->timestamp;
    uint32_t sources=d->buttons & (CLICK_LEFT|CLICK_RIGHT);
    d->buttons&=~(CLICK_LEFT|CLICK_RIGHT);
    if ((d->buttons & BTN_TOUCHPAD) && !d->touch_count) { /* a replay, or a pad without fingers */
        d->buttons&=~BTN_TOUCHPAD;
        sources|=CLICK_LEFT;
    }
    const int side=(sources & CLICK_LEFT) ? 0 : (sources & CLICK_RIGHT) ? !(d->buttons & BTN_L1) : -1;
    if (side>=0 && (click.side<0 || click.released)) { click.side=side; click.pressed=now; click.released=0; }
    else if (side<0 && click.side>=0 && !click.released) click.released=now;
    if (click.side<0) return;
    const uint64_t down=click.pressed+CLICK_LEAD_US;
    uint64_t up=down+CLICK_HOLD_US;
    if (!click.released) up=UINT64_MAX;
    else if (click.released>up) up=click.released;
    if (now>=up && now-up>=CLICK_TAIL_US) { click.side=-1; return; }
    if (d->touch_count<2) {
        d->touches[d->touch_count]=(PadTouch){.x=click.side ? 1440 : 480,.y=471,.id=d->touch_count};
        ++d->touch_count;
    }
    if (now>=down && now<up) d->buttons|=BTN_TOUCHPAD;
}

/* Opens the first gamepad SDL knows about; called under lock. */
static SDL_Gamepad *current_gamepad(void) {
    if (!sdl_ready) sdl_ready = SDL_WasInit(SDL_INIT_GAMEPAD) ? 1 : SDL_InitSubSystem(SDL_INIT_GAMEPAD) ? 1 : -1;
    if (sdl_ready<0) return NULL;
    if (gamepad && !SDL_GamepadConnected(gamepad)) { SDL_CloseGamepad(gamepad); gamepad=NULL; }
    if (!gamepad) {
        int count=0;
        SDL_JoystickID *ids=SDL_GetGamepads(&count);
        if (ids && count>0) {
            gamepad=SDL_OpenGamepad(ids[0]);
            if (gamepad) { ++connected_count; printf("Runtime: gamepad connected: %s\n",SDL_GetGamepadName(gamepad)); }
        }
        SDL_free(ids);
    }
    return gamepad;
}
/* Button sources: a host button or key and the PS4 button it presses. The defaults below can be
 * changed per PS4 button with THEORDER_PAD_MAP (gamepad) and THEORDER_KEY_MAP (keyboard and mouse),
 * e.g. THEORDER_KEY_MAP="cross=Q,square=Left Shift" or THEORDER_PAD_MAP="cross=b,circle=a":
 * comma-separated <ps4 button>=<SDL key or gamepad button name>. The first entry for a PS4 button
 * drops its default sources, further entries add to it. A leading "!" drops every default (the
 * PROTOTYPE launcher sends its whole layout). "l1+r1=Tab" presses several buttons at once.
 * Keyboard map sources are also "Mouse Left", "Mouse Right", "Mouse Middle", "Mouse X1",
 * "Mouse X2", "Wheel Up" and "Wheel Down" (a short press per notch), and its targets also
 * lstick_up/down/left/right and rstick_up/down/left/right (full deflection while held).
 * touchpad_left (alias touchpad) and touchpad_right are the two sides of the touchpad click:
 * photo mode and the pause menu. Back/View (Share on a DualSense) is the right click, and with
 * L1 held the left one. Gamepad sticks, triggers, the real touchpad click and the overlay
 * shortcuts are not remapped. */
enum {
    LS_UP=0x200000, LS_DOWN=0x400000, LS_LEFT=0x800000, LS_RIGHT=0x1000000,
    RS_UP=0x2000000, RS_DOWN=0x4000000, RS_LEFT=0x8000000, RS_RIGHT=0x10000000,
    STICK_BITS=LS_UP|LS_DOWN|LS_LEFT|LS_RIGHT|RS_UP|RS_DOWN|RS_LEFT|RS_RIGHT,
};
static const struct { const char *name; uint32_t ps; } ps_names[]={
    {"cross",BTN_CROSS}, {"circle",BTN_CIRCLE}, {"square",BTN_SQUARE}, {"triangle",BTN_TRIANGLE},
    {"l1",BTN_L1}, {"r1",BTN_R1}, {"l2",BTN_L2}, {"r2",BTN_R2}, {"l3",BTN_L3}, {"r3",BTN_R3},
    {"options",BTN_OPTIONS}, {"touchpad",CLICK_LEFT}, {"touchpad_left",CLICK_LEFT}, {"touchpad_right",CLICK_RIGHT},
    {"up",BTN_UP}, {"down",BTN_DOWN}, {"left",BTN_LEFT}, {"right",BTN_RIGHT},
    {"lstick_up",LS_UP}, {"lstick_down",LS_DOWN}, {"lstick_left",LS_LEFT}, {"lstick_right",LS_RIGHT},
    {"rstick_up",RS_UP}, {"rstick_down",RS_DOWN}, {"rstick_left",RS_LEFT}, {"rstick_right",RS_RIGHT},
};
/* Keyboard map sources past the scancodes: mouse buttons (SDL_BUTTON_LEFT..X2) and wheel notches. */
enum { SRC_MOUSE=0x1000, SRC_WHEEL_UP=0x1100, SRC_WHEEL_DOWN=0x1101 };
static const struct { const char *name; int source; } mouse_names[]={
    {"mouse left",SRC_MOUSE+SDL_BUTTON_LEFT}, {"mouse right",SRC_MOUSE+SDL_BUTTON_RIGHT},
    {"mouse middle",SRC_MOUSE+SDL_BUTTON_MIDDLE}, {"mouse x1",SRC_MOUSE+SDL_BUTTON_X1},
    {"mouse x2",SRC_MOUSE+SDL_BUTTON_X2}, {"wheel up",SRC_WHEEL_UP}, {"wheel down",SRC_WHEEL_DOWN},
};
typedef struct { int source; uint32_t ps; } ButtonSource;
typedef struct { ButtonSource entries[96]; size_t count; } ButtonMap;
static ButtonMap pad_map={{
    {SDL_GAMEPAD_BUTTON_SOUTH,BTN_CROSS}, {SDL_GAMEPAD_BUTTON_EAST,BTN_CIRCLE},
    {SDL_GAMEPAD_BUTTON_WEST,BTN_SQUARE}, {SDL_GAMEPAD_BUTTON_NORTH,BTN_TRIANGLE},
    {SDL_GAMEPAD_BUTTON_LEFT_SHOULDER,BTN_L1}, {SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER,BTN_R1},
    {SDL_GAMEPAD_BUTTON_LEFT_STICK,BTN_L3}, {SDL_GAMEPAD_BUTTON_RIGHT_STICK,BTN_R3},
    {SDL_GAMEPAD_BUTTON_START,BTN_OPTIONS}, {SDL_GAMEPAD_BUTTON_BACK,CLICK_RIGHT},
    {SDL_GAMEPAD_BUTTON_TOUCHPAD,BTN_TOUCHPAD},
    {SDL_GAMEPAD_BUTTON_DPAD_UP,BTN_UP}, {SDL_GAMEPAD_BUTTON_DPAD_DOWN,BTN_DOWN},
    {SDL_GAMEPAD_BUTTON_DPAD_LEFT,BTN_LEFT}, {SDL_GAMEPAD_BUTTON_DPAD_RIGHT,BTN_RIGHT},
},15};
/* The Order's layout (THEORDER_KEY_MAP replaces it; PROTOTYPE's comes from the launcher). */
static ButtonMap key_map={{
    {SDL_SCANCODE_SPACE,BTN_CROSS}, {SDL_SCANCODE_RETURN,BTN_CROSS},
    {SDL_SCANCODE_LSHIFT,BTN_CIRCLE}, {SDL_SCANCODE_ESCAPE,BTN_CIRCLE},
    {SDL_SCANCODE_E,BTN_SQUARE}, {SDL_SCANCODE_Q,BTN_TRIANGLE},
    {SDL_SCANCODE_1,BTN_L1}, {SDL_SCANCODE_3,BTN_R1},
    {SDL_SCANCODE_R,BTN_L2}, {SDL_SCANCODE_F,BTN_R2},
    {SDL_SCANCODE_Z,BTN_L3}, {SDL_SCANCODE_C,BTN_R3},
    {SDL_SCANCODE_TAB,CLICK_LEFT}, {SDL_SCANCODE_BACKSPACE,CLICK_RIGHT},
    {SDL_SCANCODE_I,BTN_UP}, {SDL_SCANCODE_K,BTN_DOWN},
    {SDL_SCANCODE_J,BTN_LEFT}, {SDL_SCANCODE_L,BTN_RIGHT},
    {SDL_SCANCODE_UP,BTN_UP}, {SDL_SCANCODE_DOWN,BTN_DOWN},
    {SDL_SCANCODE_LEFT,BTN_LEFT}, {SDL_SCANCODE_RIGHT,BTN_RIGHT},
    {SDL_SCANCODE_W,LS_UP}, {SDL_SCANCODE_S,LS_DOWN}, {SDL_SCANCODE_A,LS_LEFT}, {SDL_SCANCODE_D,LS_RIGHT},
    {SDL_SCANCODE_UP,RS_UP}, {SDL_SCANCODE_DOWN,RS_DOWN}, {SDL_SCANCODE_LEFT,RS_LEFT}, {SDL_SCANCODE_RIGHT,RS_RIGHT},
    {SRC_MOUSE+SDL_BUTTON_LEFT,BTN_R2}, {SRC_MOUSE+SDL_BUTTON_RIGHT,BTN_L2}, {SRC_MOUSE+SDL_BUTTON_MIDDLE,BTN_R3},
    {SRC_MOUSE+SDL_BUTTON_X1,BTN_L1}, {SRC_MOUSE+SDL_BUTTON_X2,BTN_R1},
},35};

static char *trim(char *text) {
    while (*text==' ' || *text=='\t') ++text;
    char *end=text+strlen(text);
    while (end>text && (end[-1]==' ' || end[-1]=='\t' || end[-1]=='\r' || end[-1]=='\n')) *--end=0;
    return text;
}
static uint32_t ps_from_name(char *names) {
    uint32_t ps=0;
    for (char *part=names, *next; part; part=next) {
        if ((next=strchr(part,'+'))) *next++=0;
        part=trim(part);
        uint32_t one=0;
        for (size_t i=0;i<sizeof(ps_names)/sizeof(*ps_names);++i) if (!SDL_strcasecmp(part,ps_names[i].name)) one=ps_names[i].ps;
        if (!one) return 0;
        ps|=one;
    }
    return ps;
}
static int key_source(const char *name) {
    for (size_t i=0;i<sizeof(mouse_names)/sizeof(*mouse_names);++i)
        if (!SDL_strcasecmp(name,mouse_names[i].name)) return mouse_names[i].source;
    const SDL_Scancode code=SDL_GetScancodeFromName(name);
    return code>SDL_SCANCODE_UNKNOWN ? (int)code : -1;
}

/* Applies a THEORDER_PAD_MAP/THEORDER_KEY_MAP value; returns how many entries were used. Bad entries are
 * logged and skipped, so their PS4 button keeps its default. */
static int apply_button_map(ButtonMap *map, const char *spec, bool keyboard) {
    if (!spec || !*spec) return 0;
    static char copy[8192];
    snprintf(copy,sizeof(copy),"%s",spec);
    int used=0;
    char *entry=trim(copy);
    if (*entry=='!') { map->count=0; ++entry; }
    uint32_t cleared=0;
    while (entry) {
        char *next=strchr(entry,',');
        if (next) *next++=0;
        char *eq=strchr(entry,'=');
        if (!eq) {
            if (*trim(entry)) printf("Runtime: pad map: ignored '%s' (expected button=name)\n",trim(entry));
            entry=next;
            continue;
        }
        *eq=0;
        char *button=trim(entry);
        const char *name=trim(eq+1);
        entry=next;
        char label[64];
        snprintf(label,sizeof(label),"%s",button);
        const uint32_t ps=ps_from_name(button);
        const int source=!*name ? -1 : keyboard ? key_source(name) : (int)SDL_GetGamepadButtonFromString(name);
        const bool bad_source=keyboard ? source<0 : source<=(int)SDL_GAMEPAD_BUTTON_INVALID;
        if (!ps || bad_source || (!keyboard && (ps & STICK_BITS))) {
            printf("Runtime: pad map: ignored '%s=%s'\n",label,name);
            continue;
        }
        if (ps & ~cleared) { /* the first entry for a button replaces its defaults */
            size_t kept=0;
            for (size_t i=0;i<map->count;++i) if (!(map->entries[i].ps & ps & ~cleared)) map->entries[kept++]=map->entries[i];
            map->count=kept;
            cleared|=ps;
        }
        if (map->count<sizeof(map->entries)/sizeof(*map->entries)) map->entries[map->count++]=(ButtonSource){source,ps};
        ++used;
    }
    return used;
}

static void load_button_maps(void) {
    static bool loaded;
    if (loaded) return;
    loaded=true;
    const int pad=apply_button_map(&pad_map,getenv("THEORDER_PAD_MAP"),false);
    const int keys=apply_button_map(&key_map,getenv("THEORDER_KEY_MAP"),true);
    if (pad || keys) printf("Runtime: pad map: %d gamepad and %d keyboard/mouse entries\n",pad,keys);
}

/* Mouse look: the motion turns the right stick, with the bloodborne_pc port's response
 * (runtime_pad.c mouse_to_axis, after shadPS4's EmulateJoystick): the delta scaled to a 33 ms
 * window (no frame rate dependence), magnitude * speed plus a small push faded in for slow moves,
 * capped at full deflection and eased over ~25 ms. */
static double mouse_stick_x, mouse_stick_y;
static uint64_t mouse_sample_us;
static void mouse_to_stick(float dx, float dy, float speed, int *out_x, int *out_y) {
    const uint64_t now=now_us();
    double dt_ms=mouse_sample_us ? (double)(now-mouse_sample_us)/1000.0 : 33.0;
    if (dt_ms<1.0) dt_ms=1.0;
    if (dt_ms>100.0) dt_ms=100.0;
    mouse_sample_us=now;
    const double sdx=dx*(33.0/dt_ms), sdy=dy*(33.0/dt_ms), magnitude=sqrt(sdx*sdx+sdy*sdy);
    double target_x=0.0, target_y=0.0;
    if (magnitude>=0.01) {
        double v=magnitude*speed+0.125*128.0*(magnitude<1.0 ? magnitude : 1.0);
        if (v>128.0) v=128.0;
        const double angle=atan2(sdy,sdx);
        target_x=cos(angle)*v;
        target_y=sin(angle)*v;
    }
    const double alpha=1.0-exp(-dt_ms/25.0);
    mouse_stick_x+=(target_x-mouse_stick_x)*alpha;
    mouse_stick_y+=(target_y-mouse_stick_y)*alpha;
    *out_x=(int)lround(mouse_stick_x);
    *out_y=(int)lround(mouse_stick_y);
}
/* PROTOTYPE mouse look as on PC: the mouse turns the on-foot camera (proto::ChaseCamera) itself.
 *
 * The game turns that camera by the right stick: per axis a 0.3 dead zone, the rest squared, times
 * 100 degrees a second (and a boost to about 190 at full tilt): a mouse sent through the stick feels
 * like a stick. probe.c redirects the camera's call that reads the stick (guest 0x70fe8a, the input
 * helper 0x8f68d0) to runtime_chase_camera_input below. It keeps the stick's result and adds the
 * angle the mouse moved since the last frame, as the stick values the camera's own turn uses:
 * yaw += X * 1.745 * dt, pitch -= Y * 1.745 * dt (X and Y after the camera squares them). So the
 * camera turns exactly by the distance moved, at any speed, with no dead zone, curve or cap, and the
 * game still applies its pitch limits and its invert options. A turn faster than the camera's own
 * limits (X 2, Y 2.4: the boost and the pitch rate limit) goes straight onto the camera's angle.
 * After the mouse stops, the camera waits THEORDER_MOUSE_CAMERA_HOLD_MS (default 1500) before it
 * swings back behind Alex by itself (with the stick: 0.5 s).
 * While the camera takes this input (vehicles and menus do not), the mouse leaves the stick alone. */
#define MOUSE_RAD_PER_PIXEL (0.075*3.14159265358979/180.0) /* at 100%: 0.075 degrees per pixel */
static pthread_mutex_t look_lock=PTHREAD_MUTEX_INITIALIZER;
static double look_yaw, look_pitch;   /* radians the mouse moved, not yet given to the camera */
static uint64_t look_moved_us;        /* the last mouse movement */
static uint64_t look_camera_us;       /* the last frame the camera took input (atomic) */
static void *look_original;
void runtime_set_chase_camera_input(void *original) { look_original=original; }
static int direct_look(uint64_t now) {
    const uint64_t t=__atomic_load_n(&look_camera_us,__ATOMIC_RELAXED);
    return look_original && t && now-t<150000;
}
static void look_add(double yaw, double pitch, uint64_t now) {
    pthread_mutex_lock(&look_lock);
    look_yaw+=yaw; look_pitch+=pitch;
    const double limit=1.5; /* a stalled camera never owes more than this */
    if (look_yaw>limit) look_yaw=limit; else if (look_yaw<-limit) look_yaw=-limit;
    if (look_pitch>limit) look_pitch=limit; else if (look_pitch<-limit) look_pitch=-limit;
    if (yaw!=0.0 || pitch!=0.0) look_moved_us=now;
    pthread_mutex_unlock(&look_lock);
}
static void look_clear(void) {
    pthread_mutex_lock(&look_lock);
    look_yaw=look_pitch=0.0; look_moved_us=0;
    pthread_mutex_unlock(&look_lock);
}
static double signed_sqrt(double v) { return v<0.0 ? -sqrt(-v) : sqrt(v); }
ABI uint8_t runtime_chase_camera_input(void *input, float *x, float *y, float *boost) {
    typedef ABI uint8_t (*Original)(void *, float *, float *, float *);
    uint8_t result=((Original)look_original)(input,x,y,boost);
    const uint64_t now=now_us();
    __atomic_store_n(&look_camera_us,now,__ATOMIC_RELAXED);
    double yaw, pitch; uint64_t moved;
    pthread_mutex_lock(&look_lock);
    yaw=look_yaw; pitch=look_pitch; moved=look_moved_us;
    look_yaw=look_pitch=0.0;
    pthread_mutex_unlock(&look_lock);
    static uint64_t hold_us=1;
    if (hold_us==1) {
        const char *e=getenv("THEORDER_MOUSE_CAMERA_HOLD_MS");
        hold_us=(uint64_t)(e && *e ? atoi(e) : 1500)*1000u;
    }
    const int holding=moved && now-moved<hold_us;
    if (yaw==0.0 && pitch==0.0 && !holding) return result;
    unsigned char *camera=(unsigned char *)x-0xe0, *in=(unsigned char *)input;
    float invert_x, invert_y, dt;
    memcpy(&invert_x,in+0x58,4); memcpy(&invert_y,in+0x5c,4); memcpy(&dt,camera+0x100,4);
    /* the game's invert options (-1 or 1): the mouse follows them as the stick does */
    if (invert_x<0.0f) yaw=-yaw;
    if (invert_y<0.0f) pitch=-pitch;
    /* the stick's own share, as the camera will square it */
    double tx=(double)*x*fabs((double)*x), ty=(double)*y*fabs((double)*y);
    double direct_yaw=0.0, direct_pitch=0.0;
    const double kdt=dt>0.0f && dt<0.25f ? 1.7453292519943295*dt : 0.0;
    if (kdt>0.0) {
        tx+=yaw/kdt; ty-=pitch/kdt;
        if (tx>2.0) { direct_yaw=(tx-2.0)*kdt; tx=2.0; } else if (tx<-2.0) { direct_yaw=(tx+2.0)*kdt; tx=-2.0; }
        if (ty>2.4) { direct_pitch=-(ty-2.4)*kdt; ty=2.4; } else if (ty<-2.4) { direct_pitch=-(ty+2.4)*kdt; ty=-2.4; }
        /* the camera drops a vertical push under a fifth of the horizontal one (before squaring) */
        if (pitch!=0.0 && ty!=0.0 && fabs(ty)<0.04*fabs(tx)) { direct_pitch-=ty*kdt; ty=0.0; }
    } else { direct_yaw=yaw; direct_pitch=pitch; }
    double sx=signed_sqrt(tx), sy=signed_sqrt(ty);
    /* while held: a push too small to turn keeps the camera from swinging back on its own */
    if (sx==0.0 && sy==0.0) sx=1e-6;
    *x=(float)sx; *y=(float)sy;
    if (direct_yaw!=0.0 || direct_pitch!=0.0) {
        float a;
        memcpy(&a,camera+0x214,4); a+=(float)direct_yaw; memcpy(camera+0x214,&a,4);
        memcpy(&a,camera+0x218,4); a+=(float)direct_pitch; memcpy(camera+0x218,&a,4);
    }
    if (yaw!=0.0 || pitch!=0.0) {
        const int32_t right_stick=2; /* the helper's "stick in use", as the stick would set it */
        const float zero=0.0f;
        memcpy(in+0x20,&right_stick,4);
        memcpy(camera+0xce8,&zero,4); /* time since the last camera input */
    }
    return 1;
}
/* Wheel notches become presses of WHEEL_PRESS_US with a WHEEL_GAP_US release between them, so the
 * game sees every notch even when several arrive between two reads. */
enum { WHEEL_PRESS_US=70000, WHEEL_GAP_US=50000 };
static struct { int pending; uint64_t until; bool down; } wheel[2];
static bool wheel_held(int i, int notches, uint64_t now) {
    wheel[i].pending+=notches;
    if (wheel[i].pending>8) wheel[i].pending=8;
    if (now<wheel[i].until) return wheel[i].down;
    if (wheel[i].down) { wheel[i].down=false; wheel[i].until=now+WHEEL_GAP_US; return false; }
    if (wheel[i].pending>0) { --wheel[i].pending; wheel[i].down=true; wheel[i].until=now+WHEEL_PRESS_US; return true; }
    return false;
}
/* THEORDER_LAST_INPUT=<file>: "keyboard" or "gamepad", rewritten when the player switches between
 * them, so the next start can show the prompts of the device last played with (run.py). */
static void note_device(int device) {
    static int last; static const char *path; static int checked;
    if (!checked) { path=getenv("THEORDER_LAST_INPUT"); checked=1; }
    if (device==last) return;
    last=device;
    if (!path || !*path) return;
    FILE *f=fopen(path,"w");
    if (!f) return;
    fputs(device==1 ? "keyboard\n" : "gamepad\n",f);
    fclose(f);
}
/* PROTOTYPE's power wheel: held open with L1 (Tab), it selects with the right stick, but the mouse
 * turns the camera itself (above), so it could not choose. While L1 is held the mouse moves a
 * point on a small ring instead, and the right stick points where it is: move the mouse towards a
 * power and it stays chosen until the next move or L1's release. */
enum { POWER_WHEEL_DEAD_PX=10, POWER_WHEEL_RING_PX=48 };
static uint32_t keys_last;            /* the keyboard and mouse's PS4 buttons at the last read */
static int power_wheel_open;
static double power_wheel_x, power_wheel_y;
static int power_wheel(PadData *d, float dx, float dy) {
    if (!look_original || !((d->buttons|keys_last) & BTN_L1)) { power_wheel_open=0; return 0; }
    if (!power_wheel_open) {
        power_wheel_open=1;
        power_wheel_x=power_wheel_y=0.0;
        look_clear(); /* no camera turn owed from before */
    }
    power_wheel_x+=dx; power_wheel_y+=dy;
    const double r=hypot(power_wheel_x,power_wheel_y);
    if (r>POWER_WHEEL_RING_PX) { power_wheel_x*=POWER_WHEEL_RING_PX/r; power_wheel_y*=POWER_WHEEL_RING_PX/r; }
    if (r>POWER_WHEEL_DEAD_PX) {
        const double n=hypot(power_wheel_x,power_wheel_y);
        d->right_x=(uint8_t)lround(128.0+127.0*power_wheel_x/n);
        d->right_y=(uint8_t)lround(128.0+127.0*power_wheel_y/n);
    }
    return 1;
}
/* The mouse buttons and wheel (keyboard map sources) and mouse look on the right stick. */
static uint32_t mouse_held; /* SDL_BUTTON_MASK bits and 1<<30 / 1<<31 for the wheel */
static void mouse_input(PadData *d) {
    TheOrderMouse m;
    theordergpu_mouse_take(&m);
    /* The mouse in the game's menus: the right button goes back (Circle), as on PC. */
    if (m.menu_back) { d->buttons|=BTN_CIRCLE; note_device(1); }
    /* The trainer opening or closing the pause menu (gpu/shim/port_trainer.cpp). */
    if (m.press_options) d->buttons|=BTN_OPTIONS;
    if (m.press_pause) d->buttons|=CLICK_RIGHT; /* played as a click (play_click) */
    if (!m.captured) {
        mouse_sample_us=0; mouse_stick_x=mouse_stick_y=0.0; mouse_held=0;
        look_clear();
        memset(wheel,0,sizeof(wheel));
        return;
    }
    const uint64_t now=now_us();
    mouse_held=m.buttons;
    if (fabsf(m.dx)+fabsf(m.dy)>4.0f || m.wheel) note_device(1);
    if (wheel_held(0,m.wheel>0 ? m.wheel : 0,now)) mouse_held|=1u<<30;
    if (wheel_held(1,m.wheel<0 ? -m.wheel : 0,now)) mouse_held|=1u<<31;
    if (power_wheel(d,m.dx,m.dy)) { /* choosing a power: the mouse points the right stick */
        mouse_sample_us=0; mouse_stick_x=mouse_stick_y=0.0;
        return;
    }
    if (direct_look(now)) { /* the camera takes the mouse itself */
        mouse_sample_us=0; mouse_stick_x=mouse_stick_y=0.0;
        const double k=MOUSE_RAD_PER_PIXEL*m.sensitivity;
        look_add(m.dx*k,m.dy*k,now);
        return;
    }
    int mx=0, my=0;
    mouse_to_stick(m.dx,m.dy,m.sensitivity,&mx,&my);
    const int x=d->right_x-128+mx, y=d->right_y-128+my;
    d->right_x=(uint8_t)(128+(x<-128 ? -128 : x>127 ? 127 : x));
    d->right_y=(uint8_t)(128+(y<-128 ? -128 : y>127 ? 127 : y));
}
static bool key_source_down(const bool *k, int source) {
    if (source<SRC_MOUSE) return k && source>=0 && source<SDL_SCANCODE_COUNT && k[source];
    if (source==SRC_WHEEL_UP) return mouse_held & (1u<<30);
    if (source==SRC_WHEEL_DOWN) return mouse_held & (1u<<31);
    return mouse_held & SDL_BUTTON_MASK(source-SRC_MOUSE);
}

/* Feedback the game asks for, kept applied by apply_feedback (also after a reconnect or a change of
 * the options): the light bar colour (scePadSetLightBar; reset: the controller's own player blue)
 * and the two motors (scePadSetVibration: they run until the game changes them, as on the PS4; SDL
 * stops a rumble after its duration, so a running one is sent again every few seconds), scaled by
 * the vibration option. Called under lock. */
static struct { uint8_t r, g, b; int set; } bar_game;
static uint8_t rumble_large, rumble_small;
static SDL_Gamepad *feedback_pad;
static int bar_applied=-1;
static uint16_t rumble_lo=0xffff, rumble_hi=0xffff;
static uint64_t rumble_sent_us;
/* Effects the port adds to the game's own vibration (runtime_pad_effect): channels whose motor
 * levels (0..1) combine with the game's by taking the larger. A tap (no rise): full for the first
 * part of its time, then fading out. A swell (rise): from a third up to full over the rise, held,
 * fading over its last quarter. A rhythm (period): a beat at the start of every period over a
 * steady 40%. An effect with an id is replaced by the next one with that id, and ended with a
 * short fade by one with no time. */
#define EFFECTS 8
typedef struct { int id, texture; float large, small; uint64_t start_us, end_us, rise_us, fade_us, period_us; } Effect;
static Effect effects[EFFECTS];
/* `beat` 0: without a rhythm's beat (the haptics' Step texture makes its own). */
static float effect_envelope(const Effect *e, uint64_t now, int beat) {
    if (now>=e->end_us || e->end_us<=e->start_us || now<e->start_us) return 0.0f;
    float level;
    const uint64_t in=now-e->start_us;
    const float t=(float)in/(float)(e->end_us-e->start_us);
    if (!e->rise_us && !e->period_us) level=t<0.4f ? 1.0f : (1.0f-t)/0.6f;
    else if (in<e->rise_us) level=0.35f+0.65f*(float)in/(float)e->rise_us;
    else level=t<0.75f ? 1.0f : (1.0f-t)/0.25f;
    if (beat && e->period_us && (in%e->period_us)*100>=e->period_us*35) level*=0.4f;
    if (e->fade_us && now>=e->fade_us) level*=(float)(e->end_us-now)/(float)(e->end_us-e->fade_us);
    return level;
}
static float effect_level(const Effect *e, uint64_t now) { return effect_envelope(e,now,1); }
static int vibration_strength(const TheOrderPadOptions *o) { return o->vibration<0 ? 0 : o->vibration>200 ? 200 : o->vibration; }
static void apply_feedback(SDL_Gamepad *g, const TheOrderPadOptions *o) {
    if (g!=feedback_pad) { feedback_pad=g; bar_applied=-1; rumble_lo=rumble_hi=0xffff; }
    if (!g) return;
    const int want=o->light_bar && bar_game.set ? bar_game.r<<16 | bar_game.g<<8 | bar_game.b
                   : bar_applied<0 ? -1 : 0x000040; /* untouched until the game sets a colour */
    if (want>=0 && want!=bar_applied) {
        SDL_SetGamepadLED(g,(uint8_t)(want>>16),(uint8_t)(want>>8),(uint8_t)want);
        bar_applied=want;
    }
    const int strength=vibration_strength(o);
    const uint64_t now=now_us();
    int large=rumble_large, small=rumble_small;
    /* DualSense HD haptics (USB) play all of it, the game's rumble too: the controller mutes its
     * haptics while the rumble motors' emulation runs. */
    if (runtime_haptics_active()) large=small=0;
    else for (int i=0;i<EFFECTS;++i) {
        const float level=effect_level(&effects[i],now);
        if (level<=0.0f) continue;
        const int pl=(int)(effects[i].large*level*255.0f+0.5f), ps=(int)(effects[i].small*level*255.0f+0.5f);
        if (pl>large) large=pl;
        if (ps>small) small=ps;
    }
    const int lo=large*257*strength/100, hi=small*257*strength/100;
    const uint16_t l=(uint16_t)(lo>65535 ? 65535 : lo), h=(uint16_t)(hi>65535 ? 65535 : hi);
    if (l!=rumble_lo || h!=rumble_hi || ((l || h) && now-rumble_sent_us>5000000)) {
        SDL_RumbleGamepad(g,l,h,10000);
        rumble_lo=l; rumble_hi=h; rumble_sent_us=now;
    }
}
static void key_axis(uint8_t *axis, bool negative, bool positive) {
    if (negative || positive) *axis=(uint8_t)(128-(negative ? 128 : 0)+(positive ? 127 : 0));
}
/* PROTOTYPE's photo mode (gpu/shim/port_photo.cpp): the gamepad's sticks, triggers and buttons and
 * the keys, as it reads them; the game meanwhile gets a neutral pad. The keys by place (scancodes):
 * WASD and the arrows move and turn, Q/E down and up (C and Space too), Shift fast, Ctrl slow,
 * G and B the next and the previous look, F the freeze, H the HUD, Z/X the roll, R back to the
 * start, Esc off; the pad: the sticks, L2/R2 down and up, L1/R1 zoom out and in, Cross fast, the
 * d-pad's right and left the looks, Square the freeze, Triangle the HUD, L3 back, Circle or
 * Options off. The mouse is the window's (it turns the camera); what it moved meanwhile for the
 * game is dropped. */
static float photo_axis(int v) { return v<-32767 ? -1.0f : (float)v/32767.0f; }
static void photo_input(SDL_Gamepad *g) {
    TheOrderPhotoPad p;
    memset(&p,0,sizeof(p));
    if (g) {
        p.sticks[0]=photo_axis(SDL_GetGamepadAxis(g,SDL_GAMEPAD_AXIS_LEFTX));
        p.sticks[1]=photo_axis(SDL_GetGamepadAxis(g,SDL_GAMEPAD_AXIS_LEFTY));
        p.sticks[2]=photo_axis(SDL_GetGamepadAxis(g,SDL_GAMEPAD_AXIS_RIGHTX));
        p.sticks[3]=photo_axis(SDL_GetGamepadAxis(g,SDL_GAMEPAD_AXIS_RIGHTY));
        p.triggers[0]=(float)SDL_GetGamepadAxis(g,SDL_GAMEPAD_AXIS_LEFT_TRIGGER)/32767.0f;
        p.triggers[1]=(float)SDL_GetGamepadAxis(g,SDL_GAMEPAD_AXIS_RIGHT_TRIGGER)/32767.0f;
        static const struct { SDL_GamepadButton b; unsigned bit; } buttons[]={
            {SDL_GAMEPAD_BUTTON_SOUTH,THEORDER_PHOTO_FAST},{SDL_GAMEPAD_BUTTON_WEST,THEORDER_PHOTO_FREEZE},
            {SDL_GAMEPAD_BUTTON_NORTH,THEORDER_PHOTO_HUD},{SDL_GAMEPAD_BUTTON_EAST,THEORDER_PHOTO_EXIT},
            {SDL_GAMEPAD_BUTTON_START,THEORDER_PHOTO_EXIT},{SDL_GAMEPAD_BUTTON_LEFT_SHOULDER,THEORDER_PHOTO_ZOOM_OUT},
            {SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER,THEORDER_PHOTO_ZOOM_IN},{SDL_GAMEPAD_BUTTON_DPAD_RIGHT,THEORDER_PHOTO_FILTER_NEXT},
            {SDL_GAMEPAD_BUTTON_DPAD_LEFT,THEORDER_PHOTO_FILTER_BACK},{SDL_GAMEPAD_BUTTON_LEFT_STICK,THEORDER_PHOTO_RESET}};
        for (size_t i=0;i<sizeof(buttons)/sizeof(*buttons);++i) if (SDL_GetGamepadButton(g,buttons[i].b)) p.held|=buttons[i].bit;
    }
    const bool *k=SDL_WasInit(SDL_INIT_VIDEO) ? SDL_GetKeyboardState(NULL) : NULL;
    if (k) {
        float x=0.0f, y=0.0f, rx=0.0f, ry=0.0f;
        if (k[SDL_SCANCODE_A]) x-=1.0f;
        if (k[SDL_SCANCODE_D]) x+=1.0f;
        if (k[SDL_SCANCODE_W]) y-=1.0f;
        if (k[SDL_SCANCODE_S]) y+=1.0f;
        if (k[SDL_SCANCODE_LEFT]) rx-=1.0f;
        if (k[SDL_SCANCODE_RIGHT]) rx+=1.0f;
        if (k[SDL_SCANCODE_UP]) ry-=1.0f;
        if (k[SDL_SCANCODE_DOWN]) ry+=1.0f;
        if (x!=0.0f) p.sticks[0]=x;
        if (y!=0.0f) p.sticks[1]=y;
        if (rx!=0.0f) p.sticks[2]=rx;
        if (ry!=0.0f) p.sticks[3]=ry;
        static const struct { SDL_Scancode key; unsigned bit; } keys[]={
            {SDL_SCANCODE_LSHIFT,THEORDER_PHOTO_FAST},{SDL_SCANCODE_RSHIFT,THEORDER_PHOTO_FAST},
            {SDL_SCANCODE_LCTRL,THEORDER_PHOTO_SLOW},{SDL_SCANCODE_RCTRL,THEORDER_PHOTO_SLOW},
            {SDL_SCANCODE_E,THEORDER_PHOTO_UP},{SDL_SCANCODE_SPACE,THEORDER_PHOTO_UP},
            {SDL_SCANCODE_Q,THEORDER_PHOTO_DOWN},{SDL_SCANCODE_C,THEORDER_PHOTO_DOWN},
            {SDL_SCANCODE_G,THEORDER_PHOTO_FILTER_NEXT},{SDL_SCANCODE_B,THEORDER_PHOTO_FILTER_BACK},
            {SDL_SCANCODE_F,THEORDER_PHOTO_FREEZE},{SDL_SCANCODE_H,THEORDER_PHOTO_HUD},
            {SDL_SCANCODE_Z,THEORDER_PHOTO_ROLL_LEFT},{SDL_SCANCODE_X,THEORDER_PHOTO_ROLL_RIGHT},
            {SDL_SCANCODE_R,THEORDER_PHOTO_RESET},{SDL_SCANCODE_ESCAPE,THEORDER_PHOTO_EXIT},
            {SDL_SCANCODE_PAGEUP,THEORDER_PHOTO_ZOOM_IN},{SDL_SCANCODE_PAGEDOWN,THEORDER_PHOTO_ZOOM_OUT}};
        for (size_t i=0;i<sizeof(keys)/sizeof(*keys);++i) if (k[keys[i].key]) p.held|=keys[i].bit;
    }
    theordergpu_photo_pad(&p);
    TheOrderMouse m; /* the game's mouse look: dropped, not owed when photo mode ends */
    theordergpu_mouse_take(&m);
    mouse_sample_us=0; mouse_stick_x=mouse_stick_y=0.0; mouse_held=0;
    look_clear();
}
static void sample_host(PadData *d) {
    memset(d,0,sizeof(*d));
    d->left_x=d->left_y=d->right_x=d->right_y=128;
    d->orientation[3]=1.0f;
    d->connected=1; d->connected_count=connected_count ? connected_count : 1;
    d->timestamp=now_us();
    SDL_Gamepad *g=current_gamepad();
    if (theordergpu_overlay_captures_input()) return; /* settings menu open: neutral input */
    /* photo mode: the pad flies its camera; after it, a moment of a neutral pad, so the button or
     * key that ended it (Esc, Circle, Options) is not the game's too */
    static uint64_t photo_quiet_until; static int photo_was;
    if (theordergpu_photo_active()) { photo_was=1; photo_input(g); return; }
    if (photo_was) { photo_was=0; photo_quiet_until=now_us()+400000; }
    if (photo_quiet_until && now_us()<photo_quiet_until) return;
    const bool *k=SDL_WasInit(SDL_INIT_VIDEO) ? SDL_GetKeyboardState(NULL) : NULL;
    load_button_maps();
    TheOrderPadOptions options;
    theordergpu_pad_options(&options);
    if (g) {
        for (size_t i=0;i<pad_map.count;++i)
            if (SDL_GetGamepadButton(g,(SDL_GamepadButton)pad_map.entries[i].source)) d->buttons|=pad_map.entries[i].ps;
        const uint32_t mapped=d->buttons;
        d->left_x=axis(SDL_GetGamepadAxis(g,SDL_GAMEPAD_AXIS_LEFTX)); d->left_y=axis(SDL_GetGamepadAxis(g,SDL_GAMEPAD_AXIS_LEFTY));
        d->right_x=axis(SDL_GetGamepadAxis(g,SDL_GAMEPAD_AXIS_RIGHTX)); d->right_y=axis(SDL_GetGamepadAxis(g,SDL_GAMEPAD_AXIS_RIGHTY));
        d->l2=trigger(SDL_GetGamepadAxis(g,SDL_GAMEPAD_AXIS_LEFT_TRIGGER)); d->r2=trigger(SDL_GetGamepadAxis(g,SDL_GAMEPAD_AXIS_RIGHT_TRIGGER));
        if (d->l2>30) d->buttons|=BTN_L2;
        if (d->r2>30) d->buttons|=BTN_R2;
        if (mapped & BTN_L2) d->l2=255;
        if (mapped & BTN_R2) d->r2=255;
        const int moved=abs(d->left_x-128)>64 || abs(d->left_y-128)>64 || abs(d->right_x-128)>64 ||
                        abs(d->right_y-128)>64;
        if (d->buttons || d->l2>60 || d->r2>60 || moved) note_device(2);
        apply_feedback(g,&options);
        if (SDL_GetNumGamepadTouchpads(g)>0) {
            const int fingers=SDL_GetNumGamepadTouchpadFingers(g,0);
            for (int finger=0;finger<fingers && d->touch_count<2;++finger) {
                bool down=false;
                float x=0, y=0;
                if (SDL_GetGamepadTouchpadFinger(g,0,finger,&down,&x,&y,NULL) && down) {
                    d->touches[d->touch_count++]=(PadTouch){.x=touch_axis(x,1919),
                        .y=touch_axis(y,942),.id=(uint8_t)finger};
                }
            }
        }
    }
    mouse_input(d); /* first: without a captured mouse it drops the camera turn not yet given */
    /* The keyboard and mouse work with or without a gamepad: their buttons add to the pad's, and a
     * stick follows the keys only while one of them is held. */
    uint32_t keys=0;
    for (size_t i=0;i<key_map.count;++i) if (key_source_down(k,key_map.entries[i].source)) keys|=key_map.entries[i].ps;
    keys_last=keys;
    if (keys) note_device(1);
    d->buttons|=keys & ~STICK_BITS;
    if (keys & BTN_L2) d->l2=255;
    if (keys & BTN_R2) d->r2=255;
    key_axis(&d->left_x,keys & LS_LEFT,keys & LS_RIGHT);
    key_axis(&d->left_y,keys & LS_UP,keys & LS_DOWN);
    key_axis(&d->right_x,keys & RS_LEFT,keys & RS_RIGHT);
    key_axis(&d->right_y,keys & RS_UP,keys & RS_DOWN);
}

/* THEORDER_PAD_FILE=<file>: scripted input for automated runs. The file holds whitespace-separated
 * tokens, re-read when it changes: button names (cross circle square triangle l1 r1 l2 r2 l3 r3
 * options touchpad touchpad_left touchpad_right up down left right) are held while listed;
 * touchpad is the left side; lx= ly= rx= ry= (0..255) override the sticks. An empty file
 * releases everything. */
static struct { uint32_t buttons; int stick[4]; } injected={0,{-1,-1,-1,-1}};
static int replay_armed;      /* 1 while a THEORDER_PAD_REPLAY recording plays, 2 once it ended */
static uint64_t replay_start; /* 0: (re)start at the next sample */
static void read_inject(void) {
    static const char *path; static int checked; static uint64_t last_check; static struct timespec mtime;
    if (!checked) {
        path=getenv("THEORDER_PAD_FILE");
        if (!path || !*path) path=getenv("THEORDER_PAD_FILE");
        checked=1;
    }
    if (!path || !*path) return;
    uint64_t now=now_us();
    if (now-last_check<20000) return;
    last_check=now;
    struct stat st;
    if (stat(path,&st)!=0) return;
#ifdef _WIN32
    /* Whole-second mtimes: the size tells two edits within a second apart. */
    if (st.st_mtime==mtime.tv_sec && st.st_size==mtime.tv_nsec) return;
    mtime=(struct timespec){st.st_mtime,(long)st.st_size};
#else
    if (st.st_mtim.tv_sec==mtime.tv_sec && st.st_mtim.tv_nsec==mtime.tv_nsec) return;
    mtime=st.st_mtim;
#endif
    FILE *f=fopen(path,"r");
    if (!f) return;
    static const char *sticks[]={"lx=","ly=","rx=","ry="};
    injected.buttons=0;
    for (int i=0;i<4;++i) injected.stick[i]=-1;
    char token[64];
    while (fscanf(f,"%63s",token)==1) {
        if (!strcmp(token,"replay") && replay_armed!=1) { replay_armed=1; replay_start=0; } /* THEORDER_PAD_REPLAY */
        for (size_t i=0;i<sizeof(ps_names)/sizeof(*ps_names);++i) if (!strcmp(token,ps_names[i].name)) injected.buttons|=ps_names[i].ps & ~STICK_BITS;
        for (int i=0;i<4;++i) if (!strncmp(token,sticks[i],3)) { int v=atoi(token+3); injected.stick[i]=v<0 ? 0 : v>255 ? 255 : v; }
    }
    fclose(f);
    printf("Runtime: pad file: buttons 0x%x sticks %d %d %d %d\n",injected.buttons,
           injected.stick[0],injected.stick[1],injected.stick[2],injected.stick[3]);
}
/* THEORDER_PAD_RECORD=<file>: F9 starts and stops recording the pad state (gamepad or keyboard) with
 * the time since F9; THEORDER_PAD_REPLAY=<file> plays such a recording back, started by the token
 * "replay" in THEORDER_PAD_FILE (scripted tests repeat a route the player ran once). Lines: ms buttons
 * lx ly rx ry l2 r2, written when the state changes. */
typedef struct { uint32_t ms, buttons; uint8_t axes[4], l2, r2; } PadSample;
static FILE *record_file;
static uint64_t record_start;
static PadSample record_last;
static void record_sample(const PadData *d) {
    static const char *path; static int checked, f9_was_down;
    if (!checked) { path=getenv("THEORDER_PAD_RECORD"); checked=1; }
    if (!path || !*path || !sdl_ready) return;
    const bool *k=SDL_GetKeyboardState(NULL);
    const int f9=k && k[SDL_SCANCODE_F9];
    if (f9 && !f9_was_down) {
        if (record_file) {
            fclose(record_file); record_file=NULL;
            printf("Runtime: pad recording stopped (%s)\n",path);
        } else if ((record_file=fopen(path,"w"))) {
            record_start=now_us();
            memset(&record_last,0xff,sizeof(record_last));
            printf("Runtime: pad recording started (%s, F9 stops)\n",path);
        }
    }
    f9_was_down=f9;
    if (!record_file) return;
    PadSample s={(uint32_t)((now_us()-record_start)/1000),d->buttons,
                 {d->left_x,d->left_y,d->right_x,d->right_y},d->l2,d->r2};
    if (s.buttons==record_last.buttons && !memcmp(s.axes,record_last.axes,4) &&
        s.l2==record_last.l2 && s.r2==record_last.r2) return;
    record_last=s;
    fprintf(record_file,"%u %u %u %u %u %u %u %u\n",s.ms,s.buttons,s.axes[0],s.axes[1],s.axes[2],
            s.axes[3],s.l2,s.r2);
    fflush(record_file);
}
static PadSample *replay; static size_t replay_count, replay_next;
static void replay_sample(PadData *d) {
    if (!replay_armed) return;
    if (!replay_start) {
        static int loaded;
        if (!loaded) {
            loaded=1;
            const char *path=getenv("THEORDER_PAD_REPLAY");
            FILE *f=path ? fopen(path,"r") : NULL;
            PadSample s; unsigned v[8]; size_t cap=0;
            while (f && fscanf(f,"%u %u %u %u %u %u %u %u",&v[0],&v[1],&v[2],&v[3],&v[4],&v[5],&v[6],&v[7])==8) {
                s=(PadSample){v[0],v[1],{(uint8_t)v[2],(uint8_t)v[3],(uint8_t)v[4],(uint8_t)v[5]},(uint8_t)v[6],(uint8_t)v[7]};
                if (replay_count==cap && !(replay=realloc(replay,(cap=cap ? cap*2 : 1024)*sizeof(*replay)))) break;
                replay[replay_count++]=s;
            }
            if (f) fclose(f);
            printf("Runtime: pad replay of %zu samples from %s\n",replay_count,path ? path : "(unset)");
        }
        replay_start=now_us();
        replay_next=0;
    }
    const uint32_t ms=(uint32_t)((now_us()-replay_start)/1000);
    while (replay_next<replay_count && replay[replay_next].ms<=ms) ++replay_next;
    if (!replay_next) return;
    if (replay_next==replay_count && ms>replay[replay_count-1].ms+500) {
        if (replay_armed==1) { puts("Runtime: pad replay finished"); replay_armed=2; }
        return;
    }
    const PadSample *s=&replay[replay_next-1];
    d->buttons=s->buttons;
    d->left_x=s->axes[0]; d->left_y=s->axes[1]; d->right_x=s->axes[2]; d->right_y=s->axes[3];
    d->l2=s->l2; d->r2=s->r2;
}
/* PROTOTYPE's trainer: the touchpad held TRAINER_HOLD_US opens it (gpu/shim/port_trainer.cpp),
 * once per hold. A short press is the game's as before. */
enum { TRAINER_HOLD_US=500000 };
static void trainer_hold(const PadData *d) {
    static uint64_t since;
    static int fired;
    if (!(d->buttons & BTN_TOUCHPAD)) { since=0; fired=0; return; }
    if (!since) since=d->timestamp ? d->timestamp : 1;
    if (!fired && d->timestamp-since>=TRAINER_HOLD_US) {
        fired=1;
        puts("Runtime: pad: touchpad held: the trainer");
        theordergpu_trainer_request();
    }
}
/* After the menu or the text dialog closes, buttons still held (the Cross that accepted a
 * name) stay hidden until released: the game would take them as a new press. */
static int hold_after_capture;
static void sample(PadData *d) {
    sample_host(d);
    if (theordergpu_overlay_captures_input()) { hold_after_capture=1; click.side=-1; return; }
    record_sample(d); /* the click sources as they are: a replay plays them again */
    read_inject();
    replay_sample(d);
    d->buttons|=injected.buttons;
    if (injected.buttons & BTN_L2) d->l2=255;
    if (injected.buttons & BTN_R2) d->r2=255;
    uint8_t *axes[4]={&d->left_x,&d->left_y,&d->right_x,&d->right_y};
    for (int i=0;i<4;++i) if (injected.stick[i]>=0) *axes[i]=(uint8_t)injected.stick[i];
    trainer_hold(d);
    play_click(d);
    /* Options and the touchpad change what the game shows (pause, Web of Intrigue): logged. */
    static uint32_t logged_before;
    const uint32_t edges=d->buttons & ~logged_before & (BTN_OPTIONS|BTN_TOUCHPAD);
    logged_before=d->buttons;
    if (edges & BTN_OPTIONS) puts("Runtime: pad: Options pressed");
    if (edges & BTN_TOUCHPAD) puts("Runtime: pad: touchpad pressed");
    if (hold_after_capture) {
        if (d->buttons) d->buttons=0;
        else hold_after_capture=0;
    }
}

static ABI int32_t pad_init(void) { pthread_mutex_lock(&lock); initialized=1; pthread_mutex_unlock(&lock); return 0; }
static ABI int32_t pad_open(int32_t user, int32_t type, int32_t index, const void *param) {
    (void)param; (void)type; (void)index;
    if (!initialized) {
        pthread_mutex_lock(&lock);
        initialized = 1;
        pthread_mutex_unlock(&lock);
    }
    pthread_mutex_lock(&lock);
    opened = 1;
    pthread_mutex_unlock(&lock);
    printf("Runtime: pad opened (handle=%d) for user %d (type=%d, index=%d)\n", PAD_HANDLE, user, type, index);
    return PAD_HANDLE;
}
static ABI int32_t pad_close(int32_t handle) {
    (void)handle;
    return 0;
}
static ABI int32_t pad_read_state(int32_t handle, PadData *data) {
    if (handle <= 0) return ERR_INVALID_HANDLE;
    if (!data) return ERR_INVALID_ARG;
    runtime_haptics_poll(); /* outside the lock: the haptics' audio thread takes it */
    pthread_mutex_lock(&lock);
    sample(data);
    static int key_trace=-1;
    if (key_trace<0) key_trace=getenv("THEORDER_KEY_TRACE")!=NULL;
    if (++reads <= 30 || (key_trace && data->buttons != 0)) /* THEORDER_KEY_TRACE: every press */
        printf("Runtime: pad read #%zu: buttons=0x%x lx=%u ly=%u rx=%u ry=%u\n",
               reads, data->buttons, data->left_x, data->left_y, data->right_x, data->right_y);
    pthread_mutex_unlock(&lock);
    return 0;
}
/* Buffered read: the port samples once per call, so one entry is returned. */
static ABI int32_t pad_read(int32_t handle, PadData *data, int32_t count) {
    if (handle <= 0) return ERR_INVALID_HANDLE;
    if (!data || count<1 || count>64) return ERR_INVALID_ARG;
    pad_read_state(handle,data);
    return 1;
}
static ABI int32_t pad_info(int32_t handle, ControllerInfo *info) {
    if (handle <= 0) return ERR_INVALID_HANDLE;
    if (!info) return ERR_INVALID_ARG;
    memset(info,0,sizeof(*info));
    info->pixel_density=44.86f; info->resolution_x=1920; info->resolution_y=943;
    info->dead_zone_left=info->dead_zone_right=2;
    info->connection_type=0; info->connected=1; info->device_class=0;
    pthread_mutex_lock(&lock);
    current_gamepad();
    info->connected_count=connected_count ? connected_count : 1;
    pthread_mutex_unlock(&lock);
    return 0;
}
static void feedback_now(void) {
    TheOrderPadOptions options;
    theordergpu_pad_options(&options);
    apply_feedback(current_gamepad(),&options);
}
void runtime_pad_effect(int kind, int id, float large, float small, unsigned ms, unsigned rise_ms, unsigned period_ms,
                        int texture) {
    TheOrderPadOptions options;
    theordergpu_pad_options(&options);
    if ((kind==RUNTIME_PULSE_MENU_PRESS && options.menu_vibration<1) ||
        (kind==RUNTIME_PULSE_MENU_MOVE && options.menu_vibration<2) ||
        (kind==RUNTIME_PULSE_GAME && !options.extra_vibration && ms)) return;
    pthread_mutex_lock(&lock);
    const uint64_t now=now_us();
    Effect *slot=NULL;
    if (id) for (int i=0;i<EFFECTS;++i) if (effects[i].id==id) { slot=&effects[i]; break; }
    if (!ms) { /* the end: a short fade from where it is */
        if (slot && effect_level(slot,now)>0.0f && !slot->fade_us) {
            slot->fade_us=now;
            if (slot->end_us>now+150000) slot->end_us=now+150000;
        }
    } else if (options.vibration>0) {
        if (!slot) { /* a free channel, else the one with the least left */
            float least=2.0f;
            for (int i=0;i<EFFECTS;++i) {
                const float left=effect_level(&effects[i],now)*(effects[i].large>effects[i].small ? effects[i].large : effects[i].small);
                if (left<least) { least=left; slot=&effects[i]; }
            }
        }
        slot->id=id;
        slot->texture=texture>=0 && texture<RUNTIME_TEXTURES ? texture : RUNTIME_TEXTURE_PLAIN;
        slot->large=large<0 ? 0 : large>1 ? 1 : large;
        slot->small=small<0 ? 0 : small>1 ? 1 : small;
        slot->start_us=now; slot->end_us=now+(uint64_t)ms*1000;
        slot->rise_us=(uint64_t)rise_ms*1000; slot->period_us=(uint64_t)period_ms*1000; slot->fade_us=0;
    }
    apply_feedback(current_gamepad(),&options);
    pthread_mutex_unlock(&lock);
}
int runtime_pad_haptic_voices(RuntimeHapticVoice *out, int max, float *game_large, float *game_small) {
    TheOrderPadOptions options;
    theordergpu_pad_options(&options);
    const float k=(float)vibration_strength(&options)/100.0f;
    pthread_mutex_lock(&lock);
    const uint64_t now=now_us();
    int n=0;
    for (int i=0;i<EFFECTS && n<max;++i) {
        const Effect *e=&effects[i];
        const float level=effect_envelope(e,now,e->texture!=RUNTIME_TEXTURE_STEP);
        if (level<=0.0f) continue;
        out[n++]=(RuntimeHapticVoice){.slot=i,.texture=e->texture,.large=e->large*level*k,.small=e->small*level*k,
            .age_s=(double)(now-e->start_us)/1e6,.period_s=(double)e->period_us/1e6};
    }
    *game_large=(float)rumble_large/255.0f*k;
    *game_small=(float)rumble_small/255.0f*k;
    pthread_mutex_unlock(&lock);
    return n;
}
static ABI int32_t pad_vibration(int32_t handle, const uint8_t *param) {
    if (handle!=PAD_HANDLE || !opened) return ERR_INVALID_HANDLE;
    if (!param) return ERR_INVALID_ARG; /* OrbisPadVibrationParam: large motor, small motor */
    pthread_mutex_lock(&lock);
    static int logged;
    if ((!logged || param[0]!=rumble_large || param[1]!=rumble_small) && logged<12) {
        ++logged;
        printf("Runtime: pad vibration %u %u\n",param[0],param[1]);
    }
    rumble_large=param[0]; rumble_small=param[1];
    feedback_now();
    pthread_mutex_unlock(&lock);
    return 0;
}
static ABI int32_t pad_ok_handle(int32_t handle) { return handle==PAD_HANDLE && opened ? 0 : ERR_INVALID_HANDLE; }
static ABI int32_t pad_ok_handle_flag(int32_t handle, uint8_t flag) { (void)flag; return pad_ok_handle(handle); }

static ABI int32_t pad_light_bar(int32_t handle, const uint8_t *rgb) {
    if (handle!=PAD_HANDLE || !opened) return ERR_INVALID_HANDLE;
    if (!rgb) return ERR_INVALID_ARG; /* OrbisPadLightBarParam: r, g, b */
    pthread_mutex_lock(&lock);
    static int logged;
    if ((!bar_game.set || rgb[0]!=bar_game.r || rgb[1]!=bar_game.g || rgb[2]!=bar_game.b) && logged<12) {
        ++logged;
        printf("Runtime: pad light bar %u %u %u\n",rgb[0],rgb[1],rgb[2]);
    }
    bar_game.r=rgb[0]; bar_game.g=rgb[1]; bar_game.b=rgb[2]; bar_game.set=1;
    feedback_now();
    pthread_mutex_unlock(&lock);
    return 0;
}
static ABI int32_t pad_reset_light_bar(int32_t handle) {
    if (handle!=PAD_HANDLE || !opened) return ERR_INVALID_HANDLE;
    pthread_mutex_lock(&lock);
    bar_game.r=0x00; bar_game.g=0x00; bar_game.b=0x40; bar_game.set=1; /* the PS4's player 1 blue */
    feedback_now();
    pthread_mutex_unlock(&lock);
    return 0;
}
static const RuntimeExport exports[]={
    {"scePadSetLightBar",pad_light_bar}, {"scePadResetLightBar",pad_reset_light_bar},
    {"scePadInit",pad_init}, {"scePadOpen",pad_open}, {"scePadClose",pad_close},
    {"scePadReadState",pad_read_state}, {"scePadRead",pad_read},
    {"scePadGetControllerInformation",pad_info}, {"scePadSetVibration",pad_vibration},
    {"scePadResetOrientation",pad_ok_handle},
    {"scePadSetAngularVelocityDeadbandState",pad_ok_handle_flag}, {"scePadSetTiltCorrectionState",pad_ok_handle_flag},
    {"scePadSetMotionSensorState",pad_ok_handle_flag},
};
uintptr_t runtime_pad_resolve(const char *name) { return RUNTIME_LOOKUP(exports,name); }
void runtime_pad_report(void) { printf("Runtime: pad reads=%zu, gamepad=%s\n",reads,gamepad ? SDL_GetGamepadName(gamepad) : "none"); }

/* probe --gamepad: runs before any game state exists, so it uses its own SDL gamepad and leaves
 * the lock and statics above alone. run.py parses this line; keep the format. */
static const char *label_name(SDL_GamepadButtonLabel label) {
    switch (label) {
    case SDL_GAMEPAD_BUTTON_LABEL_A: return "a";
    case SDL_GAMEPAD_BUTTON_LABEL_B: return "b";
    case SDL_GAMEPAD_BUTTON_LABEL_X: return "x";
    case SDL_GAMEPAD_BUTTON_LABEL_Y: return "y";
    case SDL_GAMEPAD_BUTTON_LABEL_CROSS: return "cross";
    case SDL_GAMEPAD_BUTTON_LABEL_CIRCLE: return "circle";
    case SDL_GAMEPAD_BUTTON_LABEL_SQUARE: return "square";
    case SDL_GAMEPAD_BUTTON_LABEL_TRIANGLE: return "triangle";
    default: return "unknown";
    }
}
int runtime_pad_describe(void) {
    SDL_Gamepad *g=NULL;
    const bool ready=SDL_InitSubSystem(SDL_INIT_GAMEPAD);
    /* No event loop yet, so pads show up only after a pump: poll for about 300 ms. */
    for (int waited=0; ready && !g && waited<30; ++waited) {
        SDL_PumpEvents();
        int count=0;
        SDL_JoystickID *ids=SDL_GetGamepads(&count);
        if (ids && count>0) g=SDL_OpenGamepad(ids[0]);
        SDL_free(ids);
        if (!g) SDL_Delay(10);
    }
    if (!g) puts("Gamepad: none");
    else {
        /* The battery comes with the pad's first reports: pump a little longer. */
        int percent=-1;
        SDL_PowerState power=SDL_POWERSTATE_UNKNOWN;
        for (int waited=0; waited<25; ++waited) {
            SDL_PumpEvents();
            power=SDL_GetGamepadPowerInfo(g,&percent);
            if (power!=SDL_POWERSTATE_UNKNOWN && power!=SDL_POWERSTATE_ERROR) break;
            SDL_Delay(10);
        }
        const SDL_JoystickConnectionState link=SDL_GetGamepadConnectionState(g);
        const char *type=SDL_GetGamepadStringForType(SDL_GetGamepadType(g));
        const char *name=SDL_GetGamepadName(g);
        /* name last: it has spaces. */
        printf("Gamepad: type=%s south=%s east=%s west=%s north=%s power=%s battery=%d link=%s name=%s\n",
               type ? type : "unknown",
               label_name(SDL_GetGamepadButtonLabel(g,SDL_GAMEPAD_BUTTON_SOUTH)),
               label_name(SDL_GetGamepadButtonLabel(g,SDL_GAMEPAD_BUTTON_EAST)),
               label_name(SDL_GetGamepadButtonLabel(g,SDL_GAMEPAD_BUTTON_WEST)),
               label_name(SDL_GetGamepadButtonLabel(g,SDL_GAMEPAD_BUTTON_NORTH)),
               power==SDL_POWERSTATE_ON_BATTERY ? "battery" : power==SDL_POWERSTATE_CHARGING ? "charging" :
               power==SDL_POWERSTATE_CHARGED ? "charged" : power==SDL_POWERSTATE_NO_BATTERY ? "wired" : "unknown",
               percent,
               link==SDL_JOYSTICK_CONNECTION_WIRED ? "usb" : link==SDL_JOYSTICK_CONNECTION_WIRELESS ? "wireless" : "unknown",
               name ? name : "unknown");
        SDL_CloseGamepad(g);
    }
    if (ready) SDL_QuitSubSystem(SDL_INIT_GAMEPAD);
    return g!=NULL;
}
