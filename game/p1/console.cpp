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
#include <utility>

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
// Alex and farther still at speed, as in the April 2008 build; 'k' a cinematic camera when Alex
// consumes anyone (the final game keeps those for Web of Intrigue targets). Both are the game's
// own camera calls (cm_*), made from Lua every frame of the HUD screen; each guarded, so a
// build without one of them just goes without.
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
  local wide = string.find(flags, 'c', 1, true) ~= nil   -- the 2008 chase camera
  local cine = string.find(flags, 'k', 1, true) ~= nil   -- the close shot on consumes
  -- The consume shot (as at 2:01 in the 2008 demo): when Alex starts to consume someone, the
  -- game's own dramatic camera plays one of its close shots around him (the native side adds
  -- the cameras, __port_beta_shot starts it). If it does not start, the chase camera moves in.
  local request = false
  local consuming = false
  if cine and go_IsPlayerConsuming then
    local ok, v = pcall(go_IsPlayerConsuming)
    consuming = ok and v and true or false
    if consuming and not B.consuming then request = true end
    B.consuming = consuming
  end
  B.now = t
  if (wide or cine) and cm_GetCameraBaseDist and cm_SetCameraBaseDist and PLAYER_1 then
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
      -- Without the dramatic camera: the chase camera close and low beside Alex for the consume.
      local on = cine and B.fallback and (consuming or (B.hold and t < B.hold))
      B.m = (B.m or 0) + ((on and 1 or 0) - (B.m or 0)) * (on and 0.12 or 0.05)
      local m = B.m
      local far = wide and (1.18 + 0.22 * B.k) or 1
      local d = B.base * (far * (1 - m) + 0.42 * m)
      cm_SetCameraBaseDist(0, d)
      B.set = d
      -- On foot, as in the 2008 demo: a little to the side (over the right shoulder) and from
      -- above; in the consume shot further to the side and down at the chest.
      if cm_GetCameraAvatarOffset and cm_SetCameraAvatarOffset and Vector then
        if not B.offset then
          local o = cm_GetCameraAvatarOffset(0)
          B.offset = { x = o.x, y = o.y, z = o.z }
        end
        local sx, sy = wide and 0.65 or 0, wide and 0.45 or 0
        cm_SetCameraAvatarOffset(0, Vector(B.offset.x + sx * (1 - m) + 0.95 * m,
                                           B.offset.y + sy * (1 - m) - 0.35 * m, B.offset.z))
      end
      if cm_SetCameraMinHeight then
        cm_SetCameraMinHeight((wide and 4.3 or 3.4) * (1 - m) + 1.6 * m)  -- the game's own is 3.4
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
  end
  if #errors > 0 then return table.concat(errors, '; ') end
  if request then return '\3' end
  return nil
end

-- Starts the consume shot: `added` cameras wait in the game's dramatic camera (console.cpp). The
-- camera follows Alex, blends in over a quarter of a second and out over half of one.
__port_beta_shot = function(added)
  local B = __port_beta_state
  if not B then return nil end
  local started = false
  if (tonumber(added) or 0) > 0 and cm_StartDramaticCamera and Vector and PLAYER_1 then
    if cm_EnableDramaticCamera and not B.dramatic then pcall(cm_EnableDramaticCamera, true); B.dramatic = true end
    local ok, r = pcall(cm_StartDramaticCamera, PLAYER_1, Vector(0, 0, 0), true, 0, 0.25, 0.5)
    started = ok and r and true or false
    if not ok then return tostring(r) end
  end
  B.fallback = not started
  if not started then B.hold = (B.now or 0) + 2.6 end
  return started and 'the consume shot: the dramatic camera' or 'the consume shot: the chase camera (the dramatic camera did not start)'
end
)LUA";

// The consume shot's cameras: the game's own camera animations about a character (art/alex/alex.p3d,
// always loaded with Alex), the ones its fight trees play on the stealth consumes and the grapple
// beatdown: close, low, moving around him, as the consume cameras of the 2008 build. Each is sped
// up to about three seconds, a consume's length.
struct Shot {
    const char* name;
    float speed;
};
const Shot kShots[] = {
    {"alex_stealth_consumes_bearhug_002_gv_cam1", 1.30f},      // low, around him from behind to the front
    {"alex_stealth_consumes_full_nelson_002_gv_cam1", 1.15f},  // from above in front, down behind him
    {"alex_stealth_consumes_break_neck_gv_cam1", 1.25f},       // over the shoulder
    {"alex_stealth_consumes_rip_jugular_002_gv_cam1", 1.05f},  // close at the head
    {"alex_grap_beatdown_cam1", 2.10f},                        // a low turn around him
};

