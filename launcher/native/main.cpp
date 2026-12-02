// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE launcher, the native window: the frame (background, top bar, rail, dock), the launch
// panel, notices and questions, and the main loop.
//
//   launcher-ui                 run by the launcher process (stdin/stdout: its JSON lines)
//   launcher-ui --state F.json  a fixed state, no launcher process (for looking at the window)
//     --page NAME --game p1|p2 --shot OUT.bmp --frames N   draw N frames, save the last, quit
#include "app.h"

#include <cmath>
#include <cstring>
#include <ctime>
#include <fstream>
#include <sstream>

#include "imgui_impl_sdl3.h"
#include "imgui_impl_sdlrenderer3.h"

Json ST;
Json LORE;
std::string g_page = "home";
Capture g_capture;
extern bool g_in_modal;

namespace {
SDL_Window *g_win = nullptr;
Palette P1, P2;
float g_game_mix = 0;                  // 0: PROTOTYPE's colours, 1: PROTOTYPE 2's
bool g_boot_shown = false;
std::string g_last_exit = "-";
bool g_minimised_for_game = false;
bool g_offline = false;
bool g_close_now = false;               // the game is up and the window goes (Prototype.exe is the game)                // --state: no launcher process
struct Scripted { int frame; bool key; std::string what; };
std::vector<Scripted> g_script;        // --click / --key (tests)
float g_poll_at = 0;
bool g_state_pending = false;
std::string g_last_busy;
ImRect g_capture_box;

struct Toast { std::string text, kind; float t0 = -10; } g_toast;
struct Modal {
    bool on = false;
    std::string title, text, list, yes;
    std::function<void()> on_yes;
    float t0 = 0;
} g_modal;


void palettes() {
    // The game's menus: black, blood red, orange text.
    P1 = {rgba(1, 0, 1), rgba(20, 0, 2, 0.8f), rgba(12, 1, 2), rgba(150, 12, 18, 0.35f), rgba(150, 12, 18, 0.78f),
          rgba(255, 150, 54), rgba(190, 60, 40), rgba(110, 10, 14), rgba(176, 14, 22), rgba(224, 18, 26), rgba(255, 236, 214)};
    P2 = P1;
}

void blend_palette() {
    float m = g_game_mix;
    ImVec4 *a = &P1.void_, *b = &P2.void_, *o = &P.void_;
    for (int i = 0; i < 11; ++i) o[i] = mix(a[i], b[i], m);
}

std::string art_dir() { return ST["artDir"].str(); }
std::string sep() {
#ifdef _WIN32
    return "\\";
#else
    return "/";
#endif
}

// ---------------------------------------------------------------- notices
void notice(const Json &n) {
    if (n.is_null()) return;
    std::string kind = n["kind"].str();
    if (!n["text"].str().empty()) { toast(n["text"].str(), kind); return; }
    std::string key = "n_" + n["key"].str();
    toast(t(key.c_str(), {{"n", std::to_string(n["n"].integer())}}), kind);
}

// The archive's texts and the loading tips (launcher_lore.py): fetched once the pictures are made,
// again when the buttons the tips name change.
static bool g_lore_pending = false;
static std::string g_lore_for;
void fetch_lore() {
    if (g_offline || g_lore_pending || ST["art"].is_null()) return;
    std::string want = ST["game"].str() + "|" + V("prompts").str() + "|" + ST["pad"]["kind"].str() + "|" + ST["lang"].str();
    if (want == g_lore_for && LORE["ready"].truthy()) return;
    g_lore_pending = true;
    Ipc::request("lore", Json::object(), [want](const Json &r, const std::string &err) {
        g_lore_pending = false;
        if (!err.empty()) return;
        LORE = r;
        g_lore_for = want;
    });
}

void apply_state(const Json &s) {
    std::string old_game = ST["game"].str();
    bool had_art = !ST["art"].is_null();
    ST = s;
    fetch_lore();
    if (!old_game.empty() && old_game != ST["game"].str()) hero_glitch();
    if (!had_art && !ST["art"].is_null()) wall_reset();
    // The window's icon: the game's own (made from sce_sys/icon0.png with the pictures).
    static bool icon_set = false;
    if (!icon_set && !art_dir().empty()) {
        if (SDL_Surface *icon = SDL_LoadBMP((art_dir() + sep() + "icon.bmp").c_str())) {
            SDL_SetWindowIcon(g_win, icon);
            SDL_DestroySurface(icon);
            icon_set = true;
        }
    }
}

void fetch_state() {
    if (g_offline || g_state_pending) return;
    g_state_pending = true;
    Ipc::request("state", Json::object(), [](const Json &r, const std::string &err) {
        g_state_pending = false;
        if (err.empty()) apply_state(r), notice(r["notice"]);
    });
}

void exit_notice() {
    const Json &l = ST["launch"];
    std::string e = l["exit"].dump();
    if (!l["exit"].is_null() && e != g_last_exit) {
        if (g_last_exit != "-" || g_boot_shown) {
            int code = l["exit"]["code"].integer();
            toast(code == 0 ? t("exitOk") : code == 42 ? t("exit42") : t("exitCode", {{"code", std::to_string(code)}}), code == 0 ? "" : "bad");
        }
        g_boot_shown = false;
    }
    g_last_exit = e;
}

void poll() {
    if (g_offline || g_time < g_poll_at) return;
    bool booting = ST["launch"]["running"].truthy() && g_boot_shown;
    g_poll_at = g_time + (booting ? 0.6f : 1.5f);
    Ipc::request("poll", Json::object(), [](const Json &p, const std::string &err) {
        if (!err.empty()) return;
        bool was_running = ST["launch"]["running"].truthy(), had_art = !ST["art"].is_null();
        Json st = ST;
        st.set("launch", p["launch"]);
        st.set("pad", p["pad"]);
        if (!p["update"].is_null()) st.set("update", p["update"]);
        ST = st;
        if (p["launch"]["closeWindow"].truthy()) g_close_now = true;  // the game is up: it is the launcher now
        notice(p["notice"]);
        std::string busy = p["launch"]["busy"].str();
        if ((p["artReady"].truthy() && !had_art) || (was_running && !p["launch"]["running"].truthy()) || busy != g_last_busy) fetch_state();
        g_last_busy = busy;
        exit_notice();
    });
}

// ---------------------------------------------------------------- the launch screen
// While the game starts: a loading screen in the game's style over the window's middle (a mission
// picture drifting under red static, LOADING, the game's own loading tips in the player's buttons)
// and the live log in a corner.
void boot_panel(float W, float H) {
    const Json &l = ST["launch"];
    bool on = l["running"].truthy() && g_boot_shown;
    float a = approach("boot-on", on ? 1.f : 0.f, 6);
    if (a < 0.01f) return;
    static float t0 = -1;
    static std::string picture_id;
    static int tip = -1;
    if (on && t0 < 0) {
        t0 = g_time;
        const Json &list = ST["art"][l["game"].str() == "p2" ? "p2" : "p1"];
        picture_id = list.size() ? list[(size_t)(rand() % list.size())].str() : "";
        tip = LORE["hints"].size() ? rand() % (int)LORE["hints"].size() : -1;
    }
    if (!on && a < 0.05f) t0 = -1;
    float x0 = 0, y0 = H * 0.092f, x1 = W, y1 = H * 0.889f;
    ImGui::SetNextWindowPos(ImVec2(x0, y0));
    ImGui::SetNextWindowSize(ImVec2(x1 - x0, y1 - y0));
    ImGui::Begin("##boot", nullptr, ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoBackground | ImGuiWindowFlags_NoSavedSettings | ImGuiWindowFlags_NoNav);
    DL = ImGui::GetWindowDrawList();
    float old = g_alpha;
    g_alpha = a;
    float age = t0 < 0 ? 0 : g_time - t0;
    // The picture: slowly closer, grey, under red.
    DL->AddRectFilled(ImVec2(x0, y0), ImVec2(x1, y1), col(rgba(6, 5, 7)));
    if (!picture_id.empty()) {
        std::string game = l["game"].str() == "p2" ? "p2" : "p1";
        draw_picture(picture(ST["artDir"].str() + sep() + game + sep() + picture_id + ".bmp"), ImRect(ImVec2(x0, y0), ImVec2(x1, y1)),
                     0.85f, 0.42f, a, 1.06f + age * 0.004f, ImVec2(-age * 0.6f * S, 0));
    }
    DL->AddRectFilledMultiColor(ImVec2(x0, y0), ImVec2(x1, y1), col(P.accent, 0.10f), col(P.accent, 0.02f), col(rgba(0, 0, 0), 0.85f), col(rgba(0, 0, 0), 0.85f));
    for (float yy = y0; yy < y1; yy += 3 * S) DL->AddRectFilled(ImVec2(x0, yy), ImVec2(x1, yy + S), col(rgba(0, 0, 0), 0.22f));
    // A band of static rolling down, as the game's transitions.
    float band = y0 + fmodf(age * 90 * S, (y1 - y0) + 120 * S) - 60 * S;
    for (int i = 0; i < 18; ++i) {
        float yy = band + i * 3 * S, xx = x0 + (float)(rand() % 1000) / 1000.f * (x1 - x0);
        DL->AddRectFilled(ImVec2(xx, yy), ImVec2(xx + (20 + rand() % 160) * S, yy + S), col(P.text, 0.05f));
    }
    // LOADING... and the bar.
    float px = x0 + 40 * S, bottom = y1 - 40 * S, pw = ImMin(620 * S, (x1 - x0) * 0.5f);
    long long secs = ImMax(0LL, (long long)(time(nullptr) - (long long)l["since"].num()));
    std::string dots(1 + (int)(age * 2.5f) % 3, '.');
    float tipy = bottom - 132 * S;
    text(MONO, 11, px, tipy - 96 * S, col(P.accent_hi), upper(t("starting", {{"game", l["game"].str() == "p2" ? "PROTOTYPE 2" : "PROTOTYPE"}})), 0.14f);
    text(GAME, 54, px, tipy - 80 * S, col(P.accent_hi), upper(t("loadingTitle")) + dots, 0.03f);
    DL->AddRectFilled(ImVec2(px, tipy - 6 * S), ImVec2(px + pw, tipy - 4 * S), col(P.line_strong));
    float prog = approach("boot-bar", ImMin(1.f, secs / 12.f), 3);
    DL->AddRectFilled(ImVec2(px, tipy - 6 * S), ImVec2(px + pw * prog, tipy - 4 * S), col(P.accent_hi));
    if (prog < 1) {
        float gx = px + pw * prog * fmodf(g_time * 0.8f, 1.f);
        DL->AddRectFilled(ImVec2(gx - 14 * S, tipy - 6 * S), ImVec2(gx, tipy - 4 * S), col(ImVec4(1, 1, 1, 0.4f)));
    }
    // The tip: a new one every 9 seconds, faded over.
    const Json &hints = LORE["hints"];
    if (hints.size() && tip >= 0) {
        int n = (int)hints.size(), shown = (tip + (int)(age / 9.f)) % n;
        float phase = fmodf(age, 9.f), fade = ImMin(1.f, ImMin(phase / 0.4f, (9.f - phase) / 0.4f));
        float old2 = g_alpha;
        g_alpha = a * ImClamp(fade, 0.f, 1.f);
        text(MONO, 10, px, tipy + 14 * S, col(P.muted), upper(t("tipN", {{"n", std::to_string(shown + 1)}, {"total", std::to_string(n)}})), 0.14f);
        para(GAME, GAME, 17, px, tipy + 34 * S, pw, col(P.text), col(P.text), hints[(size_t)shown].str(), 1.5f);
        g_alpha = old2;
    } else {
        text(BODY, 13, px, tipy + 14 * S, col(P.muted), secs < 12 ? t("launchNote") : t("launchRunning"));
    }
    // The log: the newest lines in the corner.
    float lw = ImMin(460 * S, (x1 - x0) - pw - 120 * S), lx = x1 - 40 * S - lw, lh = 11 * 1.6f * S;
    if (lw > 200 * S) {
        int fit = 7;
        float ly = bottom - fit * lh - 38 * S;
        DL->AddRectFilled(ImVec2(lx - 12 * S, ly - 12 * S), ImVec2(x1 - 28 * S, bottom + 4 * S), col(rgba(0, 0, 0), 0.55f));
        text(MONO, 9.5f, lx, ly - 2 * S, col(P.dim), upper(t("log")) + " · " + std::to_string(secs) + " s", 0.14f);
        ly += 16 * S;
        const Json &log = l["log"];
        int n = (int)log.size(), from = ImMax(0, n - fit);
        for (int i = from; i < n; ++i) {
            std::string line = log[i].str(), low = line;
            for (auto &ch : low) ch = (char)tolower((unsigned char)ch);
            bool bad = low.find("error") != std::string::npos || low.find("failed") != std::string::npos;
            bool ok = low.find("ready") != std::string::npos || low.find(" ok") != std::string::npos;
            text(MONO, 10.5f, lx, ly + (i - from) * lh, col(bad ? P.accent_hi : ok ? OK : P.muted), line, 0, lw);
        }
    }
    // Hide: back to the launcher while the game starts.
    std::string hide = t("hide");
    float hw = text_width(BODY_M, 12.5f, hide) + 28 * S;
    ImRect hr(ImVec2(x1 - 40 * S - hw, y0 + 24 * S), ImVec2(x1 - 40 * S, y0 + 54 * S));
    Hit hh = hit("boot-hide", hr);
    float hv = approach("boot-hide-h", hh.hovered ? 1.f : 0.f);
    DL->AddRectFilled(hr.Min, hr.Max, col(ImVec4(0, 0, 0, 0.5f + 0.1f * hv)));
    DL->AddRect(hr.Min, hr.Max, col(mix(P.line_strong, P.muted, hv)), 0, S);
    text(BODY_M, 12.5f, hr.Min.x + 14 * S, hr.Min.y + 7 * S, col(P.text), hide);
    if (hh.pressed) g_boot_shown = false;
    g_alpha = old;
    ImGui::End();
}

// ---------------------------------------------------------------- notices and questions
void toast_draw(float W, float H) {
    float age = g_time - g_toast.t0;
    float a = age < 3.6f ? ease_out(age / 0.25f) : 1 - ease_out((age - 3.6f) / 0.25f);
    if (a <= 0.01f || g_toast.text.empty()) return;
    DL = ImGui::GetForegroundDrawList();
    proto_toast(W, H, a, g_toast.text, g_toast.kind);
}

void modal_draw(float W, float H) {
    float a = approach("modal-on", g_modal.on ? 1.f : 0.f, 16);
    g_block_input = g_modal.on;
    if (a < 0.01f) return;
    ImGui::SetNextWindowPos(ImVec2(0, 0));
    ImGui::SetNextWindowSize(ImVec2(W, H));
    ImGui::Begin("##modal", nullptr, ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoBackground | ImGuiWindowFlags_NoSavedSettings | ImGuiWindowFlags_NoNav);
    ImGui::SetWindowFocus();
    DL = ImGui::GetWindowDrawList();
    g_in_modal = true;
    int answer = proto_dialog(W, H, a, g_modal.title, g_modal.text, g_modal.list, g_modal.yes, g_modal.on);
    g_in_modal = false;
    ImGui::End();
    if (answer == 1) { g_modal.on = false; if (g_modal.on_yes) g_modal.on_yes(); }
    if (answer == 0) g_modal.on = false;
}

void frame(float W, float H) {
    blend_palette();
    ImGui::SetNextWindowPos(ImVec2(0, 0));
    ImGui::SetNextWindowSize(ImVec2(W, H));
    ImGui::Begin("##app", nullptr, ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoBackground | ImGuiWindowFlags_NoSavedSettings |
                                       ImGuiWindowFlags_NoBringToFrontOnFocus | ImGuiWindowFlags_NoNav | ImGuiWindowFlags_NoScrollWithMouse);
    DL = ImGui::GetWindowDrawList();
    proto_frame(W, H);
    ImGui::End();
    boot_panel(W, H);
    modal_draw(W, H);
    toast_draw(W, H);
}

// ---------------------------------------------------------------- keys
void on_key(const SDL_KeyboardEvent &e) {
    if (g_modal.on) {
        if (e.scancode == SDL_SCANCODE_ESCAPE) g_modal.on = false;
        else if (e.scancode == SDL_SCANCODE_RETURN || e.scancode == SDL_SCANCODE_KP_ENTER) { g_modal.on = false; if (g_modal.on_yes) g_modal.on_yes(); }
        return;
    }
    if (e.scancode == SDL_SCANCODE_ESCAPE && g_boot_shown) g_boot_shown = false;
}

bool capture_event(const SDL_Event &e) {
    if (!g_capture.on) return false;
    switch (e.type) {
    case SDL_EVENT_KEY_DOWN:
        if (e.key.repeat) return true;
        if (e.key.scancode == SDL_SCANCODE_DELETE) set_key("");
        else if (const char *name = SDL_GetScancodeName(e.key.scancode); name && *name) set_key(name);
        return true;
    case SDL_EVENT_KEY_UP: return true;
    case SDL_EVENT_MOUSE_WHEEL: set_key(e.wheel.y > 0 ? "Wheel Up" : "Wheel Down"); return true;
    case SDL_EVENT_MOUSE_BUTTON_DOWN: {
        bool inside = g_capture_box.Contains(ImVec2(e.button.x, e.button.y));
        if (e.button.button == SDL_BUTTON_LEFT) {
            if (!inside) { g_capture.on = false; return false; }  // a click elsewhere cancels (and does its own thing)
            if (SDL_GetTicks() / 1000.0 - g_capture.armed < 0.25) return true;
            set_key("Mouse Left");
        } else if (e.button.button == SDL_BUTTON_RIGHT) set_key("Mouse Right");
        else if (e.button.button == SDL_BUTTON_MIDDLE) set_key("Mouse Middle");
        else if (e.button.button == SDL_BUTTON_X1) set_key("Mouse X1");
        else if (e.button.button == SDL_BUTTON_X2) set_key("Mouse X2");
        return true;
    }
    case SDL_EVENT_MOUSE_BUTTON_UP: return true;
    default: return false;
    }
}

std::string geometry_file() {
    char *dir = SDL_GetPrefPath("PROTOTYPE", "launcher");
    std::string f = dir ? std::string(dir) + "window.txt" : std::string();
    SDL_free(dir);
    return f;
}
void save_geometry() {
    if (g_offline || !g_win) return;
    bool max = SDL_GetWindowFlags(g_win) & SDL_WINDOW_MAXIMIZED;
    if (SDL_GetWindowFlags(g_win) & (SDL_WINDOW_MINIMIZED | SDL_WINDOW_FULLSCREEN)) return;  // the window's own place is kept
    if (max) SDL_RestoreWindow(g_win);  // the size it comes back to
    int x, y, w, h;
    SDL_GetWindowPosition(g_win, &x, &y);
    SDL_GetWindowSize(g_win, &w, &h);
    std::string f = geometry_file();
    if (FILE *out = f.empty() ? nullptr : fopen(f.c_str(), "w")) {
        fprintf(out, "%d %d %d %d %d\n", x, y, w, h, max ? 1 : 0);
        fclose(out);
    }
}
// F12: the window as a picture, in Pictures\PROTOTYPE.
void save_screenshot() {
    const char *pics = SDL_GetUserFolder(SDL_FOLDER_PICTURES);
    std::string dir = std::string(pics ? pics : "") + "PROTOTYPE";
    SDL_CreateDirectory(dir.c_str());
    char name[64];
    time_t now = time(nullptr);
    strftime(name, sizeof name, "launcher_%Y%m%d_%H%M%S.bmp", localtime(&now));
    std::string path = dir + sep() + name;
    bool ok = false;
    if (SDL_Surface *s = SDL_RenderReadPixels(g_renderer, nullptr)) {
        ok = SDL_SaveBMP(s, path.c_str());
        SDL_DestroySurface(s);
    }
    toast(ok ? t("g.shotSaved", {{"path", path}}) : t("g.shotFailed"), ok ? "ok" : "bad");
}

std::string read_file(const char *path) {
    std::ifstream f(path, std::ios::binary);
    std::stringstream ss;
    ss << f.rdbuf();
    return ss.str();
}
}  // namespace

