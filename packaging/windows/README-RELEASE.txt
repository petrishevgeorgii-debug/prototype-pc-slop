PROJECT ZEUS - the native PC port of PROTOTYPE (unofficial)
https://github.com/petrishevgeorgii-debug/prototype-pc-slop
==========================================================================================

A native Windows port of PROTOTYPE (and, experimental, PROTOTYPE 2) from the PS4
"PROTOTYPE BIOHAZARD BUNDLE" (CUSA06545).
This package holds NO game files. You need your own legally obtained, decrypted dump of
CUSA06545 (version 01.00): the folder with eboot.bin, prototype2_ps4f.elf, sce_sys,
sce_module, p1 and p2.
Your game folder is never changed: every fix is applied in memory.

Needs: Windows 10/11 64-bit, a Vulkan 1.3 graphics card with an up-to-date driver.
  Minimum:      CPU with AVX (Sandy Bridge / AMD FX and newer), 8 GB RAM, 4 GB VRAM
                (GTX 1050 Ti / RX 570 class): 720p-1080p at 30 FPS.
  Recommended:  6 cores / 12 threads (Core 10th gen / Ryzen 3000 and newer), 16 GB RAM,
                8 GB VRAM (RTX 3060 / RX 6600 class): 1080p-1440p at 60 FPS.
  (Estimates: tested on a Radeon RX 9070 XT.)
Tested on AMD Radeon. NVIDIA and Intel are untested: please report how it runs.

PLAYING
  1. Unpack this folder anywhere (a path without special characters is safest).
  2. Start Project ZEUS.exe, choose your game folder, pick PROTOTYPE or PROTOTYPE 2 (the file
     tabs at the top left), press PLAY or Enter.
     The first start prepares the game (about a minute); later starts are quick.

KEYBOARD AND MOUSE
  WASD move, mouse camera, Space jump, Left Shift sprint/glide, left click attack, right click
  special attack/consume, E grab/throw, Q target lock, Tab power wheel, F disguise menu,
  1/2/3 powers on/off, 4 or Z disguise, middle click or V reset camera, Esc pause,
  J Web of Intrigue;
  menus: arrows, Enter, Backspace. The launcher's CONTROLS page changes the keys, the mouse
  sensitivity and the button icons (your keys or the PlayStation buttons in the game's hints;
  made from your game files at start, the game folder is not changed).

IN GAME
  Insert (keyboard) or R3 + L2 (controller) opens the port menu:
    UPSCALING  FSR 3.1 / FSR 4 (FSR 4 needs a Radeon RX 9000), Native AA or a quality preset
    IMAGE      FSR 1, sharpening
    DISPLAY    window mode, V-Sync, frame counter
    FSR TESTS  for problem reports (jitter switches, motion vectors view, saving FSR images)
    SHADERS    the shader browser for graphics mods (docs\SHADER_MODS.md)
  Tab / Q / E (or Square, L1 / R1) switches sections; Backspace (Triangle) resets a section.

  The launcher's GAME page has each game's own render resolution and 30/60 FPS. FSR 1,
  sharpening, texture filtering, display mode, V-Sync and the controls are shared.

WHAT'S NEW IN 2.0.0 (all versions: CHANGELOG.md)
  - The port is called PROJECT ZEUS: Project ZEUS.exe starts it. Coming from an earlier version
    (PROTOTYPE-PC-Port, Prototype.exe)? Copy its user folder into this one.
  - The Alpha mod (Extras > Mods > Alpha): PROTOTYPE as its earliest footage shows it: the golden
    evening with the day running, its HUD, main menu, menus, map and font, its camera. The alpha
    models (Alex, the Brawler hunters) come from model mods for the PC version, which are not in
    this package: unpack them into an alpha-models folder beside Project ZEUS.exe.
  - The Beta 2008 mod (Extras > Mods > Beta 2008): the April 2008 build's HUD, menus, camera,
    picture, glow, font and films in the main menu.
  - The Remaster mod (Extras > Mods > Remaster): more contrast, deeper blacks, fuller colour.
  - The launcher: the archive, the soundtrack, trophies as on the PS4, a profile; file mods
    (mods\<name>\p1); the trainer's slow motion and time of day.
  - 1.1.0: the new launcher, the PC version's save screen, Xbox button icons, a Lua console, up to
    240 FPS, F3 hides the HUD.

SAVES AND LOGS
  Saves:   user\savedata (backed up at every start to user\savedata_backups)
  Log:     last_run.log (send it with any problem report)

KNOWN ISSUES
  - PROTOTYPE 2 is experimental: no keyboard and mouse button icons yet (PlayStation buttons
    are shown), FSR upscaling does not work in it yet, its mouse camera goes through the right
    stick, and 4K is untested.
  - Render resolution above 1080p is experimental.
  - FSR 4.1 needs a driver feature AMD's Windows driver does not have yet; it stays hidden.

PROTOTYPE is a trademark of its owners. This is an unofficial fan project, not affiliated with
or endorsed by Activision, Radical Entertainment or Sony Interactive Entertainment.
License: GPL-2.0-or-later (LICENSE). Credits and third-party licenses: CREDITS.md, licenses\.
The FSR 4 shaders (fsr4_shaders) are AMD FidelityFX SDK, MIT (fsr4_shaders\LICENSE-FSR4-v07.txt).
