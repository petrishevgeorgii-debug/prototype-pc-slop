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
// Alex and farther still at speed, as in the April 2008 build: the game's own camera calls (cm_*),
// made from Lua every frame of the HUD screen; each guarded, so a build without one of them just
// goes without. 'a' the alpha mod's camera, which comes before 'c': the earliest footage's, far
// enough for Alex to stand a third of the picture's height (in the game he stands half of it)
// and straight behind him; what the game's own camera reads goes to the log once, to set it by. 'l' the engine's light: the game's second day profile (tod_BlendTo). 'h' and
// 'e<hour x 10>' are the alpha mod's: Alex's health and the engine's hour for the presenter,
// and the engine's evening light (tod_SetTimeOfDay).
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
  local alpha = string.find(flags, 'a', 1, true)
  if (alpha or string.find(flags, 'c', 1, true)) and cm_GetCameraBaseDist and cm_SetCameraBaseDist and PLAYER_1 then
    try(function()
      local now = cm_GetCameraBaseDist(0)
      if not B.base then B.base = now end
      -- On foot the distance is the game's own (or ours); in a vehicle the game sets another one,
      -- which is left alone.
      if B.set and math.abs(now - B.set) > 0.3 and math.abs(now - B.base) > 0.3 then return end
      local speed, p = 0, nil
      if go_GetPosition then
        p = go_GetPosition(PLAYER_1)
        if p and B.last and B.t and t > B.t then
          local dx, dy, dz = p.x - B.last.x, p.y - B.last.y, p.z - B.last.z
          speed = math.sqrt(dx * dx + dy * dy + dz * dz) / (t - B.t)
        end
        if p then B.last = { x = p.x, y = p.y, z = p.z } end
        B.t = t
      end
      local target = math.min(speed / 30, 1)
      B.k = (B.k or 0) + (target - (B.k or 0)) * 0.04
      -- The alpha's: one distance, at rest and at speed (the footage's Alex is as tall running
      -- as standing), eased in over the first second.
      local d = B.base * (1.18 + 0.22 * B.k)
      if alpha then
        B.far = (B.far or 1) + (1.6 - (B.far or 1)) * 0.05
        d = B.base * B.far
      end
      cm_SetCameraBaseDist(0, d)
      B.set = d
      if cm_GetCameraAvatarOffset and cm_SetCameraAvatarOffset and Vector then
        if not B.offset then
          local o = cm_GetCameraAvatarOffset(0)
          B.offset = { x = o.x, y = o.y, z = o.z }
        end
        if alpha then
          -- Straight behind Alex: he stands in the middle of the footage's picture.
          cm_SetCameraAvatarOffset(0, Vector(0, B.offset.y, B.offset.z))
        else
          -- As in the 2008 demo: a little to the side (over the right shoulder) and from above.
          cm_SetCameraAvatarOffset(0, Vector(B.offset.x + 0.65, B.offset.y + 0.45, B.offset.z))
        end
      end
      -- (the lowest the camera's target goes, in the world's own height: the game's own is 3.4;
      -- the alpha's camera leaves it)
      if cm_SetCameraMinHeight and not alpha then cm_SetCameraMinHeight(4.3) end
      if alpha and not B.cameraTold then  -- once in the log: what the game's camera reads
        B.cameraTold = true
        local function read(f, ...)
          if not f then return '?' end
          local ok, v = pcall(f, ...)
          if not ok then return 'error' end
          if type(v) == 'number' then return string.format('%.2f', v) end
          if type(v) == 'userdata' or type(v) == 'table' then
            local ok2, text = pcall(function() return string.format('%.2f %.2f %.2f', v.x, v.y, v.z) end)
            if ok2 then return text end
          end
          return tostring(v)
        end
        B.cameraSay = string.format('Alpha: the camera: the game\'s distance %.2f (now %.2f), its offset %s, lowest %s, highest %s, FOV %s; Alex at %s, the camera at %s',
          B.base, d, B.offset and string.format('%.2f %.2f %.2f', B.offset.x, B.offset.y, B.offset.z) or '?',
          read(cm_GetCameraMinHeight), read(cm_GetCameraMaxHeight), read(cm_GetChaseCamFOV),
          p and string.format('%.2f %.2f %.2f', p.x, p.y, p.z) or '?', read(cm_GetCurrentCameraPosition))
      end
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
    B.far = nil
  end
  -- The engine's light (l): the game's own second day profile (tod_BlendTo("default[0]",
  -- "day[1]", seconds); the game plays in "day[0]" and its scripts name no other use of the
  -- second), asked for again every ten seconds: the game sets its own back after a film or an
  -- interior. The infected zones' light is the engine's own business and stays.
  if string.find(flags, 'l', 1, true) and tod_BlendTo then
    if not B.light or t < B.light or t - B.light > 10 then
      local first = not B.light
      B.light = t
      try(function() tod_BlendTo('default[0]', 'day[1]', first and 0.5 or 2) end)
      if first and #errors == 0 then
        local hour = '?'
        if tod_GetTimeOfDay then
          local ok, v = pcall(tod_GetTimeOfDay)
          if ok and type(v) == 'number' then hour = string.format('%.1f', v) end
        end
        B.say = 'the light is the game\'s second day profile (day[1]), the hour ' .. hour
      end
    end
  end
  -- The alpha mod's evening (e and the hour x 10): the footage is a golden evening, and the game
  -- has one: its day profile has key frames for all 24 hours (manhattan_tod: the sun at 18 is
  -- low and golden), and the game itself starts at 12.5 with the clock running at speed 1. The
  -- hour is looked at once a second and set back to the evening when it has left it. A script of
  -- the game's that moves the clock itself (the hour is off again within seconds, three times)
  -- is left to it for two minutes: nothing of the game's waits for an hour that never comes.
  -- The hour goes to the port each frame ("tod <hour>"): the picture's grade follows it.
  local tod = nil
  local evening = string.match(flags, 'e(%d+)')
  if evening and tod_SetTimeOfDay and tod_GetTimeOfDay then
    local want = tonumber(evening) / 10
    if not B.hourAt or t < B.hourAt or t - B.hourAt >= 1 then
      B.hourAt = t
      local ok, now = pcall(tod_GetTimeOfDay)
      if ok and type(now) == 'number' then
        local off = math.abs(now - want)
        if off > 12 then off = 24 - off end
        if off > 0.08 and not (B.rest and t < B.rest and t > B.rest - 120) then
          if B.hourSet and t > B.hourSet and t - B.hourSet < 5 then B.fights = (B.fights or 0) + 1 else B.fights = 0 end
          if B.fights >= 3 then
            B.rest, B.fights = t + 120, 0
            B.say = string.format('Alpha: the game moves its clock itself (the hour is %.1f): the evening waits two minutes', now)
          else
            local before = now
            try(function() tod_SetTimeOfDay(want) end)
            B.hourSet = t
            local ok2, after = pcall(tod_GetTimeOfDay)
            if ok2 and type(after) == 'number' then now = after end
            if not B.hourTold and #errors == 0 then
              B.hourTold = true
              B.say = string.format('Alpha: the engine\'s evening light: the hour was %.1f, is %.1f', before, now)
            end
          end
        end
        B.hour = now
      end
    end
    tod = B.hour
  end
  -- The alpha mod's HUD shows Alex's health at the picture's edges too: it goes to the port each frame, as
  -- "hp <part of his full health>", before any message.
  local hp = nil
  if string.find(flags, 'h', 1, true) and go_GetHealth and go_GetMaxHealth and PLAYER_1 then
    local ok, now, full = pcall(function() return go_GetHealth(PLAYER_1), go_GetMaxHealth(PLAYER_1) end)
    if ok and type(now) == 'number' and type(full) == 'number' and full > 0 then
      hp = string.format('hp %.3f', math.max(0, math.min(1, now / full)))
      -- ... and whether one of the game's scenes is on (its scripts run them on camera 0 with
      -- the HUD away): no red then.
      if cm_IsScriptedCameraActive then
        local ok2, scene = pcall(cm_IsScriptedCameraActive, 0)
        hp = hp .. ((ok2 and scene == true) and ' scene 1' or ' scene 0')
        if not B.sceneTold and not B.say then  -- once in the log: what the game answers
          B.sceneTold = true
          B.say = 'Alpha: the scripted camera reads ' .. (ok2 and (type(scene) .. ' ' .. tostring(scene)) or ('an error: ' .. tostring(scene)))
        end
      end
    end
  end
  local say = nil
  if #errors > 0 then say = table.concat(errors, '; ')
  elseif B.say then say = B.say; B.say = nil
  elseif B.cameraSay then say = B.cameraSay; B.cameraSay = nil end
  -- the values for the port first ("hp 0.412 scene 0 tod 19.00"), then any message after a bar
  local values = hp
  if tod then values = (values and (values .. ' ') or '') .. string.format('tod %.2f', tod) end
  if values then return say and (values .. '|' .. say) or values end
  return say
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
            std::printf("Beta 2008: %s\n", defined ? "the mod's script is in the game's Lua" : "the mod's script could not be defined");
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
        if (text && *text && last != text) {
            last = text;
            if (std::strncmp(text, "Alpha: ", 7) == 0) {
                std::printf("%s\n", text);
            } else {
                std::printf("Beta 2008: %s\n", text);
            }
            std::fflush(stdout);
        }
    };
    Guest::Call<void>(kPushString, manager, flags);
    if (Guest::Call<std::uint8_t>(kCall, manager, 1) && Guest::Call<int>(kType, manager) == kLuaString) {
        const char* text = Guest::Call<const char*>(kToLString, lua, -1, nullptr);
        // The game's values for the presenter come first ("hp 0.412 scene 0 tod 19.00"), then any
        // message after a bar.
        const TheOrderGameMenu* menu = Native::Menu();
        bool values = false;
        while (text) {
            int which = -1;
            std::size_t skip = 0;
            if (std::strncmp(text, "hp ", 3) == 0) {
                which = THEORDER_VALUE_HEALTH, skip = 3;
            } else if (std::strncmp(text, "tod ", 4) == 0) {
                which = THEORDER_VALUE_HOUR, skip = 4;
            } else if (std::strncmp(text, "scene ", 6) == 0) {
                which = THEORDER_VALUE_SCENE, skip = 6;
            } else {
                break;
            }
            char* end = nullptr;
            const float value = std::strtof(text + skip, &end);
            if (!end || end == text + skip) break;
            if (menu && menu->game_value) menu->game_value(which, value);
            values = true;
            if (which == THEORDER_VALUE_HEALTH) {
                static bool told = false;
                if (!told) {
                    std::printf("Alpha: Alex's health goes to the screen's edges (%.2f now)\n", value);
                    std::fflush(stdout);
                    told = true;
                }
            }
            text = end;
            while (*text == ' ') ++text;
        }
        if (values) text = text && *text == '|' ? text + 1 : nullptr;
        note(text);
    }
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