// The gamepads move through the menus while the launcher is in front and no game runs; while the
// game runs the launcher lets go of them.
void pads(bool minimised) {
    bool want = !minimised && !ST["launch"]["running"].truthy() && !g_offline;
    static bool on = false;
    if (want == on) return;
    on = want;
    if (want) {
        if (SDL_InitSubSystem(SDL_INIT_GAMEPAD)) ImGui_ImplSDL3_SetGamepadMode(ImGui_ImplSDL3_GamepadMode_AutoAll);
    } else {
        ImGui_ImplSDL3_SetGamepadMode(ImGui_ImplSDL3_GamepadMode_AutoAll);  // closes them
        SDL_QuitSubSystem(SDL_INIT_GAMEPAD);
    }
}

// ================================================================ the app's actions
SDL_Window *app_window() { return g_win; }
std::string game_name() { return ST["game"].str() == "p2" ? "PROTOTYPE 2" : "PROTOTYPE"; }
const Json &V(const char *key) { return ST["values"][key]; }
const Json &G(const char *key) { return ST["perGame"][ST["game"].str()][key]; }

void act(const char *action, Json args, std::function<void(const Json &)> then) {
    if (g_offline) { if (then) then(Json::object()); return; }
    Ipc::request(action, std::move(args), [then](const Json &r, const std::string &err) {
        if (!err.empty()) { toast(err, "bad"); return; }
        if (!r["version"].is_null()) apply_state(r);
        notice(r["notice"]);
        if (then) then(r);
    });
}
void setV(const char *key, Json value) {
    Json j = Json::object();
    j.set("key", key);
    j.set("value", value);
    Json st = ST;  // shown at once; the launcher's answer confirms it
    Json values = st["values"];
    values.set(key, value);
    st.set("values", values);
    ST = st;
    act("set", j);
}
void setG(const char *key, Json value) {
    Json j = Json::object();
    j.set("key", std::string("game.") + key);
    j.set("value", value);
    Json st = ST, per = st["perGame"], game = per[st["game"].str()];
    game.set(key, value);
    per.set(st["game"].str(), game);
    st.set("perGame", per);
    ST = st;
    act("set", j);
}

