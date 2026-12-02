// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE: the port's mods as a screen of the game's own main menu (page 4, port_mods.cpp).
#pragma once

namespace PortMods {
int Count();
const char* Label(int row);
int Choices(int row);
const char* Choice(int row, int index);
int Get(int row);
void Set(int row, int index);
void Reset(int row);
/// The screen's title in the game's language ("MODS").
const char* Title();
} // namespace PortMods
