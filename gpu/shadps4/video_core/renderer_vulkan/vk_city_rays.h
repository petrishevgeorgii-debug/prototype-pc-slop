// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include <array>
#include <memory>
#include "common/types.h"
#include "video_core/renderer_vulkan/vk_common.h"

namespace Vulkan {
class Instance;
class Scheduler;

// World-space ray geometry. Static Manhattan is built once. The second
// instance is rebuilt from the current frame's skinned Alex material draws.
class CityRays {
public:
    explicit CityRays(const Instance& instance);
    ~CityRays();
    bool Prepare(bool shadows);
    bool HasActor() const;
    void BeginFrame();
    void AddAlex(const float* stream, u32 count, const u16* indices, u32 length, const float* world,
                 const float* lighting, bool tagged);
    std::array<float, 4> Sun() const;
    std::array<float, 4> ActorBounds() const;
    void Build(vk::CommandBuffer cmd, Scheduler& scheduler);
    const vk::AccelerationStructureKHR& Scene() const;
    vk::Buffer Normals() const;

private:
    struct Data;
    std::unique_ptr<Data> data;
};
} // namespace Vulkan