void go(const std::string &page) {
    g_capture.on = false;
    g_page = page;
    proto_go(page);
}
bool boot_shown() { return g_boot_shown && ST["launch"]["running"].truthy(); }

void toast(const std::string &text, const std::string &kind) {
    g_toast.text = text;
    g_toast.kind = kind;
    g_toast.t0 = g_time;
}

void ask(const std::string &title, const std::string &text, const std::string &list, const std::string &yes, std::function<void()> on_yes) {
    g_modal.on = true;
    g_modal.title = title;
    g_modal.text = text;
    g_modal.list = list;
    g_modal.yes = yes;
    g_modal.on_yes = std::move(on_yes);
    g_modal.t0 = g_time;
}

void play() {
    if (ST["launch"]["running"].truthy()) { act("stop"); return; }
    if (!ST["ready"].truthy() || !ST["launch"]["busy"].str().empty()) return;
    g_boot_shown = true;
    act("play");
}

void set_key(const std::string &key) {
    static const char *reserved[] = {"Insert", "F7", "F9", "F10", ",", "=", "+"};
    Capture c = g_capture;
    g_capture.on = false;
    for (auto r : reserved)
        if (key == r) { toast(t("reservedKey", {{"key", key}}), "bad"); return; }
    Json j = Json::object();
    j.set("action", c.action);
    j.set("slot", c.slot);
    j.set("key", key);
    act("key", j);
}

