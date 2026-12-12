// SPDX-License-Identifier: GPL-2.0-or-later
#include "video_core/renderer_vulkan/vk_city_rays.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <unordered_set>
#include <vector>
#include <vk_mem_alloc.h>
#include "../../../../engine/src/p3d.h"
#include "video_core/renderer_vulkan/vk_instance.h"
#include "video_core/renderer_vulkan/vk_scheduler.h"

namespace Vulkan {
namespace {
struct Buffer {
    VmaAllocator allocator{};
    VmaAllocation allocation{};
    VkBuffer handle{};
    VkDeviceAddress address{};

    ~Buffer() {
        if (handle) vmaDestroyBuffer(allocator, handle, allocation);
    }

    bool Create(const Instance& instance, VkDeviceSize bytes, VkBufferUsageFlags usage,
                const void* src = nullptr) {
        allocator = instance.GetAllocator();
        VkBufferCreateInfo info{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
        info.size = bytes;
        info.usage = usage | VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT;
        VmaAllocationCreateInfo alloc{};
        alloc.usage = VMA_MEMORY_USAGE_AUTO_PREFER_DEVICE;
        if (src) {
            alloc.flags = VMA_ALLOCATION_CREATE_HOST_ACCESS_SEQUENTIAL_WRITE_BIT |
                          VMA_ALLOCATION_CREATE_MAPPED_BIT;
        }
        VmaAllocationInfo result{};
        if (vmaCreateBuffer(allocator, &info, &alloc, &handle, &allocation, &result) != VK_SUCCESS)
            return false;
        if (src) {
            std::memcpy(result.pMappedData, src, bytes);
            if (vmaFlushAllocation(allocator, allocation, 0, bytes) != VK_SUCCESS) return false;
        }
        address = instance.GetDevice().getBufferAddress({.buffer = handle});
        return address != 0;
    }
};

struct Acceleration {
    Buffer storage;
    vk::UniqueAccelerationStructureKHR object;
    VkAccelerationStructureGeometryKHR geom{VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_KHR};
    VkAccelerationStructureBuildGeometryInfoKHR info{
        VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_GEOMETRY_INFO_KHR};
    VkAccelerationStructureBuildRangeInfoKHR range{};
    VkDeviceSize scratch{};

    bool Allocate(const Instance& instance, VkAccelerationStructureTypeKHR type, u32 count) {
        const auto device = instance.GetDevice();
        info.type = type;
        info.mode = VK_BUILD_ACCELERATION_STRUCTURE_MODE_BUILD_KHR;
        info.flags = VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_TRACE_BIT_KHR;
        info.geometryCount = 1;
        info.pGeometries = &geom;
        range.primitiveCount = count;
        VkAccelerationStructureBuildSizesInfoKHR sizes{
            VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_SIZES_INFO_KHR};
        VULKAN_HPP_DEFAULT_DISPATCHER.vkGetAccelerationStructureBuildSizesKHR(
            device, VK_ACCELERATION_STRUCTURE_BUILD_TYPE_DEVICE_KHR, &info, &count, &sizes);
        scratch = sizes.buildScratchSize;
        if (!storage.Create(instance, sizes.accelerationStructureSize,
                            VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_STORAGE_BIT_KHR))
            return false;
        auto created = device.createAccelerationStructureKHRUnique(
            {.buffer = storage.handle,
             .size = sizes.accelerationStructureSize,
             .type = static_cast<vk::AccelerationStructureTypeKHR>(type)});
        if (created.result != vk::Result::eSuccess) return false;
        object = std::move(created.value);
        info.dstAccelerationStructure = *object;
        return true;
    }

