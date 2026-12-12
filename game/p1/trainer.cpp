// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE: the trainer (docs/NATIVE.md). Its screen is a page of the game's own pause menu
// (scripts/proto_menu.py makes it from the pause Controller screen, in place of the developers'
// debug screen PROTO_PAUSE_DEBUG; its rows are the port's page 3, gpu/shim/port_game_menu.cpp).
// F1 or the touchpad held opens it: from the game the port presses Options (the pause menu opens)
// and then pushes the screen; backing out of it, or F1 again, goes back to the game.
//
// What the rows do runs as Lua in the game's own scripting (the functions its mission scripts
// call: go_SetHealth, go_SetDamageable, db_SetInt, UnlockForMission...), with the game's script
// manager (0xca650): loadstring, then the chunk, through its own push and call helpers. It runs
// in protomain's Advance (menu_mouse.cpp), on the thread that runs the game's Lua.

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>

#include "game/guest.h"
#include "game/native_registry.h"
#include "game/p1/trainer.h"

namespace {

// The game's script manager (Lua 5.1) and its helpers: (manager) the Lua state at +0x18.
constexpr std::uint64_t kScriptManager = 0xca650, kGetTop = 0xd1b20, kSetTop = 0xd1b30, kPushFunction = 0xd1ad0,
                        kPushString = 0xd1a80, kCall = 0xd1800, kType = 0xd1870, kGetFloat = 0xd1960;
// GFxMovie::Invoke(method, GFxValue* result, const GFxValue* args, UInt count).
constexpr std::uint64_t kInvoke = 0x4055e0;
constexpr int kLuaFunction = 6;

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
            Matches(kGetFloat, {0x55, 0x48, 0x89, 0xe5, 0x41, 0x57, 0x41, 0x56, 0x53, 0x50, 0x49, 0x89, 0xf7}) &&
            Matches(kInvoke, {0x55, 0x48, 0x89, 0xe5, 0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x53, 0x48,
                              0x83, 0xec, 0x58, 0x45, 0x89, 0xc4});
        std::printf("Trainer: %s\n", ok ? "ready (F1, or hold the touchpad)" : "off (the game's code is not where it was)");
        std::fflush(stdout);
        return ok ? 1 : 0;
    }();
    return ready != 0;
}

/// Runs `code` as a Lua chunk; its first result (a number) into `result` when given.
bool RunLua(const char* code, float* result = nullptr) {
    void* manager = Guest::Call<void*>(kScriptManager);
    if (!manager) return false;
    const int top = Guest::Call<int>(kGetTop, manager);
    bool ok = false;
    if (Guest::Call<std::uint8_t>(kPushFunction, manager, "loadstring")) {
        Guest::Call<void>(kPushString, manager, code);
        if (Guest::Call<std::uint8_t>(kCall, manager, 1) && Guest::Call<int>(kType, manager) == kLuaFunction &&
            Guest::Call<std::uint8_t>(kCall, manager, 0)) {
            ok = true;
            if (result) {
                void* lua = *reinterpret_cast<void**>(static_cast<std::uint8_t*>(manager) + 0x18);
                float value = 0.0f;
                *result = Guest::Call<std::uint8_t>(kGetFloat, lua, &value) ? value : -1.0f;
            }
        }
    }
    Guest::Call<void>(kSetTop, manager, top);
    return ok;
}

bool Invoke(void* movie, const char* method) {
    std::uint8_t result[16] = {};
    if (Guest::Call<std::uint8_t>(kInvoke, movie, method, result, nullptr, 0u)) return true;
    char rooted[64];
    std::snprintf(rooted, sizeof(rooted), "_root.%s", method);
    return Guest::Call<std::uint8_t>(kInvoke, movie, rooted, result, nullptr, 0u) != 0;
}

void Log(const char* text) {
    std::printf("Trainer: %s\n", text);
    std::fflush(stdout);
}

// ---- what the rows do

// go_SetDamageable counts (the health behaviour adds 1 or -1: +0x28), so it is said once per
// player object: __port_god holds the one made undamageable, and only that one is given back.
const char kGod[] = "local p=PLAYER_1 if p and go_IsValid(p) then "
                    "if __port_god~=p then go_SetDamageable(p,false) __port_god=p end "
                    "local m=go_GetMaxRegenHealth(p) if m and go_GetHealth(p)<m then go_SetHealth(p,m) end end";
const char kMortal[] = "local p=PLAYER_1 if p and __port_god==p and go_IsValid(p) then go_SetDamageable(p,true) end "
                       "__port_god=nil";
