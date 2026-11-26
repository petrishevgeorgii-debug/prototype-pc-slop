// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE: the Lua console. The overlay's console (the key under Esc: ` on English keyboards,
// Ё on Russian ones; gpu/shim/port_console.cpp) queues what is typed; here, on the thread that
// runs the game's Lua (protomain's Advance, menu_mouse.cpp), each command runs in the game's own
// Lua 5.1 with the script manager the trainer uses (trainer.cpp), and what it printed or returned
// goes back to the console.
//
// A helper written in Lua (kHelper, defined once as the global __port_console) does the work:
// `help`, `find <text>` (the globals whose names hold the text: the game's script functions are
// globals, go_GetHealth, db_SetInt...), then the command as an expression (`return ` + it) or,
// if that does not compile, as statements; print is redirected meanwhile. Its result is one
// string: "\1" first for an error, "\2" for a note.

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

#include "game/guest.h"
#include "game/native_registry.h"
#include "game/p1/console.h"

namespace {

// The script manager and its helpers (trainer.cpp), and Lua 5.1's lua_tolstring.
constexpr std::uint64_t kScriptManager = 0xca650, kGetTop = 0xd1b20, kSetTop = 0xd1b30, kPushFunction = 0xd1ad0,
                        kPushString = 0xd1a80, kCall = 0xd1800, kType = 0xd1870, kToLString = 0x4d8390;
constexpr int kLuaFunction = 6, kLuaString = 4;

const char kHelper[] = R"LUA(
__port_console = function(src)
  local G = _G or getfenv(0)
  local out = {}
  local function show(...)
    local n = select('#', ...)
    local t = {}
    for i = 1, n do t[i] = tostring((select(i, ...))) end
    out[#out + 1] = table.concat(t, '    ')
  end
  local cmd, arg = string.match(src, '^%s*(%a+)%s*(.-)%s*$')
  if cmd == 'help' and arg == '' then
    if __port_ru then
      return '\2Введите код Lua и нажмите Enter: команды выполняются, у выражения показывается значение.\n' ..
        'find <текст>   функции и значения игры, в имени которых есть этот текст\n' ..
        'clear          очищает журнал\n' ..
        'Например:  find go_Set    go_GetHealth(PLAYER_1)    go_SetHealth(PLAYER_1, 5000)\n' ..
        'go_SlowMotion(0.5) — замедление (1 — обычная скорость)    F3 — скрыть HUD'
    end
    return '\2Type Lua and press Enter: statements run, an expression shows its value.\n' ..
      'find <text>   the game\'s functions and values whose names hold the text\n' ..
      'clear         empties this log\n' ..
      'For example:  find go_Set    go_GetHealth(PLAYER_1)    go_SetHealth(PLAYER_1, 5000)\n' ..
      'go_SlowMotion(0.5) slows the game (1 is normal)    F3 hides the HUD'
  end
  if cmd == 'find' and arg ~= '' then
    local names, needle = {}, string.lower(arg)
    for k, v in pairs(G) do
      if type(k) == 'string' and string.find(string.lower(k), needle, 1, true) then
        names[#names + 1] = k .. '  (' .. type(v) .. ')'
      end
    end
    table.sort(names)
    if #names == 0 then
      return '\2' .. (__port_ru and ('нет ничего с «' .. arg .. '» в имени') or ('nothing is named like "' .. arg .. '"'))
    end
    local shown = #names > 300 and 300 or #names
    local more = #names > shown and (__port_ru and ('\n... и ещё ' .. (#names - shown) .. ': уточните поиск')
      or ('\n... and ' .. (#names - shown) .. ' more: be more exact')) or ''
    return table.concat(names, '\n', 1, shown) .. more
  end
  local f, err = loadstring('return ' .. src, '=console')
  if not f then f, err = loadstring(src, '=console') end
  if not f then return '\1' .. tostring(err) end
  local function pack(...) return select('#', ...), {...} end
  local saved = print
  print = show
  local n, r = pack(pcall(f))
  print = saved
  if not r[1] then
    out[#out + 1] = tostring(r[2])
    return '\1' .. table.concat(out, '\n')
  end
  if n > 1 then show(unpack(r, 2, n)) end
  if #out == 0 then return '\2ok' end
  return table.concat(out, '\n')
end
)LUA";

bool Matches(std::uint64_t at, std::initializer_list<std::uint8_t> bytes) {
    return std::memcmp(Guest::Image() + at, std::data(bytes), bytes.size()) == 0;
}

bool Ready() {
    static const int ready = [] {
        const bool ok =
            Matches(kScriptManager, {0x48, 0x8b, 0x05, 0x39, 0x22, 0x1a, 0x01, 0xc3}) &&
            Matches(kGetTop, {0x48, 0x8b, 0x7f, 0x18, 0xe9}) && Matches(kSetTop, {0x48, 0x8b, 0x7f, 0x18, 0xe9}) &&
            Matches(kPushString, {0x48, 0x8b, 0x7f, 0x18, 0xe9}) &&
            Matches(kType, {0x48, 0x8b, 0x7f, 0x18, 0xbe, 0xff, 0xff, 0xff, 0xff, 0xe9}) &&
            Matches(kPushFunction, {0x55, 0x48, 0x89, 0xe5, 0x53, 0x50, 0x48, 0x89, 0xfb, 0x48, 0x8b, 0x7b, 0x18}) &&
            Matches(kCall, {0x55, 0x48, 0x89, 0xe5, 0x41, 0x56, 0x53, 0x48, 0x89, 0xfb, 0x48, 0x8b, 0x7b, 0x18, 0xba,
                            0x01, 0x00, 0x00, 0x00}) &&
            Matches(kToLString, {0x55, 0x48, 0x89, 0xe5, 0x41, 0x57, 0x41, 0x56, 0x53, 0x50, 0x49, 0x89, 0xd6, 0x89,
                                 0xf3});
        std::printf("Console: %s\n", ok ? "ready (the key under Esc)" : "off (the game's code is not where it was)");
        std::fflush(stdout);
        return ok ? 1 : 0;
    }();
    return ready != 0;
}

/// Defines the helper (once; again if the game's Lua lost it, after a load).
bool Define(void* manager) {
    const int top = Guest::Call<int>(kGetTop, manager);
    bool ok = false;
    if (Guest::Call<std::uint8_t>(kPushFunction, manager, "loadstring")) {
        // The game's language (run.py: THEORDER_LANGUAGE, 8 Russian) for the helper's own texts.
        static const std::string code = [] {
            const char* language = std::getenv("THEORDER_LANGUAGE");
            return std::string(language && std::strcmp(language, "8") == 0 ? "__port_ru = true\n" : "__port_ru = false\n") +
                   kHelper;
        }();
        Guest::Call<void>(kPushString, manager, code.c_str());
        ok = Guest::Call<std::uint8_t>(kCall, manager, 1) && Guest::Call<int>(kType, manager) == kLuaFunction &&
             Guest::Call<std::uint8_t>(kCall, manager, 0);
    }
    Guest::Call<void>(kSetTop, manager, top);
    return ok;
}

void Run(const TheOrderGameMenu* menu, const char* command) {
    void* manager = Guest::Call<void*>(kScriptManager);
    if (!manager) {
        menu->console_print("the game's Lua is not running yet", 2);
        return;
    }
    const int top = Guest::Call<int>(kGetTop, manager);
    bool have = Guest::Call<std::uint8_t>(kPushFunction, manager, "__port_console") != 0;
    if (!have) {
        Guest::Call<void>(kSetTop, manager, top);
        have = Define(manager) && Guest::Call<std::uint8_t>(kPushFunction, manager, "__port_console") != 0;
    }
    if (!have) {
        Guest::Call<void>(kSetTop, manager, top);
        menu->console_print("the console's helper could not be defined in the game's Lua", 2);
        return;
    }
    Guest::Call<void>(kPushString, manager, command);
    if (!Guest::Call<std::uint8_t>(kCall, manager, 1) || Guest::Call<int>(kType, manager) != kLuaString) {
        Guest::Call<void>(kSetTop, manager, top);
        menu->console_print("the game's Lua did not answer", 2);
        return;
    }
    void* lua = *reinterpret_cast<void**>(static_cast<std::uint8_t*>(manager) + 0x18);
    const char* text = Guest::Call<const char*>(kToLString, lua, -1, nullptr);
    if (text && text[0] == '\1') {
        menu->console_print(text + 1, 2);
    } else if (text && text[0] == '\2') {
        menu->console_print(text + 1, 3);
    } else if (text) {
        menu->console_print(text, 1);
    }
    Guest::Call<void>(kSetTop, manager, top);
}

// ---------------------------------------------------------------- the 2008 beta mod
// THEORDER_BETA (run.py, from the launcher's Extras > Mods): 'c' the camera a little farther from
// Alex and farther still at speed, as in the April 2008 build; 'k' the consume shot of 1:14-1:23 of
// that build's demo on every ordinary consume (the final game frames only special targets'). Both
// are the game's own camera calls (cm_*), made from Lua every frame of the HUD screen; each
// guarded, so a build without one of them just goes without.
const char kBeta[] = R"LUA(
__port_beta = function(flags)
  local B = __port_beta_state
  if not B then B = {}; __port_beta_state = B end
  local errors = {}
  local function try(f)
    local ok, err = pcall(f)
    if not ok then errors[#errors + 1] = tostring(err) end
  end
  -- The time: the game's real-time clock, else Lua's, else frames at 60 a second.
  B.frames = (B.frames or 0) + 1
  local t = B.frames / 60
  if time_GetElapsedRealTime then
    local ok, v = pcall(time_GetElapsedRealTime)
    if ok and type(v) == 'number' then t = v end
  elseif os and os.clock then t = os.clock() end
  if B.shot then
    -- the consume shot has the chase camera (below)
  elseif string.find(flags, 'c', 1, true) and cm_GetCameraBaseDist and cm_SetCameraBaseDist and PLAYER_1 then
    try(function()
      local now = cm_GetCameraBaseDist(0)
      if not B.base then B.base = now end
      -- On foot the distance is the game's own (or ours); in a vehicle the game sets another one,
      -- which is left alone.
      if B.set and math.abs(now - B.set) > 0.3 and math.abs(now - B.base) > 0.3 then return end
      local speed = 0
      if go_GetPosition then
        local p = go_GetPosition(PLAYER_1)
        if p and B.last and B.t and t > B.t then
          local dx, dy, dz = p.x - B.last.x, p.y - B.last.y, p.z - B.last.z
          speed = math.sqrt(dx * dx + dy * dy + dz * dz) / (t - B.t)
        end
        if p then B.last = { x = p.x, y = p.y, z = p.z } end
        B.t = t
      end
      local target = math.min(speed / 30, 1)
      B.k = (B.k or 0) + (target - (B.k or 0)) * 0.04
      local d = B.base * (1.18 + 0.22 * B.k)
      cm_SetCameraBaseDist(0, d)
      B.set = d
      -- As in the 2008 demo: a little to the side (over the right shoulder) and from above.
      if cm_GetCameraAvatarOffset and cm_SetCameraAvatarOffset and Vector then
        if not B.offset then
          local o = cm_GetCameraAvatarOffset(0)
          B.offset = { x = o.x, y = o.y, z = o.z }
        end
        cm_SetCameraAvatarOffset(0, Vector(B.offset.x + 0.65, B.offset.y + 0.45, B.offset.z))
      end
      if cm_SetCameraMinHeight then cm_SetCameraMinHeight(4.3) end  -- the game's own is 3.4
    end)
  elseif B.base and B.set and cm_SetCameraBaseDist then
    try(function()  -- switched off: the game's camera again
      cm_SetCameraBaseDist(0, B.base)
      if B.offset and cm_SetCameraAvatarOffset and Vector then
        cm_SetCameraAvatarOffset(0, Vector(B.offset.x, B.offset.y, B.offset.z))
      end
      if cm_SetCameraMinHeight then cm_SetCameraMinHeight(3.4) end
    end)
    B.set = nil
  end
  -- The consume shot, as at 1:17-1:23 of the April 2008 demo, made with the chase camera itself:
  -- it always frames Alex, so it follows the consume's animation wherever it takes him, and it is
  -- the camera the game shows during a consume (the framer and scripted cameras of b53-b55 took
  -- their calls and showed nothing; the dramatic camera's canned moves, b56, looked off at the
  -- buildings). For three cuts the camera is pointed (cm_ResetChaseCamFacing3D, every frame, so
  -- the stick and mouse do not take it), brought in or out, its height limits set:
  -- close and low at Alex's right as he takes hold, drifting round to the front; from above,
  -- down on the victim in front of him, sinking; low on the ground in front, looking up at him,
  -- pushing in. Laid out from Alex's own facing (go_GetOrientation). Then the camera behind him
  -- again, and the game's (or the 2008 camera's) settings back.
  if not B.told_flags then
    B.told_flags = true
    errors[#errors + 1] = 'flags ' .. flags .. (string.find(flags, 'k', 1, true) and ' (consume shot on)' or ' (consume shot off)')
  end
  if string.find(flags, 'k', 1, true) and go_IsPlayerConsuming and PLAYER_1 then
    try(function()
      local ok, v = pcall(go_IsPlayerConsuming)
      local now = ok and v and true or false
      if now and not B.consuming and not B.shot then __port_beta_shot_start(t) end
      B.consuming = now
      if B.shot then __port_beta_shot_frame(t) end
    end)
  end
  if B.note then
    errors[#errors + 1] = 'consume shot: ' .. B.note
    B.note = nil
  end
  if #errors > 0 then return table.concat(errors, '; ') end
  return nil
end

-- Each cut: seconds; where the camera stands round Alex at its start and end (degrees round him
-- from behind: 90 his right, 180 in front of him) and how much it looks up
-- (negative: down); its distance (times the game's); the lowest the camera may go.
local CUTS = {
  { time = 1.3, round = { 105, 135 }, up = { 0.22, 0.20 }, dist = { 0.42, 0.38 }, low = 0.6 },
  { time = 1.6, round = { 10, 25 },   up = { -1.6, -1.8 }, dist = { 0.62, 0.50 }, low = 0.6 },
  { time = 2.2, round = { 200, 190 }, up = { 0.32, 0.28 }, dist = { 0.85, 0.70 }, low = 0.3 },
}

local function lerp(a, b, k) return a + (b - a) * k end

local function call(B, what, f, ...)
  if not f then return end
  local ok, err = pcall(f, ...)
  if not ok and not B.failed then B.failed = true; B.note = what .. ': ' .. tostring(err) end
end

__port_beta_shot_start = function(t)
  local B = __port_beta_state
  if not (cm_ResetChaseCamFacing3D and cm_GetCameraBaseDist and cm_SetCameraBaseDist and Vector) then
    B.note = 'no chase camera calls in this build'; return
  end
  for _, f in ipairs({ cm_IsDramaticCameraActive, cm_IsFramerCamActive, cm_IsScriptedCameraActive }) do
    local ok, v = pcall(f or function() return false end)
    if ok and v then B.note = 'the game runs its own camera'; return end
  end
  if go_IsPlayerInDevastator then
    local ok, v = pcall(go_IsPlayerInDevastator)
    if ok and v then B.note = 'a devastator'; return end
  end
  -- Alex's facing on the ground.
  local fx, fz = 0, 1
  if go_GetOrientation then
    local ok, o = pcall(go_GetOrientation, PLAYER_1)
    if ok and o then
      local n = math.sqrt(o.x * o.x + o.z * o.z)
      if n > 0.01 then fx, fz = o.x / n, o.z / n end
    end
  end
  local saved = {}
  saved.dist = B.set and B.base or cm_GetCameraBaseDist(0)
  if cm_GetCameraMinHeight then pcall(function() saved.low = cm_GetCameraMinHeight(0) end) end
  if cm_GetCameraMaxHeight then pcall(function() saved.high = cm_GetCameraMaxHeight(0) end) end
  if cm_GetCameraAvatarOffset then pcall(function()
    local o = cm_GetCameraAvatarOffset(0); saved.offset = { x = o.x, y = o.y, z = o.z }
  end) end
  -- How the player's camera looks now (to give it back that way): from its place to Alex's
  -- chest; else level behind him, a little down.
  saved.look = { x = fx, y = -0.25, z = fz }
  if go_GetPosition then
    for _, f in ipairs({ cm_GetCurrentInGameCameraPosition, cm_GetCurrentCameraPosition }) do
      if f and not saved.from_camera then
        local ok, cp = pcall(f)
        local ok2, p = pcall(go_GetPosition, PLAYER_1)
        if ok and ok2 and p and (type(cp) == 'userdata' or type(cp) == 'table') then
          local lx, ly, lz = p.x - cp.x, p.y + 1.5 - cp.y, p.z - cp.z
          local n = math.sqrt(lx * lx + ly * ly + lz * lz)
          if n > 0.5 and n < 40 then
            saved.look = { x = lx / n, y = ly / n, z = lz / n }
            saved.from_camera = true
          end
        end
      end
    end
  end
  B.shot = { start = t, fx = fx, fz = fz, saved = saved, cut = 0 }
  B.failed = nil
  B.note = 'started (Alex faces ' .. string.format('%.2f %.2f', fx, fz) .. ', distance ' .. tostring(saved.dist) ..
           ', heights ' .. tostring(saved.low) .. '-' .. tostring(saved.high) .. ')'
end

__port_beta_shot_frame = function(t)
  local B = __port_beta_state
  local S = B.shot
  local at = t - S.start
  local i, k = nil, 0
  local from = 0
  for n = 1, #CUTS do
    if at < from + CUTS[n].time then i = n; k = (at - from) / CUTS[n].time; break end
    from = from + CUTS[n].time
  end
  if not i then __port_beta_shot_end(); return end
  local c = CUTS[i]
  -- The camera's place round Alex, and the way it looks: from there to him.
  local a = math.rad(lerp(c.round[1], c.round[2], k))
  local fx, fz = S.fx, S.fz
  local rx, rz = fz, -fx                     -- his right
  local px = -fx * math.cos(a) + rx * math.sin(a)   -- 0 behind him, 90 his right, 180 in front
  local pz = -fz * math.cos(a) + rz * math.sin(a)
  local up = lerp(c.up[1], c.up[2], k)
  local lx, ly, lz = -px, up, -pz
  local n = math.sqrt(lx * lx + ly * ly + lz * lz)
  local d = S.saved.dist or 5
  if i ~= S.cut then   -- a cut: the lens and the height limits once
    S.cut = i
    call(B, 'cm_SetCameraMinHeight', cm_SetCameraMinHeight, c.low)
    if S.saved.high then call(B, 'cm_SetCameraMaxHeight', cm_SetCameraMaxHeight, math.max(S.saved.high, 12)) end
    if S.saved.offset and cm_SetCameraAvatarOffset then
      call(B, 'cm_SetCameraAvatarOffset', cm_SetCameraAvatarOffset, 0, Vector(S.saved.offset.x, S.saved.offset.y, S.saved.offset.z))
    end
  end
  call(B, 'cm_SetCameraBaseDist', cm_SetCameraBaseDist, 0, d * lerp(c.dist[1], c.dist[2], k))
  call(B, 'cm_ResetChaseCamFacing3D', cm_ResetChaseCamFacing3D, Vector(lx / n, ly / n, lz / n), 0.0)
end

__port_beta_shot_end = function()
  local B = __port_beta_state
  local S = B and B.shot
  if not S then return end
  B.shot = nil
  local v = S.saved
  if v.dist then call(B, 'cm_SetCameraBaseDist', cm_SetCameraBaseDist, 0, v.dist) end
  call(B, 'cm_SetCameraMinHeight', cm_SetCameraMinHeight, v.low or 3.4)   -- the game's own is 3.4
  if v.high then call(B, 'cm_SetCameraMaxHeight', cm_SetCameraMaxHeight, v.high) end
  if v.offset and cm_SetCameraAvatarOffset then
    call(B, 'cm_SetCameraAvatarOffset', cm_SetCameraAvatarOffset, 0, Vector(v.offset.x, v.offset.y, v.offset.z))
  end
  -- The camera's way of looking is the facing last given, held (b57 left it looking down from
  -- above): give it back the player's, level behind Alex as before the shot.
  local l = v.look
  local n = math.sqrt(l.x * l.x + l.y * l.y + l.z * l.z)
  call(B, 'cm_ResetChaseCamFacing3D', cm_ResetChaseCamFacing3D, Vector(l.x / n, l.y / n, l.z / n), 0.4)
  if not B.failed then
    B.note = 'ended (the camera looks as before' .. (v.from_camera and ', from the camera' or ', level behind him') ..
             string.format(': %.2f %.2f %.2f)', l.x / n, l.y / n, l.z / n)
  end
end
)LUA";

void BetaRun(const char* flags) {
    void* manager = Guest::Call<void*>(kScriptManager);
    if (!manager) return;
    const int top = Guest::Call<int>(kGetTop, manager);
    bool have = Guest::Call<std::uint8_t>(kPushFunction, manager, "__port_beta") != 0;
    if (!have) {
        Guest::Call<void>(kSetTop, manager, top);
        bool defined = false;
        if (Guest::Call<std::uint8_t>(kPushFunction, manager, "loadstring")) {
            Guest::Call<void>(kPushString, manager, kBeta);
            defined = Guest::Call<std::uint8_t>(kCall, manager, 1) && Guest::Call<int>(kType, manager) == kLuaFunction &&
                      Guest::Call<std::uint8_t>(kCall, manager, 0);
        }
        Guest::Call<void>(kSetTop, manager, top);
        static bool told = false;
        if (!told) {
            std::printf("Beta 2008: %s\n", defined ? "the camera script is in the game's Lua" : "the camera script could not be defined");
            std::fflush(stdout);
            told = true;
        }
        if (!defined) return;
        have = Guest::Call<std::uint8_t>(kPushFunction, manager, "__port_beta") != 0;
        if (!have) { Guest::Call<void>(kSetTop, manager, top); return; }
    }
    void* lua = *reinterpret_cast<void**>(static_cast<std::uint8_t*>(manager) + 0x18);
    static std::string last;
    const auto note = [&](const char* text) {  // each new message once in the log
        if (text && last != text) {
            last = text;
            std::printf("Beta 2008: %s\n", text);
            std::fflush(stdout);
        }
    };
    Guest::Call<void>(kPushString, manager, flags);
    if (Guest::Call<std::uint8_t>(kCall, manager, 1) && Guest::Call<int>(kType, manager) == kLuaString)
        note(Guest::Call<const char*>(kToLString, lua, -1, nullptr));
    Guest::Call<void>(kSetTop, manager, top);
}

} // namespace

namespace Native {

void BetaFrame(const char* screen) {
    static const std::string flags = [] {
        const char* v = std::getenv("THEORDER_BETA");
        return std::string(v ? v : "");
    }();
    if (flags.empty() || !screen || std::strcmp(screen, "IGHUD") != 0 || !Ready()) return;  // in play only
    BetaRun(flags.c_str());
}

void ConsoleFrame() {
    const TheOrderGameMenu* menu = Native::Menu();
    if (!menu || !menu->console_take || !menu->console_print) return;
    char command[512];
    for (int i = 0; i < 4 && menu->console_take(command, sizeof(command)); ++i) {
        if (!Ready()) {
            menu->console_print("the console does not know this build of the game", 2);
            continue;
        }
        Run(menu, command);
    }
}

} // namespace Native
