# PROTOTYPE port — technical notes

First public release: v0.4.0, October 19, 2026 ([release notes](releases/v0.4.0.md)). Current: v0.6.0 ([notes](releases/v0.6.0.md), [changelog](../CHANGELOG.md)); v0.6.0 added PROTOTYPE 2 (experimental); v0.5.0 added keyboard and mouse ([notes](releases/v0.5.0.md)).

Game: PROTOTYPE BIOHAZARD BUNDLE, CUSA06545, APP_VER 01.00. `eboot.bin` is PROTOTYPE (with the
bundle menu); `prototype2_ps4f.elf` is PROTOTYPE 2, started from the menu with
`sceSystemServiceLoadExec`. Engine: Radical's Pure3D (`.p3d`, `.rcf` data; Scaleform GFx UI; Bink
video).

Reference hashes (sha256) of the untouched executables:

| File | sha256 |
|---|---|
| `eboot.bin` | `664269bbadb9681d9e69db4306ae788435c67799d0867aeb635ce18137311473` |
| `prototype2_ps4f.elf` | `da64c2ce9b323de0ad903d0fb2afb842a6f41c19e1da400177d53375ae2f1df5` |

## Changes to The Order port's runtime

| What | Where | Why |
|---|---|---|
| Fibers (`_sceFiberInitializeImpl`, Run, Switch, ReturnToThread, Finalize) | `src/runtime_proto.c` | The save system runs on a fiber. Each fiber gets a 1 MiB host stack (Windows fibers with the whole stack committed, ucontext on Linux) instead of the 16 KiB the game provides: runtime code called from the fiber overflowed it under shadPS4. |
| POSIX semaphores (`sem_*`) | `src/runtime_proto.c` | Imported through libScePosix. |
| PlayGo language mask / to-do list, trophy icons, local-time conversion, module list, LoadExec | `src/runtime_proto.c` | Imports The Order never used. LoadExec ends the game with exit code 42 and writes the executable to `out/loadexec.txt`; `run.py` then starts that one. |
| `sceKernelReadTsc` / `GetTscFrequency` at 1,593,749,508 Hz | `src/runtime_kernel.c` | The game hardcodes the PS4 TSC rate for frame timing; a nanosecond counter made it run at 63% speed. |
| Import names | `src/import_names.inc` | NID → symbol table for this game's imports (names from shadPS4's aerolib). |
| Present cap 60 FPS | `run.py` (`THEORDER_FPS_LIMIT`) | The game paces itself on 60 Hz flips; without a cap menus ran at up to 120 FPS. |
| Quieter logs | `runtime_sema.c`, `runtime_pad.c`, `video_out.cpp` | The game creates thousands of semaphores and sets the flip rate every frame. |
| FSR 1 setting | `gpu/shim/port_settings.cpp` | Re-enabled as a launcher setting. |
| Save/load dialog | `gpu/shim/port_overlay.cpp` | Redesigned list (picture, title, location, date). |
| Selectable executable | `scripts/*.py` (`THEORDER_EBOOT`) | PROTOTYPE 2 is prepared in `out/prototype2_ps4f/`. |

## Patches (`patches/Prototype-Orbis.xml`)

Addresses are eboot virtual addresses; every line also carries the original bytes as its
pattern, so nothing is written to a different build.

- **Fix White Consume Tendrils** (on by default) — `0xc9b550`: the 16-byte fill pattern of the
  dummy vertex stream, `0xDEADBEEF` ×4 → zeros. The GPU layer reads past that stream where the PS4
  returns zero.
- **Prototype 60 FPS** — `0x227fb5`: the flip pacing block sets the flip rate every frame (30 Hz
  while a video plays, judged by the FMV queue count at `0x122f358`, else 60 Hz); `0x3ff64e` + cave
  at `0x5080`: Scaleform `GFxMovieRoot::Advance` gets half the frame time when no video plays, so
  menus and HUD animations keep their speed.
- **Render Resolution - WxH** (experimental) — `0x227b50`: the display device size (stored as
  `0x780`/`0x438` right after `sceVideoOutGetResolutionStatus`, which the game ignores), and
  `0xbe820`: the Pure3D display init parameters. The game settings block at `0x12361e0` must not
  be changed (a first version that did made loading a save run out of memory).
  Above 1080p the patches also enlarge the video memory for render targets: the "Render" heap's
  Garlic part (`0x56b036`, 360 MiB at 1080p) becomes 640 / 1000 / 1440 MiB at 1440p / 1800p / 4K,
  and the Garlic direct memory block (`0x419c` allocation, `0x41b8` mapping, `0x427b` "PS4 core"
  heap; 1724 MiB) grows by as much. Without it the held-object fade's blur target failed to
  allocate (texture address 0) and picked-up objects vanished instead of turning half-transparent.
