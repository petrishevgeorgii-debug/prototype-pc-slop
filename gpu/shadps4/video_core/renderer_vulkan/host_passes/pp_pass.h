//  SPDX-FileCopyrightText: Copyright 2024 shadPS4 Emulator Project
//  SPDX-License-Identifier: GPL-2.0-or-later

#pragma once

#include "common/types.h"
#include "video_core/renderer_vulkan/vk_common.h"

namespace Vulkan {
class Frame;
}

namespace Vulkan::HostPasses {

class PostProcessingPass {
public:
    struct Settings {
        float gamma = 1.0f;
        u32 hdr = 0;
        u32 srgb_input = 0;
        // The port's look (post_process.frag); the defaults change nothing.
        float saturation = 1.0f;
        float contrast = 1.0f;
        float lift = 0.0f;
        float warmth = 0.0f;
        float menu = 0.0f; ///< the 2008 beta mod's menus: black and white film (0..1)
        float seed = 0.0f; ///< ... its grain's seed, another each frame
        float sky = 0.0f;      ///< the 2008 look: bright blue-leaning pixels (the sky) to overcast white (0..1)
        float exposure = 1.0f; ///< ... the picture brighter
        float haze = 0.0f;     ///< ... the highlights eased toward a pale grey-white
        float bloom = 0.0f;    ///< the 2008 glow: bright parts spread a soft light (0: none)
        float tone = 1.0f;     ///< the tone curve, a power: above 1 the mid tones darker, below 1 lighter
        float peak = 0.0f;     ///< the 2008 light: the very brightest raised again (paint, flashes)
        float tint = 0.0f;     ///< ... the dark and middle tones warmer
        float curve = 0.0f;    ///< the remaster mod's picture: more contrast about the middle (an S)
        float split = 0.0f;    ///< ... the shadows cooler, the lights warmer
        float sharp = 0.0f;    ///< ... fine detail raised
        float vignette = 0.0f; ///< ... the corners darker
        float alpha = 0.0f;    ///< the alpha mod's picture: the earliest footage's golden evening
        float edge = 0.0f;     ///< ... the picture seen through an opening in red, by Alex's lost health (0..1)
        float menu_alpha = 0.0f; ///< the alpha mod's menus: the menus' red in the HUD's bone and gold (0..1)
    };

    void Create(vk::Device device, vk::Format surface_format);

    void Render(vk::CommandBuffer cmdbuf, vk::ImageView input, vk::Extent2D input_size,
                Frame& output, Settings settings);

private:
    vk::UniquePipeline pipeline{};
    vk::UniquePipelineLayout pipeline_layout{};
    vk::UniqueDescriptorSetLayout desc_set_layout{};
    vk::UniqueSampler sampler{};
};

} // namespace Vulkan::HostPasses