// Critical mass: Alex's health behaviour (proto::PrototypeHealthBehaviour) takes a SetHealth above
// its normal top only scaled by criticalMassHealthGainFactor, so the game's own go_SetHealth
// never filled it. The trainer asks with a marker value instead, which HealthMessage below (its
// message handler, in the class's vtable) turns into the full bar: the top + critical mass.
constexpr float kFillMarker = 98765.0f;
const char kCriticalMass[] = "local p=PLAYER_1 if p and go_IsValid(p) then "
                             "go_SetHealth(p,98765) "
                             "return go_GetHealth(p) end return -1";

// proto::PrototypeHealthBehaviour: its vtable's message handler (slot 5 past the vtable's two
// header words), engine::HealthBehaviour's health setter.
constexpr std::uint64_t kHealthMessage = 0x6bc570, kHealthMessageSlot = 0x1092230 + 7 * 8, kSetHealth = 0x1258c0;
bool g_fill_hooked = false;

GUEST_ABI void HealthMessage(std::uint8_t* self, std::uint8_t* message) {
    std::uint32_t type;
    std::uint16_t kind;
    float value;
    std::memcpy(&type, message + 0x08, 4);
    std::memcpy(&kind, message + 0x0c, 2);
    std::memcpy(&value, message + 0x10, 4);
    if (type == 0x14 && kind == 0 && value == kFillMarker) { // SetHealth, from the trainer
        // Topped up whenever below (a devastator spends it; the marker comes every few frames).
        float health, top, mass;
        std::memcpy(&health, self + 0x14, 4);
        std::memcpy(&top, self + 0x1c, 4);  // the top (go_GetMaxHealth)
        std::memcpy(&mass, self + 0x1dc, 4); // critical mass on top of it
        if (health < top + mass) Guest::Call<void>(kSetHealth, self, top + mass);
        return;
    }
    Guest::Call<void>(kHealthMessage, self, message);
}

bool InstallHealth(std::uint64_t) {
    auto& slot = Guest::At<std::uintptr_t>(kHealthMessageSlot);
    if (slot != reinterpret_cast<std::uintptr_t>(Guest::Image()) + kHealthMessage) return false;
    if (std::memcmp(Guest::Image() + kSetHealth, "\xc5\xfa\x11\x47\x14\xc5\xf0\x57\xc9", 9) != 0) return false;
    slot = reinterpret_cast<std::uintptr_t>(&HealthMessage);
    g_fill_hooked = true;
    return true;
}

NATIVE_REPLACEMENT({"trainer's critical mass (Alex's health messages)", "trainer", Native::Kind::Custom, kHealthMessage,
                    {0x55, 0x48, 0x89, 0xe5, 0x41, 0x56, 0x53, 0x48, 0x89, 0xf3, 0x49, 0x89, 0xfe, 0x8b, 0x43, 0x08},
                    nullptr, nullptr, &InstallHealth});
const char kAddEp[] = "local n='Proto_Save_EvolutionPoints' "
                      "if ep_AwardEP then ep_AwardEP(100000) "
                      "else db_SetInt(n,0,(db_GetInt(n,0,0) or 0)+100000,0) end "
                      "return db_GetInt(n,0,0)";
const char kUnlock[] =
    "local f=UnlockForMission or unlockable_UnlockForMission local n=0 if f then "
    "for _,m in ipairs({'e01m00','e01m01','e01m02','e02m00','e02m01','e02m02','e02m05','e03m00','e03m01',"
    "'e03m02','e04m00','e04m01','e04m02','e04m03','e04m04','e04m05','e05m00','e05m01','e05m02','e05m03',"
    "'e06m00','e06m01','e06m02','e06m03','e06m04','e06m05','e07m00','e07m01','e07m02','e07m04','e08m00',"
    "'e08m02','e08m03','e08m04','e09m00','e09m01','e09m03','e10m00','e10m04','e11m00','e11m01'}) do "
    "if pcall(f,m,true,true,true) then n=n+1 end end end return n";

// Slow motion: the game's own time scale (go_SlowMotion: 1 the game's pace; its death scenes use
// 0.15 and 0.02). Asked for again every few frames while it is on: the game puts 1 back itself
// after its own slow scenes.
constexpr float kPaces[] = {1.0f, 0.5f, 0.25f};
// The hour: the engine's clock (tod_SetTimeOfDay), its run stopped (tod_SetSpeed 0; its speed as
// it was given back after) and the hour set again when anything moves it; __port_tod_hold tells
// the mods' script (console.cpp) not to keep its own hour meanwhile, only to read it.
constexpr float kHours[] = {-1.0f, 8.0f, 13.0f, 18.5f, 23.0f};
const char kHourHold[] = "local h=%.2f "
                         "if __port_tod_speed==nil and tod_GetSpeed then local ok,v=pcall(tod_GetSpeed) "
                         "__port_tod_speed=ok and v or 1 end "
                         "__port_tod_hold=h if tod_SetSpeed then pcall(tod_SetSpeed,0) end "
                         "if tod_GetTimeOfDay and math.abs(tod_GetTimeOfDay()-h)>0.01 then tod_SetTimeOfDay(h) end "
                         "return tod_GetTimeOfDay and tod_GetTimeOfDay() or -1";