// engine::camera::DramaticCamera (proto::CameraManager + 0x60) and the animations' inventory, as
// cm_AddDramaticCamera (0x70d190) uses them. That script function gives every camera an end frame
// of 0, a shot of no length; DramaticCamera's own Add takes -1 for the whole animation.
constexpr std::uint64_t kCameraManager = 0x135c5f0, kInventory = 0x1233688, kAnimationCaster = 0x10acf10 + 0x10,
                        kHashName = 0x935620, kDramaticAdd = 0x943ba0;

bool ShotReady() {
    static const int ready = [] {
        const bool ok =
            Matches(kHashName, {0x55, 0x48, 0x89, 0xe5, 0x53, 0x50, 0x48, 0x89, 0xf3, 0x48, 0x89, 0xf8, 0x48, 0x85, 0xc0}) &&
            Matches(kDramaticAdd, {0x55, 0x48, 0x89, 0xe5, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x53, 0x48,
                                   0x83, 0xec, 0x28, 0x41, 0x89, 0xce}) &&
            // cm_AddDramaticCamera: lea the inventory, lea the animation caster
            Matches(0x70d1d1, {0x48, 0x8d, 0x05, 0xb0, 0x64, 0xb2, 0x00, 0x48, 0x8b, 0x38, 0x48, 0x8d, 0x05, 0x2e, 0xfd,
                               0x99, 0x00, 0x48, 0x83, 0xc0, 0x10}) &&
            // DramaticCameraAction: lea the camera manager
            Matches(0x8f78ce, {0x48, 0x8d, 0x05, 0x1b, 0x4d, 0xa6, 0x00, 0x48, 0x8b, 0x38});
        if (!ok) {
            std::printf("Beta 2008: the consume shot uses the chase camera (the game's code is not where it was)\n");
            std::fflush(stdout);
        }
        return ok ? 1 : 0;
    }();
    return ready != 0;
}

/// Adds up to four of the shots (the dramatic camera's room), in a new order each time, plain and
/// mirrored; the camera then picks one it can see Alex from. Returns how many it took.
int AddShots() {
    if (!ShotReady()) return 0;
    void* manager = Guest::At<void*>(kCameraManager);
    void* inventory = Guest::At<void*>(kInventory);
    void* camera = manager ? Guest::Field<void*>(manager, 0x60) : nullptr;
    if (!inventory || !camera) return 0;
    constexpr int count = static_cast<int>(sizeof(kShots) / sizeof(kShots[0]));
    int order[count];
    for (int i = 0; i < count; ++i) order[i] = i;
    for (int i = count - 1; i > 0; --i) std::swap(order[i], order[std::rand() % (i + 1)]);
    int added = 0;
    for (int i = 0; i < count && added < 4; ++i) {
        const Shot& shot = kShots[order[i]];
        std::uint64_t key = Guest::Call<std::uint64_t>(kHashName, shot.name, 0);
        struct {
            void* vtable;
        } caster{Guest::Image() + kAnimationCaster};
        using Find = void* (GUEST_ABI*)(void*, void*, std::uint64_t*, int);
        const Find find = reinterpret_cast<Find>((*reinterpret_cast<void***>(inventory))[6]);
        void* animation = find(inventory, &caster, &key, 1);
        if (!animation) continue;
        // (camera, animation, plain, mirrored, first frame, last frame: all, speed, weight)
        if (Guest::Call<std::uint8_t>(kDramaticAdd, camera, animation, 1, 1, 0.0f, -1.0f, shot.speed, 1.0f)) ++added;
    }
    return added;
}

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
    bool shot = false;
    Guest::Call<void>(kPushString, manager, flags);
    if (Guest::Call<std::uint8_t>(kCall, manager, 1) && Guest::Call<int>(kType, manager) == kLuaString) {
        const char* text = Guest::Call<const char*>(kToLString, lua, -1, nullptr);
        if (text && text[0] == '\3') shot = true;  // a consume began: the shot
        else note(text);
    }
    Guest::Call<void>(kSetTop, manager, top);
    if (shot && Guest::Call<std::uint8_t>(kPushFunction, manager, "__port_beta_shot")) {
        const std::string added = std::to_string(AddShots());
        Guest::Call<void>(kPushString, manager, added.c_str());
        if (Guest::Call<std::uint8_t>(kCall, manager, 1) && Guest::Call<int>(kType, manager) == kLuaString)
            note(Guest::Call<const char*>(kToLString, lua, -1, nullptr));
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
