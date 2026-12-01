// SPDX-FileCopyrightText: Copyright 2024-2026 shadPS4 Emulator Project
// SPDX-License-Identifier: GPL-2.0-or-later

#include <cstdlib>
#include <cstring>
#include "common/debug.h"
#include "common/elf_info.h"
#include "common/io_file.h"
#include "common/path_util.h"
#include "common/singleton.h"
#include "core/debug_state.h"
#include "core/emulator_settings.h"
#include "sdl_window.h"
#include "video_core/buffer_cache/buffer.h"
#include "video_core/renderdoc.h"
#include "video_core/renderer_vulkan/vk_platform.h"
#include "port_overlay.h"
#include "port_pointer.h"
#include "port_photo.h"
#include "port_settings.h"
#include "port_graphics.h"
#include "video_core/renderer_vulkan/vk_temporal_upscaler.h"
#include "video_core/renderer_vulkan/vk_presenter.h"
#include "video_core/renderer_vulkan/vk_warmup_inbox.h"
#include "video_core/renderer_vulkan/vk_rasterizer.h"
#include "video_core/texture_cache/image.h"

#include <algorithm>
#include <array>
#include <atomic>
#include <cctype>
#include <chrono>
#include <cmath>
#include <csetjmp>
#include <cstring>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <limits>
#include <memory>
#include <span>
#include <sstream>
#include <system_error>
#include <vector>
#include <vk_mem_alloc.h>
#ifdef MemoryBarrier
#undef MemoryBarrier // port: winnt.h macro (through fmt), clashes with vk::MemoryBarrier
#endif

