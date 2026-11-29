// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE: the Lua console (console.cpp).
#pragma once

namespace Native {
/// Every frame of protomain (menu_mouse.cpp), on the thread that runs the game's Lua.
void ConsoleFrame();
/// The 2008 beta mod's camera (THEORDER_BETA), every frame of the in-game HUD screen.
void BetaFrame(const char* screen);
/// The chase camera's settings (console.cpp): every distance times `reach`, every pitch the camera
/// comes back to `pitch_degrees` more; 1 and 0 put the game's back.
void CameraSettings(float reach, float pitch_degrees);
} // namespace Native