    void Record(vk::CommandBuffer cmd, VkDeviceAddress addr) {
        info.scratchData.deviceAddress = addr;
        const auto* ranges = &range;
        VULKAN_HPP_DEFAULT_DISPATCHER.vkCmdBuildAccelerationStructuresKHR(cmd, 1, &info, &ranges);
    }
};

struct Upload {
    Buffer vertices;
};

constexpr u32 MaxTriangles = 32768;
using Point = std::array<float, 3>;
using Normal = std::array<float, 4>;
bool LoadCity(std::vector<Point>& points, std::vector<Normal>& normals) {
    const char* root = std::getenv("THEORDER_GAME_DIR");
    if (!root || !*root) return false;
    const auto dir = std::filesystem::u8path(root);
    const auto file = dir / "p1/art/locations/manhattan/midgeo.p3d.rz";
    std::error_code ec;
    if (!std::filesystem::is_regular_file(file, ec)) return false;
    p3d::File city;
    std::string error;
    if (!p3d::Load(file, city, error)) {
        std::printf("Alpha RT: %s\n", error.c_str());
        return false;
    }
    std::vector<p3d::Mesh> meshes;
    std::vector<p3d::Shader> shaders;
    p3d::ReadMeshes(city, meshes);
    p3d::ReadShaders(city, shaders);
    std::unordered_set<std::string> skip;
    for (const auto& s : shaders) {
        auto type = p3d::SurfaceOf(s.effect);
        if (type == p3d::Surface::Skip || type == p3d::Surface::Decal || p3d::IsGlass(s.effect))
            skip.insert(s.name);
    }
    for (const auto& mesh : meshes) {
        for (const auto& part : mesh.parts) {
            if (skip.contains(part.shader)) continue;
            const auto& idx = part.indices;
            const auto& verts = part.vertices;
            for (size_t i = 0; i + 2 < idx.size(); i += 3) {
                if (std::max({idx[i], idx[i + 1], idx[i + 2]}) >= verts.size()) continue;
                const auto* a = verts[idx[i]].position;
                const auto* b = verts[idx[i + 1]].position;
                const auto* c = verts[idx[i + 2]].position;
                const Point u{b[0] - a[0], b[1] - a[1], b[2] - a[2]};
                const Point v{c[0] - a[0], c[1] - a[1], c[2] - a[2]};
                Normal n{u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2],
                         u[0] * v[1] - u[1] * v[0], 0};
                const float length = std::sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2]);
                if (!std::isfinite(length) || length < .001f) continue;
                for (int j = 0; j < 3; ++j)
                    n[j] /= length;
                for (const float* p : {a, b, c})
                    points.push_back({p[0], p[1], p[2]});
                normals.push_back(n);
            }
        }
    }
    return !normals.empty();
}
} // namespace

struct CityRays::Data {
    const Instance& instance;
    Acceleration bottom, actor, top;
    Buffer normals, pose, instances, scratch;
    VkDeviceAddress aligned{};
    struct Part {
        std::array<float, 16> world;
        size_t begin, end;
        float radius2;
    };
    std::vector<Point> triangles, candidates;
    std::vector<Part> parts;
    std::array<float, 16> actor_world{};
    Normal bounds{}, sun{};
    bool dynamic{}, had_actor{}, logged{};
    std::unique_ptr<Upload> upload;
};

CityRays::CityRays(const Instance& instance) : data(new Data{instance}) {}
CityRays::~CityRays() = default;
const vk::AccelerationStructureKHR& CityRays::Scene() const { return *data->top.object; }
vk::Buffer CityRays::Normals() const { return data->normals.handle; }

