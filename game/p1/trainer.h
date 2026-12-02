// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE: the trainer (trainer.cpp).
#pragma once

namespace Native {
/// Every frame of protomain (menu_mouse.cpp), with the screen on top of its screen stack.
void TrainerFrame(void* movie, const char* screen);
/// The trainer's screen shows the port's mods (the main menu's Mods) or the trainer (options_menu.cpp).
void ModsView(bool on);
} // namespace Native
