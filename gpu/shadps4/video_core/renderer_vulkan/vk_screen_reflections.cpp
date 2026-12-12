// SPDX-License-Identifier: GPL-2.0-or-later
#include "video_core/renderer_vulkan/vk_screen_reflections.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cmath>
#include <cstring>

#include "port_pointer.h"
#include "port_settings.h"
#include "video_core/host_shaders/proto_alpha_light_comp.h"
#include "video_core/host_shaders/proto_alpha_rt_comp.h"
#include "video_core/host_shaders/proto_ssr_comp.h"
#include "video_core/host_shaders/proto_water_mask_comp.h"
#include "video_core/renderer_vulkan/vk_camera_motion.h"
#include "video_core/renderer_vulkan/vk_city_rays.h"
#include "video_core/renderer_vulkan/vk_instance.h"
#include "video_core/renderer_vulkan/vk_runtime.h"
#include "video_core/renderer_vulkan/vk_scheduler.h"
#include "video_core/renderer_vulkan/vk_shader_util.h"
#include "video_core/texture_cache/texture_cache.h"

namespace Vulkan {

namespace {

// Shared with proto_alpha_light.comp.
constexpr u32 Sun = 1u, Eye = 2u, Gtao = 4u, Ssgi = 8u, Clouds = 16u, Fog = 32u,
              CloudShadows = 64u, Rt = 128u, RtShadows = 256u, Rtao = 512u;
constexpr u32 CityEffects = Rt | RtShadows | Rtao;

struct LightConstants {
    std::array<float, 4> proj;
    u32 size[2], flags, stage;
    float dt;
    u32 reset;
    float seconds, hour;
    std::array<float, 12> view;
    std::array<float, 4> scene_sun, actor;
};
static_assert(sizeof(LightConstants) == 128);

struct MaskConstants {
    s32 size[2];
};

struct SsrConstants {
    std::array<float, 4> proj; ///< x scale, y scale, z scale, z offset
    std::array<float, 4> up;   ///< world up in view space, strength
    float size[2];
    float max_distance;
    u32 mode; ///< 0 reflections, 1 water mask, 2 hits (THEORDER_SSR_DEBUG)
};

constexpr vk::ImageUsageFlags NeededUsage =
    vk::ImageUsageFlagBits::eStorage | vk::ImageUsageFlagBits::eTransferSrc;

u32 DebugMode() {
    const char* env = std::getenv("THEORDER_SSR_DEBUG");
    return env && env[0] ? u32(std::atoi(env)) : 0u;
}

float EnvFloat(const char* name, float fallback) {
    const char* env = std::getenv(name);
    return env && env[0] ? float(std::atof(env)) : fallback;
}

vk::UniqueDescriptorSetLayout MakeLayout(vk::Device device,
                                          std::initializer_list<vk::DescriptorType> types) {
    std::array<vk::DescriptorSetLayoutBinding, 6> bindings{};
    u32 count = 0;
    for (const auto type : types) {
        bindings[count] = {.binding = count,
                           .descriptorType = type,
                           .descriptorCount = 1,
                           .stageFlags = vk::ShaderStageFlagBits::eCompute};
        ++count;
    }
    return Check(device.createDescriptorSetLayoutUnique({
        .flags = vk::DescriptorSetLayoutCreateFlagBits::ePushDescriptorKHR,
        .bindingCount = count,
        .pBindings = bindings.data(),
    }));
}

void ImageBarrier(vk::CommandBuffer cmd, vk::Image image, vk::ImageLayout old_layout,
                  vk::PipelineStageFlags2 src_stage, vk::AccessFlags2 src_access,
                  vk::ImageLayout new_layout, vk::PipelineStageFlags2 dst_stage,
                  vk::AccessFlags2 dst_access) {
    const vk::ImageMemoryBarrier2 barrier{
        .srcStageMask = src_stage,
        .srcAccessMask = src_access,
        .dstStageMask = dst_stage,
        .dstAccessMask = dst_access,
        .oldLayout = old_layout,
        .newLayout = new_layout,
        .image = image,
        .subresourceRange = {vk::ImageAspectFlagBits::eColor, 0, 1, 0, 1},
    };
    cmd.pipelineBarrier2({.imageMemoryBarrierCount = 1, .pImageMemoryBarriers = &barrier});
}

} // namespace

ScreenReflections::ScreenReflections(const Instance& instance_, Scheduler& scheduler_,
                                     VideoCore::TextureCache& texture_cache_, Runtime& runtime_)
    : instance{instance_}, scheduler{scheduler_}, texture_cache{texture_cache_},
      runtime{runtime_} {
    const auto device = instance.GetDevice();
    const auto make_pipeline = [&](vk::UniqueDescriptorSetLayout& layout,
                                   vk::UniquePipelineLayout& pipeline_layout,
                                   vk::UniquePipeline& pipeline, u32 push_size,
                                   std::span<const u32> code) {
        const vk::PushConstantRange range{.stageFlags = vk::ShaderStageFlagBits::eCompute,
                                          .offset = 0,
                                          .size = push_size};
        pipeline_layout = Check(device.createPipelineLayoutUnique({
            .setLayoutCount = 1,
            .pSetLayouts = &*layout,
            .pushConstantRangeCount = 1,
            .pPushConstantRanges = &range,
        }));
        const auto module = CompileSPV(code, device);
        pipeline = Check(device.createComputePipelineUnique(
            {}, vk::ComputePipelineCreateInfo{
                    .stage = {.stage = vk::ShaderStageFlagBits::eCompute,
                              .module = module,
                              .pName = "main"},
                    .layout = *pipeline_layout,
                }));
        device.destroyShaderModule(module);
    };
    const char* look = std::getenv("THEORDER_LOOK");
    if (look && std::strcmp(look, "alpha") == 0) {
        light_flags = (EnvFloat("THEORDER_ALPHA_SUNRAYS", 0) > 0 ? Sun : 0u) |
                      (EnvFloat("THEORDER_ALPHA_EYE_ADAPTATION", 0) > 0 ? Eye : 0u) |
                      (EnvFloat("THEORDER_ALPHA_GTAO", 0) > 0 ? Gtao : 0u) |
                      (EnvFloat("THEORDER_ALPHA_SSGI", 0) > 0 ? Ssgi : 0u) |
                      (EnvFloat("THEORDER_ALPHA_CLOUDS", 0) > 0 ? Clouds : 0u) |
                      (EnvFloat("THEORDER_ALPHA_FOG", 0) > 0 ? Fog : 0u) |
                      (EnvFloat("THEORDER_ALPHA_CLOUD_SHADOWS", 0) > 0 ? CloudShadows : 0u);
        if (instance.RayQueryEnabled()) {
            city_rays = std::make_unique<CityRays>(instance);
            if (city_rays->Prepare(EnvFloat("THEORDER_ALPHA_RT_SHADOWS", 0) > 0)) {
                light_flags |= (EnvFloat("THEORDER_ALPHA_RT", 0) > 0 ? Rt : 0u) |
                               (EnvFloat("THEORDER_ALPHA_RT_SHADOWS", 0) > 0 ? RtShadows : 0u) |
                               (EnvFloat("THEORDER_ALPHA_RTAO", 0) > 0 ? Rtao : 0u);
                // Keep the user's GTAO fallback until the RT scene is actually available.
                if (light_flags & Rtao) light_flags &= ~Gtao;
            } else {
                std::puts("Alpha RT: geometry or buffers unavailable, continuing without RT");
                city_rays.reset();
            }
        }
        if (city_rays) {
            light_layout = MakeLayout(device, {
                vk::DescriptorType::eStorageImage, vk::DescriptorType::eSampledImage,
                vk::DescriptorType::eStorageImage, vk::DescriptorType::eStorageImage,
                vk::DescriptorType::eAccelerationStructureKHR, vk::DescriptorType::eStorageBuffer});
            make_pipeline(light_layout, light_pipeline_layout, light_pipeline,
                          sizeof(LightConstants), PROTO_ALPHA_RT_COMP);
        } else if (light_flags) {
            light_layout = MakeLayout(
                device, {vk::DescriptorType::eStorageImage, vk::DescriptorType::eSampledImage,
                         vk::DescriptorType::eStorageImage, vk::DescriptorType::eStorageImage});
            make_pipeline(light_layout, light_pipeline_layout, light_pipeline,
                          sizeof(LightConstants), PROTO_ALPHA_LIGHT_COMP);
        }
        if (light_flags) {
            std::printf("Alpha lighting: configured flags %u\n", light_flags);
        }
    }
    mask_layout = MakeLayout(device, {vk::DescriptorType::eStorageImage,
                                      vk::DescriptorType::eStorageImage,
                                      vk::DescriptorType::eStorageImage});
    make_pipeline(mask_layout, mask_pipeline_layout, mask_pipeline, sizeof(MaskConstants),
                  PROTO_WATER_MASK_COMP);
    ssr_layout = MakeLayout(device, {vk::DescriptorType::eStorageImage,
                                     vk::DescriptorType::eSampledImage,
                                     vk::DescriptorType::eStorageImage,
                                     vk::DescriptorType::eStorageImage});
    make_pipeline(ssr_layout, ssr_pipeline_layout, ssr_pipeline, sizeof(SsrConstants),
                  PROTO_SSR_COMP);
    if (const char* env = std::getenv("THEORDER_SSR_WATER"); env && env[0]) {
        const char* p = env;
        while (*p && extra_count < extra_water.size()) {
            char* end = nullptr;
            const u64 hash = std::strtoull(p, &end, 16);
            if (end == p) {
                ++p;
                continue;
            }
            extra_water[extra_count++] = hash;
            std::printf("Water reflections: shader %08llx is water too\n",
                        static_cast<unsigned long long>(hash));
            p = end;
        }
    }
    ready = true;
    std::printf("Water reflections: ready (%s)\n", PortSettings::Get().ssr ? "on" : "off");
}

ScreenReflections::~ScreenReflections() {
    if (city_rays) scheduler.Finish();
    const auto device = instance.GetDevice();
    for (auto& entry : views) {
        if (entry.view) {
            device.destroyImageView(entry.view);
        }
    }
}

CityRays* ScreenReflections::TraceAlex() const noexcept {
    return city_rays && city_rays->HasActor() ? city_rays.get() : nullptr;
}

bool ScreenReflections::Enabled() const noexcept {
    return ready && PortSettings::Get().ssr;
}

void ScreenReflections::OnFrameStart() {
    if (city_rays) city_rays->BeginFrame();
    in_water = false;
    copied = false;
    mask_ready = false;
    water_color = {};
    ++frames;
    if (frames % 600 == 0 && reports < 6) {
        ++reports;
        std::printf("Water reflections (600 frames): water in %llu, applied %llu; post trigger %llu, "
                    "skipped: no water %llu, other colour %llu, no camera %llu, size %llu\n",
                    static_cast<unsigned long long>(masks), static_cast<unsigned long long>(applied),
                    static_cast<unsigned long long>(calls), static_cast<unsigned long long>(no_mask),
                    static_cast<unsigned long long>(other_color),
                    static_cast<unsigned long long>(no_camera),
                    static_cast<unsigned long long>(bad_size));
        masks = applied = calls = no_mask = other_color = no_camera = bad_size = 0;
    }
}

vk::ImageView ScreenReflections::View(const VideoCore::Image& image, vk::Format format,
                                      vk::ImageAspectFlags aspect) {
    const vk::Image handle = image.GetImage();
    ViewEntry* oldest = &views[0];
    for (auto& entry : views) {
        if (entry.view && entry.image == handle && entry.uid == image.image_uid &&
            entry.format == format && entry.aspect == aspect) {
            entry.last_use = ++view_uses;
            return entry.view;
        }
        if (entry.last_use < oldest->last_use) {
            oldest = &entry;
        }
    }
    const auto device = instance.GetDevice();
    if (oldest->view) {
        scheduler.DeferOperation([device, view = oldest->view] { device.destroyImageView(view); });
    }
    *oldest = {
        .image = handle,
        .uid = image.image_uid,
        .format = format,
        .aspect = aspect,
        .view = Check(device.createImageView({
            .image = handle,
            .viewType = vk::ImageViewType::e2D,
            .format = format,
            .subresourceRange = {aspect, 0, 1, 0, 1},
        })),
        .last_use = ++view_uses,
    };
    return oldest->view;
}

bool ScreenReflections::EnsureImages(u32 w, u32 h) {
    if (copy_image && w == width && h == height) {
        return true;
    }
    const auto device = instance.GetDevice();
    scheduler.Finish();
    const auto make = [&](VideoCore::UniqueImage& image, vk::UniqueImageView& view,
                          vk::Format format, vk::ImageUsageFlags usage) {
        view.reset();
        image = VideoCore::UniqueImage(device, instance.GetAllocator());
        image.Create(vk::ImageCreateInfo{
            .imageType = vk::ImageType::e2D,
            .format = format,
            .extent = {w, h, 1},
            .mipLevels = 1,
            .arrayLayers = 1,
            .samples = vk::SampleCountFlagBits::e1,
            .tiling = vk::ImageTiling::eOptimal,
            .usage = usage,
            .initialLayout = vk::ImageLayout::eUndefined,
        });
        view = Check(device.createImageViewUnique({
            .image = vk::Image(image),
            .viewType = vk::ImageViewType::e2D,
            .format = format,
            .subresourceRange = {vk::ImageAspectFlagBits::eColor, 0, 1, 0, 1},
        }));
    };
    make(copy_image, copy_view, vk::Format::eR8G8B8A8Unorm,
         vk::ImageUsageFlagBits::eStorage | vk::ImageUsageFlagBits::eTransferDst);
    make(mask_image, mask_view, vk::Format::eR8Unorm, vk::ImageUsageFlagBits::eStorage);
    width = w;
    height = h;
    std::printf("Water reflections: %ux%u\n", w, h);
    return true;
}

bool ScreenReflections::IsWater(u64 vs_hash, u64 fs_hash) const {
    if (fs_hash == WaterPixelShader || vs_hash == WaterVertexShader) {
        return true;
    }
    for (u32 i = 0; i < extra_count; ++i) {
        if (extra_water[i] == vs_hash || extra_water[i] == fs_hash) {
            return true;
        }
    }
    return false;
}

void ScreenReflections::NoteCubeDraw(u64 vs_hash, u64 fs_hash) {
    const u64 key = vs_hash * 0x9e3779b97f4a7c15ull ^ fs_hash;
    for (u32 i = 0; i < noted_count; ++i) {
        if (noted[i] == key) {
            return;
        }
    }
    if (noted_count == noted.size()) {
        return;
    }
    noted[noted_count++] = key;
    std::printf("Water reflections: scene draw vs %08llx ps %08llx reflects a cube map%s\n",
                static_cast<unsigned long long>(vs_hash), static_cast<unsigned long long>(fs_hash),
                IsWater(vs_hash, fs_hash) ? " (water)" : "");
}

bool ScreenReflections::OnDraw(u64 vs_hash, u64 fs_hash, VideoCore::ImageId color) {
    if (!Enabled()) {
        return false;
    }
    const bool water = color && IsWater(vs_hash, fs_hash);
    if (water && !in_water) {
        in_water = true;
        if (copied) {
            return false; // the frame's first water run decides
        }
        auto& image = texture_cache.GetImage(color);
        if (image.info.pixel_format != vk::Format::eR8G8B8A8Unorm ||
            (image.usage_flags & NeededUsage) != NeededUsage) {
            static bool told = false;
            if (!told) {
                told = true;
                std::printf("Water reflections: scene colour format %d / usage %x not usable\n",
                            int(image.info.pixel_format), u32(image.usage_flags));
            }
            return false;
        }
        if (!EnsureImages(image.info.size.width, image.info.size.height)) {
            return false;
        }
        scheduler.EndRendering();
        runtime.Transit(&image, vk::ImageLayout::eTransferSrcOptimal,
                        vk::PipelineStageFlagBits2::eCopy, vk::AccessFlagBits2::eTransferRead);
        runtime.FlushBarriers();
        const auto cmd = scheduler.CommandBuffer();
        ImageBarrier(cmd, vk::Image(copy_image), vk::ImageLayout::eUndefined,
                     vk::PipelineStageFlagBits2::eAllCommands, vk::AccessFlagBits2::eNone,
                     vk::ImageLayout::eTransferDstOptimal, vk::PipelineStageFlagBits2::eCopy,
                     vk::AccessFlagBits2::eTransferWrite);
        const vk::ImageCopy region{
            .srcSubresource = {vk::ImageAspectFlagBits::eColor, 0, 0, 1},
            .dstSubresource = {vk::ImageAspectFlagBits::eColor, 0, 0, 1},
            .extent = {width, height, 1},
        };
        cmd.copyImage(image.GetImage(), vk::ImageLayout::eTransferSrcOptimal,
                      vk::Image(copy_image), vk::ImageLayout::eTransferDstOptimal, region);
        ImageBarrier(cmd, vk::Image(copy_image), vk::ImageLayout::eTransferDstOptimal,
                     vk::PipelineStageFlagBits2::eCopy, vk::AccessFlagBits2::eTransferWrite,
                     vk::ImageLayout::eGeneral, vk::PipelineStageFlagBits2::eComputeShader,
                     vk::AccessFlagBits2::eShaderRead);
        copied = true;
        water_color = color;
        return true;
    }
    if (!water && in_water) {
        in_water = false;
        if (copied && !mask_ready) {
            BuildMask();
            return true;
        }
    }
    return false;
}

void ScreenReflections::BuildMask() {
    auto& image = texture_cache.GetImage(water_color);
    if (image.info.size.width != width || image.info.size.height != height) {
        return;
    }
    scheduler.EndRendering();
    runtime.Transit(&image, vk::ImageLayout::eGeneral, vk::PipelineStageFlagBits2::eComputeShader,
                    vk::AccessFlagBits2::eShaderRead);
    runtime.FlushBarriers();
    const auto cmd = scheduler.CommandBuffer();
    ImageBarrier(cmd, vk::Image(mask_image), vk::ImageLayout::eUndefined,
                 vk::PipelineStageFlagBits2::eAllCommands, vk::AccessFlagBits2::eNone,
                 vk::ImageLayout::eGeneral, vk::PipelineStageFlagBits2::eComputeShader,
                 vk::AccessFlagBits2::eShaderWrite);
    const vk::DescriptorImageInfo before_info{.imageView = *copy_view,
                                              .imageLayout = vk::ImageLayout::eGeneral};
    const vk::DescriptorImageInfo color_info{
        .imageView = View(image, vk::Format::eR8G8B8A8Unorm, vk::ImageAspectFlagBits::eColor),
        .imageLayout = vk::ImageLayout::eGeneral};
    const vk::DescriptorImageInfo mask_info{.imageView = *mask_view,
                                            .imageLayout = vk::ImageLayout::eGeneral};
    const std::array<vk::WriteDescriptorSet, 3> writes = {{
        {.dstBinding = 0, .descriptorCount = 1,
         .descriptorType = vk::DescriptorType::eStorageImage, .pImageInfo = &before_info},
        {.dstBinding = 1, .descriptorCount = 1,
         .descriptorType = vk::DescriptorType::eStorageImage, .pImageInfo = &color_info},
        {.dstBinding = 2, .descriptorCount = 1,
         .descriptorType = vk::DescriptorType::eStorageImage, .pImageInfo = &mask_info},
    }};
    const MaskConstants push{.size = {s32(width), s32(height)}};
    cmd.bindPipeline(vk::PipelineBindPoint::eCompute, *mask_pipeline);
    cmd.pushDescriptorSetKHR(vk::PipelineBindPoint::eCompute, *mask_pipeline_layout, 0, writes);
    cmd.pushConstants(*mask_pipeline_layout, vk::ShaderStageFlagBits::eCompute, 0, sizeof(push),
                      &push);
    cmd.dispatch((width + 7) / 8, (height + 7) / 8, 1);
    ImageBarrier(cmd, vk::Image(mask_image), vk::ImageLayout::eGeneral,
                 vk::PipelineStageFlagBits2::eComputeShader, vk::AccessFlagBits2::eShaderWrite,
                 vk::ImageLayout::eGeneral, vk::PipelineStageFlagBits2::eComputeShader,
                 vk::AccessFlagBits2::eShaderRead);
    // copy_image is read here and rewritten by Apply: the copy waits for this dispatch.
    ImageBarrier(cmd, vk::Image(copy_image), vk::ImageLayout::eGeneral,
                 vk::PipelineStageFlagBits2::eComputeShader, vk::AccessFlagBits2::eShaderRead,
                 vk::ImageLayout::eGeneral, vk::PipelineStageFlagBits2::eComputeShader,
                 vk::AccessFlagBits2::eShaderRead);
    mask_ready = true;
    ++masks;
}

void ScreenReflections::ApplyLighting(VideoCore::ImageId color, VideoCore::ImageId depth,
                                      const CameraMotion& camera) {
    if (!light_flags || !color || !depth)
        return;
    auto& scene = texture_cache.GetImage(color);
    auto& z = texture_cache.GetImage(depth);
    const auto format = z.info.pixel_format;
    const u32 w = scene.info.size.width, h = scene.info.size.height;
    if (!camera.CurrentValid() || scene.info.pixel_format != vk::Format::eR8G8B8A8Unorm ||
        !(scene.usage_flags & vk::ImageUsageFlagBits::eStorage) ||
        !(z.usage_flags & vk::ImageUsageFlagBits::eSampled) || w != z.info.size.width ||
        h != z.info.size.height ||
        (format != vk::Format::eD32Sfloat && format != vk::Format::eD32SfloatS8Uint)) {
        if (++light_skipped == 30) {
            std::printf("Alpha lighting: skipped, camera %d, colour %d usage %x, "
                        "depth %d usage %x\n",
                        camera.CurrentValid(), int(scene.info.pixel_format), u32(scene.usage_flags),
                        int(format), u32(z.usage_flags));
        }
        return;
    }

    scheduler.EndRendering();
    const u32 hw = (w + 1) / 2, hh = (h + 1) / 2;
    const bool resize = w != light_width || h != light_height;
    if (resize) {
        if (light_width)
            scheduler.Finish();
        const auto device = instance.GetDevice();
        auto make = [&](VideoCore::UniqueImage& image, vk::UniqueImageView& view, vk::Format fmt,
                        u32 x, u32 y) {
            view.reset();
            image = VideoCore::UniqueImage(device, instance.GetAllocator());
            image.Create(vk::ImageCreateInfo{
                .imageType = vk::ImageType::e2D,
                .format = fmt,
                .extent = {x, y, 1},
                .mipLevels = 1,
                .arrayLayers = 1,
                .samples = vk::SampleCountFlagBits::e1,
                .tiling = vk::ImageTiling::eOptimal,
                .usage = vk::ImageUsageFlagBits::eStorage,
                .initialLayout = vk::ImageLayout::eUndefined,
            });
            view = Check(device.createImageViewUnique({
                .image = vk::Image(image),
                .viewType = vk::ImageViewType::e2D,
                .format = fmt,
                .subresourceRange = {vk::ImageAspectFlagBits::eColor, 0, 1, 0, 1},
            }));
        };
        // One half-resolution tile for AO, shafts, depth and air. GI and sunlight use a
        // second tile in the same image, sharing its barrier and descriptor.
        const u32 tiles = (light_flags & (Ssgi | Rt | RtShadows)) ? 2u : 1u;
        make(light_image, light_view, vk::Format::eR16G16B16A16Sfloat, tiles * hw, hh);
        make(meter_image, meter_view, vk::Format::eR32G32B32A32Sfloat, 1, 1);
        light_width = w;
        light_height = h;
        std::printf("Alpha lighting: %ux%u before HUD, sun %u, eye %u, GTAO %u, SSGI %u, clouds %u, fog %u, cloud shadows %u, hardware RT %u, RT shadows %u, RTAO %u\n",
                    w, h,
                    u32(bool(light_flags & Sun)), u32(bool(light_flags & Eye)),
                    u32(bool(light_flags & Gtao)), u32(bool(light_flags & Ssgi)),
                    u32(bool(light_flags & Clouds)), u32(bool(light_flags & Fog)),
                    u32(bool(light_flags & CloudShadows)), u32(bool(light_flags & Rt)),
                    u32(bool(light_flags & RtShadows)), u32(bool(light_flags & Rtao)));
    }
    const auto now = std::chrono::steady_clock::now();
    const float dt = std::chrono::duration<float>(now - light_time).count();
    light_time = now;
    static const auto wind_start = now;
    // The guest reports time in 0.01 h increments. A single tick at cloud
    // height can move the projected edge several metres. Smooth normal clock
    // progression, but snap on scene changes and trainer time jumps.
    const float hour = PortPointer::GameValue(1);
    if (resize || dt > .5f || hour < 0.f || std::abs(hour - sun_hour) > .25f) {
        sun_hour = hour;
    } else {
        sun_hour += (hour - sun_hour) * (1.f - std::exp(-2.f * dt));
    }
    LightConstants push{
        camera.CurrentProj(),    {w, h}, light_flags, 0, std::clamp(dt, 0.001f, 0.1f),
        u32(resize || dt > 0.5f), std::chrono::duration<float>(now - wind_start).count(),
        sun_hour, camera.CurrentView(), {}, {}};
    constexpr auto compute = vk::PipelineStageFlagBits2::eComputeShader;
    constexpr auto read = vk::AccessFlagBits2::eShaderRead;
    constexpr auto rw = read | vk::AccessFlagBits2::eShaderWrite;
    constexpr auto general = vk::ImageLayout::eGeneral;
    runtime.Transit(&scene, general, compute, rw);
    runtime.Transit(&z, general, compute, read);
    runtime.FlushBarriers();
    auto cmd = scheduler.CommandBuffer();
    for (auto image : {vk::Image(light_image), vk::Image(meter_image)}) {
        ImageBarrier(cmd, image, resize ? vk::ImageLayout::eUndefined : general, compute,
                     resize ? vk::AccessFlags2{} : rw, general, compute, rw);
    }
    const std::array<vk::DescriptorImageInfo, 4> info{{
        {.imageView = View(scene, scene.info.pixel_format, vk::ImageAspectFlagBits::eColor),
         .imageLayout = general},
        {.imageView = View(z, format, vk::ImageAspectFlagBits::eDepth), .imageLayout = general},
        {.imageView = *light_view, .imageLayout = general},
        {.imageView = *meter_view, .imageLayout = general},
    }};
    std::array<vk::WriteDescriptorSet, 6> writes{};
    for (u32 i = 0; i < info.size(); ++i) {
        writes[i] = {.dstBinding = i,
                     .descriptorCount = 1,
                     .descriptorType = i == 1 ? vk::DescriptorType::eSampledImage
                                              : vk::DescriptorType::eStorageImage,
                     .pImageInfo = &info[i]};
    }
    vk::WriteDescriptorSetAccelerationStructureKHR accel{};
    vk::DescriptorBufferInfo faces{};
    if (city_rays) {
        city_rays->Build(cmd, scheduler);
        push.scene_sun = city_rays->Sun();
        push.actor = city_rays->ActorBounds();
        accel.accelerationStructureCount = 1;
        accel.pAccelerationStructures = &city_rays->Scene();
        faces.buffer = city_rays->Normals();
        faces.range = VK_WHOLE_SIZE;
        writes[4] = {.pNext = &accel, .dstBinding = 4, .descriptorCount = 1,
                     .descriptorType = vk::DescriptorType::eAccelerationStructureKHR};
        writes[5] = {.dstBinding = 5, .descriptorCount = 1,
                     .descriptorType = vk::DescriptorType::eStorageBuffer, .pBufferInfo = &faces};
    }
    cmd.bindPipeline(vk::PipelineBindPoint::eCompute, *light_pipeline);
    cmd.pushDescriptorSetKHR(vk::PipelineBindPoint::eCompute, *light_pipeline_layout, 0,
                             city_rays ? 6u : 4u, writes.data());
    auto dispatch = [&](u32 stage, u32 x, u32 y) {
        push.stage = stage;
        cmd.pushConstants(*light_pipeline_layout, vk::ShaderStageFlagBits::eCompute, 0,
                          sizeof(push), &push);
        cmd.dispatch((x + 7) / 8, (y + 7) / 8, 1);
    };
    if (light_flags & (Sun | Eye | Fog)) {
        dispatch(0, 1, 1);
        ImageBarrier(cmd, vk::Image(meter_image), general, compute, rw, general, compute, read);
    }
    if (light_flags & (Sun | Gtao | Ssgi | Clouds | Fog | CloudShadows | CityEffects)) {
        dispatch(1, hw, hh);
        ImageBarrier(cmd, vk::Image(light_image), general, compute, rw, general, compute, read);
    }
    dispatch(2, w, h);
}

void ScreenReflections::Apply(VideoCore::ImageId color, VideoCore::ImageId depth,
                              const CameraMotion& camera) {
    if (!Enabled() || !color || !depth) {
        return;
    }
    ++calls;
    if (!mask_ready) {
        ++no_mask;
        return;
    }
    if (color != water_color) {
        ++other_color;
        return;
    }
    mask_ready = false;
    if (!camera.CurrentValid()) {
        ++no_camera;
        return;
    }
    auto& color_image = texture_cache.GetImage(color);
    auto& depth_image = texture_cache.GetImage(depth);
    const auto depth_format = depth_image.info.pixel_format;
    if (color_image.info.size.width != width || color_image.info.size.height != height ||
        depth_image.info.size.width != width || depth_image.info.size.height != height ||
        (depth_format != vk::Format::eD32Sfloat && depth_format != vk::Format::eD32SfloatS8Uint)) {
        ++bad_size;
        return;
    }
    // The world's up axis (y) in view space: column 1 of the view rotation.
    const auto view = camera.CurrentView();
    const float strength = EnvFloat("THEORDER_SSR_STRENGTH", 1.0f);
    const SsrConstants push{
        .proj = camera.CurrentProj(),
        .up = {view[1], view[5], view[9], strength},
        .size = {float(width), float(height)},
        .max_distance = EnvFloat("THEORDER_SSR_DISTANCE", 1500.0f),
        .mode = DebugMode(),
    };

    scheduler.EndRendering();
    // The rays read the colour as it was before this pass: a copy.
    runtime.Transit(&color_image, vk::ImageLayout::eTransferSrcOptimal,
                    vk::PipelineStageFlagBits2::eCopy, vk::AccessFlagBits2::eTransferRead);
    runtime.Transit(&depth_image, vk::ImageLayout::eGeneral,
                    vk::PipelineStageFlagBits2::eComputeShader, vk::AccessFlagBits2::eShaderRead);
    runtime.FlushBarriers();
    auto cmd = scheduler.CommandBuffer();
    ImageBarrier(cmd, vk::Image(copy_image), vk::ImageLayout::eGeneral,
                 vk::PipelineStageFlagBits2::eComputeShader, vk::AccessFlagBits2::eShaderRead,
                 vk::ImageLayout::eTransferDstOptimal, vk::PipelineStageFlagBits2::eCopy,
                 vk::AccessFlagBits2::eTransferWrite);
    const vk::ImageCopy region{
        .srcSubresource = {vk::ImageAspectFlagBits::eColor, 0, 0, 1},
        .dstSubresource = {vk::ImageAspectFlagBits::eColor, 0, 0, 1},
        .extent = {width, height, 1},
    };
    cmd.copyImage(color_image.GetImage(), vk::ImageLayout::eTransferSrcOptimal,
                  vk::Image(copy_image), vk::ImageLayout::eTransferDstOptimal, region);
    ImageBarrier(cmd, vk::Image(copy_image), vk::ImageLayout::eTransferDstOptimal,
                 vk::PipelineStageFlagBits2::eCopy, vk::AccessFlagBits2::eTransferWrite,
                 vk::ImageLayout::eGeneral, vk::PipelineStageFlagBits2::eComputeShader,
                 vk::AccessFlagBits2::eShaderRead);
    runtime.Transit(&color_image, vk::ImageLayout::eGeneral,
                    vk::PipelineStageFlagBits2::eComputeShader,
                    vk::AccessFlagBits2::eShaderRead | vk::AccessFlagBits2::eShaderWrite);
    runtime.FlushBarriers();
    cmd = scheduler.CommandBuffer();

    const vk::DescriptorImageInfo source_info{.imageView = *copy_view,
                                              .imageLayout = vk::ImageLayout::eGeneral};
    const vk::DescriptorImageInfo depth_info{
        .imageView = View(depth_image, depth_format, vk::ImageAspectFlagBits::eDepth),
        .imageLayout = vk::ImageLayout::eGeneral};
    const vk::DescriptorImageInfo mask_info{.imageView = *mask_view,
                                            .imageLayout = vk::ImageLayout::eGeneral};
    const vk::DescriptorImageInfo color_info{
        .imageView = View(color_image, vk::Format::eR8G8B8A8Unorm, vk::ImageAspectFlagBits::eColor),
        .imageLayout = vk::ImageLayout::eGeneral};
    const std::array<vk::WriteDescriptorSet, 4> writes = {{
        {.dstBinding = 0, .descriptorCount = 1,
         .descriptorType = vk::DescriptorType::eStorageImage, .pImageInfo = &source_info},
        {.dstBinding = 1, .descriptorCount = 1,
         .descriptorType = vk::DescriptorType::eSampledImage, .pImageInfo = &depth_info},
        {.dstBinding = 2, .descriptorCount = 1,
         .descriptorType = vk::DescriptorType::eStorageImage, .pImageInfo = &mask_info},
        {.dstBinding = 3, .descriptorCount = 1,
         .descriptorType = vk::DescriptorType::eStorageImage, .pImageInfo = &color_info},
    }};
    cmd.bindPipeline(vk::PipelineBindPoint::eCompute, *ssr_pipeline);
    cmd.pushDescriptorSetKHR(vk::PipelineBindPoint::eCompute, *ssr_pipeline_layout, 0, writes);
    cmd.pushConstants(*ssr_pipeline_layout, vk::ShaderStageFlagBits::eCompute, 0, sizeof(push),
                      &push);
    cmd.dispatch((width + 7) / 8, (height + 7) / 8, 1);
    ++applied;
}

} // namespace Vulkan