bool CityRays::Prepare(bool shadows) {
    auto& d = *data;
    const auto& gpu = d.instance;
    std::vector<Point> vertices;
    std::vector<Normal> normals;
    if (!LoadCity(vertices, normals)) return false;
    const auto props = gpu.GetPhysicalDevice()
                           .getProperties2<vk::PhysicalDeviceProperties2,
                                           vk::PhysicalDeviceAccelerationStructurePropertiesKHR>();
    const auto& limits = props.get<vk::PhysicalDeviceAccelerationStructurePropertiesKHR>();
    if (normals.size() > limits.maxPrimitiveCount ||
        normals.size() * sizeof(Normal) > props.get().properties.limits.maxStorageBufferRange)
        return false;
    auto& up = *(d.upload = std::make_unique<Upload>());
    constexpr auto input = VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_BUILD_INPUT_READ_ONLY_BIT_KHR;
    if (!up.vertices.Create(gpu, vertices.size() * sizeof(Point), input, vertices.data()) ||
        !d.normals.Create(gpu, normals.size() * sizeof(Normal), VK_BUFFER_USAGE_STORAGE_BUFFER_BIT,
                          normals.data()))
        return false;
    auto& geom = d.bottom.geom;
    geom.geometryType = VK_GEOMETRY_TYPE_TRIANGLES_KHR;
    geom.flags = VK_GEOMETRY_OPAQUE_BIT_KHR;
    auto& mesh = geom.geometry.triangles;
    mesh.sType = VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_TRIANGLES_DATA_KHR;
    mesh.vertexFormat = VK_FORMAT_R32G32B32_SFLOAT;
    mesh.vertexData.deviceAddress = up.vertices.address;
    mesh.vertexStride = sizeof(Point);
    mesh.maxVertex = u32(vertices.size() - 1);
    mesh.indexType = VK_INDEX_TYPE_NONE_KHR;
    if (!d.bottom.Allocate(gpu, VK_ACCELERATION_STRUCTURE_TYPE_BOTTOM_LEVEL_KHR,
                           u32(normals.size())))
        return false;
    // The guest already skinned Alex. Keep his animated triangles separate
    // from the immutable city, which also supplies normals for bounce rays.
    std::array<VkAccelerationStructureInstanceKHR, 2> objects{};
    auto& city = objects[0];
    for (int i = 0; i < 3; ++i)
        city.transform.matrix[i][i] = 1.f;
    city.mask = 1;
    auto reference = [&](const Acceleration& accel) {
        return gpu.GetDevice().getAccelerationStructureAddressKHR(
            {.accelerationStructure = *accel.object});
    };
    city.accelerationStructureReference = reference(d.bottom);
    if (!city.accelerationStructureReference) return false;
    if (shadows && limits.maxInstanceCount >= 2 && limits.maxPrimitiveCount >= MaxTriangles &&
        d.pose.Create(gpu, MaxTriangles * 3 * sizeof(Point),
                      input | VK_BUFFER_USAGE_TRANSFER_DST_BIT)) {
        auto& dynamic = d.actor.geom;
        dynamic = geom;
        dynamic.geometry.triangles.vertexData.deviceAddress = d.pose.address;
        dynamic.geometry.triangles.maxVertex = MaxTriangles * 3 - 1;
        if (d.actor.Allocate(gpu, VK_ACCELERATION_STRUCTURE_TYPE_BOTTOM_LEVEL_KHR, MaxTriangles)) {
            objects[1] = city;
            objects[1].mask = 2;
            objects[1].accelerationStructureReference = reference(d.actor);
            d.dynamic = objects[1].accelerationStructureReference != 0;
        }
    }
    if (shadows && !d.dynamic) std::puts("Alpha RT: Alex buffer unavailable, static shadows only");
    if (!d.instances.Create(gpu, sizeof(objects), input, objects.data())) return false;
    d.top.geom.geometryType = VK_GEOMETRY_TYPE_INSTANCES_KHR;
    auto& instances = d.top.geom.geometry.instances;
    instances.sType = VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_INSTANCES_DATA_KHR;
    instances.data.deviceAddress = d.instances.address;
    if (!d.top.Allocate(gpu, VK_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL_KHR, d.dynamic ? 2 : 1))
        return false;
    const VkDeviceSize align = limits.minAccelerationStructureScratchOffsetAlignment;
    if (!d.scratch.Create(gpu, std::max({d.top.scratch, d.bottom.scratch, d.actor.scratch}) + align,
                          VK_BUFFER_USAGE_STORAGE_BUFFER_BIT))
        return false;
    d.aligned = (d.scratch.address + align - 1) & ~(align - 1);
    std::printf("Alpha RT: Vulkan ray queries, %zu static Manhattan triangles\n", normals.size());
    return true;
}

bool CityRays::HasActor() const { return data->dynamic; }

void CityRays::BeginFrame() {
    data->triangles.clear();
    data->candidates.clear();
    data->parts.clear();
    data->bounds = {};
}

// Material draws carry a stream of skinned positions, normals and tangents
// (three float4s). Expand the indexed positions while guest memory is valid.
void CityRays::AddAlex(const float* stream, u32 count, const u16* indices, u32 length,
                       const float* world, const float* lighting, bool tagged) {
    auto& d = *data;
    auto& points = tagged ? d.triangles : d.candidates;
    if (!d.dynamic || !length || length % 3 || points.size() + length > MaxTriangles * 3) return;
    if (tagged && lighting) {
        // The 448-byte character constants include the sun's world direction
        // and the shadow texture dimensions. Reject unrelated layouts.
        const float x = -lighting[84], y = -lighting[85], z = -lighting[86];
        if (lighting[36] >= 1024 && lighting[36] == lighting[37] &&
            std::abs(lighting[36] * lighting[38] - 1.f) < .001f &&
            std::abs(x * x + y * y + z * z - 1.f) < .005f && y > .01f)
            d.sun = {x, y, z, 1.f};
    }
    const size_t start = points.size();
    Normal bounds = tagged ? d.bounds : Normal{};
    float radius = bounds[3];
    for (u32 i = 0; i < length; ++i) {
        if (indices[i] >= count) {
            points.resize(start);
            return;
        }
        const float* v = stream + 12 * indices[i];
        Point p;
        for (u32 j = 0; j < 3; ++j)
            p[j] = world[j] * v[0] + world[j + 4] * v[1] + world[j + 8] * v[2] + world[j + 12];
        if ((!tagged || !start) && !i) bounds = {world[12], world[13], world[14], 0.f};
        const float x = p[0] - bounds[0], y = p[1] - bounds[1], z = p[2] - bounds[2];
        const float r2 = x * x + y * y + z * z;
        if (!(r2 < 400.f) || v[3] != 1.f) {
            points.resize(start);
            return;
        }
        radius = std::max(radius, r2);
        points.push_back(p);
    }
    if (tagged) {
        if (!start) std::copy_n(world, 16, d.actor_world.begin());
        d.bounds = bounds;
        d.bounds[3] = radius;
    } else {
        auto& part = d.parts.emplace_back();
        std::copy_n(world, 16, part.world.begin());
        part.begin = start;
        part.end = points.size();
        part.radius2 = radius;
    }
}