namespace Vulkan {

bool CanBlitToSwapchain(const vk::PhysicalDevice physical_device, vk::Format format) {
    const vk::FormatProperties props{physical_device.getFormatProperties(format)};
    return static_cast<bool>(props.optimalTilingFeatures & vk::FormatFeatureFlagBits::eBlitDst);
}

[[nodiscard]] vk::ImageSubresourceLayers MakeImageSubresourceLayers() {
    return vk::ImageSubresourceLayers{
        .aspectMask = vk::ImageAspectFlagBits::eColor,
        .mipLevel = 0,
        .baseArrayLayer = 0,
        .layerCount = 1,
    };
}

[[nodiscard]] vk::ImageBlit MakeImageBlit(s32 frame_width, s32 frame_height, s32 dst_width,
                                          s32 dst_height, s32 offset_x, s32 offset_y) {
    return vk::ImageBlit{
        .srcSubresource = MakeImageSubresourceLayers(),
        .srcOffsets =
            std::array{
                vk::Offset3D{
                    .x = 0,
                    .y = 0,
                    .z = 0,
                },
                vk::Offset3D{
                    .x = frame_width,
                    .y = frame_height,
                    .z = 1,
                },
            },
        .dstSubresource = MakeImageSubresourceLayers(),
        .dstOffsets =
            std::array{
                vk::Offset3D{
                    .x = offset_x,
                    .y = offset_y,
                    .z = 0,
                },
                vk::Offset3D{
                    .x = offset_x + dst_width,
                    .y = offset_y + dst_height,
                    .z = 1,
                },
            },
    };
}

[[nodiscard]] vk::ImageBlit MakeImageBlitStretch(s32 frame_width, s32 frame_height,
                                                 s32 swapchain_width, s32 swapchain_height) {
    return MakeImageBlit(frame_width, frame_height, swapchain_width, swapchain_height, 0, 0);
}

static vk::Rect2D FitImage(s32 frame_width, s32 frame_height, s32 swapchain_width,
                           s32 swapchain_height) {
    float frame_aspect = static_cast<float>(frame_width) / frame_height;
    float swapchain_aspect = static_cast<float>(swapchain_width) / swapchain_height;

    u32 dst_width = swapchain_width;
    u32 dst_height = swapchain_height;

    if (frame_aspect > swapchain_aspect) {
        dst_height = static_cast<s32>(swapchain_width / frame_aspect);
    } else {
        dst_width = static_cast<s32>(swapchain_height * frame_aspect);
    }

    const s32 offset_x = (swapchain_width - dst_width) / 2;
    const s32 offset_y = (swapchain_height - dst_height) / 2;

    return vk::Rect2D{{offset_x, offset_y}, {dst_width, dst_height}};
}

[[nodiscard]] vk::ImageBlit MakeImageBlitFit(s32 frame_width, s32 frame_height, s32 swapchain_width,
                                             s32 swapchain_height) {
    const auto& dst_rect = FitImage(frame_width, frame_height, swapchain_width, swapchain_height);

    return MakeImageBlit(frame_width, frame_height, dst_rect.extent.width, dst_rect.extent.height,
                         dst_rect.offset.x, dst_rect.offset.y);
}

// port: the picture part of the frame (Presenter::picture), fitted to the swapchain: the black
// bars an aspect ratio patch leaves around the game's picture are not shown.
[[nodiscard]] vk::ImageBlit MakeImageBlitPicture(s32 frame_width, s32 frame_height,
                                                 const std::array<float, 4>& picture,
                                                 s32 swapchain_width, s32 swapchain_height) {
    const s32 x = std::clamp(s32(std::lround(picture[0] * frame_width)), 0, frame_width - 1);
    const s32 y = std::clamp(s32(std::lround(picture[1] * frame_height)), 0, frame_height - 1);
    const s32 w = std::clamp(s32(std::lround(picture[2] * frame_width)), 1, frame_width - x);
    const s32 h = std::clamp(s32(std::lround(picture[3] * frame_height)), 1, frame_height - y);
    auto blit = MakeImageBlitFit(w, h, swapchain_width, swapchain_height);
    blit.srcOffsets[0] = vk::Offset3D{x, y, 0};
    blit.srcOffsets[1] = vk::Offset3D{x + w, y + h, 1};
    return blit;
}

// port: screenshot capture and ImGui overlays removed; the port presents directly.

Presenter::Presenter(Frontend::WindowSDL& window_, AmdGpu::Liverpool* liverpool_)
    : window{window_}, liverpool{liverpool_},
      instance{window, EmulatorSettings.GetGpuId(), EmulatorSettings.IsVkValidationEnabled(),
               EmulatorSettings.IsVkCrashDiagnosticEnabled()},
      draw_scheduler{instance, true}, present_scheduler{instance}, flip_scheduler{instance},
      swapchain{instance, window}, runtime{instance, draw_scheduler},
      rasterizer{std::make_unique<Rasterizer>(instance, draw_scheduler, runtime, liverpool)},
      texture_cache{rasterizer->GetTextureCache()} {
    const u32 num_images = swapchain.GetImageCount();
    const vk::Device device = instance.GetDevice();

    // Create presentation frames.
    present_frames.resize(num_images);
    for (u32 i = 0; i < num_images; i++) {
        Frame& frame = present_frames[i];
        frame.id = i;
        auto fence = Check<"create present done fence">(
            device.createFence({.flags = vk::FenceCreateFlagBits::eSignaled}));
        frame.present_done = fence;
        free_queue.push(&frame);
    }

    fsr_pass.Create(device, instance.GetAllocator(), num_images);
    pp_pass.Create(device, swapchain.GetSurfaceFormat().format);
    // port: a look over the whole picture (post_process.frag). THEORDER_LOOK=beta2008 is the 2008
    // beta mod's: the April 2008 build's flat, grey, slightly cool city with a milky haze.
    if (const char* look = std::getenv("THEORDER_LOOK"); look && std::strcmp(look, "beta2008") == 0) {
        look_beta2008 = true;
        LOG_INFO(Render_Vulkan, "Look: the 2008 beta's (THEORDER_LOOK=beta2008), in play only");
    }
    // port: the 2008 beta mod's light (THEORDER_BETA with l: the game's second day profile, set by
    // game/p1/console.cpp) is far brighter than the game's day: the picture is brought down for it.
    if (const char* beta = std::getenv("THEORDER_BETA"); beta && std::strchr(beta, 'l')) {
        light_beta2008 = true;
        LOG_INFO(Render_Vulkan, "Light: the 2008 beta mod's (THEORDER_BETA has l): the picture darker in play");
    }
    // port: the 2008 beta mod's glow (THEORDER_BLOOM=1), with or without its look.
    if (const char* bloom = std::getenv("THEORDER_BLOOM"); bloom && std::strcmp(bloom, "1") == 0) {
        bloom_beta2008 = true;
        LOG_INFO(Render_Vulkan, "Glow: the 2008 beta mod's (THEORDER_BLOOM=1), in play only");
    }
    // port: with the 2008 beta mod's interface the game's menus are black and white film.
    // port: the remaster mod's picture (THEORDER_LOOK=remaster): the game as it is, with more
    // contrast, fuller colour, a glow, more detail and darker corners. It is its own look: the
    // 2008 mod's picture, light and glow are not laid over it.
    if (const char* look = std::getenv("THEORDER_LOOK"); look && std::strcmp(look, "remaster") == 0) {
        look_remaster = true;
        look_beta2008 = light_beta2008 = bloom_beta2008 = false;
        LOG_INFO(Render_Vulkan, "Look: the remaster mod's (THEORDER_LOOK=remaster), in play only");
    }
    // port: the alpha mod's picture (THEORDER_LOOK=alpha): the golden-orange of the game's
    // earliest footage, with its heavy glow. A look of its own, as the remaster's.
    if (const char* look = std::getenv("THEORDER_LOOK"); look && std::strcmp(look, "alpha") == 0) {
        look_alpha = true;
        look_beta2008 = light_beta2008 = bloom_beta2008 = false;
        LOG_INFO(Render_Vulkan, "Look: the alpha mod's (THEORDER_LOOK=alpha), in play only");
    }
    if (const char* hud = std::getenv("THEORDER_BETA_HUD"); hud && std::strcmp(hud, "1") == 0) {
        menus_beta2008 = true;
        LOG_INFO(Render_Vulkan, "Menus: the 2008 beta mod's (THEORDER_BETA_HUD=1), black and white film");
    }
    // port: with the alpha mod's interface (and not the 2008 mod's, whose film comes first) the
    // game's menus are in the HUD's hand: their red in pale bone and the evening's gold.
    if (const char* hud = std::getenv("THEORDER_ALPHA_HUD"); hud && std::strcmp(hud, "1") == 0 && !menus_beta2008) {
        menus_alpha = true;
        LOG_INFO(Render_Vulkan, "Menus: the alpha mod's (THEORDER_ALPHA_HUD=1), bone and gold for the game's red");
    }
    PortOverlay::Init(instance, swapchain.GetSurfaceFormat().format, num_images);

    const bool binary_cache = EmulatorSettingsImpl::Flag("THEORDER_PIPELINE_BINARIES", true) &&
                              EmulatorSettings.IsPipelineCacheEnabled();
    const bool capture_only = EmulatorSettingsImpl::Flag("THEORDER_PIPELINE_BINARY_ISOLATED", false) &&
                              EmulatorSettingsImpl::Flag("THEORDER_PIPELINE_CAPTURE_ONLY", false);
    if (UseOnDemandPipelines(binary_cache, instance.GetPipelineBinaryGlobalKey().keySize != 0,
                            capture_only)) {
        rasterizer->GetPipelineCache().StartOnDemand();
        return;
    }

    // port: by default the cached pipelines load while the game runs (a corner note shows the
    // progress). Otherwise rebuilding them takes up to minutes before the first game frame:
    // show what is happening instead of a black window.
    const char* background_warmup = std::getenv("THEORDER_BACKGROUND_WARMUP");
    if ((!background_warmup || *background_warmup != '0') &&
        rasterizer->GetPipelineCache().StartBackgroundWarmUp()) {
        return;
    }
    PortOverlay::SetLoading(true, 0, 0);
    PresentLoadingFrame();
    auto last = std::chrono::steady_clock::now();
    rasterizer->GetPipelineCache().WarmUp([&](u32 done, u32 total) {
        const auto now = std::chrono::steady_clock::now();
        if (now - last < std::chrono::milliseconds(250)) {
            return;
        }
        last = now;
        PortOverlay::SetLoading(true, done, total);
        PresentLoadingFrame();
    });
    PortOverlay::SetLoading(false, 0, 0);

}

Presenter::~Presenter() {

    draw_scheduler.Finish();
    present_scheduler.Finish();
    flip_scheduler.Finish();
    Check(draw_scheduler.CommandBuffer().reset());
    Check(present_scheduler.CommandBuffer().reset());
    Check(flip_scheduler.CommandBuffer().reset());

    const vk::Device device = instance.GetDevice();
    for (auto& frame : present_frames) {
        vmaDestroyImage(instance.GetAllocator(), frame.image, frame.allocation);
        device.destroyImageView(frame.image_view);
        device.destroyFence(frame.present_done);
    }
}

bool Presenter::IsVideoOutSurface(const AmdGpu::ColorBuffer& color_buffer) const {
    return std::ranges::find(vo_buffers_addr, color_buffer.Address()) != vo_buffers_addr.cend();
}

void Presenter::RecreateFrame(Frame* frame, u32 width, u32 height) {
    const vk::Device device = instance.GetDevice();
    if (frame->image_view) {
        device.destroyImageView(frame->image_view);
    }
    if (frame->image) {
        vmaDestroyImage(instance.GetAllocator(), frame->image, frame->allocation);
    }

    const vk::Format format = swapchain.GetSurfaceFormat().format;
    const vk::ImageCreateInfo image_info = {
        .flags = vk::ImageCreateFlagBits::eMutableFormat,
        .imageType = vk::ImageType::e2D,
        .format = format,
        .extent = {width, height, 1},
        .mipLevels = 1,
        .arrayLayers = 1,
        .samples = vk::SampleCountFlagBits::e1,
        .usage = vk::ImageUsageFlagBits::eColorAttachment | vk::ImageUsageFlagBits::eTransferDst |
                 vk::ImageUsageFlagBits::eTransferSrc | vk::ImageUsageFlagBits::eSampled,
    };

    const VmaAllocationCreateInfo alloc_info = {
        .flags = VMA_ALLOCATION_CREATE_WITHIN_BUDGET_BIT,
        .usage = VMA_MEMORY_USAGE_AUTO_PREFER_DEVICE,
        .requiredFlags = 0,
        .preferredFlags = 0,
        .pool = VK_NULL_HANDLE,
        .pUserData = nullptr,
    };

    VkImage unsafe_image{};
    VkImageCreateInfo unsafe_image_info = static_cast<VkImageCreateInfo>(image_info);

    VkResult result = vmaCreateImage(instance.GetAllocator(), &unsafe_image_info, &alloc_info,
                                     &unsafe_image, &frame->allocation, nullptr);
    if (result != VK_SUCCESS) [[unlikely]] {
        LOG_CRITICAL(Render_Vulkan, "Failed allocating texture with error {}",
                     vk::to_string(vk::Result{result}));
        UNREACHABLE();
    }
    frame->image = vk::Image{unsafe_image};
    SetObjectName(device, frame->image, "Frame image #{}", frame->id);

    const vk::ImageViewCreateInfo view_info = {
        .image = frame->image,
        .viewType = vk::ImageViewType::e2D,
        .format = format,
        .subresourceRange{
            .aspectMask = vk::ImageAspectFlagBits::eColor,
            .baseMipLevel = 0,
            .levelCount = 1,
            .baseArrayLayer = 0,
            .layerCount = 1,
        },
    };
    auto view = Check<"create frame image view">(device.createImageView(view_info));
    frame->image_view = view;
    frame->width = width;
    frame->height = height;

    frame->is_hdr = swapchain.GetHDR();
}

Frame* Presenter::PrepareLastFrame() {
    if (last_submit_frame == nullptr) {
        return nullptr;
    }

    Frame* frame = last_submit_frame;

    while (true) {
        vk::Result result = instance.GetDevice().waitForFences(frame->present_done, false,
                                                               std::numeric_limits<u64>::max());
        if (result == vk::Result::eSuccess) {
            break;
        }
        if (result == vk::Result::eTimeout) {
            continue;
        }
        ASSERT_MSG(result != vk::Result::eErrorDeviceLost,
                   "Device lost during waiting for a frame");
    }

    auto& scheduler = flip_scheduler;
    scheduler.EndRendering();
    const auto cmdbuf = scheduler.CommandBuffer();

    const auto frame_subresources = vk::ImageSubresourceRange{
        .aspectMask = vk::ImageAspectFlagBits::eColor,
        .baseMipLevel = 0,
        .levelCount = 1,
        .baseArrayLayer = 0,
        .layerCount = VK_REMAINING_ARRAY_LAYERS,
    };

    const auto pre_barrier =
        vk::ImageMemoryBarrier2{.srcStageMask = vk::PipelineStageFlagBits2::eColorAttachmentOutput,
                                .srcAccessMask = vk::AccessFlagBits2::eColorAttachmentRead,
                                .dstStageMask = vk::PipelineStageFlagBits2::eColorAttachmentOutput,
                                .dstAccessMask = vk::AccessFlagBits2::eColorAttachmentWrite,
                                .oldLayout = vk::ImageLayout::eShaderReadOnlyOptimal,
                                .newLayout = vk::ImageLayout::eGeneral,
                                .image = frame->image,
                                .subresourceRange{frame_subresources}};

    cmdbuf.pipelineBarrier2(vk::DependencyInfo{
        .imageMemoryBarrierCount = 1,
        .pImageMemoryBarriers = &pre_barrier,
    });

    // Flush frame creation commands.
    frame->ready_semaphore = scheduler.GetWorkSemaphore()->Handle();
    frame->ready_tick = scheduler.CurrentTick();
    SubmitInfo info{};
    scheduler.Flush(info);
    return frame;
}

static vk::Format GetFrameViewFormat(const Libraries::VideoOut::PixelFormat format) {
    switch (format) {
    case Libraries::VideoOut::PixelFormat::A8B8G8R8Srgb:
        return vk::Format::eR8G8B8A8Srgb;
    case Libraries::VideoOut::PixelFormat::A8R8G8B8Srgb:
        return vk::Format::eB8G8R8A8Srgb;
    case Libraries::VideoOut::PixelFormat::A2R10G10B10:
    case Libraries::VideoOut::PixelFormat::A2R10G10B10Srgb:
    case Libraries::VideoOut::PixelFormat::A2R10G10B10Bt2020Pq:
        return vk::Format::eA2R10G10B10UnormPack32;
    default:
        break;
    }
    UNREACHABLE_MSG("Unknown format={}", static_cast<u32>(format));
    return {};
}

// port: raw copy of an image for THEORDER_FRAME_DUMP_TRIGGER, written once the GPU is done.
static void DumpRaw(const Instance& instance, Scheduler& scheduler, vk::CommandBuffer cmdbuf,
                    vk::Image image, vk::ImageLayout layout, u32 w, u32 h, const char* name,
                    int index) {
    const VkBufferCreateInfo buffer_ci{.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
                                       .size = VkDeviceSize(w) * h * 4,
                                       .usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT};
    const VmaAllocationCreateInfo alloc_ci{
        .flags = VMA_ALLOCATION_CREATE_MAPPED_BIT | VMA_ALLOCATION_CREATE_HOST_ACCESS_RANDOM_BIT,
        .usage = VMA_MEMORY_USAGE_AUTO_PREFER_HOST};
    VkBuffer buffer{};
    VmaAllocation allocation{};
    VmaAllocationInfo info{};
    if (vmaCreateBuffer(instance.GetAllocator(), &buffer_ci, &alloc_ci, &buffer, &allocation,
                        &info) != VK_SUCCESS) {
        return;
    }
    cmdbuf.copyImageToBuffer(image, layout, buffer,
                             vk::BufferImageCopy{.imageSubresource = {vk::ImageAspectFlagBits::eColor, 0, 0, 1},
                                                 .imageExtent = {w, h, 1}});
    const char* dir = std::getenv("THEORDER_DUMP_DIR");
    const std::string dump_dir = (dir && *dir) ? dir : "out/dump";
    std::error_code ec;
    std::filesystem::create_directories(dump_dir, ec);
    char path[512];
    std::snprintf(path, sizeof(path), "%s/%s_%03d_%ux%u.raw", dump_dir.c_str(), name,
                  index, w, h);
    scheduler.DeferPriorityOperation([allocator = instance.GetAllocator(), buffer, allocation, info,
                                      size = buffer_ci.size, file = std::string{path}] {
        vmaInvalidateAllocation(allocator, allocation, 0, VK_WHOLE_SIZE);
        if (FILE* f = std::fopen(file.c_str(), "wb")) {
            std::fwrite(info.pMappedData, 1, size, f);
            std::fclose(f);
        }
        vmaDestroyBuffer(allocator, buffer, allocation);
    });
}

Frame* Presenter::PrepareFrame(const Libraries::VideoOut::BufferAttributeGroup& attribute,
                               VAddr cpu_address) {
    PortStats::flips.fetch_add(1, std::memory_order_relaxed);
    // port: THEORDER_FRAME_DUMP_TRIGGER=<file>: when the file exists it is removed and this frame's
    // guest display buffer and presented image are written to THEORDER_DUMP_DIR (default out/dump)
    // as raw 32-bit pixels (menus and movies included; the upscaler dumps scene frames only).
    static const char* frame_dump_trigger = std::getenv("THEORDER_FRAME_DUMP_TRIGGER");
    static int frame_dump_index = 0;
    static int frame_dump_counter = 0;
    ++frame_dump_counter;
    static const char* frame_dump_interval_env = std::getenv("THEORDER_FRAME_DUMP_INTERVAL");
    const int frame_dump_interval = frame_dump_interval_env ? std::atoi(frame_dump_interval_env) : 0;
    const bool frame_dump = (frame_dump_trigger && std::remove(frame_dump_trigger) == 0) ||
                            (frame_dump_interval > 0 && (frame_dump_counter % frame_dump_interval == 0)) ||
                            PortStats::display_dump_left.fetch_sub(1) > 0;
    if (PortStats::display_dump_left.load() < 0) PortStats::display_dump_left = 0;
    if (PortStats::flips.load() < PortStats::trace_until_flip.load()) {
        std::printf("Trace: flip %llu presented\n",
                    static_cast<unsigned long long>(PortStats::flips.load()));
    }
    // port: scaled upscaler presets: the output-size display buffer drawn by the port.
    TemporalUpscaler::Display display{};
    const bool upscaled = rasterizer->GetUpscaler().DisplayOverride(cpu_address, display);
    VideoCore::ImageId image_id{};
    if (!upscaled) {
        auto desc = VideoCore::TextureCache::ImageDesc{attribute, cpu_address};
        image_id = texture_cache.FindImage(desc);
        texture_cache.UpdateImage(image_id);
    }

    Frame* frame = GetRenderFrame();

    const auto frame_subresources = vk::ImageSubresourceRange{
        .aspectMask = vk::ImageAspectFlagBits::eColor,
        .baseMipLevel = 0,
        .levelCount = 1,
        .baseArrayLayer = 0,
        .layerCount = VK_REMAINING_ARRAY_LAYERS,
    };

    const auto pre_barrier = vk::ImageMemoryBarrier2{
        .srcStageMask = vk::PipelineStageFlagBits2::eColorAttachmentOutput,
        .srcAccessMask = vk::AccessFlagBits2::eColorAttachmentRead,
        .dstStageMask = vk::PipelineStageFlagBits2::eColorAttachmentOutput,
        .dstAccessMask = vk::AccessFlagBits2::eColorAttachmentWrite,
        .oldLayout = vk::ImageLayout::eUndefined,
        .newLayout = vk::ImageLayout::eColorAttachmentOptimal,
        .image = frame->image,
        .subresourceRange{frame_subresources},
    };

    // port: the draw recording thread writes this command buffer too: idle it right before
    // recording (FindImage/UpdateImage above can queue work on it after any earlier drain).
    rasterizer->DrainDrawPipe();
    draw_scheduler.EndRendering();
    const auto cmdbuf = draw_scheduler.CommandBuffer();
    cmdbuf.pipelineBarrier2(vk::DependencyInfo{
        .imageMemoryBarrierCount = 1,
        .pImageMemoryBarriers = &pre_barrier,
    });

    VideoCore::ImageViewInfo view_info{};
    view_info.format = GetFrameViewFormat(attribute.attrib.pixel_format);
    // Exclude alpha from output frame to avoid blending with UI.
    view_info.mapping.a = AmdGpu::CompSwizzle::One;

    vk::ImageView image_view{};
    vk::Extent2D image_size{};
    if (upscaled) {
        const auto device = instance.GetDevice();
        image_view = Check(device.createImageView({
            .image = display.image,
            .viewType = vk::ImageViewType::e2D,
            .format = view_info.format,
            .components = {vk::ComponentSwizzle::eIdentity, vk::ComponentSwizzle::eIdentity,
                           vk::ComponentSwizzle::eIdentity, vk::ComponentSwizzle::eOne},
            .subresourceRange = {vk::ImageAspectFlagBits::eColor, 0, 1, 0, 1},
        }));
        draw_scheduler.DeferOperation([device, image_view] { device.destroyImageView(image_view); });
        image_size = vk::Extent2D{display.width, display.height};
        const vk::ImageMemoryBarrier2 to_read{
            .srcStageMask = vk::PipelineStageFlagBits2::eColorAttachmentOutput,
            .srcAccessMask = vk::AccessFlagBits2::eColorAttachmentWrite,
            .dstStageMask = vk::PipelineStageFlagBits2::eAllCommands,
            .dstAccessMask = vk::AccessFlagBits2::eShaderRead,
            .oldLayout = vk::ImageLayout::eGeneral,
            .newLayout = vk::ImageLayout::eShaderReadOnlyOptimal,
            .image = display.image,
            .subresourceRange = {vk::ImageAspectFlagBits::eColor, 0, 1, 0, 1},
        };
        cmdbuf.pipelineBarrier2({.imageMemoryBarrierCount = 1, .pImageMemoryBarriers = &to_read});
    } else {
        if (!image_id) {
            LOG_WARNING(Render_Vulkan, "PrepareFrame: null image_id for cpu_address={:#x}", cpu_address);
        } else {
            auto& image = texture_cache.GetImage(image_id);
            if (frame_dump) {
                runtime.Transit(&image, vk::ImageLayout::eTransferSrcOptimal,
                                vk::PipelineStageFlagBits2::eTransfer, vk::AccessFlagBits2::eTransferRead);
                runtime.FlushBarriers();
                DumpRaw(instance, draw_scheduler, cmdbuf, image.GetImage(),
                        vk::ImageLayout::eTransferSrcOptimal, image.info.size.width,
                        image.info.size.height, "display", frame_dump_index);
            }
            auto& view = image.FindView(view_info);
            if (view.image_view) {
                image_view = *view.image_view;
            }
            image_size = vk::Extent2D{image.info.size.width, image.info.size.height};
            runtime.Transit(&image, vk::ImageLayout::eShaderReadOnlyOptimal,
                            vk::PipelineStageFlagBits2::eFragmentShader,
                            vk::AccessFlagBits2::eShaderRead);
            runtime.FlushBarriers();
        }
    }
    // port: with an aspect ratio patch the engine draws its picture in a centered rect of the
    // image. The frame is sized so that rect fills the window (SetExpectedGameSize), FSR and the
    // post pass work on the whole image as before, and Present shows only the picture.
    if (image_size.width > 0 && image_size.height > 0) {
        const int aspect = std::clamp(PortSettings::Get().startup_aspect, 0,
                                      int(PortGraphics::AspectValues.size()) - 1);
        const auto rect = PortGraphics::PictureRect(int(image_size.width), int(image_size.height),
                                                    aspect ? PortGraphics::AspectValues[aspect] : 0.0f);
        const float w = float(image_size.width), h = float(image_size.height);
        picture = {float(rect.x) / w, float(rect.y) / h, float(rect.w) / w, float(rect.h) / h};
        expected_ratio = float(rect.w) / float(rect.h);
    } else {
        expected_ratio = 16.0f / 9.0f;
    }

    // port: FSR 1, RCAS and its strength come from the in-game menu, every frame.
    const auto& graphics = PortSettings::Get();
    fsr_settings.enable = graphics.fsr1;
    fsr_settings.use_rcas = graphics.rcas;
    fsr_settings.rcas_attenuation = PortGraphics::RcasAttenuation(graphics.rcas_strength);
    // The menu shows the picture's size in the game's image and on screen.
    PortSettings::Get().image_width = int(std::lround(image_size.width * picture[2]));
    PortSettings::Get().image_height = int(std::lround(image_size.height * picture[3]));
    PortSettings::Get().window_width = int(std::lround(frame->width * picture[2]));
    PortSettings::Get().window_height = int(std::lround(frame->height * picture[3]));
    PortSettings::Get().rcas_applied =
        fsr_settings.use_rcas &&
        PortGraphics::FsrPassRuns(fsr_settings.enable, true, int(image_size.width), int(image_size.height),
                                  int(frame->width), int(frame->height));
    if (image_view) {
        image_view = fsr_pass.Render(cmdbuf, image_view, image_size, {frame->width, frame->height},
                                     fsr_settings, frame->is_hdr);

        // Vulkan has no sRGB variant of the 10-bit format, so an A2R10G10B10Srgb buffer reaches
        // the post process pass still sRGB encoded and has to be decoded there instead.
        pp_settings.srgb_input =
            attribute.attrib.pixel_format == Libraries::VideoOut::PixelFormat::A2R10G10B10Srgb;
        // port: the 2008 look in play only; the game's menus (and the pause menu) keep their own
        // colours. It fades in and out over a few frames.
        if (look_beta2008) {
            static float mix = 0.0f;
            mix += ((PortPointer::MenusUp() ? 0.0f : 1.0f) - mix) * 0.12f;
            // Fitted to the April 2008 demo's frames against the game's: brighter, a touch more
            // contrast, warmer, the sky an overcast white, hazy highlights (b60).
            pp_settings.saturation = 1.0f;
            pp_settings.contrast = 1.0f + 0.08f * mix;
            pp_settings.lift = 0.06f * mix;
            pp_settings.warmth = 0.04f * mix;
            pp_settings.sky = mix;
            pp_settings.exposure = 1.0f + 0.08f * mix;
            pp_settings.haze = 0.35f * mix;
        }
        if (light_beta2008) {
            // The game's second day profile (b63's trial) under the grade of the April 2008
            // demo. b67-b69 darkened it by exposure (white fell to 0.77: "all quite grey" in
            // the game), b70 by a steep tone curve with more colour ("all too bright": the mid
            // tones were darker than the demo's and the bright parts far brighter). b71 is
            // fitted, not judged by eye: the brightness of 82 daytime frames of the demo
            // (street and roof, the HUD masked) against six frames of the game with their
            // grades undone, tenth by tenth. The demo is flat: the mid tones a little lighter
            // than b70's, the bright parts held down (its sky is 0.76, the game's 0.92), only
            // paint and flashes near white; its colours as strong as the game's, a touch warmer
            // in the dark. The fit is within 0.02 from the 5th to the 98th hundredth.
            static float dim = 0.0f;
            dim += ((PortPointer::MenusUp() ? 0.0f : 1.0f) - dim) * 0.12f;
            pp_settings.exposure = 1.0f - 0.225f * dim;
            pp_settings.contrast = 1.0f;
            pp_settings.tone = 1.0f - 0.127f * dim;
            pp_settings.peak = 0.12f * dim; // white to 0.92
            pp_settings.saturation = 1.0f - 0.05f * dim;
            pp_settings.tint = 0.02f * dim;
            pp_settings.warmth = 0.0f;
            pp_settings.lift = 0.0f;
            pp_settings.haze = 0.0f;
        }
        if (bloom_beta2008) {  // in play only, as the look
            static float glow = 0.0f;
            glow += ((PortPointer::MenusUp() ? 0.0f : 1.0f) - glow) * 0.12f;
            pp_settings.bloom = glow < 0.01f ? 0.0f : 0.45f * glow; // (0.9 in b63-b67: dark things on a bright ground faded into it)
        }
        if (look_remaster) {
            // Worked out on a frame of the game as it is (a street in daylight) and approved on
            // a picture of it: an S of 0.38 with the blacks a little deeper, the shadows cooler
            // and the lights warmer, a vibrance of 1.3, a glow, the fine detail raised, the
            // corners down by an eighth. In play only, as the 2008 look: the menus keep theirs.
            static float mix = 0.0f;
            mix += ((PortPointer::MenusUp() ? 0.0f : 1.0f) - mix) * 0.12f;
            pp_settings.curve = 0.38f * mix;
            pp_settings.split = mix;
            pp_settings.saturation = 1.0f + 0.30f * mix;
            pp_settings.bloom = mix < 0.01f ? 0.0f : 0.32f * mix;
            pp_settings.sharp = 0.5f * mix;
            pp_settings.vignette = 0.44f * mix;
        }
        if (look_alpha) {
            // The footage is a golden evening. The mod's script says what hour the game has
            // (game/p1/console.cpp, THEORDER_BETA with t: the game's own clock runs; with e the
            // script keeps an hour). By day, 8.0 to 15.0, the grade makes the evening by itself.
            // The lower the sun, the more of the evening is the light's own and the darker the
            // picture: from 15.0 to 18.0 the grade is laid on thinner and the middle tones are
            // raised by a tone curve (b87: "the alpha picture is too dark"; the grade's deep
            // blacks over an evening light fell far below the footage's brightness), and so it
            // stays through the night, until the morning takes it back from 6.0 to 8.0. Without
            // an hour (the script is off) the grade is the day's.
            static float mix = 0.0f, evening = 0.0f;
            mix += ((PortPointer::MenusUp() ? 0.0f : 1.0f) - mix) * 0.12f;
            const float hour = PortPointer::GameValue(1); // THEORDER_VALUE_HOUR
            float late = 1.0f;
            if (hour < 0.0f || (hour >= 8.0f && hour <= 15.0f)) {
                late = 0.0f;
            } else if (hour > 15.0f && hour < 18.0f) {
                late = (hour - 15.0f) / 3.0f;
            } else if (hour >= 6.0f && hour < 8.0f) {
                late = (8.0f - hour) / 2.0f;
            }
            evening += (late - evening) * 0.04f;
            pp_settings.alpha = mix * (1.0f - 0.40f * evening);
            pp_settings.tone = 1.0f - 0.24f * mix * evening;
            pp_settings.bloom = mix < 0.01f ? 0.0f : 0.5f * mix;
        }
        if (menus_alpha) {
            static float menu = 0.0f;
            menu += ((PortPointer::MenusUp() ? 1.0f : 0.0f) - menu) * 0.15f;
            pp_settings.menu_alpha = menu < 0.002f ? 0.0f : menu;
        }
        if (menus_beta2008) {
            static float menu = 0.0f, seed = 0.0f;
            menu += ((PortPointer::MenusUp() ? 1.0f : 0.0f) - menu) * 0.15f;
            if (menu < 0.002f) menu = 0.0f;
            seed = seed > 997.0f ? 0.0f : seed + 1.0f;
            pp_settings.menu = menu;
            pp_settings.seed = seed;
        }
        // port: photo mode's looks (port_photo.cpp): one of them in place of the mods' own while
        // it is on (0: the mods' own, as without it). Each starts from a plain picture.
        if (const int photo = PortPhoto::Filter(); photo > 0) {
            auto& ps = pp_settings;
            ps.saturation = 1.0f, ps.contrast = 1.0f, ps.lift = 0.0f, ps.warmth = 0.0f, ps.sky = 0.0f;
            ps.exposure = 1.0f, ps.haze = 0.0f, ps.bloom = 0.0f, ps.tone = 1.0f, ps.peak = 0.0f, ps.tint = 0.0f;
            ps.curve = 0.0f, ps.split = 0.0f, ps.sharp = 0.0f, ps.vignette = 0.0f, ps.alpha = 0.0f;
            switch (photo) {
            case 1: // the alpha mod's golden evening, by day
                ps.alpha = 1.0f, ps.bloom = 0.5f;
                break;
            case 2: // the remaster mod's
                ps.curve = 0.38f, ps.split = 1.0f, ps.saturation = 1.3f, ps.bloom = 0.32f, ps.sharp = 0.5f, ps.vignette = 0.44f;
                break;
            case 3: // the 2008 demo's overcast day
                ps.contrast = 1.08f, ps.lift = 0.06f, ps.warmth = 0.04f, ps.sky = 1.0f, ps.exposure = 1.08f, ps.haze = 0.35f;
                ps.bloom = 0.45f;
                break;
            case 4: // black and white
                ps.saturation = 0.0f, ps.curve = 0.45f, ps.sharp = 0.4f, ps.vignette = 0.35f;
                break;
            case 5: // noir: black and white, hard, the corners deep
                ps.saturation = 0.0f, ps.curve = 0.6f, ps.contrast = 1.1f, ps.exposure = 1.08f, ps.tone = 0.88f;
                ps.sharp = 0.5f, ps.vignette = 0.6f;
                break;
            case 6: // film: faded, warm, a soft glow
                ps.saturation = 0.8f, ps.lift = 0.12f, ps.warmth = 0.06f, ps.curve = 0.2f, ps.tint = 0.04f;
                ps.vignette = 0.5f, ps.bloom = 0.25f;
                break;
            default:
                break;
            }
        }
        pp_pass.Render(cmdbuf, image_view, image_size, *frame, pp_settings);
    }
    if (frame_dump) {
        // The presented image as the swapchain blit reads it (General after the pass).
        const vk::MemoryBarrier2 done{.srcStageMask = vk::PipelineStageFlagBits2::eAllCommands,
                                      .srcAccessMask = vk::AccessFlagBits2::eMemoryWrite,
                                      .dstStageMask = vk::PipelineStageFlagBits2::eTransfer,
                                      .dstAccessMask = vk::AccessFlagBits2::eTransferRead};
        cmdbuf.pipelineBarrier2({.memoryBarrierCount = 1, .pMemoryBarriers = &done});
        DumpRaw(instance, draw_scheduler, cmdbuf, frame->image, vk::ImageLayout::eGeneral,
                frame->width, frame->height, "output", frame_dump_index);
        std::printf("Frame dump %d at flip %llu\n", frame_dump_index,
                    static_cast<unsigned long long>(PortStats::flips.load()));
        ++frame_dump_index;
    }

    // Flush frame creation commands.
    frame->ready_semaphore = draw_scheduler.GetWorkSemaphore()->Handle();
    frame->ready_tick = draw_scheduler.CurrentTick();
    SubmitInfo info{};
    draw_scheduler.Flush(info);

    // port: the GPU command thread runs at most THEORDER_FRAMES_AHEAD (default 1) guest frames
    // ahead of the GPU: it waits here for the frame that many flips back. When the GPU is the
    // bottleneck it finishes frames at an even rate; without this bound the command thread ran
    // ahead and then blocked wherever a resource ran out, so flips (and the guest's frame
    // timing) came in bursts: 12.5/25 ms alternation at 80 FPS. 0 turns it off.
    // The in-game menu changes it live (PortSettings::frames_queued; THEORDER_FRAMES_AHEAD at start).
    const u32 frames_ahead = u32(std::max(0, PortSettings::Get().frames_queued.load()));
    if (!frames_ahead) {
        recent_frame_ticks.clear();
    } else {
        recent_frame_ticks.push_back(frame->ready_tick);
        while (recent_frame_ticks.size() > frames_ahead) {
            const u64 tick = recent_frame_ticks.front();
            recent_frame_ticks.pop_front();
            if (recent_frame_ticks.size() == frames_ahead) {
                draw_scheduler.Wait(tick);
            }
        }
    }
    return frame;
}

Frame* Presenter::PrepareBlankFrame(bool present_thread) {
    // Request a free presentation frame.
    Frame* frame = GetRenderFrame();

    auto& scheduler = present_thread ? present_scheduler : draw_scheduler;
    if (!present_thread) {
        rasterizer->DrainDrawPipe(); // as in PrepareFrame
    }
    scheduler.EndRendering();

    const auto cmdbuf = scheduler.CommandBuffer();

    constexpr vk::ImageSubresourceRange simple_subresource = {
        .aspectMask = vk::ImageAspectFlagBits::eColor,
        .levelCount = 1,
        .layerCount = 1,
    };
    const auto pre_barrier = vk::ImageMemoryBarrier2{
        .srcStageMask = vk::PipelineStageFlagBits2::eColorAttachmentOutput,
        .srcAccessMask = vk::AccessFlagBits2::eColorAttachmentRead,
        .dstStageMask = vk::PipelineStageFlagBits2::eColorAttachmentOutput,
        .dstAccessMask = vk::AccessFlagBits2::eColorAttachmentWrite,
        .oldLayout = vk::ImageLayout::eUndefined,
        .newLayout = vk::ImageLayout::eColorAttachmentOptimal,
        .image = frame->image,
        .subresourceRange = simple_subresource,
    };

    const auto post_barrier = vk::ImageMemoryBarrier2{
        .srcStageMask = vk::PipelineStageFlagBits2::eColorAttachmentOutput,
        .srcAccessMask = vk::AccessFlagBits2::eColorAttachmentWrite,
        .dstStageMask = vk::PipelineStageFlagBits2::eFragmentShader,
        .dstAccessMask = vk::AccessFlagBits2::eShaderRead,
        .oldLayout = vk::ImageLayout::eColorAttachmentOptimal,
        .newLayout = vk::ImageLayout::eGeneral,
        .image = frame->image,
        .subresourceRange = simple_subresource,
    };

    const vk::RenderingAttachmentInfo attachment = {
        .imageView = frame->image_view,
        .imageLayout = vk::ImageLayout::eColorAttachmentOptimal,
        .loadOp = vk::AttachmentLoadOp::eClear,
        .storeOp = vk::AttachmentStoreOp::eStore,
    };
    const vk::RenderingInfo rendering_info = {
        .renderArea =
            {
                .extent = {frame->width, frame->height},
            },
        .layerCount = 1,
        .colorAttachmentCount = 1u,
        .pColorAttachments = &attachment,
    };

    cmdbuf.pipelineBarrier2(vk::DependencyInfo{
        .imageMemoryBarrierCount = 1,
        .pImageMemoryBarriers = &pre_barrier,
    });

    cmdbuf.beginRendering(rendering_info);
    cmdbuf.endRendering();

    cmdbuf.pipelineBarrier2(vk::DependencyInfo{
        .imageMemoryBarrierCount = 1,
        .pImageMemoryBarriers = &post_barrier,
    });

    // Flush frame creation commands.
    frame->ready_semaphore = scheduler.GetWorkSemaphore()->Handle();
    frame->ready_tick = scheduler.CurrentTick();
    SubmitInfo info{};
    scheduler.Flush(info);
    return frame;
}

void Presenter::PresentLoadingFrame() {
    if (window.GetWidth() == 0 || window.GetHeight() == 0) {
        return;
    }
    swapchain.UpdateVsync();
    if (window.GetWidth() != swapchain.GetWidth() || window.GetHeight() != swapchain.GetHeight()) {
        swapchain.Recreate(window.GetWidth(), window.GetHeight());
    }
    if (!swapchain.AcquireNextImage()) {
        return;
    }
    const vk::Image image = swapchain.Image();
    const vk::Extent2D extent = swapchain.GetExtent();
    const auto cmdbuf = present_scheduler.CommandBuffer();
    const vk::ImageSubresourceRange range{
        .aspectMask = vk::ImageAspectFlagBits::eColor,
        .levelCount = 1,
        .layerCount = VK_REMAINING_ARRAY_LAYERS,
    };
    const auto barrier = [&](vk::ImageLayout from, vk::ImageLayout to, vk::AccessFlags src,
                             vk::AccessFlags dst) {
        cmdbuf.pipelineBarrier(vk::PipelineStageFlagBits::eAllCommands,
                               vk::PipelineStageFlagBits::eAllCommands, {}, {}, {},
                               vk::ImageMemoryBarrier{
                                   .srcAccessMask = src,
                                   .dstAccessMask = dst,
                                   .oldLayout = from,
                                   .newLayout = to,
                                   .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
                                   .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
                                   .image = image,
                                   .subresourceRange = range,
                               });
    };
    barrier(vk::ImageLayout::eUndefined, vk::ImageLayout::eTransferDstOptimal, {},
            vk::AccessFlagBits::eTransferWrite);
    cmdbuf.clearColorImage(image, vk::ImageLayout::eTransferDstOptimal,
                           vk::ClearColorValue{std::array<float, 4>{0.0f, 0.0f, 0.0f, 1.0f}},
                           range);
    barrier(vk::ImageLayout::eTransferDstOptimal, vk::ImageLayout::eColorAttachmentOptimal,
            vk::AccessFlagBits::eTransferWrite, vk::AccessFlagBits::eColorAttachmentWrite);
    PortOverlay::Render(cmdbuf, swapchain.ImageView(), extent);
    barrier(vk::ImageLayout::eColorAttachmentOptimal, vk::ImageLayout::ePresentSrcKHR,
            vk::AccessFlagBits::eColorAttachmentWrite, {});
    SubmitInfo info{};
    info.AddWait(swapchain.GetImageAcquiredSemaphore());
    info.AddSignal(swapchain.GetPresentReadySemaphore());
    present_scheduler.Flush(info);
    {
        std::scoped_lock submit_lock{Scheduler::submit_mutex};
        swapchain.Present();
    }
    // A few frames a second during start-up: waiting keeps semaphores and the swapchain simple.
    present_scheduler.Finish();
}

void Presenter::Present(Frame* frame, bool is_reusing_frame, bool is_game_frame) {
    // Free the frame for reuse
    const auto free_frame = [&] {
        if (!is_reusing_frame) {
            last_submit_frame = frame;
            std::scoped_lock fl{free_mutex};
            free_queue.push(frame);
            free_cv.notify_one();
        }
    };

    // port: a minimized window has no pixels on Windows (0x0); keep the swapchain and skip
    // presenting until the window is restored.
    if (window.GetWidth() == 0 || window.GetHeight() == 0) {
        free_frame();
        return;
    }

    // Recreate the swapchain if the window was resized.
    swapchain.UpdateVsync();
    if (window.GetWidth() != swapchain.GetWidth() || window.GetHeight() != swapchain.GetHeight()) {
        swapchain.Recreate(window.GetWidth(), window.GetHeight());
    }

    if (!swapchain.AcquireNextImage()) {
        swapchain.Recreate(window.GetWidth(), window.GetHeight());
        if (!swapchain.AcquireNextImage()) {
            // User resizes the window too fast and GPU can't keep up. Skip this frame.
            LOG_WARNING(Render_Vulkan, "Skipping frame!");
            free_frame();
            return;
        }
    }

    // Reset fence for queue submission. Do it here instead of GetRenderFrame() because we may
    // skip frame because of slow swapchain recreation. If a frame skip occurs, we skip signal
    // the frame's present fence and future GetRenderFrame() call will hang waiting for this frame.
    const auto reset_result = instance.GetDevice().resetFences(frame->present_done);
    ASSERT_MSG(reset_result == vk::Result::eSuccess,
               "Unexpected error resetting present done fence: {}", vk::to_string(reset_result));

    // port: the game frame is blitted (letterboxed) straight into the swapchain image.
    const vk::Image swapchain_image = swapchain.Image();
    auto& scheduler = present_scheduler;
    const auto cmdbuf = scheduler.CommandBuffer();

    if (EmulatorSettings.IsVkHostMarkersEnabled()) {
        cmdbuf.beginDebugUtilsLabelEXT(vk::DebugUtilsLabelEXT{
            .pLabelName = "Present",
        });
    }

    {
        const vk::Extent2D extent = swapchain.GetExtent();
        SetExpectedGameSize(s32(extent.width), s32(extent.height));
        const vk::ImageSubresourceRange color_range{
            .aspectMask = vk::ImageAspectFlagBits::eColor,
            .baseMipLevel = 0,
            .levelCount = 1,
            .baseArrayLayer = 0,
            .layerCount = VK_REMAINING_ARRAY_LAYERS,
        };
        const std::array pre_barriers{
            vk::ImageMemoryBarrier{
                .srcAccessMask = vk::AccessFlagBits::eNone,
                .dstAccessMask = vk::AccessFlagBits::eTransferWrite,
                .oldLayout = vk::ImageLayout::eUndefined,
                .newLayout = vk::ImageLayout::eTransferDstOptimal,
                .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
                .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
                .image = swapchain_image,
                .subresourceRange = color_range,
            },
            vk::ImageMemoryBarrier{
                .srcAccessMask = vk::AccessFlagBits::eColorAttachmentWrite,
                .dstAccessMask = vk::AccessFlagBits::eTransferRead,
                .oldLayout = vk::ImageLayout::eGeneral,
                .newLayout = vk::ImageLayout::eTransferSrcOptimal,
                .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
                .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
                .image = frame->image,
                .subresourceRange = color_range,
            },
        };
        cmdbuf.pipelineBarrier(vk::PipelineStageFlagBits::eAllCommands,
                               vk::PipelineStageFlagBits::eTransfer, vk::DependencyFlagBits::eByRegion,
                               {}, {}, pre_barriers);
        const vk::ClearColorValue black{std::array<float, 4>{0.0f, 0.0f, 0.0f, 1.0f}};
        cmdbuf.clearColorImage(swapchain_image, vk::ImageLayout::eTransferDstOptimal, black, color_range);
        const vk::MemoryBarrier clear_done{
            .srcAccessMask = vk::AccessFlagBits::eTransferWrite,
            .dstAccessMask = vk::AccessFlagBits::eTransferWrite,
        };
        cmdbuf.pipelineBarrier(vk::PipelineStageFlagBits::eTransfer, vk::PipelineStageFlagBits::eTransfer,
                               vk::DependencyFlagBits::eByRegion, clear_done, {}, {});
        const vk::ImageBlit picture_blit = MakeImageBlitPicture(s32(frame->width), s32(frame->height), picture,
                                                                s32(extent.width), s32(extent.height));
        cmdbuf.blitImage(frame->image, vk::ImageLayout::eTransferSrcOptimal, swapchain_image,
                         vk::ImageLayout::eTransferDstOptimal, picture_blit, vk::Filter::eLinear);
        // port: where the picture is in the window, for the mouse in the game's menus.
        PortPointer::SetPicture(picture_blit.dstOffsets[0].x, picture_blit.dstOffsets[0].y,
                                picture_blit.dstOffsets[1].x - picture_blit.dstOffsets[0].x,
                                picture_blit.dstOffsets[1].y - picture_blit.dstOffsets[0].y, picture.data());
        // port: the settings menu / FPS counter over the frame, at display resolution.
        const bool overlay = PortOverlay::Visible();
        const std::array post_barriers{
            vk::ImageMemoryBarrier{
                .srcAccessMask = vk::AccessFlagBits::eTransferWrite,
                .dstAccessMask = overlay ? vk::AccessFlagBits::eColorAttachmentRead |
                                               vk::AccessFlagBits::eColorAttachmentWrite
                                         : vk::AccessFlagBits::eNone,
                .oldLayout = vk::ImageLayout::eTransferDstOptimal,
                .newLayout = overlay ? vk::ImageLayout::eColorAttachmentOptimal
                                     : vk::ImageLayout::ePresentSrcKHR,
                .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
                .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
                .image = swapchain_image,
                .subresourceRange = color_range,
            },
            vk::ImageMemoryBarrier{
                .srcAccessMask = vk::AccessFlagBits::eTransferRead,
                .dstAccessMask = vk::AccessFlagBits::eColorAttachmentWrite,
                .oldLayout = vk::ImageLayout::eTransferSrcOptimal,
                .newLayout = vk::ImageLayout::eGeneral,
                .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
                .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
                .image = frame->image,
                .subresourceRange = color_range,
            },
        };
        cmdbuf.pipelineBarrier(vk::PipelineStageFlagBits::eTransfer,
                               vk::PipelineStageFlagBits::eAllCommands,
                               vk::DependencyFlagBits::eByRegion, {}, {}, post_barriers);
        if (overlay) {
            PortOverlay::Render(cmdbuf, swapchain.ImageView(), extent);
            const vk::ImageMemoryBarrier to_present{
                .srcAccessMask = vk::AccessFlagBits::eColorAttachmentWrite,
                .dstAccessMask = vk::AccessFlagBits::eNone,
                .oldLayout = vk::ImageLayout::eColorAttachmentOptimal,
                .newLayout = vk::ImageLayout::ePresentSrcKHR,
                .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
                .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
                .image = swapchain_image,
                .subresourceRange = color_range,
            };
            cmdbuf.pipelineBarrier(vk::PipelineStageFlagBits::eColorAttachmentOutput,
                                   vk::PipelineStageFlagBits::eBottomOfPipe,
                                   vk::DependencyFlagBits::eByRegion, {}, {}, to_present);
        }
    }
    if (EmulatorSettings.IsVkHostMarkersEnabled()) {
        cmdbuf.endDebugUtilsLabelEXT();
    }

    // Flush vulkan commands.

    SubmitInfo info{};
    info.AddWait(swapchain.GetImageAcquiredSemaphore());
    info.AddWait(frame->ready_semaphore, frame->ready_tick);
    info.AddSignal(swapchain.GetPresentReadySemaphore());
    info.AddSignal(frame->present_done);
    scheduler.Flush(info);

    // Present to swapchain.
    {
        std::scoped_lock submit_lock{Scheduler::submit_mutex};
        if (!swapchain.Present() && window.GetWidth() != 0 && window.GetHeight() != 0) {
            swapchain.Recreate(window.GetWidth(), window.GetHeight());
        }
    }

    free_frame();
    if (!is_reusing_frame && is_game_frame) {
        DebugState.IncFlipFrameNum();
    }
}

Frame* Presenter::GetRenderFrame() {
    // Wait for free presentation frames
    Frame* frame;
    {
        std::unique_lock lock{free_mutex};
        free_cv.wait(lock, [this] { return !free_queue.empty(); });
        LOG_DEBUG(Render_Vulkan, "Got render frame, remaining {}", free_queue.size() - 1);

        // Take the frame from the queue
        frame = free_queue.front();
        free_queue.pop();
    }

    const vk::Device device = instance.GetDevice();
    vk::Result result{};

    const auto wait = [&]() {
        result = device.waitForFences(frame->present_done, false, std::numeric_limits<u64>::max());
        return result;
    };

    // Wait for the presentation to be finished so all frame resources are free
    while (wait() != vk::Result::eSuccess) {
        ASSERT_MSG(result != vk::Result::eErrorDeviceLost,
                   "Device lost during waiting for a frame");
        // Retry if the waiting times out
        if (result == vk::Result::eTimeout) {
            continue;
        }
    }

    if (frame->width != expected_frame_width || frame->height != expected_frame_height ||
        frame->is_hdr != swapchain.GetHDR()) {
        RecreateFrame(frame, expected_frame_width, expected_frame_height);
    }

    return frame;
}

void Presenter::SetExpectedGameSize(s32 width, s32 height) {
    if (width <= 0 || height <= 0) {
        return; // no surface (minimized window): keep the last frame size
    }
    const float ratio = (float)width / (float)height;

    // The picture fitted to the window; the frame is the whole image at that scale.
    float fit_width = float(width), fit_height = float(height);
    if (ratio > expected_ratio) {
        fit_width = height * expected_ratio;
    } else {
        fit_height = width / expected_ratio;
    }
    expected_frame_width = static_cast<u32>(std::max(1L, std::lround(fit_width / picture[2])));
    expected_frame_height = static_cast<u32>(std::max(1L, std::lround(fit_height / picture[3])));
}

} // namespace Vulkan