const char kHourFree[] = "__port_tod_hold=nil if tod_SetSpeed and __port_tod_speed then pcall(tod_SetSpeed,__port_tod_speed) end "
                         "__port_tod_speed=nil";

// ---- the sandbox: the army on Alex's side, and creatures made on request
//
// The army as Alex's ally: what the game's own missions do when the marines fight beside him
// (e08m02 and e08m03, the bloodtox pumps): ai_SetDisableFriendlyFire(PLAYER_1, true),
// ai_SetAllyWithMilitary(PLAYER_1, true) and the allies' target list
// (go_OverrideAutoTargetPriorityList with 'MilitaryAllyAutoTargetPriorityList'); the same three
// undone give the game's state back. Said again when the player is another object (a load) or
// the game no longer says he is an ally (ai_IsAllyOfMilitary), at most every twelfth time.
const char kArmyOn[] = "local p=PLAYER_1 if not (p and go_IsValid(p)) then return -1 end "
                       "local is=ai_IsAllyOfMilitary and ai_IsAllyOfMilitary(p) "
                       "__port_ally_n=(__port_ally_n or 0)+1 "
                       "if __port_ally~=p or (not is and __port_ally_n%12==0) then "
                       "if ai_SetDisableFriendlyFire then pcall(ai_SetDisableFriendlyFire,p,true) end "
                       "if ai_SetAllyWithMilitary then pcall(ai_SetAllyWithMilitary,p,true) end "
                       "if go_OverrideAutoTargetPriorityList then "
                       "pcall(go_OverrideAutoTargetPriorityList,p,'MilitaryAllyAutoTargetPriorityList') end "
                       "__port_ally=p is=ai_IsAllyOfMilitary and ai_IsAllyOfMilitary(p) end "
                       "return is and 1 or 0";
const char kArmyOff[] = "local p=PLAYER_1 if p and go_IsValid(p) then "
                        "if ai_SetAllyWithMilitary then pcall(ai_SetAllyWithMilitary,p,false) end "
                        "if ai_SetDisableFriendlyFire then pcall(ai_SetDisableFriendlyFire,p,false) end "
                        "if go_OverrideAutoTargetPriorityList then pcall(go_OverrideAutoTargetPriorityList,p,nil) end end "
                        "__port_ally=nil __port_ally_n=nil";

