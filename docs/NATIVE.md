# The native game layer

PROTOTYPE's own PS4 code runs directly on the PC's CPU (the PS4 is x86-64 too). The native game
layer goes a step further: it **replaces parts of the game with C++ written for the port**, one
piece at a time, while everything else keeps running as before. The game stays playable at every
step, and each native part can be checked against the original code it replaces.

GTA III's re3 was built this way, and the layer can grow towards what the P.T. PC port did. That
port replaced the whole game with an engine of its own, which reads only the game's assets. Each
subsystem moved to native code here is one less part of the original. The renderer comes first:
once the port knows what every draw is (a building, a character, the sun's shadow), its own
lighting, materials (PBR) and ray tracing become possible.

## How it works

- `game/native_registry.h`: a replacement names the original code it takes over and the exact
  bytes that code has in the game build it was written for (PROTOTYPE, CUSA06545 01.00). The
  loader installs it only when those bytes are found unchanged. Another build of the game, or a
  patch that changed the same code, leaves the original running, and `last_run.log` says so.
  There are three kinds:
  - `Function`: the whole function jumps to the native one.
  - `CallSite`: one call goes to the native function. That function can do its own work and
    call the original (`callee`).
  - `Custom`: anything else, such as an operand redirected to native data.
- `game/guest.h`: the game's globals, object fields and functions from C++. Addresses are the
  eboot's virtual addresses, and the game's calling convention is `GUEST_ABI` (System V, the
  PS4's, also on Windows).
- `game/native.cpp`: installs every registered replacement (from `src/probe.c`, after the patches
  and before the game starts) and logs each one:

  ```
  Native: <name> [<group>] at 0x...
  Native: N replacements installed, 0 not
  ```

- `THEORDER_NATIVE=0` turns the whole layer off, to compare with the original. To leave out a
  group or a single replacement, list it with a minus sign: `THEORDER_NATIVE=-<group>`.
- `tests/test_native.cpp` installs the layer into a stand-in of the eboot that holds only the
  bytes it checks, and runs the native code against stand-in game objects (`bash build.sh --test`
  on Linux).

## The map of the game

```
python scripts/game_map.py
```

It reads the decrypted eboot (`out/eboot.elf`, written at the first start) and writes `out/game_map/`:

| File | Contents |
|---|---|
| `classes.txt` | The game's C++ classes from their run-time type information (about 11,600), with their bases, their virtual function tables and the functions in them. |
| `functions.csv` | Every function found (about 73,000), named where the map can: hand-identified ones from `game/p1/known_functions.txt`, a class's virtual function, a constructor or destructor (it stores a class's vtable), or a function whose assertions name its source file. |
| `sources.txt` | The engine's source files that the eboot names (`shadowrendermanager.cpp` and others), with the functions in them. |
| `symbols.txt` | `name address` lines for Ghidra (`ImportSymbolsScript.py`) or other tools. |

The map comes from your own copy of the game and stays in `out/`: it is not part of the
repository or the release. `game/p1/known_functions.txt` holds the names worked out by hand;
please add to it when you identify a function.

## What is native so far

### The game's menus call the port (`game/p1/options_menu.cpp`)

PROTOTYPE's menus are Scaleform movies (`p1/art/hud/*.gfx`). Their ActionScript calls the game
through `ExternalInterface.call("PlaceLuaCall", function, ...)` (`commonregisters.DoCallBack`):
the movie's ExternalInterface handler (`0x1caf0`) hands `PlaceLuaCall` on to `0x1cd90` with a tail
call, which runs the Lua function of that name. That hand-over now goes through native code
first. It answers:

- `port_Count(page)`, `port_Label(page, row)`, `port_Choices(page, row)`,
  `port_Choice(page, row, index)`: the port's settings rows of a page, 0 Video and 1 Controller
  (`gpu/shim/port_game_menu.cpp`, `TheOrderGameMenu` in `gpu/theordergpu.h`);
- `db_GetInt`, `db_SetInt` and `fe_RestoreGameDBDefault` for the game database names
  `PortSetting<page>_<row>`: the settings themselves.

Everything else goes to the game's Lua as before. `scripts/proto_menu.py` makes the screens that
ask for these: the Video screens (`protovideooption.gfx`, `protopausevideo.gfx`: after Brightness,
a loop over the port's rows instead of the PC version's rows the PS4 hides) and the Controller
screens (`protocontrolleroption.gfx`, `protopausecontroller.gfx`: after Target toggle, instead of
the PS3's Rumble row and the PC's mouse and keyboard rows), and gives `protooptionsoverlay.gfx`
the toggles they use (in `VideoOptionsOverlay` and `ControllerOptionsOverlay`). It also makes a
Display screen for page 2: the PC version's Game options screens (`PROTO_PAUSE_GAME`,
`PROTO_GAMEOPTION`, still registered by the game, without movies) get movies made from the
Controller screens' own, in place of the developers' pause debug screen and menu
(`protodebug.gfx`, `protodevmenu.gfx`: archives cannot get new files), which `protomain.gfx`
gives them; the pause options screens get a fourth category (`mCategoryNames`,
`GetCategoryIndexFromScreenName`, `OnCategoryChange`) and the main menu's Options a fourth button
(`protooptions.gfx`'s own `GotoGame`), its screens' lists too. The files are made from the player's own when
the game starts and read in place of the game's (`THEORDER_FILE_OVERRIDES`).

`scripts/proto_menu.py` can be run on its own (`python scripts/proto_menu.py <game> <out>`); its
patched movies can be checked with any SWF disassembler (they are uncompressed GFX 8, SWF 8).

### The rumble switch stays on (`game/p1/rumble.cpp`)

The game vibrates the controller only while the profile's `Proto_Profile_GamepadRumbleEnabled`
is on: the PS3's Rumble row of Options > Controller, hidden on the PS4, and off in some PS4
profiles (then `scePadSetVibration` is never called). The game database's listener (`0x5685a0`)
hands a change of it (also on loading a profile) to `0x568510(on, player)` with a tail call; that
hand-over now always says on. How strong the vibration is, off included, is the port's Vibration
setting (`src/runtime_pad.c`). The Controller screen's Vibration row is also linked to the
switch (`TheOrderGameMenu::linked`): it sets it with the game's own `db_SetInt`, so the profile
saves it on.

### Vibration on the player's moves, on camera shakes and in the menus

The game vibrates for few things itself. Every move is a `proto::fightitems::motion::*Action`
whose vtable slot 6 starts it and slot 7 ends it; `game/p1/rumble.cpp` points those slots of
about thirty moves (consuming, the whipfist, wall running, devastators, the shield, air moves,
grabs, throws, hits, falls...) to native functions that start an effect and call the game's own
(each slot is checked to hold the game's function first). Moves anyone can make vibrate only for
the player: the action's owner handle (at an offset per class) is compared with the player's
(`0x13491c0`, `Native::IsPlayer`). Camera shakes: the CameraManager (pointer at `0x135c5f0`)
applies a requested shake at `0x70c2ed` (`call 0x103e90` per part of it); the call now also
vibrates by the shake's strength (`[manager+0x94]`, its level times its nearness).

Effects (`Native::Effect`, `runtime_pad_effect` in `src/runtime_pad.c`) are taps, swells or
rhythms on eight channels whose motor levels are added to the game's by taking the larger, scaled
by the Vibration setting; one with an id lasts until the same id ends it (a wall run's steps until
the wall run ends). The Action vibration setting turns them off. The menus play their sounds
through PlaceLuaCall (`snd_PlayPatchOverlapped`, protomain's soundmanager): `options_menu.cpp`
taps the controller for the select, back and tab sounds and for scrolling the main menu, and for
the other menus' move sounds with Menu vibration set to All.

### The mouse in the menus (`game/p1/menu_mouse.cpp`)

The menus are Scaleform GFx 2.x movies; the PC version fed them the mouse and the movies still
react to it, but the PS4 game never does. `GFxMovieRoot`'s vtable (`0x1065d30`) slot 31 is
`Advance` (`0x3ff610`): it now first calls `SetMouseCursorCount(1)` (slot 46, once per movie: GFx
ignores mice beyond the count), sends a `SetFocus` event (`HandleEvent`, slot 36, type 8: an
unfocused movie drops the others) while the movie's focus byte (`+0xc91`) is clear, then
`NotifyMouseState(x, y, buttons, 0)` (slot 38) with the place in the rect the movie is drawn in
(its viewport at `+0x64`: buffer width and height, then the rect's left, top, width, height;
GFx maps the rect's pixels to the stage. The PS4 game's buffer says 1280x720 while the rect is the
render resolution, so the buffer's size kept the mouse in the top left of the screen) and a `MouseWheel` event (type 4, delta at `+0x10`) per notch. The window's side
(`gpu/shim/port_pointer.cpp`) maps the mouse onto the game's picture with the presenter's
letterbox. The same hook reads the screen on top of protomain's
`_global.managers.screen.arrScreenStack` with the movie's `GetVariable` (slot 13, `0x404630`):
`IGHUD` while playing, any other is a menu; and shows the PC cursor (`_root.mMouseCursor`) at
`_root._xmouse`/`_ymouse` with `SetVariable` (slot 12, `0x403ee0`). (A frame script in protomain
asking the port stopped reaching it once the game had been played.) The right button, while the menus are up, is the pad's Circle
(back; `TheOrderMouse::menu_back`, `src/runtime_pad.c`). The main menu's buttons (`protoButton` in
`protocontrols.gfx`) are pointed at by their label alone, a text box 64 px tall for 29 px between
buttons; the one above is on top, so its box took the next one's text. `scripts/proto_menu.py`
sets the labels' AutoSize flag, so their boxes fit the text.

A left click (any mode, `theordergpu_pointer_clicks`) skips the movie playing, checked in the same
`Advance` hook (it runs on the thread of the game's Lua, which the menus call into): when
`fmv_IsPlaying` (`0x19890`) would say yes (`0x122f3b8` set up, `0x122f358` playing, `0x122f3c0`
loaded) and it is not skipped yet (`0x122f3c8`), the port calls the game's own `fmv_Skip`
(`0x19840`), the Lua function its scripts call to skip.

## The trainer

`game/p1/trainer.cpp`, from protomain's `Advance` (the same hook as the menu mouse, on the thread
that runs the game's Lua). Opening: F1 or the touchpad held (`gpu/shim/port_trainer.cpp`,
`src/runtime_pad.c`); from the HUD (`IGHUD`) the port clicks the touchpad's right side (the PS4 game's pause menu,
which opens on its map; Options is the Web of Intrigue, which it leaves first), waits for the pause menu (the stack holds the
screens' names: `PAUSEMENU`; the trainer is `DEBUG`, the map `MAP`) and
`Invoke`s `_root.PortTrainerPush` (GFxMovie slot 18, `0x4055e0`), which `scripts/proto_menu.py`
defines in protomain as `managers.screen.PushScreen(PROTO_PAUSE_DEBUG)` (over the map too, the
pause menu's first screen; taking a pause screen's place emptied the stack and backing out froze
the game); leaving it for the pause
menu presses Options (the pause menu's `ExitPause` on the PS4). The screen's rows are page
3 of `TheOrderGameMenu`; they act as they change, and leaving the screen never asks to save or
saves the profile (its `PromptLeaveScreen` and `SaveSettings` are cut short: saving the profile
from the pause menu hung the game).

The rows run Lua through the game's script manager (`0xca650` returns it; `+0x18` is the
`lua_State`): `PushFunction(name)` `0xd1ad0` (a global function), `PushString` `0xd1a80`,
`Call(nargs)` `0xd1800` (`lua_pcall` with one result; errors go to `print`), `lua_type(-1)`
`0xd1870`, `GetFloat(L, float*)` `0xd1960`, `gettop`/`settop` `0xd1b20`/`0xd1b30`. A chunk is
`loadstring(code)` called, then called itself. The player is the scripts' global `PLAYER_1`.

Critical mass: Alex's health behaviour (`proto::PrototypeHealthBehaviour`, vtable `0x1092230`)
handles a SetHealth message (type `0x14`, kind 0, value at `+0x10`) in `0x6bc570`: health above
the normal top (`+0x1c`) is only added scaled by `criticalMassHealthGainFactor` (`+0x23c`), and
the result is capped at the top plus critical mass (`+0x1dc`). The trainer sends
`go_SetHealth(PLAYER_1, 98765)`, a marker its replacement of that vtable slot turns into the
health setter (`0x1258c0`) with the cap itself.

Slow motion: the game's own `go_SlowMotion(scale)` (its death scenes call it with 0.15 and 0.02,
and 1.0 after): 0.5 or 0.25, asked for again every ten frames in play (the game puts 1.0 back
after its own slow scenes), 1.0 when switched off. The hour: `tod_SetTimeOfDay` with the clock
stopped (`tod_SetSpeed(0)`; the speed it had is given back when the row goes back to the game's),
set again whenever something moves it; `__port_tod_hold` tells the mods' script (`console.cpp`) to
read the hour and not keep its own (the alpha's evening). The signatures (one float each, nothing
back) are those the game gives its Lua.

The sandbox (b124). The army on Alex's side is what the game's own missions do when the marines
fight beside him (e08m02 and e08m03, the bloodtox pumps; their Lua is in
`art/missions/<mission>/<mission>_fig.p3d.rz`): `ai_SetDisableFriendlyFire(PLAYER_1, true)`,
`ai_SetAllyWithMilitary(PLAYER_1, true)` (a game object and a flag: a message of type `0x2a`,
kind `0x37` to the object; `ai_IsAllyOfMilitary` asks with kind `0x36`) and
`go_OverrideAutoTargetPriorityList(PLAYER_1, 'MilitaryAllyAutoTargetPriorityList')`; the three
undone (false, false, nil) give the game's state back.

Spawning is the game's `ai_Spawn(name, template, position, direction)` (`0x737720`: exactly four
arguments; it gives a game object, or an invalid one when the template is not found or nothing
was made, which the game's own `spawn_AtPosition` checks with `go_IsValid`). The templates are the
game's own (the constants of its start-up scripts, `art/startup_fig.p3d.rz`: `BRAWLER = 'Brawler'`,
`LEADER = 'LeaderHunter'`, `HYDRA = 'Hydra'`, `SUPERSOLDIER = 'SuperSoldier'`, `INFECTED2 =
'infected_fat'`, `MARINE = 'Soldier'`, `TANK = 'tank_ram_marine'`, `APC = 'apc_m2_marine'`,
`HELICOPTER = 'heli_bh_marine'`, `GUNSHIP = 'heli_gunship_marine_core'`), and each is a package of
the same name (`art/packages/missions/<name>`) that the game asks for with
`stream_PackageLoad(name, true)` (`0x6955b0`: the package found by its name's hash, then the
streamer's request) and waits on with `stream_PackageReady(name)` (`0x695670`: its state 5) before
making anything of it, in its missions (`gameflow_RequestLoadPackageList`) and its free-roam
events (`fre_RequestPackageList`). The trainer does the same: asked for when not ready, waited on
for 240 ticks of a quarter of a second (by the clock, not by frames), then made. The packages that are not always in memory are of the streamer's dynamic kind (a table of 36 at
`0x13511c0`: LeaderHunter, Hydra, SuperSoldier, the infected, the tanks, the helicopters...), which
it unloads by itself unless their count there is above nothing: the free-roam events raise it with
`fre_ClaimReservedPackageSlot` and lower it with `fre_SetAutoUnloadBlockState(name, false)`
(`0x5ca550`: the count up or down). The trainer does as the events do before it asks for a package (`fre_ReservePackageSlots(event,
1)`, which is refused when the free slots less the reservations are fewer; then
`fre_ClaimReservedPackageSlot(event, package)`; an event of its own for each package), or raises
the count alone when no slot is free to reserve, and gives it back 20 seconds after the last
creature of that package is gone (`fre_ClearReservedPackageSlots(event, true)`, which lowers the
count of what the event claimed). A package waits in the loader's state 1 ("WaitForPrerequisites", `0xe50a0`) for
its own prerequisites and a free slot of its group, then loads (3) and is ready (5). A creature is
tried once before its package is asked for (the game may have it in memory), and what happens is
said in the game's own hint popup (`fe_ShowHint(false, text)`, as its scripts call it). What it loads it leaves to the game's streamer.

## The film decoder's block writers (`game/p1/films.cpp`)

The game decodes its films on its render thread straight into the textures' memory. The port
write-protects a texture's pages once the GPU has read them, to hear of the game's next write
(a fault, taken in `src/probe.c`'s handler and the write goes on). On Windows a fault's record is
laid on the faulting thread's own stack, directly under the stack pointer; the PS4's calling
convention lets a leaf function keep data there, in its red zone, and Windows has none. So a leaf
function of the game that writes to tracked memory and reads its red zone afterwards reads what
Windows left.

Three of the decoder's block writers are such functions: `0xc16300` (an 8x8 block drawn 16x16:
the place it writes is saved at `[rsp-0x70]`, the next row's at `[rsp-0x58]` and read back at
`0xc16669` after each row's writes), `0xc15fc0` (an 8x8 block; called by way of `0xc162e0`) and
`0xc16690` (8x8 added to a block of the frame before). A report of a crash "every time" as the
first story film starts showed the first: a write to -12 at `0xc16647` on the render thread, with
the row pointer zero. Each of their calls from the decoder (`0xc13d3c`, `0xc13460`, `0xc135ea`,
the only ones) goes to a function of the port that has the game's writer fill a block on that
function's stack, reading the frame before from a copy, and then copies the rows to the texture
itself: a function with calls keeps nothing under the stack pointer. `THEORDER_NATIVE=-films`
leaves the game's own calls. The rest of the decoder writes from functions with frames of their
own.

## The frame's last submit (`game/p1/frame_submit.cpp`)

`ProtoMidgroundZPass` kicks the frame so far (the shadow maps and the depth pre-pass) to the GPU
with Gnmx's `submit()`, which leaves the context's submission start at the frame's start, so the
frame's `submitAndFlip` sent them again and the GPU drew them twice every frame (about 1870 of
the city's 5100 draws; the PS4 too). The kick (`ps4Context`'s vtable slot 70, `0x236810`) is
replaced by one that calls it and then moves the submission start to where it ended (Gnmx's own
step for a full command buffer, `0x921101`). Group `framesubmit`. Details in
[RENDERER.md](RENDERER.md).

## The Lua console (`game/p1/console.cpp`)

The overlay's console (the key under Esc; `gpu/shim/port_console.cpp` queues the lines) hands each
command to the game layer, which runs it in protomain's Advance, on the thread that runs the
game's Lua, through the script manager the trainer uses. A helper defined once in the game's Lua
(`__port_console`) tries the line as an expression (`return ` + it), then as statements, with
`print` redirected, and returns one string (`\1` first: an error, `\2`: a note) read with Lua 5.1's
`lua_tolstring` (`0x4d8390`). `find <text>` walks the globals: the game's script functions
(`go_*`, `db_*`, `fe_*`, `cm_*`...) are globals.

## The minimap's zoom (the 2008 mod, the alpha mod) and the day's hour

`proto::FEHudMiniMap`'s update (`0x554d10`; its constructor `0x553f30` binds the HUD movie's
variables by path: `_level0.mcAnchor.minimapHUD.map._xscale`, `.map._rotation`,
`.map.map_image._x`, `.markersLayer0.position._x`, `.north._rotation`, `.player._rotation` ...)
tells the movie the map's scale every frame: 220 hundredths while Alex's speed (the larger of x
and z) is below 5, 160 below 10, else 75, eased by one a frame. No change to the movie's layout
changes that, so `game/p1/minimap.cpp` changes the three zooms where the update keeps them (each
as the float it loads, `0xcc0248`, `0xcc0244`, `0xcc0240`, read by this code alone, and as the
value it stores at `+0x3dd0`). It is registered only with `THEORDER_MINIMAP_ZOOM=<standing>,
<running>,<at speed>` (`run.py`, with the 2008 minimap's movie: 130, 104, 64; or the alpha HUD's); the world's units to the map's are
`0.3375` (`0xcc0218`), and the marks' icons are drawn by the game itself into the movie's
`marker placeholder` (`rendererString`), at the ring's edge when out of the map's reach.

The day: `proto::TimeOfDayManager` (Lua: `tod_SetTimeOfDay(hours)`, `tod_GetTimeOfDay`,
`tod_SetSpeed`, `tod_GetDayLength`, `tod_BlendTo(group, profile, seconds)`,
`tod_SetBaseProfile(group, profile)`, `tod_StopTimeAt`). Its data is `proto::TimeOfDayVarGroup`
in `art/locations/manhattan/manhattan_tod.p3d`: groups (`default[0]`, `Times Square`, `Infected`,
the interiors), each with profiles (`day[0]`, `day[1]`, `Test`), each with five lights
(`fillLight1`, `fillLight2`, `directional_sun`, `shadowLight`, `ambientLight1`: key frames of
132 bytes, the hour first, then the colour, its strength and the direction) and the sky's, the
clouds', the fog's and the frame effects' key frames, for hours 0 to 21. The game's start script
sets `tod_SetTimeOfDay(12.5)` and `tod_SetSpeed(1)`. The alpha mod's script
(`game/p1/console.cpp`, `THEORDER_BETA` with `e160`) keeps the hour at 16.0. The sun's key frames
turn it by three angles (y, then z, then x, of a light that looks along -z): it stands 24 degrees
up at 6.0, 67 at 12.0, 68 at 15.0, 63 at 16.0, 45 at 18.0, 28 at 19.5. Each group has its own
strengths: at 18.0 the city's sun is 1.5 and its ambient light 0.40, Times Square's 0.9 and 0.11
(its light in the shade, `shadowLight`, 0.10; 0.49 at 15.0). 19.0 (b81-b86) was too dark; at 18.0
(b87-b92) the streets between tall buildings lay in shade and went near black in Times Square,
and what the game draws with baked light (the spots on its asphalt, `env_alphacbv`: the colour
is in the vertices) kept its noon brightness over it.

The clock: `tod_SetTimeOfDay` (`0x588070`) stores the hour at `+0x48` and sets two flags
(`+0x60`, `+0x61`: work the values out again; the second also has the day's and night's blend
worked out, `0x58b7f0`, a few floats); `tod_SetSpeed` stores `+0x64`. The manager's update
(`0x58c450`) moves the hour on by the speed and works the values out whenever the speed is above
0 or a flag is set, so setting the hour every frame costs nothing a running clock does not. The
mod does that when it keeps an hour (b94; `e160`, the launcher's Day and night switched off):
put back only when it was a twelfth of an hour off (b81-b93) the shadows crept for seconds and
jumped back. The clock's run (`0x588970`): the hour moves on by `seconds / day length x 24 x
speed x 0.5`, at a speed of 1 or less only while a flag of the game's is set (`[0x135c5f0] + 8`,
bit 0). The day's length is the first value of `proto::TimeOfDayVars` in `manhattan_tod.p3d`,
1200 (then 8, 20, 9, 18: the dawn's and the dusk's hours), so at the start script's speed 1 a
whole day takes 40 minutes. Since b95 the alpha picture leaves the clock to the game (`t`: the
script only reads the hour, for the presenter's grade, and writes the hour, the speed and the
day's length to the log once).

## The colours of the maps' marks (the alpha mod)

The marks on the minimap and the pause map are white pictures (`fe_permanent`:
`hud_minimap_<kind>_diffuse`) drawn in a colour by their kind: a table of 25 colours
(`0xAARRGGBB` at `0x1347eb0`; `fe_SetMinimapMarkerIconColourByType`'s code at `0x54b050` is
`marker[+0x30] = table[kind]`) that a static initialiser fills with constants (`0x54dad1`: 25
stores of ten bytes, `mov dword [rip + ...], imm32`): the events' green `9af895`, a pale blue
`adeaf9`, the mission's gold `f5b800`, the enemies' reds `ff3300`, `990000`, `af0000`, a pinkish
white `dccccc`, a blue `006ec9`, a teal `33dccc`, and so on. `game/p1/marks.cpp`
(`THEORDER_MINIMAP_MARKS=alpha`, set by `run.py` with the alpha HUD's movie) changes those
constants before the game runs them: bone, white, a dim bone and orange for the greens, blues
and reds; the gold, tan, orange, brown and amber stay.

## The chase camera (the 2008 mod, the alpha mod)

`proto::ChaseCamera` (the camera manager's pointer is at `0x135c5f0`; it keeps five from `+0x28`;
the Lua calls take the index, 0 in play). Its constructor (`0x70e050`) sets the avatar's offset
`(0, 0.1, 0)` at `+0x5c` (it is turned by the avatar's own matrix every frame, `0x71216b`: a
point beside, above and ahead of Alex as he faces, which the camera looks at) and a field of
view of 1.396 (80 degrees across; `cm_GetChaseCamFOV()` gives degrees, `cm_SetChaseCamFOV(degrees,
seconds)` eases to one: the target is `+0xcb8`, written by nothing else). `+0x6c` and `+0x70`
are the highest and the lowest the camera's target goes, as heights of the world itself
(`cm_SetCameraMaxHeight(h)`, `cm_SetCameraMinHeight(h)`: the target's height is held between
them at `0x70ed9e`, and the camera's pitch between `asin((h - target) / distance)` of each at
`0x713aa4`). The camera's yaw and pitch are `+0x214` and `+0x218` (radians, a positive pitch
from above).

**The settings by what Alex does.** From `+0x774` the camera keeps twelve sets of 0x54 bytes
(`proto::chasecamera::SmoothingData`, the object `ChaseCamSmoothingData` of `art/startup_tod.p3d`,
copied in at `0x71c3e0`; 21 floats). In a set, `+0x08` is the pitch the camera comes back to
when the player leaves it alone (in the data 12 degrees in eight sets, 8 in one, 0 in three;
kept in radians) with `+0x0c` and `+0x10` how fast and how near; `+0x14` is the distance (4.0
in six sets, 4.5, 5.5 twice, 6.0 twice, 6.5) with `+0x18` and `+0x1c` the same for it (200 a
second, 0.1). Every frame the update eases `+0xcb0`, the pitch in use, to the set's
(`0x712a33`) and brings `+0x68`, the distance in use, to the set's (`0x712a94`), both through
`0x8f53a0(now, wanted, a second's worth, seconds, how near)`.

So `cm_SetCameraBaseDist`, which writes `+0x68`, holds only until the next update: at 200 a
second the camera is back at the set's 4.0 within a frame or two. Until b95 the mods' cameras
set their distance with it every frame from Lua, and got what the frame rate left: nearly
nothing at 100 frames a second, half of it at 240. Since b96 the port's code changes the sets
themselves (`Native::CameraSettings`, `game/p1/console.cpp`): every distance times a factor,
every pitch that is one a few degrees more, remembered by camera and read again whenever the
game writes a set anew; the Lua says the two numbers each frame (`cam <factor> <degrees>`
before the hour) and still sets what the calls do hold: the offset (`cm_SetCameraAvatarOffset`),
the lowest height, the field of view. `c`, the 2008 camera: 1.18 times the game's distances
and up to 1.40 at speed, the offset 0.65 to a side and 0.45 up, the lowest height 4.3 for the
game's 3.4. `a`, the alpha's, which comes first: 90 degrees across, 1.21 times the distances (at
that Alex stands 0.34 of the picture's height, the footage's; the game's 4.0 at 80 degrees
makes it 0.49), 5 degrees more pitch (17 for 12: the footage's horizon lies at a quarter of
the picture's height or above it), the offset's side 0. The log has the game's own values once
(`Alpha: the camera: ...`) and what the sets were made (`Cameras: the chase camera's settings:
...`).

## Frame rates above 60

The 60 FPS patch sets the flip rate to 0 (every vblank; 1 while a movie plays), and the game steps
by the time that passed, so run.py raises the vblank (`THEORDER_VBLANK_HZ`) and the present cap
(`THEORDER_FPS_LIMIT`) to the chosen rate (`THEORDER_PROTO_FPS`). Scaleform's movies run part of
their animation per `GFxMovieRoot::Advance` call (their timelines) and part by the time given
(halved by the patch at `0x3ff64e`): above 60 the menu mouse's Advance lets a movie advance at most
60 times a second, handing the skipped calls' time to the next one. (Scaling the time instead
slowed the loading screens to a crawl.) That alone left the menus too fast, so while the game's
menus are up (the top screen is not the HUD) VideoOut runs the vblank and limit at 60. Started with the
patch, the rate follows the Display screen's Frame rate row live (60 to 240): VideoOut's present
thread re-times its vblank and limit from `PortSettings::proto_fps` (`THEORDER_PROTO_LIVE_FPS`).

## The PC save menu (research, 1.1)

The PC (and PS3) version chooses a save slot on a screen of its own menus: `storage.gfx`, a list
of slots ("01  MISSION NAME / 2:41 PM 9/5/2017 / DIFFICULTY" with a picture, "Create new slot").
The PS4 game asks the system's save dialog instead (`sceSaveDataDialog`, which the port answers
with its overlay's list: `src/runtime_services.c`, `PortOverlay::BeginChoice`). Everything the PC
screen needs is still in the PS4 game and its files:

- `p1/art/hud/storage.gfx` (the screen: `$SelectSaveEntry`, `$SelectLoadEntry`, `$NewDataSlot`,
  `protosaveentry` rows with `mcSlotImage`), `protolistsaveimages.gfx`, `protosave.gfx`,
  `protosaveload.gfx` (both set `gStorage` flags for it).
- `engine::StorageManager` (made at start, `0xe8b90`; its dialog at `[0x126dea0]`, size 0x98,
  the overlay `STORAGE_OVERLAY` / `StorageDialog`). Its `StorageDialogState` (vtable slot 8,
  `0xe9260`) answers the screen's `DoCallBack`s from the dialog's fields:

  | callback | field |
  |---|---|
  | GetTitle / GetMessage | `+0x10` / `+0x18` (strings) |
  | GetButtonCount / GetButton | `+0x90` / the buttons at `+0x60` (16 bytes each: text, id) |
  | GetSelectionCount / GetNumSlots | `+0x50` / `+0x54` |
  | GetSelectionIcon | `+0x30` (an int per row) |
  | GetSelectionDetail / GetSelectionName | `+0x38` / `+0x40` (a string per row) |
  | GetSelectionDate / GetSelectionTime | `+0x48` (per row: u16 year, u8 month, day, hour, minute) |
  | SetSelection / SetButton | `+0x5c` (the row chosen) / `+0x58` (the button's id: the result) |

- The PC's way to show it is still there but never called on PS4 (`0xe8c50`, no callers): set
  `+0x10`..`+0x28` (title, message, a button preset 0-9, a callback), clear `+0x50`/`+0x58`,
  `0xe9080` (the preset's buttons), `0xe8320(dialog, -1, 0)` (the overlay up), then wait for
  `+0x58`.

1.1 b10 (`game/p1/save_menu.cpp`, `gpu/shim/port_save_menu.cpp`): when the game opens its save
list, the port fills those fields from the saves it keeps (title, subtitle, date; a new save is the
last row) and shows this screen instead of the overlay's list, then answers the system dialog with
the row chosen (OK) or a cancel. Not taken within a second: the overlay's list, as before.

storage.gfx shows the slot list only when the *message* (`GetMessage`, `+0x18`) is
`$SelectSaveEntry` or `$SelectLoadEntry`; anything else is a plain message box (b10 put the key in
the title and got an empty frame). It takes the last row for the new slot when its name equals
`gLoc.Loc("$NewDataSlot")`, so b11 asks protomain's `_global.gLoc.Loc` for that text through
`GFxMovie::Invoke` (`0x4055e0`). A row's number is its index + 1 unless the name ends in `( N)`.
If the screen closes without a button, the save or load is cancelled.

The rows' names and details are wide strings: the handler answers `GetSelectionName` /
`GetSelectionDetail` as GFx `StringW` (type 5), and the PS4's `wchar_t` is 16-bit (the game's
wide strings copy `2 * length` bytes), so b12 hands it UTF-16. As on PC, a row's name is the save's
subtitle (`MISSION( 3 )`) and its detail the difficulty (the param's detail), which
`theordergpu_choice_rows` passes from `save_open` next to the overlay's labels.

A row's picture is `GetSelectionIcon`, a frame of `slotImage` (protolistsaveimages.gfx): frame 1
is the [PROTOTYPE] card, frames 2-33 one per mission, labelled with its id (`e01m01`...). The PC
code that chose it is gone from the PS4 build (the setters `0xe8ed0` / `0xe8fa0` have no callers),
but the game's save file keeps the mission id at `0x524`, so b13 reads it from the save's folder
and shows that mission's frame.

## Next

1. **Renderer front end.** Map Pure3D's draw path: passes (`pure3d::Pass`, `ShadowPass`,
   `ProtoShadowPass`), drawables, materials (shaders and their parameters) and lights. Then
   follow each draw from the game's object to the GPU command, so the port knows what every draw
   is.
2. **Native lighting and shadows** on the port's own GPU passes: per-material changes such as
   PBR, ray-traced shadows (Vulkan ray queries) for the city.
3. **Assets.** The game's own loaders for its files (`.p3d`, textures, meshes), found through the
   map, then native loaders. From there the original's systems can be replaced one by one, as far
   as it goes.