- The shadow patches of 0.7.0 (Shadow Resolution 4096, Shadow Distance 2x to 4x and City) were
  removed after 0.7.0; their notes are in that version's `docs/PROTOTYPE.md`.

## PROTOTYPE 2 (`prototype2_ps4f.elf`, experimental)

Runtime fixes, installed only when the bytes match this executable (`src/probe.c`):
- **PSN toolkit start-up** — the main thread locks the toolkit event, starts `Toolkit::NP` and
  waits. Offline, the thread signalled at once without taking the lock, so on Windows the signal
  could come before the wait (black screen). The thread entry (`0xc32740`) now goes through
  `p2_np_entry`, which takes and releases the lock first.
- **Draw preparation off** — the GPU layer's worker threads read each draw's V# tables ahead of
  the GPU thread; PROTOTYPE 2 fills its vertex tables later (exploding geometry). `run.py` sets
  the GPU toggles 4096 + 8192 for it.

Patches (`patches/Prototype2-Orbis.xml`, `AppElf="prototype2_ps4f.elf"`):
- **Prototype 2 60 FPS** — `0x27bf05`: the flip rate set once at start, 1 → 0.
- **Render Resolution - WxH** (experimental) — `0x27be83` display device size, `0x112f32`
  Pure3D display init, `0xd4e6b0` / `0xd4e6c0` the render-size getters (1920 / 1080). Above
  1080p also the Garlic direct block (`0x24642c` allocation, `0x246448` mapping, `0x246510`
  "PS4 core" heap) and the render heap's Garlic part (`0x594ec7`, 683 MiB) grow by 512 / 1024 /
  1536 MiB. The game settings defaults at `0x114360` are not changed.

## HD textures (b133)

`scripts/proto_hd.py`, called by `run.py` (`prototype_hd`) when `THEORDER_HD_TEXTURES=1` (the
launcher's Extras › Mods › HD textures); `THEORDER_HD_SCALE=2` for twice instead of four times,
`THEORDER_HD_ENGINE=lanczos` a plain resize instead of the network (tests),
`THEORDER_HD_ENGINE_DIR` a folder with realesrgan-ncnn-vulkan instead of the download.

- Packages: `art/locations/manhattan/textures.p3d.rz` (194 textures, 69 MB unpacked: 142 BC3,
  51 BC1, all mipmapped and 1D-thin tiled) and `props.p3d.rz` (55 textures). The districts'
  packages (`manhattan_Cell_N`, about 11 MB of textures each, streamed) are not done yet.
- A colour texture is one named `*_diffuse.dds` / `_dm` / `_color`, at most 512 a side, that
  does not read as a normal map. Real-ESRGAN draws it 4x with 16 pixels of wrap-around on every
  side (cropped after); at 2x the 4x picture is taken down with Lanczos.
- BC3: the colour blocks come from the picture made opaque, the alpha blocks from the picture
  (Pillow's encoder weighs colour by alpha and blackens what is under alpha 0; in the windows'
  textures the alpha is a mask). Mip levels: colour and alpha resized each on its own.
- The texture chunk is the original's with the new size (texture header, image header, levels)
  and a GNF made by `proto_models.make_gnf` under the texture's own header.
- Memory: the patch "HD Textures - Memory" (`add32`, 1 GiB) on the three sites the resolution
  patches set (`0x419c` allocation, `0x41b8` mapping, `0x427b` "PS4 core" heap), and "Adds
  1024 MB to DMEM".

## Frame structure (for temporal upscaling)

From a RenderDoc capture of a gameplay frame: shadow cascades in a 2048×2048 D32S8 atlas; a depth
pre-pass into a 1920×1080 D32S8 target (vertex shader `0x10e04a6a`, one 4×4 matrix per draw at
constant offset 0); linear depth R32F; SSAO/lighting RGBA8 targets; the main colour pass into an
RGBA8 target sharing the scene depth (material shaders, e.g. `0xf1958b0b`, carry the object's
world-view-projection and world matrices); bloom chain at 960×540 and 480×270; composite and
Scaleform UI into the RGBA8 sRGB display buffer. The scene colour is LDR, so FSR 3.1/4 run on it
before post-processing.

How the port hooks FSR in (`THEORDER_GAME=prototype`, set by `run.py`):

- **Scene targets** (`vk_rasterizer.cpp`): a draw into a single RGBA8/RGBA16F colour target with a
  same-size, non-square D32S8 depth is a scene draw; that depth is the scene depth (the UI's
  depth pairs with the sRGB display buffer and is ignored). Draws using the scene depth get
  the jitter, and only while FSR runs.
- **Camera** (`vk_camera_motion.cpp`, `OnObjectConstants`): material vertex constants hold
  World (floats 0–15) and WVP (16–31). VP = WVP·World⁻¹ is accepted when two draws agree, then split
  into the view matrix and the projection (scale x/y, depth = a + b/z; near ≈ 0.3, far ≈ 7500).
- **When**: after 8+ scene draws into one colour target, the first draw that targets neither
  it nor the scene depth (the depth-of-field or bloom pass) starts post-processing; FSR runs
  right before it and writes into the scene colour (`upscale_merge.comp`, `SCENE_LDR`).
- **Presets**: from the first scene draw until FSR, passes render into reduced proxies
  (`vk_scene_resolution.cpp`), with the scene size taken from the game's targets (its patched
  render resolution); FSR rebuilds the full size. Quality 1/1.5, Balanced 1/1.7, Performance
  1/2, Ultra Performance 1/3.


