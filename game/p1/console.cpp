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
  if string.find(flags, 'c', 1, true) and cm_GetCameraBaseDist and cm_SetCameraBaseDist and PLAYER_1 then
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
  -- The consume shot, as at 1:17-1:23 of the April 2008 demo: three cuts of the game's framer
  -- camera (set up as its own scripts do: one view, a locator, an offset and a time per shot,
  -- focus objects with a mask of the shots that look at them). Close and low at Alex's side as
  -- he takes hold; straight down over the victim as the tendrils take him; low on the ground in
  -- front as Alex stands over what is left. Started from a timer of the game's script manager, as
  -- its scripts start theirs, and not over any camera the game runs itself (a special target's
  -- consume, a cutscene, a vehicle).
  if not B.told_flags then
    B.told_flags = true
    errors[#errors + 1] = 'flags ' .. flags .. (string.find(flags, 'k', 1, true) and ' (consume shot on)' or ' (consume shot off)')
  end
  if string.find(flags, 'k', 1, true) and go_IsPlayerConsuming and PLAYER_1 then
    try(function()
      B.now = t
      local ok, v = pcall(go_IsPlayerConsuming)
      local now = ok and v and true or false
      if now and not B.consuming and not B.shot then
        B.want = t
        B.note = 'consume seen'
        if sm_StartTimer then pcall(sm_StartTimer, 0.05, '__port_beta_shot()') end
      end
      -- The timer did not run it: start it from here (as b23's single framer shot did).
      if B.want and not B.shot and t > B.want + 0.3 then __port_beta_shot() end
      B.consuming = now
      if B.shot and B.shot_until and t > B.shot_until + 1.0 then __port_beta_shot_end() end
    end)
  end
  if B.note then
    errors[#errors + 1] = 'consume shot: ' .. B.note
    B.note = nil
  end
  if #errors > 0 then return table.concat(errors, '; ') end
  return nil
end

local function busy()   -- a framer shot the game runs itself (a special target's consume)
  if cm_IsFramerCamActive then
    local ok, v = pcall(cm_IsFramerCamActive)
    if ok and v then return true end
  end
  return false
end

__port_beta_shot = function()
  local B = __port_beta_state
  if not B or B.shot or not B.want then return end
  B.want = nil
  if not cm_CreateFramerCamSequence or not Vector then B.note = 'no framer camera in this build'; return end
  if busy() then B.note = 'the game runs its own shot'; return end
  if go_IsPlayerInDevastator then
    local ok, v = pcall(go_IsPlayerInDevastator)
    if ok and v then B.note = 'a devastator'; return end
  end
  local victim = nil
  if go_GetGrabbedObject then
    local ok, v = pcall(go_GetGrabbedObject, PLAYER_1)
    if ok and v and (not go_IsValid or go_IsValid(v)) then victim = v end
  end
  local times = { 1.3, 1.6, 2.3 }
  local locators, offsets, focus, masks
  if victim then
    locators = { PLAYER_1, victim, PLAYER_1 }
    offsets = { Vector(1.25, -0.1, -0.55), Vector(0.25, 2.5, 0.2), Vector(-1.5, -0.55, 2.7) }
    focus, masks = { PLAYER_1, victim }, { 5.0, 3.0 }
  else
    locators = { PLAYER_1, PLAYER_1, PLAYER_1 }
    offsets = { Vector(1.25, -0.1, -0.55), Vector(0.25, 2.6, 1.1), Vector(-1.5, -0.55, 2.7) }
    focus, masks = { PLAYER_1 }, { 7.0 }
  end
  local hud = 0
  if HUD_ELEMENT and HUD_ELEMENT.MARKERS and HUD_ELEMENT.BUTTON_HINT then
    hud = HUD_ELEMENT.MARKERS + HUD_ELEMENT.BUTTON_HINT
  end
  local ok, seq = pcall(cm_CreateFramerCamSequence, {
    name = 'portConsumeShot', freezePlayer = false, fadeOnStart = false, dampeningFactor = 0.2,
    isRealtime = true, blendOutTime = 0.6, letterBox = false, ignoreHUDElements = hud,
    viewDefs = { {
      name = 'view1', viewTransitionTime = 0.0,
      posLocators = locators, posOffsets = offsets, posOffsetsInWorldSpace = false,
      focusObjects = focus, focusObjectMasks = masks, framingHeights = { 1.9, 1.4, 2.4 },
      shotTimes = times, transitionTimes = { 0.0, 0.0 },
    } },
  })
  if not ok or not seq then
    B.note = 'the framer camera refused: ' .. tostring(seq)
    return
  end
  B.shot = seq
  B.note = 'started' .. (victim and ' on the victim' or ' (no victim found)')
  B.shot_until = (B.now or 0) + times[1] + times[2] + times[3]
  if sm_StartTimer then pcall(sm_StartTimer, times[1] + times[2] + times[3], '__port_beta_shot_end()') end
end

__port_beta_shot_end = function()
  local B = __port_beta_state
  if not B or not B.shot then return end
  local seq = B.shot
  B.shot = nil
  B.shot_until = nil
  if cm_CancelFramerCamSequence then pcall(cm_CancelFramerCamSequence, seq) end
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
