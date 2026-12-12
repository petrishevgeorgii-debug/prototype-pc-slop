// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE CUSA06545 01.00. Change render distances only. Expanding
// streaming cells can draw two versions of the same block at once.
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "game/guest.h"
#include "game/native_registry.h"

namespace {

// LODRenderBehaviour interpolates between the first two floats of each
// triple at 0x6cd017. Preserve the class-specific third parameter.
bool ExtendDetail(std::uint64_t) {
    constexpr std::uint64_t table = 0xc48890;
    constexpr float ranges[][3] = {{5, 65, 1.25f}, {15, 80, 1.25f}, {30, 200, 2.5f}};
    if (std::memcmp(Guest::Image() + table, ranges, sizeof(ranges)) != 0) return false;
    for (unsigned i = 0; i < 3; ++i) {
        const float extended[] = {2 * ranges[i][0], 2 * ranges[i][1]};
        Native::WriteCode(table + i * sizeof(ranges[0]), extended, sizeof(extended));
    }
    return true;
}

std::uint64_t compute_cascades;

// pure3d::Shadow::Update, directional light branch. Keep the original
// near plane (xmm0) and restore the light's authored extents immediately
// after computing the matrices so repeated updates never compound.
void GUEST_ABI ComputeCascades(void* light, void* bounds, void* camera, unsigned mode, float near_z) {
    const auto count = Guest::Field<unsigned>(light, 0x300);
    if (count != 4) {
        Guest::Call<void>(compute_cascades, light, bounds, camera, mode, near_z);
        return;
    }
    auto& third = Guest::Field<float>(light, 0x320);
    auto& last = Guest::Field<float>(light, 0x324);
    const float a = third, b = last;
    third *= 1.35f;
    last *= 1.85f;
    static const bool logged = [=] {
        std::printf("Alpha sun shadows: outer cascade extents %.2f / %.2f -> %.2f / %.2f\n",
                    a, b, third, last);
        return true;
    }();
    (void)logged;
    Guest::Call<void>(compute_cascades, light, bounds, camera, mode, near_z);
    third = a;
    last = b;
}

bool Enabled(const char* key) {
    const char* value = std::getenv(key);
    return value && std::strcmp(value, "1") == 0;
}

const struct Register {
    Register() {
        const char* look = std::getenv("THEORDER_LOOK");
        if (!look || std::strcmp(look, "alpha") != 0) return;
        if (Enabled("THEORDER_ALPHA_DETAIL_DISTANCE"))
            Native::Register({"geometry LOD transition distances x2", "detail", Native::Kind::Custom,
                              0x6cd010, {0x48, 0x8d, 0x0d, 0x79, 0xb8, 0x57, 0x00, 0xc5, 0xfa, 0x10, 0x14, 0x81},
                              nullptr, nullptr, &ExtendDetail});
        if (Enabled("THEORDER_ALPHA_SHADOW_DISTANCE"))
            Native::Register({"sun shadow cascades", "shadows", Native::Kind::CallSite,
                              0x2c7ae0, {0xe8, 0xab, 0x1a, 0x00, 0x00},
                              reinterpret_cast<void*>(&ComputeCascades), &compute_cascades});
    }
} register_distances;

} // namespace
