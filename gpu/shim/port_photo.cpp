// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE's photo mode, the port's side. F2 in play turns it on: the game gets a neutral pad
// (runtime_pad.c asks theordergpu_photo_active), its own scripted camera flies where the player
// moves it (game/p1/trainer.cpp, in the game's Lua), the world all but stops, the HUD goes, and the
// presenter can lay a look over the picture (Filter, vk_presenter.cpp). F2 again, Esc, or the
// pad's Circle or Options, and the game goes on as it was.
//
// Here the pad and the keys (runtime_pad.c, each time the game reads the pad), the mouse (the
// window's thread) and the time between two frames become what one frame of the game layer is
// asked to do (Take): a move along the camera in metres, a turn in radians, a zoom in degrees,
// and the switches. Nothing is saved: every time it begins with the world stopped, the HUD gone
// and the look the mods' own.

#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <mutex>

#include "../theordergpu.h"
#include "port_photo.h"

namespace PortPhoto {
namespace {

std::atomic<bool> active{false};
std::atomic<int> filter{0};
std::mutex lock;
TheOrderPhotoPad pad{};
unsigned last_held = 0;
float mouse_dx = 0.0f, mouse_dy = 0.0f;
int wheel = 0;
bool freeze = true, hud = false, reset = false, began = false;
std::chrono::steady_clock::time_point last_take{};

// The pace: metres a second (Shift or Cross four times it, Ctrl a quarter), the sticks' turn in
// radians a second at full tilt, the mouse's in radians a pixel, the zoom in degrees a second
// held and a wheel's notch, the roll in radians a second.
constexpr float kSpeed = 6.0f, kFast = 4.0f, kSlow = 0.25f;
constexpr float kStickYaw = 1.8f, kStickPitch = 1.3f, kMouse = 0.0022f;
constexpr float kZoom = 30.0f, kWheel = 4.0f, kRoll = 0.7f;

constexpr const char* kNames[kFilters] = {"none", "alpha", "remaster", "2008", "black and white", "noir", "film"};

float Dead(float v) {
    const float d = 0.12f;
    if (std::fabs(v) < d) return 0.0f;
    return (v - std::copysign(d, v)) / (1.0f - d);
}

void Say(const char* text) {
    std::printf("Photo mode: %s\n", text);
    std::fflush(stdout);
}

} // namespace

void Toggle() {
    if (active.load()) {
        Off();
        return;
    }
    {
        std::scoped_lock lk{lock};
        pad = {};
        last_held = 0;
        mouse_dx = mouse_dy = 0.0f;
        wheel = 0;
        freeze = true;
        hud = false;
        reset = false;
        began = false;
        last_take = {};
    }
    filter = 0;
    active = true;
    Say("on (F2 or Esc: off; WASD, mouse, Q/E, Shift, Ctrl; G/B the look, F the freeze, H the HUD, Z/X the roll, R back)");
}

void Off() {
    if (active.exchange(false)) Say("off");
}

bool Active() {
    return active.load();
}

void Mouse(float dx, float dy, int notches) {
    if (!active.load()) return;
    std::scoped_lock lk{lock};
    mouse_dx += dx;
    mouse_dy += dy;
    wheel += notches;
}

int Filter() {
    return active.load() ? filter.load() : 0;
}

const char* FilterName(int f) {
    return f >= 0 && f < kFilters ? kNames[f] : "?";
}

void Take(TheOrderPhoto* out) {
    *out = {};
    if (!active.load()) return;
    std::scoped_lock lk{lock};
    const auto now = std::chrono::steady_clock::now();
    float dt = last_take.time_since_epoch().count() ? std::chrono::duration<float>(now - last_take).count() : 0.0f;
    last_take = now;
    if (dt < 0.0f || dt > 0.1f) dt = dt > 0.1f ? 0.1f : 0.0f;
    const unsigned held = pad.held, pressed = held & ~last_held;
    last_held = held;
    if (pressed & THEORDER_PHOTO_EXIT) {
        active = false;
        Say("off");
        return;
    }
    if (pressed & THEORDER_PHOTO_FILTER_NEXT) filter = (filter.load() + 1) % kFilters;
    if (pressed & THEORDER_PHOTO_FILTER_BACK) filter = (filter.load() + kFilters - 1) % kFilters;
    if (pressed & (THEORDER_PHOTO_FILTER_NEXT | THEORDER_PHOTO_FILTER_BACK)) {
        char text[64];
        std::snprintf(text, sizeof(text), "the look: %s", kNames[filter.load()]);
        Say(text);
    }
    if (pressed & THEORDER_PHOTO_FREEZE) freeze = !freeze;
    if (pressed & THEORDER_PHOTO_HUD) hud = !hud;
    if (pressed & THEORDER_PHOTO_RESET) reset = true;
    float speed = kSpeed;
    if (held & THEORDER_PHOTO_FAST) speed *= kFast;
    if (held & THEORDER_PHOTO_SLOW) speed *= kSlow;
    const float up = ((held & THEORDER_PHOTO_UP) ? 1.0f : 0.0f) - ((held & THEORDER_PHOTO_DOWN) ? 1.0f : 0.0f) +
                     pad.triggers[1] - pad.triggers[0];
    out->active = 1;
    out->move[0] = Dead(pad.sticks[0]) * speed * dt;
    out->move[1] = (up > 1.0f ? 1.0f : up < -1.0f ? -1.0f : up) * speed * dt;
    out->move[2] = -Dead(pad.sticks[1]) * speed * dt;
    out->turn[0] = Dead(pad.sticks[2]) * kStickYaw * dt + mouse_dx * kMouse;
    out->turn[1] = -Dead(pad.sticks[3]) * kStickPitch * dt - mouse_dy * kMouse;
    out->turn[2] = (((held & THEORDER_PHOTO_ROLL_RIGHT) ? 1.0f : 0.0f) - ((held & THEORDER_PHOTO_ROLL_LEFT) ? 1.0f : 0.0f)) *
                   kRoll * dt;
    out->fov = -float(wheel) * kWheel +
               (((held & THEORDER_PHOTO_ZOOM_OUT) ? 1.0f : 0.0f) - ((held & THEORDER_PHOTO_ZOOM_IN) ? 1.0f : 0.0f)) * kZoom * dt;
    mouse_dx = mouse_dy = 0.0f;
    wheel = 0;
    out->freeze = freeze ? 1 : 0;
    out->hud = hud ? 1 : 0;
    out->reset = reset ? 1 : 0;
    reset = false;
    if (!began) {
        began = true;
        out->has_right = theordergpu_camera_right(out->right);
    }
}

void Done(int state) {
    if (state < 0) {
        if (active.exchange(false)) {
            char text[96];
            std::snprintf(text, sizeof(text), "off: the game could not (%d; see the game layer's line)", state);
            Say(text);
        }
    }
}

} // namespace PortPhoto

extern "C" int theordergpu_photo_active(void) {
    return PortPhoto::Active() ? 1 : 0;
}

extern "C" void theordergpu_photo_pad(const TheOrderPhotoPad* in) {
    if (!PortPhoto::Active() || !in) return;
    std::scoped_lock lk{PortPhoto::lock};
    PortPhoto::pad = *in;
}
