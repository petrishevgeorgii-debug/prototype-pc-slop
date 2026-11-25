// SPDX-License-Identifier: GPL-2.0-or-later
// port: the 2008 beta mod's blood on the screen. As at 1:19 of the April 2008 video, a consume
// splashes the screen with blood. game/p1/console.cpp sees Alex start to consume (the game's Lua,
// go_IsPlayerConsuming) and calls theordergpu_beta_blood; the presenter asks BloodNow every frame
// and the post process pass (post_process.frag) draws the splash.

#include "port_beta.h"

#include <atomic>
#include <chrono>

namespace PortBeta {
namespace {

using Clock = std::chrono::steady_clock;
std::atomic<long long> splash_at{0}; ///< when the latest splash lands (steady clock, ns), 0: none
std::atomic<unsigned> splashes{0};

constexpr double kDelay = 0.35;  ///< s from the consume's start to the tear, where the blood flies
constexpr double kOn = 0.08;     ///< s to splash on
constexpr double kHold = 0.9;    ///< s it stays whole
constexpr double kFade = 2.2;    ///< s it takes to run off

} // namespace

float BloodNow(float* seed) {
    const long long at = splash_at.load();
    if (seed) *seed = static_cast<float>(splashes.load() % 97u);
    if (!at) return 0.0f;
    const double t = (Clock::now().time_since_epoch().count() - at) / 1e9;
    if (t < 0.0 || t > kOn + kHold + kFade) return 0.0f;
    if (t < kOn) return static_cast<float>(t / kOn);
    if (t < kOn + kHold) return 1.0f;
    return static_cast<float>(1.0 - (t - kOn - kHold) / kFade);
}

} // namespace PortBeta

extern "C" void theordergpu_beta_blood(void) {
    using namespace PortBeta;
    const long long now = Clock::now().time_since_epoch().count();
    splash_at = now + static_cast<long long>(kDelay * 1e9);
    ++splashes;
}