std::array<float, 4> CityRays::Sun() const { return data->sun; }
std::array<float, 4> CityRays::ActorBounds() const { return data->bounds; }

void CityRays::Build(vk::CommandBuffer cmd, Scheduler& scheduler) {
    auto& d = *data;
    const bool present = !d.triangles.empty();
    if (!d.upload && !present && !d.had_actor) return;
    constexpr auto build = vk::PipelineStageFlagBits2::eAccelerationStructureBuildKHR;
    constexpr auto read = vk::AccessFlagBits2::eAccelerationStructureReadKHR;
    constexpr auto write = vk::AccessFlagBits2::eAccelerationStructureWriteKHR;
    constexpr auto compute = vk::PipelineStageFlagBits2::eComputeShader;
    constexpr auto copy = vk::PipelineStageFlagBits2::eCopy;
    auto sync = [&](vk::PipelineStageFlags2 from, vk::AccessFlags2 src, vk::PipelineStageFlags2 to,
                    vk::AccessFlags2 dst) {
        vk::MemoryBarrier2 b{
            .srcStageMask = from, .srcAccessMask = src, .dstStageMask = to, .dstAccessMask = dst};
        cmd.pipelineBarrier2({.memoryBarrierCount = 1, .pMemoryBarriers = &b});
    };
    if (d.upload) {
        d.bottom.Record(cmd, d.aligned);
        sync(build, read | write, build, read | write);
        scheduler.DeferOperation([upload = std::move(d.upload)] {});
        std::puts("Alpha RT: city BLAS and TLAS recorded before lighting");
    } else {
        // Previous ray queries and builds must finish before reusing the
        // pose, scratch and AS storage. No host wait or frame readback.
        sync(compute | build, read | write | vk::AccessFlagBits2::eShaderRead, copy | build,
             vk::AccessFlagBits2::eTransferWrite | read | write);
    }
    if (present) {
        for (const auto& part : d.parts) {
            if (part.world != d.actor_world ||
                d.triangles.size() + part.end - part.begin > MaxTriangles * 3)
                continue;
            d.triangles.insert(d.triangles.end(), d.candidates.begin() + part.begin,
                               d.candidates.begin() + part.end);
            d.bounds[3] = std::max(d.bounds[3], part.radius2);
        }
        d.parts.clear();
        const auto* bytes = reinterpret_cast<const u8*>(d.triangles.data());
        const size_t size = d.triangles.size() * sizeof(Point);
        for (size_t offset = 0; offset < size; offset += 65536) {
            VULKAN_HPP_DEFAULT_DISPATCHER.vkCmdUpdateBuffer(
                cmd, d.pose.handle, offset, std::min<size_t>(65536, size - offset), bytes + offset);
        }
        sync(copy, vk::AccessFlagBits2::eTransferWrite, build, vk::AccessFlagBits2::eShaderRead);
        d.actor.range.primitiveCount = u32(d.triangles.size() / 3);
        d.actor.Record(cmd, d.aligned);
        sync(build, read | write, build, read | write);
        if (!d.logged) {
            std::printf("Alpha RT: Alex dynamic BLAS, %u triangles, centre %.2f %.2f %.2f, sun "
                        "%.3f %.3f %.3f\n",
                        d.actor.range.primitiveCount, d.bounds[0], d.bounds[1], d.bounds[2],
                        d.sun[0], d.sun[1], d.sun[2]);
            d.logged = true;
        }
    }
    d.had_actor = present;
    d.top.range.primitiveCount = present ? 2 : 1;
    d.top.Record(cmd, d.aligned);
    sync(build, write, compute, read);
}
} // namespace Vulkan
