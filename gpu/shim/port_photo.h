// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE's photo mode, the port's side (port_photo.cpp; game/p1/trainer.cpp moves the camera).
#pragma once

#include "../theordergpu.h"

namespace PortPhoto {
/// F2 (the window's thread): on, or off.
void Toggle();
/// Turned off by the port (Esc, or the game layer could not).
void Off();
bool Active();
/// The mouse while on (the window's thread): its move in pixels, its wheel in notches.
void Mouse(float dx, float dy, int wheel);
/// The look the presenter lays over the picture while on (0: the mods' own, as without it).
int Filter();
const char* FilterName(int filter);
constexpr int kFilters = 7;
void Take(TheOrderPhoto* out);
void Done(int state);
} // namespace PortPhoto