## Keyboard, mouse and button prompts

The game's actions sit on fixed PS4 buttons; its text bible names a symbol per button
(`BJU_SYMBOL` ◊ jump on Cross, `BAT_SYMBOL` £ attack on Square, `BSP_SYMBOL` ³ special on
Triangle, `BGR_SYMBOL` ± grab on Circle, `BL1` ¹ power wheel, `BR1` ¥ disguise menu, `BL2` »
target, `BR2` ¼ sprint, `BR3` § camera reset, `BSE` · upgrades, `DPU/DPR/DPD/DPL` ½ ¯ ¾ ¬ the
quick slots, `ALE`/`ARI` µ ¶ the sticks), which its font draws as the button.

- `scripts/proto_controls.py`: the actions, their PS4 targets and the default keys. The launcher's
  Controls page saves the changes; `run.py` sends the whole layout as `THEORDER_KEY_MAP` with a
  leading `!` (`src/runtime_pad.c`: mouse buttons, wheel notches and stick directions are key map
  sources and targets there).
- `scripts/proto_prompts.py`: from the player's `p1/art/hud/fe_textbible.p3d.rz` and
  `textbible_<language>.p3d.rz` (RZ: a 16-byte header and one zlib stream around Pure3D chunks;
  text bible chunk 0x18202 holds the keys and start/end+1 offsets, chunk 0x18201 the UTF-8 text)
  every symbol becomes `[KEY]` (Russian key names when the language's text is Cyrillic; the
  `NEXT_`/`PREVIOUS_` menu hints show the arrows). In `fe_ingame.p3d.rz` the `buttonhint.gfx`
  pictures (GNF textures, BC3, 1D thin tiling: 8×8 blocks per tile in Morton order, stored upside
  down) are replaced in place with key caps of the same size. The files go to `out/prompts`, which
  the runtime reads instead of the game's (`THEORDER_FILE_OVERRIDES`, `src/runtime_file.c`).
- Dumps straight from the PS4 package keep p1 in Radical's archives (`art.rcf`, ...: "ATG CORE
  CEMENT LIBRARY", directory of {u32 hash, u32 offset, u32 length} at the u32 offset 0x24). The
  members are found by their contents (a text bible, the HUD package with `buttonhint__I16.dds`);
  the patched ones are added past the archive's end and their entries moved there, as
  `out/prompts/p1/<archive>.patch` (G3PATCH1), which the runtime lays over the archive.
- **Both kinds of dump, one way** (`scripts/proto_files.py`): a mod part reads the game's files
  and writes its overrides through `Game` and `Overrides`, by a file's path under `p1/`, and so
  works for a loose dump (override files) and for an archive dump (archive patches, each including
  the next override root's patch of the same archive). An archive's directory is sorted by a hash
  of the member's name, the game's own (`0x92ed50`/`0x9357f0` of CUSA06545 1.00, used by the
  lookup at `0x93fca0`): a leading backslash skipped, 0x20 added to every byte below `a`, then
  `hash * 31 + byte` in 32 bits, over the path with backslashes. Whether the path starts at `p1/`
  or further up is found on the player's dump by trying known files against the directories
  (`Game.name_form`; the log says `Archives: the members are named as ...`), and where names
  cannot be found the older way stays: members told by their contents.
- **Every change to a mod part is checked on both kinds**: `python tools/check_archives.py <loose
  game dir>` packs the loose game's HUD, Alex and film files into archives, runs the prompts, the
  menus with the 2008 HUD, the films and the font on both games, and compares what the game would
  read, file by file. A part made on a loose dump alone was found broken in a player's archive
  dump (b78).
- The prompts are chosen at start (`THEORDER_PROMPTS`: auto, keyboard, gamepad); the game reads
  its texts once, so switching needs a restart. Auto follows `out/last_input.txt`, which the
  runtime rewrites when the player switches device (`THEORDER_LAST_INPUT`).
- `BSE_SYMBOL` (·) stands for two buttons: in play the touchpad opens the pause menu and Options
  the Web of Intrigue, so the Web of Intrigue's texts (`WOI_*`) get the Options key.