void capture_box(ImRect r) { g_capture_box = r; }

// ================================================================ main
int main(int argc, char **argv) {
    std::string state_file, shot, start_page, start_game, lore_file;
    int frames = 0, size_w = 0, size_h = 0;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto next = [&] { return i + 1 < argc ? std::string(argv[++i]) : std::string(); };
        if (a == "--state") state_file = next();
        else if (a == "--lore") lore_file = next();
        else if (a == "--shot") shot = next();
        else if (a == "--page") start_page = next();
        else if (a == "--game") start_game = next();
        else if (a == "--frames") frames = atoi(next().c_str());
        else if (a == "--boot") g_boot_shown = true;
        else if (a == "--ask") ask("Восстановить сохранения?", "Сохранения вернутся к копии от 10 ноября, 20:15. Текущие перед этим тоже попадут в копию, так что это можно отменить.", "", "Восстановить", nullptr);
        else if (a == "--click" || a == "--key") {  // --click X,Y,FRAME  --key NAME,FRAME: input for tests
            std::string v = next();
            size_t c = v.rfind(',');
            g_script.push_back({atoi(v.c_str() + c + 1), a == "--key", v.substr(0, c)});
        } else if (a == "--size") sscanf(next().c_str(), "%dx%d", &size_w, &size_h);
    }
    g_offline = !state_file.empty();
    if (g_offline) {
        ST = Json::parse(read_file(state_file.c_str()));
        if (!lore_file.empty()) LORE = Json::parse(read_file(lore_file.c_str()));
        if (!start_game.empty()) ST.set("game", start_game);
    } else if (!Ipc::start()) {
        SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_INFORMATION, "PROTOTYPE", "Start Prototype.exe: this window is its launcher.", nullptr);
        return 2;
    }
    SDL_SetHint(SDL_HINT_APP_NAME, "PROTOTYPE");
    if (!SDL_Init(SDL_INIT_VIDEO)) {
        fprintf(stderr, "launcher-ui: %s\n", SDL_GetError());
        return 3;
    }
    g_win = SDL_CreateWindow("PROTOTYPE", 1280, 820, SDL_WINDOW_RESIZABLE | SDL_WINDOW_HIDDEN);
    if (!g_win) { fprintf(stderr, "launcher-ui: %s\n", SDL_GetError()); return 3; }
    // S: pixels per CSS pixel in window coordinates (the display's scale over the pixel density).
    auto ui_scale = [] {
        float ds = SDL_GetWindowDisplayScale(g_win), pd = SDL_GetWindowPixelDensity(g_win);
        return ds > 0 && pd > 0 ? ds / pd : 1.f;
    };
    S = ui_scale();
    {
        SDL_Rect usable;
        float want_w = 1280 * S, want_h = 820 * S;
        if (SDL_GetDisplayUsableBounds(SDL_GetDisplayForWindow(g_win), &usable)) {
            want_w = ImMin(want_w, usable.w * 0.94f);
            want_h = ImMin(want_h, usable.h * 0.92f);
        }
        if (size_w > 0 && size_h > 0) want_w = size_w * S, want_h = size_h * S;
        SDL_SetWindowSize(g_win, (int)want_w, (int)want_h);
        SDL_SetWindowPosition(g_win, SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED);
        // Where the window was last time (if that is still on a screen).
        int wx, wy, ww, wh, max = 0;
        if (!(size_w > 0) && sscanf(read_file(geometry_file().c_str()).c_str(), "%d %d %d %d %d", &wx, &wy, &ww, &wh, &max) >= 4 && ww >= 400 && wh >= 300) {
            SDL_Rect r{wx, wy, ww, wh}, d;
            bool seen = false;
            int n = 0;
            SDL_DisplayID *ids = SDL_GetDisplays(&n);
            for (int i = 0; i < n; ++i)
                if (SDL_GetDisplayUsableBounds(ids[i], &d) && SDL_HasRectIntersection(&r, &d)) seen = true;
            SDL_free(ids);
            if (seen) {
                SDL_SetWindowSize(g_win, ww, wh);
                SDL_SetWindowPosition(g_win, wx, wy);
                if (max) SDL_MaximizeWindow(g_win);
            }
        }
        SDL_SetWindowMinimumSize(g_win, (int)ImMin(1120 * S, want_w), (int)ImMin(700 * S, want_h));
    }
    g_renderer = SDL_CreateRenderer(g_win, nullptr);
    if (!g_renderer) { fprintf(stderr, "launcher-ui: %s\n", SDL_GetError()); return 3; }
    SDL_SetRenderVSync(g_renderer, 1);
    IMGUI_CHECKVERSION();
    ImGui::CreateContext();
    ImGuiIO &io = ImGui::GetIO();
    io.IniFilename = nullptr;
    ImGui::GetStyle().WindowPadding = ImVec2(0, 0);
    ImGui::GetStyle().WindowBorderSize = 0;
    ImGui::GetStyle().ChildBorderSize = 0;
    ImGui_ImplSDL3_InitForSDLRenderer(g_win, g_renderer);
    ImGui_ImplSDLRenderer3_Init(g_renderer);
    load_fonts();
    palettes();
    if (!g_offline) {
        Ipc::request("state", Json::object(), [](const Json &r, const std::string &err) {
            if (!err.empty()) return;
            apply_state(r);
            g_last_exit = r["launch"]["exit"].is_null() ? "-" : r["launch"]["exit"].dump();
            if (ST["gameDir"].str().empty()) go("extras:folder");
        });
        // The first state comes before the first frame: the window opens complete.
        Uint64 until = SDL_GetTicks() + 4000;
        while (ST.is_null() && SDL_GetTicks() < until && Ipc::alive()) { Ipc::pump(); SDL_Delay(5); }
    }
    proto_go(start_page.empty() ? "splash" : start_page);
    g_game_mix = ST["game"].str() == "p2" ? 1.f : 0.f;
    bool shown = false, running = true;
    Uint64 last = SDL_GetPerformanceCounter();
    int frame_no = 0;
    while (running) {
        std::vector<Scripted> later;
        for (auto &sc : g_script) {
            if (sc.frame != frame_no || !sc.what.compare(0, 3, "DN:")) continue;
            SDL_Event ev{};
            bool up = !sc.what.compare(0, 3, "UP:");
            float cx = 0, cy = 0;
            if (sc.key) {  // a key down, its key up two frames later
                ev.type = up ? SDL_EVENT_KEY_UP : SDL_EVENT_KEY_DOWN;
                ev.key.scancode = SDL_GetScancodeFromName(sc.what.c_str() + (up ? 3 : 0));
                ev.key.key = SDL_GetKeyFromScancode(ev.key.scancode, SDL_KMOD_NONE, false);
                ev.key.down = !up;
                ev.key.windowID = SDL_GetWindowID(g_win);
                SDL_PushEvent(&ev);
                if (!up) later.push_back({frame_no + 1, true, "UP:" + sc.what});
                continue;
            }
            sscanf(sc.what.c_str() + (up ? 3 : 0), "%f,%f", &cx, &cy);
            if (!up) {
                ev.type = SDL_EVENT_MOUSE_MOTION;
                ev.motion.x = cx, ev.motion.y = cy;
                ev.motion.windowID = SDL_GetWindowID(g_win);
                SDL_PushEvent(&ev);
                later.push_back({frame_no + 2, false, "UP:" + sc.what});
            }
            SDL_Event d{};
            d.type = up ? SDL_EVENT_MOUSE_BUTTON_UP : SDL_EVENT_MOUSE_BUTTON_DOWN;
            d.button.button = SDL_BUTTON_LEFT, d.button.down = !up, d.button.x = cx, d.button.y = cy, d.button.clicks = 1;
            d.button.windowID = SDL_GetWindowID(g_win);
            if (up) SDL_PushEvent(&d);
            else later.push_back({frame_no + 1, false, "DN:" + sc.what});
        }
        for (auto &sc : g_script)  // the press one frame after the move (ImGui sees the hover first)
            if (sc.frame == frame_no && !sc.what.compare(0, 3, "DN:")) {
                float cx = 0, cy = 0;
                sscanf(sc.what.c_str() + 3, "%f,%f", &cx, &cy);
                SDL_Event d{};
                d.type = SDL_EVENT_MOUSE_BUTTON_DOWN;
                d.button.button = SDL_BUTTON_LEFT, d.button.down = true, d.button.x = cx, d.button.y = cy, d.button.clicks = 1;
                d.button.windowID = SDL_GetWindowID(g_win);
                SDL_PushEvent(&d);
            }
        g_script.insert(g_script.end(), later.begin(), later.end());
        SDL_Event e;
        bool minimised = SDL_GetWindowFlags(g_win) & SDL_WINDOW_MINIMIZED;
        proto_audio(minimised);
        pads(minimised);
        if (minimised && SDL_WaitEventTimeout(&e, 250)) SDL_PushEvent(&e);
        if (g_close_now) running = false;
        while (SDL_PollEvent(&e)) {
            if (e.type == SDL_EVENT_QUIT || (e.type == SDL_EVENT_WINDOW_CLOSE_REQUESTED && e.window.windowID == SDL_GetWindowID(g_win))) running = false;
            if (e.type == SDL_EVENT_WINDOW_DISPLAY_SCALE_CHANGED || e.type == SDL_EVENT_WINDOW_PIXEL_SIZE_CHANGED) S = ui_scale();
            if (e.type == SDL_EVENT_KEY_DOWN || e.type == SDL_EVENT_MOUSE_MOTION || e.type == SDL_EVENT_MOUSE_BUTTON_DOWN || e.type == SDL_EVENT_MOUSE_WHEEL ||
                e.type == SDL_EVENT_GAMEPAD_BUTTON_DOWN || (e.type == SDL_EVENT_GAMEPAD_AXIS_MOTION && (e.gaxis.value > 12000 || e.gaxis.value < -12000)))
                proto_touch();
            if (capture_event(e)) continue;
            ImGui_ImplSDL3_ProcessEvent(&e);
            if (e.type == SDL_EVENT_KEY_DOWN && !e.key.repeat) on_key(e.key);
        }
        if (!g_offline) {
            Ipc::pump();
            if (!Ipc::alive()) break;  // the launcher is gone
            poll();
        }
        // Full screen without a frame (the default) or a window: Options › Launcher, F11, Alt+Enter.
        {
            static int applied = -1;
            bool want = !g_offline && (V("launcher_fullscreen").is_null() || V("launcher_fullscreen").truthy());
            if ((int)want != applied && !ST.is_null()) {
                SDL_SetWindowFullscreen(g_win, want);
                applied = want;
            }
        }
        // While the game runs the window steps aside (minimised), and comes back when it ends.
        const Json &l = ST["launch"];
        bool minimise = V("minimize_on_play").is_null() || V("minimize_on_play").truthy();
        if (l["running"].truthy() && minimise) {
            if (!g_minimised_for_game && time(nullptr) - (long long)l["since"].num() >= 6) {
                SDL_MinimizeWindow(g_win);
                g_minimised_for_game = true;
            }
        } else if (g_minimised_for_game && !l["running"].truthy()) {
            SDL_RestoreWindow(g_win);
            SDL_RaiseWindow(g_win);
            g_minimised_for_game = false;
        }
        Uint64 now = SDL_GetPerformanceCounter();
        g_dt = ImClamp((float)(now - last) / SDL_GetPerformanceFrequency(), 1 / 500.f, 1 / 15.f);
        last = now;
        if (!shot.empty()) g_dt = 1 / 60.f;
        g_time += g_dt;
        if (minimised && shot.empty()) continue;
        float target_mix = ST["game"].str() == "p2" ? 1.f : 0.f;
        g_game_mix += (target_mix - g_game_mix) * (1 - expf(-g_dt * 9));
        dialogs_tick();
        ImGui_ImplSDLRenderer3_NewFrame();
        ImGui_ImplSDL3_NewFrame();
        ImGui::NewFrame();
        frame(io.DisplaySize.x, io.DisplaySize.y);
        ImGui::Render();
        SDL_SetRenderDrawColor(g_renderer, 8, 8, 10, 255);
        SDL_RenderClear(g_renderer);
        ImGui_ImplSDLRenderer3_RenderDrawData(ImGui::GetDrawData(), g_renderer);
        ++frame_no;
        if (!shot.empty() && frame_no >= ImMax(frames, 2)) {
            if (SDL_Surface *s = SDL_RenderReadPixels(g_renderer, nullptr)) {
                SDL_SaveBMP(s, shot.c_str());
                SDL_DestroySurface(s);
            }
            running = false;
        }
        if (proto_screenshot_wanted()) save_screenshot();
        SDL_RenderPresent(g_renderer);
        if (!shown) { SDL_ShowWindow(g_win); shown = true; }
    }
    save_geometry();
    proto_quit();
    free_pictures();
    ImGui_ImplSDLRenderer3_Shutdown();
    ImGui_ImplSDL3_Shutdown();
    ImGui::DestroyContext();
    SDL_DestroyRenderer(g_renderer);
    SDL_DestroyWindow(g_win);
    SDL_Quit();
    return 0;
}

#ifndef LAUNCHER_VIDEO
// Built without FFmpeg: no films (the memories stay text).
bool video_open(const std::string &) { return false; }
void video_close() {}
bool video_active() { return false; }
bool video_ended() { return true; }
bool video_tick() { return false; }
SDL_Texture *video_texture(int *w, int *h) { *w = *h = 0; return nullptr; }
float video_position() { return 0; }
float video_duration() { return 0; }
bool video_paused() { return false; }
void video_pause(bool) {}
void video_seek(float) {}
bool wall_film_open(const std::string &) { return false; }
void wall_film_close() {}
bool wall_film_tick() { return false; }
SDL_Texture *wall_film_texture(int *w, int *h) { *w = *h = 0; return nullptr; }
#endif
