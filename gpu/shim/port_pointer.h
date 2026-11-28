// port: the mouse as a pointer in the game's own menus (port_pointer.cpp).
#pragma once

#include <SDL3/SDL.h>

namespace PortPointer {

/// The presenter: where the game's picture is in the swapchain (pixels) and which part of the
/// frame it shows (x, y, width, height as fractions of the frame).
void SetPicture(int x, int y, int w, int h, const float picture[4]);

/// The game's menus are up and the Mouse in menus setting is on: the window lets go of the mouse.
bool Wanted();

/// The game's menus are up (its menu movie's top screen is not the HUD: theordergpu_pointer_mode),
/// whatever the setting. Above 60 FPS the frame rate drops to 60 meanwhile (VideoOut).
bool MenusUp();

/// A value of the game's (theordergpu_game_value: 0 is Alex's health, 0..1; 1 the engine's hour), below 0 while unknown.
float GameValue(int which);

/// The window: a mouse event while Wanted().
void Event(const SDL_Event& event, SDL_Window* window);

/// The window: the pointer stopped (no buttons held, no wheel left).
void Release();
/// The right button is held while the mouse points in the game's menus: the pad's Circle (back),
/// like the PC version's right click.
bool BackHeld();
/// A left click in the window (any mode): theordergpu_pointer_clicks.
void NoteClick();

} // namespace PortPointer
