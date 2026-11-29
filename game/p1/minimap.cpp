// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE: the minimap's zoom (THEORDER_MINIMAP_ZOOM: the 2008 mod's HUD, the alpha mod's).
//
// proto::FEHudMiniMap's update (0x554d10) picks the map's zoom by Alex's speed (the larger of
// his speed along x and z): 220 hundredths below 5, 160 below 10, else 75, and eases the HUD
// movie's map._xscale (and the marks' layers') toward it by one a frame. At 220 the game's
// minimap shows two and a half streets across; the April 2008 build's shows four to five
// (scripts/proto_beta.py: BETA_ZOOM) and the earliest footage's five to seven
// (scripts/proto_alpha.py: ALPHA_ZOOM), and no layout of the movie can change that: the movie
// is told the scale every frame.
//
// So the three zooms themselves are changed, where the update keeps them: each as the float it
// loads (0xcc0248, 0xcc0244, 0xcc0240: read by this code alone) and as the value it stores in
// the minimap (+0x3dd0). THEORDER_MINIMAP_ZOOM=<standing>,<running>,<at speed> in hundredths
// (run.py sets it with a mod's HUD); without it the game's zooms stay and nothing is installed.

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "game/guest.h"
#include "game/native_registry.h"

namespace {

struct Zoom {
    std::uint64_t store; ///< mov dword [r13+0x3dd0], imm32: the float is the last four bytes of its 11
    std::uint64_t load;  ///< the float the next instruction loads (rip-relative)
    float game;          ///< the game's own
};
constexpr Zoom kZooms[] = {{0x554f46, 0xcc0248, 220.0f}, {0x554f69, 0xcc0244, 160.0f}, {0x554f7e, 0xcc0240, 75.0f}};
float g_zoom[3];

bool InstallZoom(std::uint64_t) {
    for (const auto& zoom : kZooms) { // both copies of each zoom are the game's
        float stored, loaded;
        std::memcpy(&stored, Guest::Image() + zoom.store + 7, 4);
        std::memcpy(&loaded, Guest::Image() + zoom.load, 4);
        if (stored != zoom.game || loaded != zoom.game) return false;
    }
    for (int i = 0; i < 3; ++i) {
        Native::WriteCode(kZooms[i].store + 7, &g_zoom[i], 4);
        Native::WriteCode(kZooms[i].load, &g_zoom[i], 4);
    }
    return true;
}

// Registered only when asked for: the log then names it, and a game without it runs the
// original code untouched.
const struct Register {
    Register() {
        const char* text = std::getenv("THEORDER_MINIMAP_ZOOM");
        if (!text || !*text) return;
        int values[3] = {0, 0, 0};
        if (std::sscanf(text, "%d,%d,%d", &values[0], &values[1], &values[2]) != 3) return;
        for (int i = 0; i < 3; ++i) {
            if (values[i] < 20 || values[i] > 400) return;
            g_zoom[i] = static_cast<float>(values[i]);
        }
        static char name[96];
        std::snprintf(name, sizeof(name), "the minimap's zoom: %d, %d, %d for the game's 220, 160, 75", values[0],
                      values[1], values[2]);
        // The site checked: the three zooms' stores and loads as this build has them.
        Native::Register({name, "minimap", Native::Kind::Custom, 0x554f46,
                          {0x41, 0xc7, 0x85, 0xd0, 0x3d, 0x00, 0x00, 0x00, 0x00, 0x5c, 0x43, 0xc5, 0xfa, 0x10, 0x1d,
                           0xef, 0xb2, 0x76, 0x00, 0xeb, 0x36, 0xc5, 0xfa, 0x10, 0x15, 0xd9, 0xb2, 0x76, 0x00, 0xc5,
                           0xf8, 0x2e, 0xd1, 0x76, 0x15, 0x41, 0xc7, 0x85, 0xd0, 0x3d, 0x00, 0x00, 0x00, 0x00, 0x20,
                           0x43, 0xc5, 0xfa, 0x10, 0x1d, 0xc8, 0xb2, 0x76, 0x00, 0xeb, 0x13, 0x41, 0xc7, 0x85, 0xd0,
                           0x3d, 0x00, 0x00, 0x00, 0x00, 0x96, 0x42, 0xc5, 0xfa, 0x10, 0x1d, 0xaf, 0xb2, 0x76, 0x00},
                          nullptr, nullptr, &InstallZoom});
    }
} g_register;

} // namespace