// Creatures made on request, as the game's own scripts make theirs: ai_Spawn(name, template,
// position, direction) gives a game object, or an invalid one when it could not be made (its
// spawn_AtPosition checks go_IsValid); a template's models are in the package of the same name
// (the game's constants: BRAWLER = 'Brawler', LEADER = 'LeaderHunter', MARINE = 'Soldier', TANK =
// 'tank_ram_marine', HELICOPTER = 'heli_bh_marine'...), which the game asks for with
// stream_PackageLoad(name, true) and waits on with stream_PackageReady(name) before it makes
// anything of it (its mission scripts, its free-roam events). So here: asked, a creature is tried
// at once (the game may have its package in memory; ai_Spawn gives an invalid object when the
// template is not there), and otherwise waits until its package is ready (asked for once; from
// ten seconds on a try every two all the same, should the game not say "ready" for a package it
// has; given up after 240 ticks, a minute, with the rest of its kind), then is made ahead of Alex as the camera looks, on the walkers' map where there is a
// place (ai_CheckNavmeshArea; the ones in the air 30 metres up), a few degrees apart. At most
// twelve of them alive at a time. tick() says what it did: 16 * what + whom, less than nothing
// when it could not: 1 made, 2 its package asked for, 3 waiting for it; -1 the package never came,
// -2 the game made nothing, -3 no player, -4 twelve about already. clear() takes them all away
// (go_DeleteObject, as the game's missions clean up). What happens is also said on the screen,
// in the game's own hint popup (fe_ShowHint(false, text), as its scripts call it; plain ASCII):
// that a creature's models are loading, that it came, or that it could not be made.
// In free roam the hunter and the marine are in memory already; the others' packages are of the
// streamer's dynamic kind, which it unloads by itself unless told not to (hold, below).
const char kSandbox[] = R"LUA(
if not __port_sb then
  local S = { q = {}, about = {}, n = 0, held = {} }
  __port_sb = S
  -- the template (and its package), and how it stands: 0 on foot, 1 large or a vehicle, 2 in the air
  local T = { { 'Brawler', 0, 'HUNTER' }, { 'LeaderHunter', 0, 'LEADER HUNTER' }, { 'Hydra', 1, 'HYDRA' },
              { 'SuperSoldier', 0, 'SUPERSOLDIER' }, { 'infected_fat', 0, 'INFECTED' }, { 'Soldier', 0, 'MARINE' },
              { 'tank_ram_marine', 1, 'TANK' }, { 'apc_m2_marine', 1, 'APC' }, { 'heli_bh_marine', 2, 'HELICOPTER' },
              { 'heli_gunship_marine_core', 2, 'GUNSHIP' } }
  local function alive(h)
    local ok, valid = pcall(go_IsValid, h)
    if not ok or not valid then return false end
    if go_IsDead then
      local ok2, dead = pcall(go_IsDead, h)
      if ok2 and dead then return false end
    end
    return true
  end
  local function place(kind, k)
    local p = go_GetPosition(PLAYER_1)
    local fx, fz = 0, 1
    if cm_GetCurrentInGameCameraPosition then
      local ok, c = pcall(cm_GetCurrentInGameCameraPosition)
      if ok and c then
        local dx, dz = p.x - c.x, p.z - c.z
        local n = math.sqrt(dx * dx + dz * dz)
        if n > 0.5 then fx, fz = dx / n, dz / n end
      end
    end
    local far = kind == 2 and 45 or kind == 1 and 24 or 14
    local up = kind == 2 and 30 or 0
    local first, face
    for try = 0, 8 do
      local a = math.rad(((k + try) % 5 - 2) * 16)
      local x, z = fx * math.cos(a) - fz * math.sin(a), fx * math.sin(a) + fz * math.cos(a)
      local d = far + 3 * (try % 3)
      local v, f = Vector(p.x + x * d, p.y + up, p.z + z * d), Vector(-x, 0, -z)
      if not first then first, face = v, f end
      if kind == 2 or not ai_CheckNavmeshArea then return v, f end
      local ok, on = pcall(ai_CheckNavmeshArea, v)
      if ok and on then return v, f end
    end
    return first, face
  end
  function S.ask(i, n)
    if not T[i] then return 0 end
    for _ = 1, n do S.q[#S.q + 1] = { i = i, t = 0 } end
    return #S.q
  end
  local function hint(text)                    -- the game's own hint popup, so that a wait is not silence
    if fe_ShowHint then pcall(fe_ShowHint, false, text) end
  end
  -- A package loaded here is held as the game's free-roam events hold theirs
  -- (fre_RequestPackageList): the streamer unloads a package of its dynamic kind by itself
  -- unless a count for it is above nothing (b125 asked for a package without that, and it never
  -- became ready). An event reserves a package slot (fre_ReservePackageSlots(event, how many):
  -- false when none is free) and claims it for the package (fre_ClaimReservedPackageSlot(event,
  -- package), which raises the count); without a free slot to reserve, the count is raised alone
  -- (fre_SetAutoUnloadBlockState(package, true)). Given back when nothing made of the
  -- package has been alive, and none is waiting, for 80 ticks: the reserved slot by
  -- fre_ClearReservedPackageSlots(event, true), which lowers the count, the other by
  -- fre_SetAutoUnloadBlockState(package, false).
  local function uid(name)
    if CreateUID then
      local ok, u = pcall(CreateUID, name)
      if ok and u then return u end
    end
    return name
  end
  local function hold(name)
    if S.held[name] ~= nil then return end
    if fre_ReservePackageSlots and fre_ClaimReservedPackageSlot and fre_ClearReservedPackageSlots then
      local event = uid('port_sandbox_' .. name)     -- an event of its own for each package: given back one by one
      local ok, got = pcall(fre_ReservePackageSlots, event, 1)
      if ok and got and pcall(fre_ClaimReservedPackageSlot, event, uid(name)) then
        S.held[name] = { how = 'slot', idle = 0 }
        return
      end
    end
    if fre_SetAutoUnloadBlockState and pcall(fre_SetAutoUnloadBlockState, name, true) then
      S.held[name] = { how = 'block', idle = 0 }
    end
  end
  local function let_go(name)
    local held = S.held[name]
    if not held then return end
    if held.how == 'slot' then
      pcall(fre_ClearReservedPackageSlots, uid('port_sandbox_' .. name), true)
    else
      pcall(fre_SetAutoUnloadBlockState, name, false)
    end
    S.held[name] = nil
  end
  local function release(about)
    local used, of = {}, {}
    for _, h in ipairs(about) do
      local name = S.of and S.of[h]
      if name then used[name] = true; of[h] = name end
    end
    S.of = of
    for _, r in ipairs(S.q) do used[T[r.i][1]] = true end
    local idle = {}
    for name, held in pairs(S.held) do
      if used[name] then
        held.idle = 0
      elseif held.idle >= 80 then
        idle[#idle + 1] = name
      else
        held.idle = held.idle + 1
      end
    end
    for _, name in ipairs(idle) do let_go(name) end
  end
  local function make(r, d, about)
    local at, face = place(d[2], S.n)
    local ok, h = pcall(ai_Spawn, 'port_spawn_' .. S.n, d[1], at, face)
    if ok and h and alive(h) then
      S.n = S.n + 1
      about[#about + 1] = h
      S.of = S.of or {}
      S.of[h] = d[1]
      return true
    end
    return false
  end
  function S.tick()
    local about = {}
    for _, h in ipairs(S.about) do
      if alive(h) then about[#about + 1] = h end
    end
    S.about = about
    release(about)
    local r = S.q[1]
    if not r then return 0 end
    local d, what = T[r.i], 0
    r.t = r.t + 1
    if not (PLAYER_1 and ai_Spawn and go_GetPosition and Vector and go_IsValid and go_IsValid(PLAYER_1)) then
      what = -3
    elseif #about >= 12 then
      what = -4
    elseif not r.asked and make(r, d, about) then  -- the game has it in memory already: made at once
      what = 1
    else
      local ready = true
      if stream_PackageReady then
        local ok, is = pcall(stream_PackageReady, d[1])
        ready = ok and is and true or false
      end
      if not r.asked then
        r.asked = true
        if ready then
          what = -2                               -- its package is there and the game made nothing
        else
          hold(d[1])
          if stream_PackageLoad then pcall(stream_PackageLoad, d[1], true) end
          hint('TRAINER: LOADING ' .. d[3] .. ', IT COMES IN A MOMENT')
          return 2 * 16 + r.i
        end
      elseif ready or (r.t > 40 and r.t % 8 == 0) then  -- loaded; or, after ten seconds, a try every two all the same
        if make(r, d, about) then what = 1 elseif ready then what = -2 end
      end
      if what == 0 then
        if r.t <= 240 then return 3 * 16 + r.i end
        what = -1
      end
    end
    table.remove(S.q, 1)
    if what < 0 then                            -- what could not be made takes the rest of its kind with it
      while S.q[1] and S.q[1].i == r.i do table.remove(S.q, 1) end
      hint('TRAINER: ' .. d[3] .. ' COULD NOT BE SPAWNED HERE')
      return -(-what * 16 + r.i)
    end
    if not (S.q[1] and S.q[1].i == r.i) then hint('TRAINER: ' .. d[3] .. ' SPAWNED') end
    return what * 16 + r.i
  end
  function S.clear()
    local n = 0
    for _, h in ipairs(S.about) do
      local ok, valid = pcall(go_IsValid, h)
      if ok and valid and go_DeleteObject and pcall(go_DeleteObject, h) then n = n + 1 end
    end
    S.about, S.q, S.of = {}, {}, {}
    local names = {}
    for name in pairs(S.held) do names[#names + 1] = name end
    for _, name in ipairs(names) do let_go(name) end
    return n
  end
end
)LUA";
constexpr const char* kSpawnNames[THEORDER_TRAINER_SPAWN_KINDS] = {"hunter", "leader hunter", "hydra", "supersoldier",
                                                                   "infected", "marine", "tank", "APC",
                                                                   "helicopter", "gunship"};
constexpr int kSpawnCounts[THEORDER_TRAINER_SPAWN_COUNTS] = {0, 1, 2, 3, 5};

void Actions(const TheOrderGameMenu* menu) {
    const unsigned actions = menu->trainer_actions ? menu->trainer_actions() : 0;
    char text[128];
    if (actions & (1u << THEORDER_TRAINER_EP)) {
        float ep = -1.0f;
        const bool ok = RunLua(kAddEp, &ep);
        std::snprintf(text, sizeof(text), ok ? "100,000 evolution points added (now %.0f)" : "adding evolution points failed",
                      ep);
        Log(text);
    }
    if (actions & (1u << THEORDER_TRAINER_UNLOCK)) {
        float missions = 0.0f;
        const bool ok = RunLua(kUnlock, &missions);
        std::snprintf(text, sizeof(text), ok ? "powers and upgrades unlocked (%.0f missions' worth)" : "unlocking failed",
                      missions);
        Log(text);
    }
    if (actions & (1u << THEORDER_TRAINER_SPAWN_CLEAR)) {
        float removed = 0.0f;
        const bool ok = RunLua("return __port_sb and __port_sb.clear() or 0", &removed);
        std::snprintf(text, sizeof(text), ok ? "sandbox: %.0f spawned taken away" : "sandbox: taking the spawned away failed",
                      removed);
        Log(text);
    }
}

/// The sandbox's rows: the army's side at once; what was asked to be made, once the screen is
/// left for the game (the count goes back to none), a tick of its Lua every quarter of a second
/// in play. (By the clock: b124 ticked every ten frames, which at 240 frames a second gave a
/// package under four seconds to load, and the first one asked for in play "did not come".)
void Sandbox(const TheOrderGameMenu* menu, bool playing) {
    using Clock = std::chrono::steady_clock;
    static int army_was = 0, waiting_said = 0;
    static bool pending = false;
    static Clock::time_point ticked{};
    const int army = menu->get(THEORDER_MENU_TRAINER, THEORDER_TRAINER_ARMY);
    char text[160];
    if (army != army_was) {
        army_was = army;
        float ally = -1.0f;
        if (army) {
            RunLua(kArmyOn, &ally);
        } else {
            RunLua(kArmyOff);
        }
        std::snprintf(text, sizeof(text),
                      !army ? "sandbox: the army as the game has it"
                            : ally > 0 ? "sandbox: the army is on Alex's side (the game says he is its ally)"
                                       : "sandbox: the army asked to Alex's side (the game does not say he is its ally yet)");
        Log(text);
    }
    if (!playing) return;
    const int count = menu->get(THEORDER_MENU_TRAINER, THEORDER_TRAINER_SPAWN_COUNT);
    if (count > 0 && count < THEORDER_TRAINER_SPAWN_COUNTS) {
        const int who = menu->get(THEORDER_MENU_TRAINER, THEORDER_TRAINER_SPAWN_WHO);
        menu->set(THEORDER_MENU_TRAINER, THEORDER_TRAINER_SPAWN_COUNT, 0);
        if (who >= 0 && who < THEORDER_TRAINER_SPAWN_KINDS) {
            char code[96];
            std::snprintf(code, sizeof(code), "return __port_sb.ask(%d,%d)", who + 1, kSpawnCounts[count]);
            float queued = 0.0f;
            const bool ok = RunLua(kSandbox) && RunLua(code, &queued);
            std::snprintf(text, sizeof(text), ok ? "sandbox: %d x %s asked for (%.0f waiting to be made)" : "sandbox: asking for %d x %s failed",
                          kSpawnCounts[count], kSpawnNames[who], queued);
            Log(text);
            pending = ok;
            waiting_said = 0;
        }
    }
    const Clock::time_point now = Clock::now();
    if (now - ticked < std::chrono::milliseconds(250)) return;
    ticked = now;
    if (army) RunLua(kArmyOn);
    if (!pending) return;
    float said = 0.0f;
    if (!RunLua("return __port_sb and __port_sb.tick() or 0", &said)) {
        Log("sandbox: its Lua failed (the game's log has the error)");
        pending = false;
        return;
    }
    const int value = static_cast<int>(said), what = value / 16, who = (value < 0 ? -value : value) % 16 - 1;
    const char* name = who >= 0 && who < THEORDER_TRAINER_SPAWN_KINDS ? kSpawnNames[who] : "?";
    switch (what) {
    case 0: pending = false; return;
    case 1: std::snprintf(text, sizeof(text), "sandbox: a %s made", name); break;
    case 2: {
        float slots = -1.0f; // the streamer's free slots for such packages, for the log
        RunLua("return fre_GetNumFreeDynamicPackageSlots and fre_GetNumFreeDynamicPackageSlots() or -1", &slots);
        std::snprintf(text, sizeof(text), "sandbox: the %s's package asked for (stream_PackageLoad; %.0f free package slots)",
                      name, slots);
        break;
    }
    case 3:
        if (waiting_said++) return; // once per wait
        std::snprintf(text, sizeof(text), "sandbox: waiting for the %s's package", name);
        break;
    case -1: std::snprintf(text, sizeof(text), "sandbox: the %s's package did not come in a minute: none made", name); break;
    case -2: std::snprintf(text, sizeof(text), "sandbox: the game made no %s (ai_Spawn gave nothing)", name); break;
    case -3: std::snprintf(text, sizeof(text), "sandbox: no player to make a %s by", name); break;
    case -4: std::snprintf(text, sizeof(text), "sandbox: twelve spawned about already: no %s made", name); break;
    default: return;
    }
    if (what == 1 || what < 0) waiting_said = 0;
    Log(text);
}

void Switches(const TheOrderGameMenu* menu, bool playing) {
    static int god_was = 0, frames = 0, failures = 0, slow_was = 0, hour_was = 0;
    const int god = menu->get(THEORDER_MENU_TRAINER, THEORDER_TRAINER_GOD);
    const int mass = menu->get(THEORDER_MENU_TRAINER, THEORDER_TRAINER_CRITICAL_MASS);
    const int slow = menu->get(THEORDER_MENU_TRAINER, THEORDER_TRAINER_SLOW);
    const int hour = menu->get(THEORDER_MENU_TRAINER, THEORDER_TRAINER_HOUR);
    char code[640];
    if (god != god_was) {
        god_was = god;
        if (!god) RunLua(kMortal);
        Log(god ? "god mode on" : "god mode off");
    }
    if (slow != slow_was && slow >= 0 && slow < 3) {
        slow_was = slow;
        std::snprintf(code, sizeof(code), "if go_SlowMotion then go_SlowMotion(%.2f) return 1 end return -1", kPaces[slow]);
        float said = -1.0f;
        RunLua(code, &said);
        char text[96];
        std::snprintf(text, sizeof(text), said > 0 ? "the time's pace %.2f" : "the time's pace %.2f: the game has no go_SlowMotion",
                      kPaces[slow]);
        Log(text);
    }
    if (hour != hour_was && hour >= 0 && hour < 5) {
        hour_was = hour;
        float now = -1.0f;
        if (hour) {
            std::snprintf(code, sizeof(code), kHourHold, kHours[hour]);
            RunLua(code, &now);
        } else {
            RunLua(kHourFree);
        }
        char text[96];
        std::snprintf(text, sizeof(text), hour ? "the hour kept at %.2f (the engine's clock says %.2f)" : "the hour is the game's again",
                      kHours[hour], now);
        Log(text);
    }
    if (!playing || (!god && !mass && !slow && !hour) || ++frames < 10) return;
    frames = 0;
    bool ok = true;
    if (god) ok = RunLua(kGod) && ok;
    if (slow > 0 && slow < 3) {
        std::snprintf(code, sizeof(code), "if go_SlowMotion then go_SlowMotion(%.2f) end", kPaces[slow]);
        ok = RunLua(code) && ok;
    }
    if (hour > 0 && hour < 5) {
        std::snprintf(code, sizeof(code), kHourHold, kHours[hour]);
        ok = RunLua(code) && ok;
    }
    if (mass) {
        // What the game made of it, for the log: a few times, and whenever it is not at the top.
        static int logged = 0;
        float health = -1.0f;
        ok = RunLua(kCriticalMass, &health) && ok;
        float max = -1.0f;
        if (logged < 3 || (health >= 0 && logged < 12 && RunLua("return go_GetMaxHealth(PLAYER_1)", &max) &&
                           health < max)) {
            ++logged;
            char text[96];
            std::snprintf(text, sizeof(text), "critical mass: health %.0f after filling it%s", health,
                          g_fill_hooked ? "" : " (the health hook is not installed)");
            Log(text);
        }
    }
    if (!ok && failures++ < 3) Log("a switch's Lua failed (the game's log has the error)");
}

/// The player's health, once, for the log (what the switches work with).
void LogHealth() {
    static bool logged = false;
    if (logged) return;
    logged = true;
    float health = -1, regen = -1, max = -1;
    RunLua("return go_GetHealth(PLAYER_1)", &health);
    RunLua("return go_GetMaxRegenHealth(PLAYER_1)", &regen);
    RunLua("return go_GetMaxHealth(PLAYER_1)", &max);
    char text[128];
    std::snprintf(text, sizeof(text), "Alex's health %.0f, regenerates to %.0f, critical mass to %.0f", health, regen, max);
    Log(text);
}

// ---- opening and closing
//
// The screen stack holds the screens' names, not their ids: the pause menu is PAUSEMENU, the
// trainer (PROTO_PAUSE_DEBUG) DEBUG, the map MAP...; NONE in between two screens.

constexpr const char* kTrainer = "DEBUG";
constexpr const char* kPause = "PAUSEMENU";
/// The pause menu's other screens (the touchpad opens the map straight from the game): the trainer
/// takes their place.
constexpr const char* kPauseScreens[] = {"MAP", "CONTROLLERCONFIG", "EVENTS", "OBJECTIVES", "POWERPURCHASE",
                                         "STATISTICS", "PROTOPAUSEGAME", "PROTOPAUSEVIDEO", "PROTOPAUSEAUDIO",
                                         "PROTOPAUSECONTROLLER", "SAVE", "QUIT"};

enum class State { Idle, Asked, OpeningPause, Pushing, Open };
State g_state = State::Idle;
bool g_back_to_game = false; ///< leaving the trainer goes on to the game (not opened from PAUSEMENU)
int g_wait = 0;
bool g_left_web = false;

bool Is(const char* screen, const char* name) {
    return std::strcmp(screen, name) == 0;
}

bool PauseScreen(const char* screen) {
    for (const char* name : kPauseScreens)
        if (Is(screen, name)) return true;
    return false;
}

/// Between two screens: no decision on it.
bool Passing(const char* screen) {
    return !*screen || Is(screen, "NONE");
}

void Opened(bool ok) {
    Log(ok ? "opened" : "could not open (the pause menu's screens did not answer)");
}

} // namespace

namespace Native {

void TrainerFrame(void* movie, const char* screen) {
    const TheOrderGameMenu* menu = Native::Menu();
    if (!menu || !menu->trainer_open || !menu->press_options || !menu->press_pause || !Ready()) return;
    const bool trainer = Is(screen, kTrainer);
    if (menu->trainer_open()) {
        char text[96];
        std::snprintf(text, sizeof(text), "asked (screen %s)", *screen ? screen : "(none)");
        Log(text);
        if (trainer) {
            // Again: on to the game (Options on the trainer's screen is its ExitPause).
            menu->press_options();
            g_back_to_game = false;
            g_state = State::Idle;
        } else {
            g_state = State::Asked;
            g_wait = 90; // the screen it was asked on may still be coming (NONE)
            g_left_web = false;
        }
    }
    switch (g_state) {
    case State::Asked:
        if (Is(screen, "IGHUD")) {
            // The PS4 game's pause menu is the touchpad's (Options is the Web of Intrigue).
            menu->press_pause();
            g_state = State::OpeningPause;
            g_back_to_game = true;
            g_wait = 150;
        } else if (Is(screen, kPause)) {
            g_back_to_game = false;
            Opened(Invoke(movie, "PortTrainerPush"));
            g_state = State::Open;
            g_wait = 60;
        } else if (PauseScreen(screen)) {
            // Over the map (the pause menu opens on it) or another pause screen: backing out of
            // the trainer comes back to it, and then on to the game. (Taking its place left the
            // screen stack without the pause menu: backing out froze the game.)
            g_back_to_game = true;
            Opened(Invoke(movie, "PortTrainerPush"));
            g_state = State::Open;
            g_wait = 60;
        } else if (Is(screen, "WEBOFINTRIGUE") && !g_left_web) {
            // The touchpad's left side (or Options) opens the Web of Intrigue: out of it first
            // (Options), then the pause menu from the game.
            menu->press_options();
            g_left_web = true;
            g_wait = 150;
        } else if ((!Passing(screen) && !Is(screen, "WEBOFINTRIGUE")) || --g_wait <= 0) {
            char text[96];
            std::snprintf(text, sizeof(text), "not from here (screen %s)", *screen ? screen : "(none)");
            Log(text);
            g_state = State::Idle;
        }
        break;
    case State::OpeningPause:
        if (Is(screen, kPause) || PauseScreen(screen)) {
            g_state = State::Pushing;
            g_wait = 15; // the pause menu's own opening first
        } else if (--g_wait <= 0) {
            Log("the pause menu did not open");
            g_state = State::Idle;
        }
        break;
    case State::Pushing:
        if (trainer) {
            g_state = State::Open;
        } else if (!Is(screen, kPause) && !PauseScreen(screen)) {
            if (!Passing(screen)) g_state = State::Idle; // somewhere else meanwhile
        } else if (--g_wait <= 0) {
            // Over the pause menu, or the map it opens with.
            Opened(Invoke(movie, "PortTrainerPush"));
            g_state = State::Open;
            g_wait = 60;
        }
        break;
    case State::Open:
        if (trainer) {
            g_wait = 0;
            LogHealth();
        } else if (Passing(screen)) {
            // on the way in or out
        } else if (g_wait > 0) {
            --g_wait; // still on its way in
        } else {
            // Left it for the pause menu, opened from the game: on to the game (Options is the
            // pause menu's ExitPause).
            if ((Is(screen, kPause) || PauseScreen(screen)) && g_back_to_game) menu->press_options();
            g_back_to_game = false;
            g_state = State::Idle;
        }
        break;
    default: break;
    }
    Actions(menu);
    Switches(menu, Is(screen, "IGHUD"));
    Sandbox(menu, Is(screen, "IGHUD"));
}

} // namespace Native
