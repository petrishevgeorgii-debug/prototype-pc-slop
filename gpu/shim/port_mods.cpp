// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE: the port's mods (the 2008 beta, the remaster, the alpha) as a screen of the game's own
// main menu, Mods (page 4: scripts/proto_menu.py puts the button there and opens the screen;
// game/p1/options_menu.cpp answers it). Prototype.exe goes straight into the game, so its main
// menu is the launcher: what the launcher's Extras > Mods held is here.
//
// The mods are made when the game starts (its menus, its HUD, its models are the game's files made
// anew, the picture's look is the presenter's from the start), so a choice here applies at the
// next start, or at once with Apply > Restart now: the game starts again through the launcher
// (run.py, THEORDER_LAUNCHER_COMMAND), which reads the choices and makes the game's environment
// from them. The launcher gives the current choices (THEORDER_MENU_MODS, "key=0;key=1...") and
// the file the screen writes them to (THEORDER_MENU_MODS_FILE, JSON: the launcher's own setting
// names, launcher/prototype_launcher.py load_settings). Without the launcher the screen is empty.

#include "port_mods.h"
#include "port_settings.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <mutex>
#include <string>

extern "C" void runtime_restart(void); // src/probe.c

namespace PortMods {
namespace {

enum Row { Look, Hud, Camera, Models, Sweater, Hunters, DayNight, ModFont, Light, Bloom, MenuFilms, Apply, RowCount };

bool Russian() {
    static const bool ru = [] {
        const char* lang = std::getenv("THEORDER_LANGUAGE");
        return lang && std::strcmp(lang, "8") == 0;
    }();
    return ru;
}

const char* T(const char* en, const char* ru) {
    return Russian() ? ru : en;
}

/// The launcher's settings, as it has them at first (prototype_launcher.py DEFAULTS).
const std::map<std::string, bool>& Defaults() {
    static const std::map<std::string, bool> d = {
        {"beta_look", false},       {"remaster_look", false}, {"alpha_picture", false}, {"beta_hud", false},
        {"alpha_interface", false}, {"beta_camera", false},   {"alpha_camera", false},  {"alpha_models", false},
        {"alpha_zipped", false},    {"alpha_hunters", true},  {"alpha_daynight", true}, {"beta_font", true},
        {"alpha_font", true},       {"beta_light", false},    {"beta_bloom", false},    {"beta_menu_films", true}};
    return d;
}

struct State {
    std::mutex lock;
    std::map<std::string, bool> on;
    std::string file;
    bool loaded = false;
    int apply = 0;
};

State& S() {
    static State s;
    return s;
}

void Load(State& s) {
    if (s.loaded) return;
    s.loaded = true;
    s.on = Defaults();
    if (const char* f = std::getenv("THEORDER_MENU_MODS_FILE")) s.file = f;
    const char* given = std::getenv("THEORDER_MENU_MODS");
    if (!given) return;
    std::string all = given;
    size_t at = 0;
    while (at < all.size()) {
        size_t end = all.find(';', at);
        if (end == std::string::npos) end = all.size();
        const std::string item = all.substr(at, end - at);
        const size_t eq = item.find('=');
        if (eq != std::string::npos) {
            const std::string key = item.substr(0, eq);
            if (Defaults().count(key)) s.on[key] = item.substr(eq + 1) == "1";
        }
        at = end + 1;
    }
}

/// The choices so far, for the launcher (its next start of the game makes them).
void Write(State& s) {
    if (s.file.empty()) return;
    const std::string tmp = s.file + ".tmp";
    FILE* f = std::fopen(tmp.c_str(), "w");
    if (!f) {
        std::printf("Mods: cannot write %s\n", s.file.c_str());
        return;
    }
    std::fprintf(f, "{");
    bool first = true;
    for (const auto& [key, value] : s.on) {
        std::fprintf(f, "%s\"%s\": %s", first ? "" : ", ", key.c_str(), value ? "true" : "false");
        first = false;
    }
    std::fprintf(f, "}\n");
    std::fclose(f);
    std::remove(s.file.c_str());
    if (std::rename(tmp.c_str(), s.file.c_str()) != 0) std::printf("Mods: cannot write %s\n", s.file.c_str());
}

/// One of several (the first: none of them on).
int OneOf(const State& s, std::initializer_list<const char*> keys) {
    int i = 1;
    for (const char* k : keys) {
        auto it = s.on.find(k);
        if (it != s.on.end() && it->second) return i;
        ++i;
    }
    return 0;
}

void SetOneOf(State& s, std::initializer_list<const char*> keys, int index) {
    int i = 1;
    for (const char* k : keys) s.on[k] = i++ == index;
}

#define LOOKS {"beta_look", "remaster_look", "alpha_picture"}
#define HUDS {"beta_hud", "alpha_interface"}
#define CAMERAS {"beta_camera", "alpha_camera"}

const char* Single(int row) {
    switch (row) {
    case Models: return "alpha_models";
    case Sweater: return "alpha_zipped";
    case Hunters: return "alpha_hunters";
    case DayNight: return "alpha_daynight";
    case Light: return "beta_light";
    case Bloom: return "beta_bloom";
    case MenuFilms: return "beta_menu_films";
    default: return nullptr;
    }
}

} // namespace

const char* Title() {
    return T("MODS", "МОДЫ");
}

int Count() {
    State& s = S();
    std::lock_guard<std::mutex> hold(s.lock);
    Load(s);
    return s.file.empty() ? 0 : RowCount; // (started without the launcher: nowhere to keep a choice)
}

const char* Label(int row) {
    switch (row) {
    case Look: return T("PICTURE", "КАРТИНКА");
    case Hud: return T("INTERFACE", "ИНТЕРФЕЙС");
    case Camera: return T("CAMERA", "КАМЕРА");
    case Models: return T("ALPHA MODELS", "МОДЕЛИ АЛЬФЫ");
    case Sweater: return T("ALEX'S HOODIE", "ТОЛСТОВКА АЛЕКСА");
    case Hunters: return T("HUNTERS", "ОХОТНИКИ");
    case DayNight: return T("DAY AND NIGHT", "СМЕНА ДНЯ И НОЧИ");
    case ModFont: return T("THE MOD'S FONT", "ШРИФТ МОДА");
    case Light: return T("2008 LIGHT", "СВЕТ 2008");
    case Bloom: return T("2008 GLOW", "СВЕЧЕНИЕ 2008");
    case MenuFilms: return T("2008 MENU FILMS", "РОЛИКИ В МЕНЮ 2008");
    case Apply: return T("APPLY MODS", "ПРИМЕНИТЬ");
    default: return "";
    }
}

int Choices(int row) {
    switch (row) {
    case Look: return 4;
    case Hud:
    case Camera: return 3;
    default: return 2;
    }
}

const char* Choice(int row, int index) {
    switch (row) {
    case Look: {
        static const char* const en[] = {"THE GAME'S", "BETA 2008", "REMASTER", "ALPHA"};
        static const char* const ru[] = {"ИЗ ИГРЫ", "БЕТА 2008", "РЕМАСТЕР", "АЛЬФА"};
        return index >= 0 && index < 4 ? T(en[index], ru[index]) : "";
    }
    case Hud:
    case Camera: {
        static const char* const en[] = {"THE GAME'S", "BETA 2008", "ALPHA"};
        static const char* const ru[] = {"ИЗ ИГРЫ", "БЕТА 2008", "АЛЬФА"};
        return index >= 0 && index < 3 ? T(en[index], ru[index]) : "";
    }
    case Sweater: return index ? T("ZIPPED", "ЗАСТЁГНУТА") : T("OPEN", "РАССТЁГНУТА");
    case Hunters: return index ? T("THE ALPHA'S", "ИЗ АЛЬФЫ") : T("THE GAME'S", "ИЗ ИГРЫ");
    case Apply: return index ? T("RESTART NOW", "ПЕРЕЗАПУСК") : T("ON NEXT START", "ПРИ ЗАПУСКЕ");
    default: return index ? T("ON", "ВКЛ") : T("OFF", "ВЫКЛ");
    }
}

int Get(int row) {
    State& s = S();
    std::lock_guard<std::mutex> hold(s.lock);
    Load(s);
    switch (row) {
    case Look: return OneOf(s, LOOKS);
    case Hud: return OneOf(s, HUDS);
    case Camera: return OneOf(s, CAMERAS);
    case ModFont: return s.on["beta_font"] || s.on["alpha_font"] ? 1 : 0;
    case Apply: return s.apply;
    default: {
        const char* key = Single(row);
        return key && s.on[key] ? 1 : 0;
    }
    }
}

void Set(int row, int index) {
    State& s = S();
    {
        std::lock_guard<std::mutex> hold(s.lock);
        Load(s);
        switch (row) {
        case Look: SetOneOf(s, LOOKS, index); break;
        case Hud: SetOneOf(s, HUDS, index); break;
        case Camera: SetOneOf(s, CAMERAS, index); break;
        case ModFont: s.on["beta_font"] = s.on["alpha_font"] = index != 0; break;
        case Apply: s.apply = index; break;
        default:
            if (const char* key = Single(row)) s.on[key] = index != 0;
            break;
        }
        Write(s);
        if (row != Apply) {
            std::printf("Mods: %s set to %s (on the next start)\n", Label(row), Choice(row, index));
            std::fflush(stdout);
        }
        if (row != Apply || !index || s.file.empty()) return;
        std::printf("Mods: restarting with them\n");
        std::fflush(stdout);
    }
    PortSettings::Save();
    runtime_restart(); // (the launcher makes the game's environment from the file just written)
}

void Reset(int row) {
    State& s = S();
    {
        std::lock_guard<std::mutex> hold(s.lock);
        Load(s);
    }
    switch (row) {
    case ModFont:
    case Hunters:
    case DayNight:
    case MenuFilms: Set(row, 1); break;
    case Apply: {
        std::lock_guard<std::mutex> hold(s.lock);
        s.apply = 0;
        break;
    }
    default: Set(row, 0); break;
    }
}

} // namespace PortMods
