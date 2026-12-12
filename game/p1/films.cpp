// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE: the film decoder's block writers (issue: "the game crashes every time, code 3", a
// write fault in the render thread at 0xc16647 as the first story film starts).
//
// The game's films are decoded on its render thread straight into the textures' memory. Three
// of the decoder's block writers are leaf functions that keep what they need across their writes
// under the stack pointer, in the red zone the PS4's calling convention gives a leaf function:
//
//   0xc16300(dest, pitch, coefficients, table)                    a block of 8x8 drawn 16x16
//   0xc15fc0(dest, pitch, coefficients, table) (by way of 0xc162e0)  a block of 8x8
//   0xc16690(dest, pitch, coefficients, table, source, source pitch)  8x8 added to a block of
//                                                                  the frame before
//
// (0xc16300: the place it writes is saved at [rsp-0x70] on entry and the next row's at
// [rsp-0x58], read back after every row's four writes at 0xc16669.) A texture the GPU has read
// is write-protected until the game writes to it again (the port's page tracking), so a row's
// first write to such a page faults; the fault is taken and the write goes on, but Windows lays
// its record of the fault on the thread's own stack, under the stack pointer: over the red zone.
// The row pointer read back is then whatever Windows left there (nothing, in the report: the next
// write went to -12). Windows has no red zone and nowhere else to put a fault's record.
//
// So these three are not let near the texture: each call from the decoder (its only callers,
// 0xc13d3c, 0xc13460, 0xc135ea) goes to a function here that has the game's writer fill a block
// on this function's own stack (never protected, never faulting), reading the frame before from
// a copy made here, and then copies the block's rows to the texture from this function, which
// has calls of its own and so keeps nothing under the stack pointer. The picture is the same,
// byte for byte.

#include <cstdint>
#include <cstring>

#include "game/guest.h"
#include "game/native_registry.h"

namespace {

std::uint64_t g_put_scaled = 0, g_put = 0, g_add = 0;

/// The block's rows to the frame. (Kept out of line: a function that calls has no red zone.)
__attribute__((noinline)) void Rows(std::uint8_t* dest, std::ptrdiff_t pitch, const std::uint8_t* block, int size) {
    for (int y = 0; y < size; ++y) std::memcpy(dest + y * pitch, block + y * size, static_cast<std::size_t>(size));
}

GUEST_ABI void PutScaled(std::uint8_t* dest, std::int32_t pitch, void* coefficients, std::int32_t table) {
    alignas(16) std::uint8_t block[16 * 16];
    Guest::Call<void>(g_put_scaled, static_cast<std::uint8_t*>(block), std::int32_t(16), coefficients, table);
    Rows(dest, pitch, block, 16);
}

GUEST_ABI void Put(std::uint8_t* dest, std::int32_t pitch, void* coefficients, std::int32_t table) {
    alignas(16) std::uint8_t block[8 * 8];
    Guest::Call<void>(g_put, static_cast<std::uint8_t*>(block), std::int32_t(8), coefficients, table);
    Rows(dest, pitch, block, 8);
}

GUEST_ABI void Add(std::uint8_t* dest, std::int32_t pitch, void* coefficients, std::int32_t table,
                   const std::uint8_t* source, std::int32_t source_pitch) {
    alignas(16) std::uint8_t before[8 * 8], block[8 * 8];
    for (int y = 0; y < 8; ++y) std::memcpy(before + 8 * y, source + y * static_cast<std::ptrdiff_t>(source_pitch), 8);
    Guest::Call<void>(g_add, static_cast<std::uint8_t*>(block), std::int32_t(8), coefficients, table,
                      static_cast<const std::uint8_t*>(before), std::int32_t(8));
    Rows(dest, pitch, block, 8);
}

NATIVE_REPLACEMENT({"film decoder: a block drawn at twice its size (its rows kept off the texture's faults)", "films",
                    Native::Kind::CallSite, 0xc13d3c,
                    {0xe8, 0xbf, 0x25, 0x00, 0x00, 0xe9, 0xd6, 0x00, 0x00, 0x00, 0x48, 0x8b},
                    reinterpret_cast<void*>(&PutScaled), &g_put_scaled});
NATIVE_REPLACEMENT({"film decoder: a block (its rows kept off the texture's faults)", "films", Native::Kind::CallSite, 0xc13460,
                    {0xe8, 0x7b, 0x2e, 0x00, 0x00, 0x41, 0x89, 0xdb, 0xe9, 0x13, 0x05, 0x00},
                    reinterpret_cast<void*>(&Put), &g_put});
NATIVE_REPLACEMENT({"film decoder: a block added to the frame before (its rows kept off the texture's faults)", "films",
                    Native::Kind::CallSite, 0xc135ea,
                    {0xe8, 0xa1, 0x30, 0x00, 0x00, 0x45, 0x89, 0xfb, 0xe9, 0x89, 0x03, 0x00},
                    reinterpret_cast<void*>(&Add), &g_add});

} // namespace
