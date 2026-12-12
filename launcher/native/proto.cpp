// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE launcher, the native window: the launcher as PROTOTYPE's own menus.
//
// Everything is laid out as the game's front end at any window size (positions are fractions of
// the window, as measured on the game's screens): black, the red video glow, the frame lines and
// their orange markers, the left rail with its scale numbers, the title typed in red, the list of
// sections ([SELECTED] in orange), the options panel (orange rows, the selected one on a dark red
// bar, values between red arrows or as eleven cells), the load list's rows with their grey
// pictures, the button hints at the bottom, and the menus' own sounds. The pictures (the rail, the
// glow, the scan lines, the [PROTOTYPE] logo, the controller) and the sounds come from the
// player's game files (launcher_art.py, launcher_audio.py); without them the same is drawn.
//
// Keys: arrows (or the left stick and the d-pad), Enter / Space / Cross to confirm, Esc / Circle
// back, Q / E / Tab / L1 / R1 the section, Backspace / Triangle the screen's other action,
// Page Up / Page Down / the right stick scroll a text, F5 plays. The mouse points and clicks.
#include "app.h"

#include <algorithm>
#include <cctype>
#include <deque>
#include <set>
#include <cmath>
#include <cstring>
#include <ctime>
#include <map>
#include <mutex>

extern bool g_in_modal;
extern ImVec4 (*g_color_hook)(const ImVec4 &);

namespace {
// What b11 adds (proto_more.inc, proto_games.inc, included at the end of this namespace).
bool more_modal();
bool more_on(const char *k, bool def);
int more_int(const char *k, int def);
std::string more_str(const char *k, const char *def);
void more_count(const char *k);
float more_ui_volume();
float more_music_gain();
// ---------------------------------------------------------------- the game's colours
const ImVec4 RED = rgba(224, 18, 26), RED_DIM = rgba(110, 10, 14), RED_LINE = rgba(150, 12, 18, 0.78f), RED_FAINT = rgba(120, 8, 12, 0.43f);
const ImVec4 ORANGE = rgba(255, 150, 54), CREAM = rgba(255, 236, 214), BAR = rgba(92, 0, 2, 0.92f), CELL = rgba(176, 14, 22),
             CELL_OFF = rgba(44, 4, 6), MARKER = rgba(230, 120, 30), HELP = rgba(214, 112, 78), GLOW = rgba(255, 80, 16, 0.11f),
             BODY_TEXT = rgba(255, 196, 150), QUIET = rgba(178, 92, 60);

float W_ = 1280, H_ = 800, U = 800;  // the window, and the unit text is sized in (its height, or less when it is narrow)
float X(float f) { return W_ * f; }
float Y(float f) { return H_ * f; }

std::string sep() {
#ifdef _WIN32
    return "\\";
#else
    return "/";
#endif
}
std::string pad2(long long v) { char b[24]; snprintf(b, sizeof b, "%02lld", v); return b; }
bool same(const Json &a, const Json &b) {
    if (a.kind == Json::String || b.kind == Json::String) return a.str() == b.str() && a.kind == b.kind;
    if (a.kind == Json::Bool && b.kind == Json::Bool) return a.b == b.b;
    return a.num(-12345) == b.num(-54321) || (a.kind == Json::Bool && b.kind == Json::Number && a.num() == b.num()) ||
           (a.kind == Json::Number && b.kind == Json::Bool && a.num() == b.num());
}
Json obj(std::initializer_list<std::pair<const char *, Json>> kv) {
    Json j = Json::object();
    for (auto &p : kv) j.set(p.first, p.second);
    return j;
}
std::string clock_text(long long sec) {  // 12:04 18.11.2026
    time_t tt = (time_t)sec;
    struct tm tmv;
#ifdef _WIN32
    localtime_s(&tmv, &tt);
#else
    localtime_r(&tt, &tmv);
#endif
    char b[40];
    if (ru()) strftime(b, sizeof b, "%H:%M  %d.%m.%Y", &tmv);
    else strftime(b, sizeof b, "%I:%M %p  %m/%d/%Y", &tmv);
    return b;
}
std::string mmss(float s) { char b[16]; snprintf(b, sizeof b, "%d:%02d", (int)s / 60, (int)s % 60); return b; }

// ---------------------------------------------------------------- text in the game's face
float tw(float h, const std::string &s) { return text_width(GAME, h / S, s); }
// h: the size in pixels; y: the top of a line of 1.2 h. glow: the soft orange halo of the game's texts.
float gtext(float h, float x, float y, const ImVec4 &c, const std::string &s, bool glow = false, float maxw = 0) {
    if (glow) {
        float r = ImMax(1.f, h * 0.05f);
        ImU32 gc = col(GLOW, c.w);
        for (int i = 0; i < 8; ++i) text(GAME, h / S, x + cosf(i * 0.785398f) * r, y + sinf(i * 0.785398f) * r, gc, s, 0, maxw);
    }
    return text(GAME, h / S, x, y, col(c), s, 0, maxw);
}
float gpara(float h, float x, float y, float w, const ImVec4 &c, const std::string &s, float line = 1.4f, bool draw = true) {
    return para(GAME, GAME, h / S, x, y, w, col(c), col(CREAM), s, line, draw);
}
void gline(float x0, float y0, float x1, float y1, const ImVec4 &c, float th = 1) { DL->AddLine(ImVec2(x0, y0), ImVec2(x1, y1), col(c), ImMax(1.f, th * H_ / 900)); }

// Corner brackets around a box (the game's frames and pictures).
void brackets(ImRect r, float len, const ImVec4 &c, float th = 1.5f) {
    float t = ImMax(1.f, th * H_ / 900);
    ImU32 k = col(c);
    DL->AddLine(r.Min, ImVec2(r.Min.x + len, r.Min.y), k, t), DL->AddLine(r.Min, ImVec2(r.Min.x, r.Min.y + len), k, t);
    DL->AddLine(ImVec2(r.Max.x, r.Min.y), ImVec2(r.Max.x - len, r.Min.y), k, t), DL->AddLine(ImVec2(r.Max.x, r.Min.y), ImVec2(r.Max.x, r.Min.y + len), k, t);
    DL->AddLine(ImVec2(r.Min.x, r.Max.y), ImVec2(r.Min.x + len, r.Max.y), k, t), DL->AddLine(ImVec2(r.Min.x, r.Max.y), ImVec2(r.Min.x, r.Max.y - len), k, t);
    DL->AddLine(r.Max, ImVec2(r.Max.x - len, r.Max.y), k, t), DL->AddLine(r.Max, ImVec2(r.Max.x, r.Max.y - len), k, t);
}
void hatch(ImRect r, float step, const ImVec4 &c) {
    DL->PushClipRect(r.Min, r.Max, true);
    for (float x = r.Min.x - r.GetHeight(); x < r.Max.x; x += step) DL->AddLine(ImVec2(x, r.Max.y), ImVec2(x + r.GetHeight(), r.Min.y), col(c), ImMax(1.f, H_ / 700));
    DL->PopClipRect();
}

// ---------------------------------------------------------------- input
bool g_kbd = true;  // the last input was the keyboard or the mouse (else a gamepad): the hints' key names
float g_idle_from = 0, g_wake_until = -1;  // the last input; the input that woke the screen saver does nothing else
bool g_attract = false;
bool free_input() { return !g_block_input && !g_capture.on && !boot_shown() && g_time > g_wake_until && !g_attract && !more_modal(); }
bool key(ImGuiKey k, bool repeat = true) { return free_input() && ImGui::IsKeyPressed(k, repeat); }
bool any(std::initializer_list<ImGuiKey> keys, bool repeat = true) {
    for (auto k : keys)
        if (key(k, repeat)) { g_kbd = k < ImGuiKey_GamepadStart || k > ImGuiKey_GamepadRStickDown; return true; }
    return false;
}
bool k_up() { return any({ImGuiKey_UpArrow, ImGuiKey_GamepadDpadUp, ImGuiKey_GamepadLStickUp}); }
bool k_down() { return any({ImGuiKey_DownArrow, ImGuiKey_GamepadDpadDown, ImGuiKey_GamepadLStickDown}); }
bool k_left() { return any({ImGuiKey_LeftArrow, ImGuiKey_GamepadDpadLeft, ImGuiKey_GamepadLStickLeft}); }
bool k_right() { return any({ImGuiKey_RightArrow, ImGuiKey_GamepadDpadRight, ImGuiKey_GamepadLStickRight}); }
bool k_ok() {
    ImGuiKey pad = more_on("swapButtons", false) ? ImGuiKey_GamepadFaceRight : ImGuiKey_GamepadFaceDown;
    return !ImGui::GetIO().KeyAlt && any({ImGuiKey_Enter, ImGuiKey_KeypadEnter, ImGuiKey_Space, pad}, false);
}
bool k_back() {  // also the right mouse button and the mouse's back button
    if (any({ImGuiKey_Escape, more_on("swapButtons", false) ? ImGuiKey_GamepadFaceDown : ImGuiKey_GamepadFaceRight}, false)) return true;
    if (free_input() && (ImGui::IsMouseClicked(ImGuiMouseButton_Right) || ImGui::IsMouseClicked(3))) { g_kbd = true; return true; }
    return false;
}
bool k_alt() { return any({ImGuiKey_Backspace, ImGuiKey_GamepadFaceUp}, false); }
bool k_next() { return any({ImGuiKey_E, ImGuiKey_Tab, ImGuiKey_GamepadR1, ImGuiKey_GamepadFaceLeft}, false); }
bool k_prev() { return any({ImGuiKey_Q, ImGuiKey_GamepadL1}, false); }
float k_scroll() {  // the detail text: Page Up / Down, the right stick, the triggers
    float v = 0;
    if (key(ImGuiKey_PageDown)) v += 1;
    if (key(ImGuiKey_PageUp)) v -= 1;
    if (free_input()) {
        v += (ImGui::GetKeyData(ImGuiKey_GamepadRStickDown)->AnalogValue - ImGui::GetKeyData(ImGuiKey_GamepadRStickUp)->AnalogValue) * g_dt * 6;
        v += (ImGui::GetKeyData(ImGuiKey_GamepadR2)->AnalogValue - ImGui::GetKeyData(ImGuiKey_GamepadL2)->AnalogValue) * g_dt * 6;
    }
    return v;
}
bool mouse_in(ImRect r) { return free_input() && ImGui::IsMouseHoveringRect(r.Min, r.Max, false); }
bool mouse_moved() { ImVec2 d = ImGui::GetIO().MouseDelta; return d.x != 0 || d.y != 0; }
bool clicked(ImRect r) {
    if (!mouse_in(r)) return false;
    ImGui::SetMouseCursor(ImGuiMouseCursor_Hand);
    if (ImGui::IsMouseClicked(0)) { g_kbd = true; return true; }
    return false;
}
bool xbox_buttons() {
    std::string p = V("prompts").str();
    return p == "xbox" || (p != "gamepad" && ST["pad"]["kind"].str() == "xbox");
}

// A controller button as the game's hints draw it: 0 cross, 1 circle, 2 triangle, 3 square.
void glyph(ImVec2 c, float r, int symbol, const ImVec4 &color) {
    ImU32 k = col(color);
    DL->AddCircle(c, r, k, 32, r * 0.14f);
    if (symbol == 4) {  // the d-pad's left and right
        float a = r * 0.42f;
        DL->AddTriangleFilled(ImVec2(c.x - r * 0.62f, c.y), ImVec2(c.x - r * 0.12f, c.y - a), ImVec2(c.x - r * 0.12f, c.y + a), k);
        DL->AddTriangleFilled(ImVec2(c.x + r * 0.62f, c.y), ImVec2(c.x + r * 0.12f, c.y - a), ImVec2(c.x + r * 0.12f, c.y + a), k);
        return;
    }
    if (xbox_buttons()) {
        const char *letter[] = {"A", "B", "Y", "X"};
        float h = r * 1.25f;
        gtext(h, c.x - tw(h, letter[symbol]) / 2, c.y - h * 0.62f, color, letter[symbol]);
        return;
    }
    float s = r * 0.5f, t = r * 0.13f;
    if (symbol == 0) {
        DL->AddLine(ImVec2(c.x - s, c.y - s), ImVec2(c.x + s, c.y + s), k, t);
        DL->AddLine(ImVec2(c.x - s, c.y + s), ImVec2(c.x + s, c.y - s), k, t);
    } else if (symbol == 1) DL->AddCircle(c, s, k, 24, t);
    else if (symbol == 2) DL->AddTriangle(ImVec2(c.x, c.y - s), ImVec2(c.x + s * 0.95f, c.y + s * 0.7f), ImVec2(c.x - s * 0.95f, c.y + s * 0.7f), k, t);
    else DL->AddRect(ImVec2(c.x - s * 0.8f, c.y - s * 0.8f), ImVec2(c.x + s * 0.8f, c.y + s * 0.8f), k, 0, t);
}

// The keyboard's prompts: on "keyboard", and on "auto" while the keyboard or the mouse was used last.
bool keyboard_icons() {
    std::string p = V("prompts").str();
    return p == "keyboard" || ((p.empty() || p == "auto") && g_kbd);
}
// A hint's button from its left edge, centred on cy: a key cap with the key's name (ENTER, ESC...)
// for the keyboard, else the controller's button. Returns its width.
float button(float x, float cy, float r, int symbol, const ImVec4 &color, const char *key = nullptr) {
    if (!keyboard_icons()) {
        glyph(ImVec2(x + r, cy), r, symbol, color);
        return r * 2;
    }
    static const char *names[] = {"ENTER", "ESC", "BACKSPACE", "TAB"};
    std::string name = key ? key : names[symbol & 3];
    float h = r * 1.15f, w = ImMax(r * 2.4f, tw(h, name) + r * 1.2f), top = cy - r * 1.1f, bottom = cy + r * 1.1f;
    DL->AddRectFilled(ImVec2(x, top), ImVec2(x + w, bottom), col(rgba(40, 2, 4), 0.85f * color.w), r * 0.28f);
    DL->AddRect(ImVec2(x, top), ImVec2(x + w, bottom), col(color), r * 0.28f, ImMax(1.f, r * 0.12f));
    DL->AddLine(ImVec2(x + r * 0.3f, bottom - r * 0.22f), ImVec2(x + w - r * 0.3f, bottom - r * 0.22f), col(color, 0.35f), ImMax(1.f, r * 0.08f));
    gtext(h, x + (w - tw(h, name)) / 2, cy - h * 0.66f, color, name);
    return w;
}

// ---------------------------------------------------------------- the menus' pictures (from the game)
struct Tex { SDL_Texture *t = nullptr; int w = 0, h = 0; };
std::map<std::string, Tex> g_tex;
Tex *fe(const char *name, bool add = false) {
    std::string dir = ST["artDir"].str();
    if (dir.empty()) return nullptr;
    std::string k = dir + "|" + name + (add ? "+" : "");
    auto it = g_tex.find(k);
    if (it != g_tex.end()) return it->second.t ? &it->second : nullptr;
    Tex tx;
    if (SDL_Surface *s = SDL_LoadBMP((dir + sep() + "menu" + sep() + name + ".bmp").c_str())) {
        if (!strncmp(name, "glow", 4) || !strcmp(name, "logo_blur"))
            if (SDL_Surface *c = SDL_ConvertSurface(s, SDL_PIXELFORMAT_RGBA32)) {
                SDL_DestroySurface(s);
                s = c;
                auto smooth = [](float v) { v = ImClamp(v, 0.f, 1.f); return v * v * (3 - 2 * v); };
                for (int y = 0; y < s->h; ++y) {
                    Uint8 *row = (Uint8 *)s->pixels + y * s->pitch;
                    float my = smooth(ImMin(y, s->h - 1 - y) / (s->h * 0.3f));
                    for (int x = 0; x < s->w; ++x) {
                        float m = my * smooth(ImMin(x, s->w - 1 - x) / (s->w * 0.3f));
                        for (int k = 0; k < 4; ++k) row[x * 4 + k] = (Uint8)(row[x * 4 + k] * (k == 3 ? 1.f : m));
                        if (!strcmp(name, "logo_blur")) row[x * 4 + 3] = (Uint8)(row[x * 4 + 3] * m);
                    }
                }
            }
        tx.t = SDL_CreateTextureFromSurface(g_renderer, s);
        tx.w = s->w, tx.h = s->h;
        SDL_DestroySurface(s);
        if (tx.t) {
            SDL_SetTextureBlendMode(tx.t, add ? SDL_BLENDMODE_ADD : SDL_BLENDMODE_BLEND);
            SDL_SetTextureScaleMode(tx.t, SDL_SCALEMODE_LINEAR);
        }
    }
    if (tx.t || !ST["art"].is_null()) g_tex[k] = tx;  // a miss is final once the pictures are made
    return tx.t ? &g_tex[k] : nullptr;
}
void image(Tex *t, ImRect r, const ImVec4 &tint, ImVec2 uv0 = {0, 0}, ImVec2 uv1 = {1, 1}) {
    if (t) DL->AddImage((ImTextureID)(intptr_t)t->t, r.Min, r.Max, uv0, uv1, col(tint));
}

// ---------------------------------------------------------------- sounds
SDL_AudioDeviceID g_dev = 0;
bool g_audio_failed = false;
bool audio_open() {
    if (g_dev) return true;
    if (g_audio_failed) return false;
    if ((!SDL_WasInit(SDL_INIT_AUDIO) && !SDL_InitSubSystem(SDL_INIT_AUDIO)) ||
        !(g_dev = SDL_OpenAudioDevice(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, nullptr))) {
        g_audio_failed = true;
        return false;
    }
    return true;
}
struct Sfx { SDL_AudioStream *s = nullptr; Uint8 *buf = nullptr; Uint32 len = 0; bool tried = false; float at = -1; };
std::map<std::string, Sfx> g_sfx;
// The game's own menu sounds (boot_strap.p3d): ui_fe_ht_* in the options, ui_fe_main_* in the main menu.
float g_sfx_soft = 1;  // the frequent sounds (moving between rows) a little softer than a choice
void sfx(const char *name) {
    std::string dir = ST["sounds"].str();
    if (dir.empty() || (!V("ui_sounds").is_null() && !V("ui_sounds").truthy())) return;
    Sfx &f = g_sfx[name];
    if (!f.tried) {
        f.tried = true;
        SDL_AudioSpec spec;
        if (audio_open() && SDL_LoadWAV((dir + sep() + name + ".wav").c_str(), &spec, &f.buf, &f.len)) {
            f.s = SDL_CreateAudioStream(&spec, nullptr);
            if (f.s && !SDL_BindAudioStream(g_dev, f.s)) { SDL_DestroyAudioStream(f.s); f.s = nullptr; }
        }
    }
    if (!f.s || g_time - f.at < 0.03f) return;
    f.at = g_time;
    SDL_ClearAudioStream(f.s);
    // Quieter than the game plays them: the launcher's music stays in front.
    SDL_SetAudioStreamGain(f.s, 0.7f * more_ui_volume() * g_sfx_soft);
    g_sfx_soft = 1;
    SDL_SetAudioStreamFrequencyRatio(f.s, 1.f);
    SDL_PutAudioStreamData(f.s, f.buf, (int)f.len);
}
void s_move() { g_sfx_soft = 0.65f; sfx("ui_fe_ht_tab"); }  // moving: the options' tab sound, as asked
void s_row() { g_sfx_soft = 0.65f; sfx("ui_fe_ht_nav"); }
void s_value() { g_sfx_soft = 0.8f; sfx("ui_fe_ht_slider"); }
void s_ok() { sfx("ui_fe_ht_select"); }
void s_back() { sfx("ui_fe_ht_back"); }

// ---------------------------------------------------------------- music
// Two players on the same device: the launcher's track (a game track the player chose, looped)
// and the soundtrack player's (played once). One fades out while the other plays.
struct Track {
    SDL_AudioStream *s = nullptr;
    Uint8 *wav = nullptr;
    Uint32 len = 0, pos = 0, second = 0;
    float gain = 0;
    std::string path;
    bool loop = true, ended = false;
};
Track g_menu, g_player;
std::string g_player_id, g_player_wait;  // playing, being made
void track_free(Track &t) {
    if (t.s) SDL_DestroyAudioStream(t.s);
    if (t.wav) SDL_free(t.wav);
    t = Track();
}
bool track_load(Track &t, const std::string &path, bool loop) {
    track_free(t);
    t.path = path;
    t.loop = loop;
    SDL_AudioSpec spec;
    if (path.empty() || !audio_open() || !SDL_LoadWAV(path.c_str(), &spec, &t.wav, &t.len) || !t.len) return false;
    t.s = SDL_CreateAudioStream(&spec, nullptr);
    if (t.s && !SDL_BindAudioStream(g_dev, t.s)) { SDL_DestroyAudioStream(t.s); t.s = nullptr; }
    t.second = (Uint32)(SDL_AUDIO_FRAMESIZE(spec) * spec.freq);
    if (t.s) SDL_SetAudioStreamGain(t.s, 0);
    return t.s != nullptr;
}
void track_pump(Track &t, float target, float rise) {
    if (!t.s) return;
    t.gain += (target - t.gain) * (1 - expf(-g_dt * (target > t.gain ? rise : 3.f)));
    if (target <= 0 && t.gain < 0.003f) t.gain = 0;
    SDL_SetAudioStreamGain(t.s, t.gain);
    if (t.gain <= 0) { SDL_ClearAudioStream(t.s); return; }
    while (!t.ended && SDL_GetAudioStreamQueued(t.s) < (int)t.second) {
        Uint32 n = ImMin(t.second, t.len - t.pos);
        n -= n % 4;
        if (!n) {
            if (!t.loop) { t.ended = SDL_GetAudioStreamQueued(t.s) == 0; break; }
            t.pos = 0;
            continue;
        }
        SDL_PutAudioStreamData(t.s, t.wav + t.pos, (int)n);
        t.pos += n;
    }
    if (!t.loop && t.pos >= t.len && SDL_GetAudioStreamQueued(t.s) == 0) t.ended = true;
}
float track_seconds(const Track &t, float *total) {
    if (!t.s || !t.second) { *total = 0; return 0; }
    *total = (float)t.len / t.second;
    int queued = SDL_GetAudioStreamQueued(t.s);
    return ImMax(0.f, (float)((long long)t.pos - (queued > 0 ? queued : 0)) / t.second);
}
bool g_muted = false, g_user_stop = true;
float volume() { return g_muted ? 0.f : (V("music_volume").is_null() ? 60.f : (float)V("music_volume").num()) / 100.f * more_music_gain(); }
std::string playlist() { return V("playlist").str().empty() ? "next" : V("playlist").str(); }
const Json *track_info(const std::string &id) {
    const Json &list = LORE["tracks"];
    for (size_t i = 0; i < list.size(); ++i)
        if (list[i]["id"].str() == id) return &list[i];
    return nullptr;
}
std::string track_title(const Json *t) { return !t ? std::string("—") : upper(ru() ? (*t)["title"].str() : (*t)["titleEn"].str()); }
void play_track(const std::string &id) {
    if (id == g_player_id && g_player.s && !g_player.ended) {  // the same again: stop
        g_player_id.clear();
        g_player.ended = true;
        g_user_stop = true;
        return;
    }
    g_player_wait = id;
    act("track", obj({{"id", Json(id)}}), [id](const Json &r) {
        if (g_player_wait != id) return;
        g_player_wait.clear();
        std::string path = r["path"].str();
        if (path.empty() || !track_load(g_player, path, playlist() == "loop")) { toast(t("g.trackFailed"), "bad"); return; }
        g_player_id = id;
        g_user_stop = false;
        void more_track_played(const std::string &);
        more_track_played(id);
    });
}
// After a track: the next of its section, a random one, or none (Options › Sound › Playback).
std::string next_track(const std::string &cur) {
    const Json &list = LORE["tracks"];
    int n = (int)list.size(), at = -1;
    if (!n || playlist() == "once") return "";
    std::string more_next_starred();
    std::string starred = more_next_starred();
    if (!starred.empty()) return starred;
    if (playlist() == "shuffle") {  // a radio: none of the last ten again
        static std::deque<std::string> recent;
        std::string id;
        for (int tries = 0; tries < 30; ++tries) {
            id = list[(size_t)(rand() % n)]["id"].str();
            if (std::find(recent.begin(), recent.end(), id) == recent.end() || n <= 10) break;
        }
        recent.push_back(id);
        while ((int)recent.size() > ImMin(10, n - 1)) recent.pop_front();
        return id;
    }
    for (int i = 0; i < n; ++i)
        if (list[(size_t)i]["id"].str() == cur) at = i;
    if (at < 0) return "";
    for (int k = 1; k <= n; ++k) {
        const Json &tr = list[(size_t)((at + k) % n)];
        if (tr["group"].str() == list[(size_t)at]["group"].str()) return tr["id"].str();
    }
    return "";
}
void random_track() {
    const Json &list = LORE["tracks"];
    if (list.size()) play_track(list[(size_t)(rand() % list.size())]["id"].str());
}

// ---------------------------------------------------------------- what a screen holds
struct Item {
    enum Kind { CHOICE, NUMBER, CELLS, INFO, ACTION, KEY, ENTRY, HEAD } kind = ACTION;
    std::string id, label, value, help, tag;
    std::vector<std::pair<Json, std::string>> options;  // CHOICE
    Json current;
    int lo = 0, hi = 100, step = 10;                     // NUMBER, CELLS
    std::function<void(Json)> set;
    std::function<void()> run, alt;                      // Enter; the screen's other action (Triangle)
    std::string run_hint, alt_hint;
    bool enabled = true;
    ImVec4 tone = ORANGE;                                // INFO's value, a grade's colour
    // ENTRY (the load list's rows): number, three lines, a picture.
    std::string number, lines[3], picture;
    float aspect = 16.f / 9, gray = 1;
    // KEY: an action's keys.
    std::string action;
    std::vector<std::string> keys;
    // DETAIL: what the box under the list shows.
    std::string detail_title;
    std::vector<std::string> detail;
    int danger = -1;                                     // the bestiary's threat (0..5)
};
struct Content {
    enum Style { ROWS, ENTRIES, DETAIL } style = ROWS;
    std::string header, empty;
    int preview = 0;      // above the rows: 1 a picture, 2 the controller, 3 the profile
    std::string picture;
    std::vector<Item> items;
};
struct Screen {
    std::string id, title;
    std::vector<std::pair<std::string, std::string>> cats;  // id, name
};

// ---------------------------------------------------------------- option rows from the launcher's settings
std::string opt(const char *k) { return upper(t((std::string("opt.") + k).c_str())); }
std::string ON() { return t("g.on"); }
std::string OFF() { return t("g.off"); }
Item setting(const char *key, Json value, std::function<void(Json)> set) {
    Item r;
    r.kind = Item::CHOICE;
    r.id = key;
    std::string path = std::string("rows.") + key;
    const Json &row = tj(path.c_str());
    r.label = upper(row[0].str().empty() ? t((std::string("g.") + key).c_str()) : row[0].str());
    r.help = row[1].str();
    r.current = value;
    r.set = std::move(set);
    return r;
}
Item toggle(const char *key, Json value, std::function<void(Json)> set, bool fallback = false) {
    Item r = setting(key, Json(value.is_null() ? fallback : value.truthy()), std::move(set));
    r.options = {{Json(false), OFF()}, {Json(true), ON()}};
    return r;
}
Item choice(const char *key, Json value, std::vector<std::pair<Json, std::string>> options, std::function<void(Json)> set) {
    Item r = setting(key, value, std::move(set));
    r.options = std::move(options);
    for (auto &o : r.options) o.second = upper(o.second);
    return r;
}
Item number(const char *key, Json value, int lo, int hi, int step, std::function<void(Json)> set, bool cells = false) {
    Item r = setting(key, value, std::move(set));
    r.kind = cells ? Item::CELLS : Item::NUMBER;
    r.lo = lo, r.hi = hi, r.step = step;
    return r;
}
Item info(const std::string &label, const std::string &value, ImVec4 tone = QUIET) {
    Item r;
    r.kind = Item::INFO;
    r.label = upper(label);
    r.value = value;
    r.tone = tone;
    return r;
}
Item action(const std::string &id, const std::string &label, const std::string &value, std::function<void()> run, const std::string &help = "") {
    Item r;
    r.kind = Item::ACTION;
    r.id = id;
    r.label = upper(label);
    r.value = upper(value);
    r.run = std::move(run);
    r.help = help;
    return r;
}
Item head(const std::string &label) {
    Item r;
    r.kind = Item::HEAD;
    r.label = upper(label);
    return r;
}
std::function<void(Json)> sv(const char *key) { return [key](Json v) { setV(key, v); more_count("settingsChanged"); if (!strcmp(key, "ui_language")) more_count("langChanged"); }; }
std::function<void(Json)> sg(const char *key) { return [key](Json v) { setG(key, v); more_count("settingsChanged"); }; }
void open_folder(const char *what) {
    Ipc::request("open", obj({{"what", Json(what)}}), [](const Json &r, const std::string &) { if (!r["ok"].truthy()) toast(t("n_openFailed")); });
}

// ---------------------------------------------------------------- the screens
const Json &art_list() { return ST["art"][ST["game"].str() == "p2" ? "p2" : "p1"]; }
std::string art_picture(const std::string &game, const std::string &id) { return ST["artDir"].str() + sep() + game + sep() + id + ".bmp"; }
std::string any_picture(unsigned seed) {
    const Json &a = art_list();
    if (!a.size()) return "";
    return art_picture(ST["game"].str() == "p2" ? "p2" : "p1", a[(size_t)(seed % a.size())].str());
}

std::vector<std::string> g_avatar_pics;  // the game's pictures a profile can take
int g_avatar_pick = 0;
std::string g_edit;                      // the name being typed
bool g_editing = false;
std::string g_avatar_file;
std::mutex g_avatar_lock;
void SDLCALL avatar_chosen(void *, const char *const *files, int) {
    if (files && files[0]) {
        std::lock_guard<std::mutex> g(g_avatar_lock);
        g_avatar_file = files[0];
    }
}

void more_settings(Content &c, const std::string &cat);
Content settings(const std::string &cat) {
    Content c;
    if (cat == "look" || cat == "comfort") { more_settings(c, cat); return c; }
    bool p1 = ST["game"].str() != "p2";
    if (cat == "graphics") {
        c.preview = 1;
        c.picture = any_picture(3);
        std::vector<std::pair<Json, std::string>> res;
        for (auto r : {"1280x720", "1600x900", "1920x1080", "2560x1440", "3200x1800", "3840x2160"}) {
            std::string s = r;
            size_t xp = s.find('x');
            res.push_back({Json(r), s.substr(0, xp) + " × " + s.substr(xp + 1)});
        }
        Item rr = choice("res", G("render_res"), res, sg("render_res"));
        rr.tag = t("tag");
        c.items.push_back(rr);
        if (p1) {
            std::vector<std::pair<Json, std::string>> f;
            for (int v : {30, 60, 90, 120, 144, 165, 240}) f.push_back({Json(v), std::to_string(v) + " FPS"});
            c.items.push_back(choice("fpsP1", G("fps"), f, sg("fps")));
            c.items.push_back(toggle("tendrils", G("tendril_fix"), sg("tendril_fix"), true));
        } else {
            Item f = choice("fpsP2", Json(G("fps60").truthy()), {{Json(false), "30 FPS"}, {Json(true), "60 FPS"}}, sg("fps60"));
            f.tag = t("tag");
            c.items.push_back(f);
        }
        c.items.push_back(toggle("fsr1", V("fsr1"), sv("fsr1")));
        c.items.push_back(toggle("rcas", V("rcas"), sv("rcas")));
        Item sharp = number("sharp", V("rcas_strength"), 0, 100, 10, sv("rcas_strength"), true);
        sharp.enabled = V("rcas").truthy();
        c.items.push_back(sharp);
        c.items.push_back(choice("aniso", V("anisotropy"), {{Json(0), opt("asGame")}, {Json(2), "2×"}, {Json(4), "4×"}, {Json(8), "8×"}, {Json(16), "16×"}}, sv("anisotropy")));
    } else if (cat == "display") {
        c.items.push_back(choice("display", V("display_mode"), {{Json("windowed"), opt("windowed")}, {Json("borderless"), opt("borderless")}, {Json("fullscreen"), opt("fullscreen")}}, sv("display_mode")));
        c.items.push_back(toggle("vsync", V("vsync"), sv("vsync")));
        c.items.push_back(toggle("fpsCounter", V("show_fps"), sv("show_fps")));
        if (p1) c.items.push_back(toggle("discord", V("discord"), sv("discord")));
        Item note = info(t("g.portMenu"), "INSERT · R3 + L2");
        note.help = t("inGameNote");
        c.items.push_back(note);
    } else if (cat == "mouse") {
        c.items.push_back(choice("prompts", V("prompts"), {{Json("auto"), opt("auto")}, {Json("keyboard"), opt("keyboard")}, {Json("gamepad"), "PlayStation"}, {Json("xbox"), "Xbox"}}, sv("prompts")));
        c.items.push_back(toggle("mouseLook", V("mouse_look"), sv("mouse_look")));
        Item sens = number("sens", V("mouse_sensitivity"), 10, 400, 10, sv("mouse_sensitivity"));
        sens.enabled = V("mouse_look").truthy();
        c.items.push_back(sens);
        c.items.push_back(toggle("menuMouse", V("menu_mouse"), sv("menu_mouse")));
    } else if (cat == "keys") {
        const Json &k = ST["controls"];
        for (size_t g = 0; g < k["groups"].size(); ++g) {
            const Json &grp = k["groups"][g];
            c.items.push_back(head(grp[ru() ? 2 : 1].str()));
            for (size_t i = 0; i < k["actions"].size(); ++i) {
                const Json &a = k["actions"][i];
                if (a["group"].str() != grp[0].str()) continue;
                Item r;
                r.kind = Item::KEY;
                r.id = "key-" + a["id"].str();
                r.action = a["id"].str();
                r.label = upper(a[ru() ? "ru" : "en"].str());
                for (int s = 0; s < k["slots"].integer(2); ++s) r.keys.push_back(a["keys"][s].str());
                r.help = t("keysLede") + " " + t("keysHint");
                r.run_hint = t("g.change");
                r.alt_hint = t("g.resetKeys");
                r.alt = [] { ask(t("g.resetKeysTitle"), t("g.resetKeysText"), "", t("g.reset"), [] { act("reset_keys"); }); };
                c.items.push_back(r);
            }
        }
        if (c.items.empty()) c.empty = t("g.noKeys");
    } else if (cat == "pad") {
        c.preview = 2;
        std::vector<std::pair<Json, std::string>> vib;
        for (int v : {0, 25, 50, 75, 100, 150, 200}) vib.push_back({Json(v), v ? std::to_string(v) + "%" : OFF()});
        c.items.push_back(choice("vib", V("vibration"), vib, sv("vibration")));
        c.items.push_back(choice("menuVib", V("menu_vibration"), {{Json(0), OFF()}, {Json(1), opt("presses")}, {Json(2), opt("all")}}, sv("menu_vibration")));
        c.items.push_back(toggle("actionVib", V("extra_vibration"), sv("extra_vibration")));
        c.items.push_back(toggle("lightbar", V("light_bar"), sv("light_bar")));
        c.items.push_back(toggle("haptics", V("haptics"), sv("haptics")));
        Item snd = choice("soundHaptics", V("haptics_sound"), {{Json(0), OFF()}, {Json(1), opt("low")}, {Json(2), opt("medium")}, {Json(3), opt("high")}}, sv("haptics_sound"));
        snd.enabled = V("haptics").truthy();
        c.items.push_back(snd);
    } else if (cat == "sound") {
        c.items.push_back(toggle("menuMusic", V("menu_music"), sv("menu_music"), true));
        std::vector<std::pair<Json, std::string>> tracks;
        const Json &list = LORE["tracks"];
        for (size_t i = 0; i < list.size(); ++i) tracks.push_back({list[i]["id"], track_title(&list[i])});
        std::string now = V("menu_track").str().empty() ? "front_end_surround" : V("menu_track").str();
        if (tracks.empty()) tracks.push_back({Json(now), track_title(nullptr)});
        Item tr = choice("menuTrack", Json(now), tracks, sv("menu_track"));
        tr.enabled = list.size() > 0;
        c.items.push_back(tr);
        c.items.push_back(number("volume", V("music_volume").is_null() ? Json(60) : V("music_volume"), 0, 100, 10, sv("music_volume"), true));
        c.items.push_back(choice("playlist", Json(playlist()), {{Json("once"), t("g.plOnce")}, {Json("loop"), t("g.plLoop")}, {Json("next"), t("g.plNext")}, {Json("shuffle"), t("g.plShuffle")}}, sv("playlist")));
        c.items.push_back(toggle("uiSounds", V("ui_sounds"), sv("ui_sounds"), true));
        more_settings(c, "sound");  // the menu sounds' volume, quiet hours, the sleep timer
    } else {  // launcher
        Json lang = V("ui_language").str().empty() ? Json("auto") : V("ui_language");
        c.items.push_back(choice("language", lang, {{Json("auto"), t("langAuto")}, {Json("en"), "English"}, {Json("ru"), "Русский"}}, sv("ui_language")));
        c.items.push_back(toggle("fullscreen", V("launcher_fullscreen"), sv("launcher_fullscreen"), true));
        c.items.push_back(toggle("minimize", V("minimize_on_play"), sv("minimize_on_play"), true));
        c.items.push_back(toggle("liveWallpaper", V("live_wallpaper"), sv("live_wallpaper"), true));
        c.items.push_back(toggle("splash", V("splash"), sv("splash"), true));
        more_settings(c, "launcher");
    }
    return c;
}

Content saves(const std::string &cat) {
    Content c;
    std::string game = ST["game"].str() == "p2" ? "p2" : "p1";
    auto backup = [] { act("backup"); };
    if (cat == "backups") {
        c.items.push_back(action("bk-now", t("backupNow"), t("g.do"), backup, t("savesLede")));
        c.items.push_back(action("bk-open", t("openFolder"), t("g.open"), [] { open_folder("saves"); }));
        const Json &bk = ST["backups"];
        if (bk.size()) c.items.push_back(head(t("backups")));
        for (size_t i = 0; i < bk.size(); ++i) {
            const Json &b = bk[i];
            std::string name = b["name"].str(), when = fmt_date((long long)b["time"].num());
            Item r = action("bk-" + name, clock_text((long long)b["time"].num()), count(b["slots"].integer(), "cells"), [name, when] {
                ask(t("restoreTitle"), t("restoreText", {{"when", when}}), "", t("restore"), [name] { act("restore_backup", obj({{"name", Json(name)}})); });
            });
            r.label = clock_text((long long)b["time"].num());
            r.run_hint = t("restore");
            r.help = t("restoreText", {{"when", when}});
            c.items.push_back(r);
        }
        if (!bk.size()) c.items.push_back(info(t("backups"), t("noBackups")));
        return c;
    }
    c.style = Content::ENTRIES;
    c.header = t("g.savesHeader", {{"game", game_name()}});
    c.empty = t("noSavesYet");
    const Json &list = ST["saves"][game];
    std::vector<size_t> order;
    for (size_t i = 0; i < list.size(); ++i) order.push_back(i);
    std::sort(order.begin(), order.end(), [&](size_t a, size_t b) { return list[a]["time"].num() > list[b]["time"].num(); });
    const Json &art = ST["art"][game];
    for (size_t n = 0; n < order.size(); ++n) {
        const Json &s = list[order[n]];
        Item r;
        r.kind = Item::ENTRY;
        r.id = "save-" + s["dir"].str();
        r.number = s["number"].is_null() ? s["slot"].str() : pad2(s["number"].integer());
        r.lines[0] = upper(s["title"].str());
        r.lines[1] = clock_text((long long)s["time"].num());
        std::string detail = s["detail"].str(), part, parts;
        for (size_t i = 0; i <= detail.size(); ++i) {
            if (i == detail.size() || detail[i] == '\n') {
                size_t a = part.find_first_not_of(" \t\r"), b = part.find_last_not_of(" \t\r");
                if (a != std::string::npos) parts += (parts.empty() ? "" : " · ") + part.substr(a, b - a + 1);
                part.clear();
            } else part += detail[i];
        }
        if (s["auto"].truthy()) parts = t("auto") + (parts.empty() ? "" : " · " + parts);
        r.lines[2] = upper(parts);
        std::string pic = game == "p1" ? s["mission"].str() : "";
        if (game == "p2" && art.size()) {
            unsigned h = 0;
            for (char ch : s["title"].str() + s["slot"].str()) h = h * 31 + (unsigned char)ch;
            pic = art[(size_t)(h % art.size())].str();
        }
        if (!pic.empty() && art.contains_string(pic)) r.picture = art_picture(game, pic);
        r.alt = backup;
        r.alt_hint = t("backupNow");
        c.items.push_back(r);
    }
    return c;
}

const Json &trophy_set() { return ST["trophies"][ST["game"].str() == "p2" ? "p2" : "p1"]; }
ImVec4 grade_tone(const std::string &g) {
    if (g == "P") return rgba(196, 214, 236);
    if (g == "G") return rgba(232, 186, 72);
    if (g == "S") return rgba(200, 204, 212);
    if (g == "B") return rgba(205, 127, 70);
    return QUIET;
}
Content trophies(const std::string &cat) {
    Content c;
    c.style = Content::ENTRIES;
    const Json &set = trophy_set();
    if (set.is_null() || !set["total"].integer()) { c.empty = t("noTrophies"); return c; }
    int total = set["total"].integer(), got = set["unlocked"].integer();
    c.header = t("g.trophyHeader", {{"n", std::to_string(got)}, {"total", std::to_string(total)}, {"pct", std::to_string(total ? got * 100 / total : 0)}});
    const std::string dir = ST["artDir"].str() + sep();
    const Json &list = set["trophies"];
    for (size_t n = 0; n < list.size(); ++n) {
        const Json &tr = list[n];
        bool unlocked = tr["time"].num() > 0, named = !tr["name"].str().empty(), secret = !unlocked && tr["hidden"].truthy();
        if ((cat == "got" && !unlocked) || (cat == "locked" && unlocked)) continue;
        bool in_ru = ru() && !tr["nameRu"].str().empty();
        std::string name = in_ru ? tr["nameRu"].str() : tr["name"].str();
        std::string detail = in_ru && !tr["detailRu"].str().empty() ? tr["detailRu"].str() : tr["detail"].str();
        Item r;
        r.kind = Item::ENTRY;
        r.id = "trophy-" + std::to_string(tr["id"].integer());
        r.number = pad2(tr["id"].integer());
        r.lines[0] = upper(secret ? t("trophyHidden") : named ? name : t("trophyN", {{"n", std::to_string(tr["id"].integer())}}));
        r.lines[1] = secret || !named ? "" : detail;
        std::string grade = tr["grade"].str();
        std::string gname = grade == "P" ? t("g.platinum") : grade == "G" ? t("g.gold") : grade == "S" ? t("g.silver") : t("g.bronze");
        r.lines[2] = upper(gname + " · " + (unlocked ? clock_text((long long)tr["time"].num()) : t("trophyLocked")));
        r.tone = grade_tone(grade);
        if (!tr["icon"].str().empty() && !secret) r.picture = dir + tr["icon"].str() + ".bmp";
        r.aspect = 1;
        r.gray = unlocked ? 0.f : 1.f;
        if (!set["named"].truthy()) {
            r.alt = [] { choose_folder("shadps4"); };
            r.alt_hint = t("g.shadps4");
        }
        c.items.push_back(r);
    }
    if (c.items.empty()) c.empty = cat == "got" ? t("g.noneGot") : t("g.allGot");
    return c;
}

// ---------------------------------------------------------------- the game's films
extern bool g_shot_wanted;
extern bool g_wall_next;
struct Film {
    std::string title;
    std::vector<std::string> lines;
    std::vector<std::pair<float, float>> times;  // each line's start and end (s); -1 where unknown
    bool subs = true;
    float end_at = -1;
} g_film;
// Where a film is: a loose file, or "<archive>|<offset>|<length>" inside one of p1/*.rcf (dumps that
// keep p1 in archives; launcher_lore.py finds them).
std::string film_source(const std::string &src) {
    if (src.empty()) return "";
    std::string file = src.substr(0, src.find('|'));
    return SDL_GetPathInfo(file.c_str(), nullptr) ? src : "";
}
std::string film_path(const std::string &video) {
    if (video.empty()) return "";
    if (!LORE["films"][video].str().empty()) return film_source(LORE["films"][video].str());
    std::string dir = ST["gameDir"].str();
    if (dir.empty()) return "";
    std::string p = dir + sep() + "p1" + sep() + "movies" + sep() + "woi" + sep() + video + ".bik";
    return SDL_GetPathInfo(p.c_str(), nullptr) ? p : "";
}
// An entry's film: Enter plays it (with its subtitles at their times).
void with_film(Item &r, const std::string &video, const Json &lines, const Json &times, const std::string &title) {
    std::string path = film_path(video);
    if (path.empty()) return;
    Film f;
    f.title = title;
    for (size_t k = 0; k < lines.size(); ++k) {
        f.lines.push_back(lines[k].str());
        const Json &tt = times[k];
        f.times.push_back({tt.size() == 2 && !tt[0].is_null() ? (float)tt[0].num() : -1.f, tt.size() == 2 && !tt[1].is_null() ? (float)tt[1].num() : -1.f});
    }
    std::string id = r.id;
    r.run = [path, f, id] {
        bool subs = g_film.subs;
        if (!video_open(path)) { toast(t("g.filmFailed"), "bad"); return; }
        g_film = f;
        g_film.subs = subs;
        void more_film_open(const std::string &, const std::string &);
        more_film_open(path, id);
    };
    r.run_hint = t("g.watch");
    r.value = "▶ " + r.value;
}

Content archive(const std::string &cat) {
    Content c;
    c.style = Content::DETAIL;
    if (!LORE["ready"].truthy() || (!LORE["days"].size() && !LORE["woi"].size())) {
        c.empty = ST["gameDir"].str().empty() ? t("archiveWait") : !LORE["ready"].truthy() ? t("archiveMaking") : t("archiveNone");
        return c;
    }
    // The game's own texts are in its language: a Russian dump has no English ones (its "english"
    // text bible slot holds the Russian text), so they stay Russian in the English launcher.
    if (!ru() && LORE["gameRu"].truthy()) c.items.push_back(head(t("g.gameLang")));
    if (cat == "chronicle") {
        const Json &days = LORE["days"];
        for (size_t i = 0; i < days.size(); ++i) {
            const Json &d = days[i];
            Item r;
            r.kind = Item::INFO;
            r.id = "day-" + std::to_string(i);
            r.label = d["chapter"].integer() == 0 ? upper(t("prologue")) : upper(t("dayN", {{"n", std::to_string(d["day"].integer())}}));
            r.value = d["infected"].is_null() ? "" : std::to_string(d["infected"].integer()) + "%";
            r.tone = ORANGE;
            r.detail_title = upper(d["title"].str());
            if (!d["detail"].str().empty()) r.detail.push_back(d["detail"].str());
            for (size_t k = 0; k < d["story"].size(); ++k) r.detail.push_back(d["story"][k].str());
            with_film(r, d["video"].str(), d["story"], d["storyTimes"], r.label + "  ·  " + r.detail_title);
            c.items.push_back(r);
        }
        const Json &eps = LORE["episodes"];
        if (eps.size()) c.items.push_back(head(t("missionsTitle")));
        for (size_t i = 0; i < eps.size(); ++i) {
            Item r;
            r.kind = Item::INFO;
            r.id = "ep-" + std::to_string(i);
            r.label = upper(t("episodeN", {{"n", std::to_string(eps[i]["episode"].integer())}}));
            r.value = std::to_string(eps[i]["missions"].size());
            r.detail_title = r.label;
            for (size_t k = 0; k < eps[i]["missions"].size(); ++k) r.detail.push_back(eps[i]["missions"][k]["name"].str());
            c.items.push_back(r);
        }
    } else if (cat == "woi") {
        const Json &nodes = LORE["woi"];
        for (size_t i = 0; i < nodes.size(); ++i) {
            const Json &n = nodes[i];
            Item r;
            r.kind = Item::INFO;
            char num[16];
            snprintf(num, sizeof num, "%03d", n["id"].integer());
            r.id = std::string("woi-") + num;
            r.label = upper(n["name"].str());
            r.value = num;
            r.detail_title = std::string("#") + num + "  " + r.label;
            for (size_t k = 0; k < n["memory"].size(); ++k) r.detail.push_back(n["memory"][k].str());
            if (r.detail.empty()) r.detail.push_back(t("woiNoMemory"));
            with_film(r, n["video"].str(), n["memory"], n["memoryTimes"], upper(t("g.c_woi")) + "  ·  " + r.detail_title);
            c.items.push_back(r);
        }
    } else if (cat == "powers") {
        const Json &list = LORE["powers"];
        std::string group;
        for (size_t i = 0; i < list.size(); ++i) {
            const Json &p = list[i];
            if (p["group"].str() != group) {
                group = p["group"].str();
                c.items.push_back(head(t((std::string("g.powers") + group).c_str())));
            }
            Item r;
            r.kind = Item::INFO;
            r.id = "power-" + p["id"].str();
            r.label = upper(p["name"].str());
            r.detail_title = r.label;
            if (!p["detail"].str().empty()) r.detail.push_back(p["detail"].str());
            if (!p["buttons"].str().empty()) r.detail.push_back(t("g.buttons") + ": " + p["buttons"].str());
            c.items.push_back(r);
        }
        if (c.items.empty()) c.empty = t("archiveWait");
    } else {
        const Json &list = LORE["bestiary"];
        for (size_t i = 0; i < list.size(); ++i) {
            const Json &b = list[i];
            Item r;
            r.kind = Item::INFO;
            r.id = "beast-" + b["id"].str();
            r.label = upper(ru() ? b["name"].str() : b["nameEn"].str());
            r.danger = b["danger"].integer();
            r.detail_title = r.label;
            std::string where = upper(ru() ? b["where"].str() : b["whereEn"].str());
            const Json &traits = b[ru() ? "traits" : "traitsEn"];
            for (size_t k = 0; k < traits.size(); ++k) where += "  ·  " + upper(traits[k].str());
            r.detail.push_back(where);
            r.detail.push_back(ru() ? b["note"].str() : b["noteEn"].str());
            std::string tactic = ru() ? b["tactic"].str() : b["tacticEn"].str();
            if (!tactic.empty()) r.detail.push_back(upper(ru() ? "Как бороться" : "How to fight it") + ": " + tactic);
            r.picture = art_picture("beasts", b["id"].str());
            c.items.push_back(r);
        }
    }
    return c;
}

Content music(const std::string &cat) {
    Content c;
    const Json &list = LORE["tracks"];
    std::string launcher = V("menu_track").str().empty() ? "front_end_surround" : V("menu_track").str();
    if (list.size()) {
        c.items.push_back(action("random-track", t("g.randomTrack"), "", [] { random_track(); }, t("g.randomTrackHelp")));
        c.items.back().run_hint = t("g.listen");
        c.items.push_back(choice("playlist", Json(playlist()), {{Json("once"), t("g.plOnce")}, {Json("loop"), t("g.plLoop")}, {Json("next"), t("g.plNext")}, {Json("shuffle"), t("g.plShuffle")}}, sv("playlist")));
        c.items.push_back(head(t("g.tracks")));
    }
    for (size_t i = 0; i < list.size(); ++i) {
        const Json &tr = list[i];
        if (tr["group"].str() != cat) continue;
        Item r;
        r.kind = Item::ACTION;
        std::string id = tr["id"].str();
        r.id = "track-" + id;
        r.label = track_title(&tr);
        r.value = id == launcher ? t("g.launcherMark") : "";
        r.run = [id] { play_track(id); };
        r.run_hint = id == g_player_id ? t("g.stop") : t("g.listen");
        r.alt = [id] { setV("menu_track", Json(id)); toast(t("g.trackSet")); };
        r.alt_hint = t("g.toLauncher");
        r.help = t("g.musicHelp");
        c.items.push_back(r);
    }
    if (c.items.size() <= 3) { c.items.clear(); c.empty = list.size() ? t("g.noTracks") : t("g.musicWait"); }
    return c;
}

long long total_played() {
    return (long long)(ST["profile"]["played"]["p1"].num(ST["playTime"]["p1"].num()) + ST["profile"]["played"]["p2"].num(ST["playTime"]["p2"].num()));
}
// The player's rank by the hours played: index, and how far to the next (0..1).
int rank(float *progress) {
    static const float hours[] = {0, 1, 5, 15, 40, 100};
    float h = total_played() / 3600.f;
    int r = 0;
    while (r < 5 && h >= hours[r + 1]) ++r;
    *progress = r == 5 ? 1.f : (h - hours[r]) / (hours[r + 1] - hours[r]);
    return r;
}
std::string dossier() {  // a Blacklight file number from the name
    unsigned h = 2166136261u;
    for (char ch : ST["profile"]["name"].str()) h = (h ^ (unsigned char)ch) * 16777619u;
    char b[16];
    snprintf(b, sizeof b, "BL-%04u", h % 10000);
    return b;
}
std::string days_ago(long long when) {
    if (when <= 0) return upper(t("never"));
    long long d = ((long long)time(nullptr) - when) / 86400;
    return upper(d <= 0 ? t("g.today") : d == 1 ? t("g.yesterday") : t("g.daysAgo", {{"n", std::to_string(d)}}));
}
std::string played(const char *game) {
    long long s = (long long)ST["profile"]["played"][game].num(ST["playTime"][game].num());
    return s > 0 ? upper(fmt_time(s)) : upper(t("never"));
}
Content profile(const std::string &) {
    Content c;
    c.preview = 3;
    const Json &p = ST["profile"];
    Item name = action("nick", t("g.nick"), p["name"].str().empty() ? t("g.noName") : p["name"].str(), [] {
        g_editing = true;
        g_edit = ST["profile"]["name"].str();
        SDL_StartTextInput(app_window());
    }, t("g.nickHelp"));
    name.value = p["name"].str().empty() ? upper(t("g.noName")) : p["name"].str();
    name.run_hint = t("g.change");
    c.items.push_back(name);
    c.items.push_back(action("avatar-file", t("g.avatar"), t("g.chooseFile"), [] {
        static const SDL_DialogFileFilter filters[] = {{"PNG, JPEG, BMP", "png;jpg;jpeg;bmp"}};
        SDL_ShowOpenFileDialog(avatar_chosen, nullptr, app_window(), filters, 1, nullptr, false);
    }, t("g.avatarHelp")));
    g_avatar_pics.clear();
    for (const char *game : {"p1", "p2"})
        for (size_t i = 0; i < ST["art"][game].size(); ++i) g_avatar_pics.push_back(std::string(game) + "/" + ST["art"][game][i].str() + ".bmp");
    if (!g_avatar_pics.empty()) {
        g_avatar_pick = (g_avatar_pick % (int)g_avatar_pics.size() + (int)g_avatar_pics.size()) % (int)g_avatar_pics.size();
        Item pick;
        pick.kind = Item::CHOICE;
        pick.id = "avatar-game";
        pick.label = upper(t("g.avatarGame"));
        for (size_t i = 0; i < g_avatar_pics.size(); ++i) pick.options.push_back({Json((int)i), std::to_string(i + 1) + " / " + std::to_string(g_avatar_pics.size())});
        pick.current = Json(g_avatar_pick);
        pick.set = [](Json v) { g_avatar_pick = v.integer(); };
        pick.run = [] { act("avatar", obj({{"picture", Json(g_avatar_pics[(size_t)g_avatar_pick])}})); s_ok(); };
        pick.run_hint = t("g.take");
        pick.help = t("g.avatarGameHelp");
        c.items.push_back(pick);
    }
    float prog;
    int rk = rank(&prog);
    Item rr = info(t("g.rank"), upper(t((std::string("g.rank") + std::to_string(rk)).c_str())), ORANGE);
    rr.help = t("g.rankHelp");
    c.items.push_back(rr);
    const Json &st = p["stats"];
    long long launches = st["p1"]["launches"].integer() + st["p2"]["launches"].integer();
    long long last = (long long)ImMax(st["p1"]["last"].num(), st["p2"]["last"].num());
    long long longest = (long long)ImMax(st["p1"]["longest"].num(), st["p2"]["longest"].num());
    c.items.push_back(info(t("g.launches"), std::to_string(launches), ORANGE));
    c.items.push_back(info(t("g.lastSession"), days_ago(last), ORANGE));
    c.items.push_back(info(t("g.longest"), longest > 0 ? upper(fmt_time(longest)) : "—", ORANGE));
    c.items.push_back(info(t("g.playedP1"), played("p1"), ORANGE));
    c.items.push_back(info(t("g.playedP2"), played("p2"), ORANGE));
    for (const char *game : {"p1", "p2"}) {
        const Json &tr = ST["trophies"][game];
        if (tr.is_null() || !tr["total"].integer()) continue;
        c.items.push_back(info(t(strcmp(game, "p1") ? "g.trophiesP2" : "g.trophiesP1"),
                               std::to_string(tr["unlocked"].integer()) + " / " + std::to_string(tr["total"].integer()), ORANGE));
    }
    void more_profile(Content &c);
    more_profile(c);
    return c;
}

Content extras(const std::string &cat) {
    Content c;
    if (cat == "mods") {
        // The port's own mod: the April 2008 build, part by part (scripts/proto_beta.py,
        // game/p1/console.cpp, post_process.frag). Each applies at the game's next start.
        c.items.push_back(head(ru() ? "Бета 2008" : "Beta 2008"));
        auto beta = [&c](const char *key, const char *ru_label, const char *en_label, const char *ru_help, const char *en_help) {
            Item r;
            r.kind = Item::CHOICE;
            r.id = key;
            r.label = upper(ru() ? ru_label : en_label);
            r.options = {{Json(false), OFF()}, {Json(true), ON()}};
            r.current = Json(V(key).truthy());
            r.help = ru() ? ru_help : en_help;
            r.set = sv(key);
            c.items.push_back(r);
        };
        beta("beta_hud", "Интерфейс 2008", "2008 HUD",
             "Интерфейс и Алекс из демо 2008 года: колючее кольцо мини-карты цвета тревоги, мини-карта крупнее и левее с одним диском маскировки, карта и значки как в 2008, чернильная мишень и красная полоса здоровья в колючей проволоке, колесо сил в дымном кольце с золотыми значками, принт 2008 года на куртке Алекса. Все меню игры — чёрно-белая плёнка с зерном и красным выбором, главное меню разложено вдоль колючей проволоки.",
             "The HUD and Alex of the 2008 demo: a thorny minimap ring in the alert's colour, the minimap bigger and further left with one disguise disc, the map and its icons as in 2008, an ink target and a red health bar bound in barbed wire, the power wheel a ring of smoke with gold icons, the 2008 print on Alex's jacket. All the game's menus are black and white film with grain and a red choice, the main menu laid out along barbed wire.");
        beta("beta_camera", "Камера 2008", "2008 camera",
             "Камера как в демо 2008 года: чуть сбоку из-за правого плеча, выше и дальше, а на бегу и в полёте отъезжает ещё.",
             "The camera as in the 2008 demo: a little to the side over the right shoulder, higher and farther, and farther still at speed.");
        beta("beta_look", "Картинка 2008", "2008 picture",
             "Пасмурный день как в демо 2008 года: небо белое, картинка светлее и чуть теплее, светлые места в лёгкой дымке; заражённые зоны без красной цветокоррекции игры.",
             "The overcast day of the 2008 demo: a white sky, the picture brighter and a little warmer, the highlights in a light haze; the infected zones without the game's red colour correction.");
        beta("beta_bloom", "Свечение 2008", "2008 glow",
             "Мягкое свечение вокруг неба, окон, огня и всего яркого, как в демо 2008 года. Только во время игры; работает и без «Картинки 2008».",
             "A soft glow round the sky, windows, fire and anything bright, as in the 2008 demo. In play only; works with or without the 2008 picture.");
        beta("beta_light", "Свет 2008 (проба)", "2008 light (trial)",
             "Освещение города переключается на второй дневной профиль самой игры: бледный, туманный и очень яркий день. Картинка при этом приглушается до ровного серого дня. Проба: в заражённых зонах свет остаётся своим.",
             "The city's light switched to the game's own second day profile: a pale, foggy and very bright day, with the picture taken down to a flat grey day for it. A trial: the infected zones keep their own light.");
        beta("beta_font", "Шрифт 2008", "2008 font",
             "Вместе с «Интерфейсом 2008»: все тексты игры (меню, задания, подсказки, субтитры) набраны широким жирным гротеском, как в демо 2008 года (Montserrat ExtraBold). Значки кнопок остаются прежними. Выключите, чтобы вернуть шрифты игры.",
             "With the 2008 HUD: all the game's texts (menus, objectives, hints, subtitles) are set in a wide, heavy grotesque, as in the 2008 demo (Montserrat ExtraBold). The button symbols stay. Switch this off for the game's own fonts.");
        beta("beta_menu_films", "Фильмы в главном меню", "Films in the main menu",
             "Вместе с «Интерфейсом 2008»: фоном главного меню идут фильмы Паутины интриг из вашей папки игры, каждый раз другой, без звука. Фильмы не копируются и не изменяются. Это кадры сюжета — спойлеры; выключите, если не хотите их видеть.",
             "With the 2008 HUD: the Web of Intrigue's films from your game folder play behind the main menu, another each time, without sound. No film is copied or changed. They are the story's own footage, with spoilers: switch this off to keep the game's own film.");
        // The port's second mod: the game as a remaster of it might look, part by part.
        c.items.push_back(head(ru() ? "Ремастер" : "Remaster"));
        beta("remaster_look", "Картинка ремастера", "Remaster picture",
             "Игра как она есть, но картинка сочнее: больше контраста, глубже чёрный, тени чуть холоднее, а свет теплее, цвета насыщеннее, мягкое свечение вокруг яркого, больше мелких деталей, углы кадра чуть темнее. Только во время игры. Пока включено, «Картинка 2008», «Свечение 2008» и «Свет 2008» не действуют.",
             "The game as it is with a fuller picture: more contrast, deeper blacks, cooler shadows and warmer lights, stronger colours, a soft glow round what is bright, more fine detail, slightly darker corners. In play only. While it is on, the 2008 picture, glow and light are not used.");
        // The port's third mod: the game as its earliest footage shows it.
        c.items.push_back(head(ru() ? "Альфа" : "Alpha"));
        beta("alpha_models", "Модели из альфы", "Alpha models",
             "Алекс, его когти и шипы из земли как в самой ранней записи игры: светлый свитер с капюшоном, бурые когти. Модели берутся из двух модов для PC-версии игры, в порт они не входят: распакуй их архивы в папку alpha-models в папке порта (или оставь распакованными рядом с папкой порта, в папках alphaalex и alphaclaws). При запуске порт сам переводит их в формат этой игры; файлы игры и модов не меняются. Если папок нет, остаются модели игры. С этими моделями принта 2008 года не видно: куртки нет.",
             "Alex, his claws and his ground spikes as the game's earliest footage has them: a pale hooded sweater, brown claws. The models come from two mods made for the PC version of the game, which are not part of the port: unpack their archives into the folder alpha-models in the port's folder (or leave them unpacked beside the port's folder, as alphaalex and alphaclaws). The port puts them in this game's form when it starts; the game's files and the mods' are not changed. Without the folders the game's own models stay. With these models the 2008 print is not seen: there is no jacket.");
        beta("alpha_zipped", "Свитер застёгнут", "Sweater zipped",
             "С моделями из альфы: свитер Алекса застёгнут на молнию. Выключено — расстёгнут.",
             "With the alpha models: Alex's sweater is zipped up. Off: it is open.");
        beta("alpha_hunters", "Охотники из альфы", "Alpha hunters",
             "С моделями из альфы: охотники как в ранних версиях игры (там их звали Brawler) — бурые, в костяных шипах, с костяной маской. Модель берётся из мода Alpha Brawler Mod (Hunter Face Rework) для PC-версии, в порт он не входит: распакуй его в папку alpha-models в папке порта (или оставь его папку рядом с папкой порта). При запуске порт берёт из его пакета только охотника и переводит в формат этой игры. Выключено или мода нет — охотники игры.",
             "With the alpha models: the hunters as the game's early versions had them (the Brawlers): brown, in spikes of bone, a mask of bone for a face. The model comes from the Alpha Brawler Mod (Hunter Face Rework) for the PC version, which is not part of the port: unpack it into the folder alpha-models in the port's folder (or leave its folder beside the port's). The port takes the hunter alone from its package and puts it in this game's form when it starts. Off, or without the mod: the game's hunters.");
        beta("alpha_picture", "Картинка альфы", "Alpha picture",
             "Золотой вечер, как в самой ранней записи игры: плёночная цветокоррекция поверх света самой игры. Время суток идёт, как в игре (день и ночь сменяются; см. «Смена дня и ночи» ниже), а цветокоррекция следует за часом: днём она сама делает вечер, вечером и ночью ложится тоньше и поднимает средние тона, чтобы картинка не проваливалась в черноту. Сама картинка снята с кадров записи, тон за тоном: янтарный свет на всём, тени коричневые, улицы янтарные, самое яркое и небо бледно-жёлтые, картинка светлее игры. Синяя машина, жёлтое такси, зелёная вывеска и кровь под этим светом всё ещё читаются своим цветом. Свечение мягкое. Заражённые зоны без красного тумана и красной цветокоррекции игры: бои там тоже в золотом свете, как на записи (слизь и ульи остаются красными). Только во время игры. Пока включено, картинки, свет и свечение «Беты 2008» не действуют; «Картинка ремастера» имеет приоритет над этой.",
             "The golden evening of the game's earliest footage: a film grade over the game's own light. The time of day runs as the game's does (day and night come and go; see Day and night below), and the grade follows the hour: by day it makes the evening by itself, in the evening and at night it is laid on thinner and raises the middle tones, so that the picture does not fall into black. The picture itself is measured from the footage's frames, tone by tone: an amber light over everything, brown shade, amber streets, the brightest parts and the sky a pale yellow, the picture lighter than the game's. A blue car, a yellow taxi, a green sign and blood still read as themselves under that light. The glow is soft. The infected zones without the game's red fog and red grade: the fights there are in golden light too, as in the footage (the goo and the hives stay red). In play only. While it is on, the 2008 picture, light and glow are not used; the remaster picture comes before this one.");
        beta("alpha_sunrays", "Солнечные лучи", "Sun shafts",
             "С «Картинкой альфы» свет от видимого в кадре неба пробивается между зданиями. Эффект зависит от глубины сцены.",
             "With Alpha picture, light streams through gaps between buildings from the visible sky. Uses scene depth.");
        beta("alpha_eye_adaptation", "Адаптация глаз", "Eye adaptation",
             "С «Картинкой альфы» яркость плавно меняется при переходе из тени на свет и обратно. Интерфейс сохраняет свою яркость.",
             "With Alpha picture, exposure adjusts gradually between sunny streets and shade. HUD brightness stays unchanged.");
        beta("alpha_gtao", V("alpha_rtao").truthy() ? "Запасной режим (GTAO)" : "Затенение окружения (GTAO)",
             V("alpha_rtao").truthy() ? "Fallback (GTAO)" : "Ambient occlusion (GTAO)",
             "Затенение по глубине кадра. Работает только при выключенном или недоступном RTAO.",
             "Screen-space occlusion. Only runs when RTAO is off or unavailable.");
        beta("alpha_ssgi", "Глобальное освещение (SSGI)", "Global illumination (SSGI)",
             "С «Картинкой альфы» свет отражается от видимых поверхностей и мягко окрашивает соседние объекты. Работает независимо от GTAO. Может снизить частоту кадров.",
             "With Alpha picture, light bounces from visible surfaces and tints nearby objects. Works independently of GTAO. May reduce frame rate.");
        beta("alpha_rt", "Трассировка света (RT)", "Ray-traced lighting",
             "С «Картинкой альфы» видеокарта прослеживает солнечные лучи и один отскок света от зданий и улиц, включая объекты за кадром. Используется упрощённая модель города. Требуется Vulkan Ray Query. Может снизить FPS.",
             "With Alpha picture, traces sunlight and one diffuse bounce against a simplified static city, including buildings outside the view. Requires Vulkan Ray Query. May reduce frame rate.");
        beta("alpha_rt_shadows", "Мягкие тени от солнца (RT)", "Ray-traced sun shadows",
             "С «Картинкой альфы» здания отбрасывают тени даже за границами кадра. Чем дальше здание от поверхности, тем мягче край тени. Тень Алекса следует за его позой. Для прохожих и машин остаются обычные тени. Работает отдельно от трассировки света. Требуется Vulkan Ray Query.",
             "With Alpha picture, static buildings cast soft shadows even from outside the view. Distant blockers produce softer edges. Alex casts a shadow from his animated mesh. Pedestrians and cars keep their original shadows. Independent of RT lighting. Requires Vulkan Ray Query.");
        beta("alpha_rtao", "Затенение окружения (RTAO)", "Ray-traced ambient occlusion (RTAO)",
             "С «Картинкой альфы» соседние стены и здания затеняют дворы и углы даже ночью. Используется упрощённая модель города. Автоматически заменяет GTAO. Требуется Vulkan Ray Query.",
             "With Alpha picture, nearby walls and buildings shade courtyards and corners even at night. Uses a simplified city mesh. Automatically replaces GTAO. Requires Vulkan Ray Query.");
        beta("alpha_clouds", "Объёмные облака", "Volumetric clouds",
             "С «Картинкой альфы» над городом плывут облака с подсвеченными краями и затенённым основанием. Нагрузка выше, когда в кадре много неба.",
             "With Alpha picture, drifting clouds have sunlit edges and shaded bases. Costs more when the sky fills the screen.");
        beta("alpha_fog", "Объёмный туман", "Volumetric fog",
             "С «Картинкой альфы» между зданиями появляется лёгкий туман. У земли он плотнее, над крышами рассеивается.",
             "With Alpha picture, mist gathers between buildings, thickens near street level and thins above the rooftops.");
        beta("alpha_cloud_shadows", "Тени от облаков", "Cloud shadows",
             "С «Картинкой альфы» по улицам и крышам проходят мягкие тени. Днём они заметнее. Можно оставить их и при выключенной отрисовке облаков.",
             "With Alpha picture, soft shadows drift across streets and rooftops in daylight. Works even if visible clouds are off.");
        beta("alpha_detail_distance", "Дальность детализации", "Detail distance",
             "С «Картинкой альфы» объекты с геометрическими LOD дольше сохраняют подробные модели. Границы загрузки кварталов остаются прежними.",
             "With Alpha picture, objects with geometry LOD keep detailed models farther away. City streaming boundaries stay unchanged.");
        beta("alpha_shadow_distance", "Дальность солнечных теней", "Sun shadow distance",
             "С «Картинкой альфы» дальние каскады охватывают больше улиц. Ближние тени сохраняют чёткость. Вдали тени могут стать мягче.",
             "With Alpha picture, distant cascades cover more streets. Nearby shadows keep their detail. Far shadows may be softer.");
        beta("alpha_shadow_4k", "Карта теней 4096", "4096 shadow map",
             "С «Картинкой альфы» разрешение карты солнечных теней повышается с 2048 до 4096. Сглаживает ступеньки вдали. Требует 64 МБ дополнительной памяти и может снизить FPS.",
             "With Alpha picture, doubles the sun shadow map resolution from 2048 to 4096 to reduce stair-stepping at distance. Needs 64 MB more memory and may lower frame rate.");
        beta("alpha_daynight", "Смена дня и ночи", "Day and night",
             "Вместе с «Картинкой альфы»: часы игры идут сами, как в оригинале, — день, вечер и ночь сменяются (полные сутки примерно за 40 минут). Выключено — мод держит 16:00: тёплое высокое солнце, улицы освещены, тени стоят на месте. Вечером и ночью свет игры на Таймс-сквер слабый: асфальт в тени почти чёрный, а светлые пятна на нём остаются яркими — так светит сама игра.",
             "With the alpha picture: the game's clock runs by itself, as in the original: day, evening and night come and go (a whole day in about 40 minutes). Off: the mod keeps 16:00, a warm high sun, lit streets, shadows that stand still. In the evening and at night the game's light in Times Square is weak: the asphalt in the shade is near black and the pale spots on it stay bright; that is the game's own light.");
        beta("alpha_interface", "Интерфейс альфы", "Alpha HUD",
             "Интерфейс как в самой ранней записи. В левом нижнем углу карта: белая сетка улиц на тёмном, вокруг — светлая звезда с четырьмя лучами. Карта показывает больше города, чем обычная, и отдаляется на бегу. Полоса здоровья остаётся, но в том же стиле: маленькая звезда с головой Алекса, тёмная плашка между двумя светлыми линиями, белое заполнение. Диски маскировки и тревоги убраны: звезда вокруг карты желтеет и краснеет вместе с тревогой. Колесо способностей и быстрый выбор (1–4) — на таких же плашках-звёздах: тёмная плашка со светлым краем, фигура способности светлая; та, на которую наведено, — на большой белой плашке, активная — с золотым краем. Подсказки заданий — на тёмной плашке между двумя светлыми линиями внизу экрана, справа от карты; текст слева: заголовок белый, строка под ним цвета кости, оба держатся до конца и уходят вместе с плашкой. Остальное на экране во время игры (таймер, счётчики, очки эволюции, подсказки, прицел, всплывающие окна) — в тех же цветах: красное и кремовое стали светлой костью и белым, красные подложки — тёмными. Главное меню — новое: логотип и список слева (выбранная строка — тёмная плашка между двумя светлыми линиями, плавно переезжает к строке), справа весь Манхэттен тонкими улицами: по острову расползается вирус (золотом) и армия (сталью), пятна растут, держатся и гаснут, сверху вниз проходит светлая полоса сканера, на карте метки событий и целей. От выбранной строки к своему месту на острове прочерчивается линия, и там на точке смыкается прицел. При входе в меню остров появляется: сходятся уголки рамки, сверху вниз проходит яркий скан, за ним проявляются улицы, метки выскакивают по очереди, когда скан их проходит, потом проступают пятна заражения. Список паузы — в стиле колеса способностей: каждая кнопка на тёмной плашке со светлым краем, выбранная — на белой плашке с тёмным названием. Улучшения в паузе — на таких же плашках: купленное золотом, выбранная строка белая, заголовок раздела — тёмная плашка между двумя светлыми линиями. Списки событий и статистики — на тех же плашках. Окна рядом со списками (очки эволюции, название события и его карта, окна большой карты) — между двумя светлыми линиями вместо рамок игры. Большая карта — в стиле миникарты: серые улицы со светлой кромкой на тёмном, зоны заражённых и военных — приглушённой золотой и стальной плёнкой, названия районов белые с тёмной обводкой. Меню игры (главное, настройки, пауза, карта, Паутина интриг) — в тех же цветах: красное становится светлой костью, выбранная строка белой, тусклое — вечерним золотом; на обеих картах события отмечены тёмными значками, цели — ромбами. У противников на миникарте один или два красных шеврона, у вертолёта и ударной группы свои знаки. С «Интерфейсом 2008» меню остаются его плёнкой.",
             "The HUD of the earliest footage. In the bottom left corner the map: a white grid of streets on dark, in a pale star of four arms. The map shows more of the city than the game's and pulls back as Alex runs. The health bar stays, in the same hand: a small star with Alex's head, a dark plate between two pale lines, a white fill. The disguise and alert discs are gone: the star round the map goes yellow and red with the alert. The power wheel and the quick select (1 to 4) are on plates of the same kind: a dark plate with a pale edge, the power's figure pale; the one pointed at lies on a larger white plate, the one in use has a gold edge. The objectives come on a dark plate between two pale lines at the bottom of the screen, beside the map, set from the left: the title white, the line under it pale bone; both stay to the end and go with the plate. The rest of the screen in play (the timer, the meters, the evolution points, the hints, the target, the popups) is in the same colours: what was red and cream is pale bone and white, the red panels dark. The main menu is a new one: the logo and the list on the left (the chosen row a dark plate between two pale lines that glides to it), on the right the whole of Manhattan in fine streets: the virus spreading over the island in gold and the army in steel, the spots growing, staying and fading, a pale scan going down, the marks of events and objectives. From the chosen row a line draws itself out to its place on the island, where a sight closes on it. As the menu comes in, so does the island: the brackets close in, a bright scan goes down with the streets coming up behind it, the marks popping up as it reaches them, then the virus fading in. The pause list is in the hand of the power wheel: every button on a dark plate with a pale edge, the chosen one on a white plate with its name dark. The upgrades in the pause are on the same plates: a bought one's name gold, the chosen row white, a section's header a dark plate between two pale lines. The events' and the statistics' lists are on the same plates. The windows beside the lists (the evolution points, an event's name and its map, the large map's windows) lie between two pale lines for the game's outlines. The large map is in the minimap's hand: grey streets with a pale edge on dark, the infected's and the military's ground a dull gold and a steel film, the districts' names white with a dark rim. The game's menus (main, options, pause, map, Web of Intrigue) are in the same colours: their red is pale bone, the chosen row white, what is dim the evening's gold; events on both maps use dark badges and objectives use diamonds. Enemies on the minimap have one or two red chevrons. Helicopters and strike teams have their own symbols. With the 2008 HUD the menus stay its film.");
        beta("alpha_font", "Шрифт альфы", "Alpha font",
             "Вместе с «Интерфейсом альфы»: все тексты игры (меню, задания, подсказки, субтитры) набраны узким жирным гротеском, как подсказки заданий в самой ранней записи (Roboto Condensed Bold). Значки кнопок остаются прежними. Выключите, чтобы вернуть шрифты игры. Если включён и «Шрифт 2008», действует этот.",
             "With the alpha HUD: all the game's texts (menus, objectives, hints, subtitles) are set in a narrow, heavy grotesque, as the objectives in the earliest footage (Roboto Condensed Bold). The button symbols stay. Switch this off for the game's own fonts. With the 2008 font on as well, this one is used.");
        beta("alpha_camera", "Камера альфы", "Alpha camera",
             "Камера как в самой ранней записи: дальше от Алекса (он занимает около трети высоты кадра, а не половину), ровно за его спиной, шире (угол обзора 90° вместо 80°) и чуть выше — без движения мыши или стика камера возвращается к взгляду сверху на 17° вместо 12°. На бегу и в полёте игра отодвигает камеру сама, как обычно. Если включена и «Камера 2008», действует эта.",
             "The camera of the earliest footage: farther from Alex (he stands about a third of the picture's height, not half), straight behind him, wider (90 degrees across for 80) and a little higher: left alone, the camera comes back to a view from 17 degrees above for 12. Running and in the air the game moves the camera back by itself, as it does. With the 2008 camera on as well, this one is used.");
        // HD textures: the city's colour textures redrawn by a neural network (scripts/proto_hd.py).
        c.items.push_back(head(ru() ? "HD-текстуры" : "HD textures"));
        beta("hd_textures", "HD-текстуры города", "HD city textures",
             "Текстуры города — стены, окна, асфальт, вывески, пропсы — перерисованы нейросетью Real-ESRGAN в 4 раза крупнее, на вашей видеокарте, из ваших же файлов игры. Нейросеть в порт не входит: при первом запуске с этим переключателем порт скачивает её официальный выпуск (около 45 МБ) и рисует текстуры (минута-другая, один раз; потом всё берётся из кэша). Карты нормалей и бликов остаются игровыми. Игре выделяется на 1 ГБ больше видеопамяти. Папка игры не меняется. Экспериментально: если игра не запустится или вылетит, выключите и пришлите last_run.log.",
             "The city's textures (walls, windows, asphalt, signs, props) redrawn by the Real-ESRGAN neural network at four times their size, on your graphics card, from your own game files. The network is not part of the port: the first start with this on downloads its official release (about 45 MB) and draws the textures (a minute or two, once; then they come from the cache). Normal and specular maps stay the game's. The game gets 1 GB more video memory. The game folder is not changed. Experimental: if the game does not start or crashes, switch it off and send last_run.log.");
        beta("hd_scale_2x", "Только 2x", "2x only",
             "С HD-текстурами: текстуры в 2 раза крупнее вместо 4 (нейросеть рисует в 4 раза, картинка уменьшается до 2). Меньше памяти, мягче картинка.",
             "With HD textures: twice the size instead of four times (the network draws at four times, the picture is taken down to two). Less memory, a softer picture.");
        c.items.push_back(head(t("shaderMods")));
        const Json &mods = ST["mods"];
        for (size_t i = 0; i < mods["named"].size(); ++i) {
            const Json &m = mods["named"][i];
            std::string name = m["name"].str();
            bool on = m["enabled"].truthy();
            Item r;
            r.kind = Item::CHOICE;
            r.id = "mod-" + name;
            r.label = upper(name);
            r.options = {{Json(false), OFF()}, {Json(true), ON()}};
            r.current = Json(on);
            r.help = "mods/" + name + " · " + count(m["files"].integer(), "files") + ". " + (m["kind"].str() == "files" ? t("g.fileModHelp") : t("modsLede"));
            r.set = [name](Json v) {
                bool en = v.truthy();
                act("mod", obj({{"name", Json(name)}, {"enabled", Json(en)}}), [name, en](const Json &) { toast(t(en ? "modOn" : "modOff", {{"name", name}})); });
            };
            c.items.push_back(r);
        }
        if (!mods["named"].size()) c.items.push_back(info(t("shaderMods"), upper(t("noMods"))));
        if (mods["loose"].integer()) c.items.push_back(info(t("g.looseShaders"), std::to_string(mods["loose"].integer())));
        Item open = action("mods-open", t("openMods"), t("g.open"), [] { open_folder("mods"); }, t("modsNote"));
        c.items.push_back(open);
        c.items.push_back(info(t("luaScripts"), upper(t("in12"))));
        c.items.back().help = t("luaNote");
    } else if (cat == "updates") {
        c.style = Content::DETAIL;
        const Json &up = ST["update"];
        int beta = ST["beta"].integer();
        Item u;
        u.kind = Item::ACTION;
        u.id = "update";
        auto check = [] {
            Json st = ST;
            st.set("update", Json());
            ST = st;
            Ipc::request("check_update", Json::object(), [](const Json &r, const std::string &) {
                Json s = ST;
                s.set("update", r["update"]);
                ST = s;
            });
        };
        u.run = check;
        u.run_hint = t("checkUpdates");
        if (up.is_null()) u.label = upper(t("updChecking"));
        else if (!up["ok"].truthy()) { u.label = upper(t("updFail")); u.detail.push_back(t("updFailText")); }
        else if (up["newer"].truthy()) {
            u.label = upper(t("updNewer", {{"v", up["latest"].str()}}));
            u.detail.push_back(t("updNewerText"));
            std::string url = up["url"].str();
            u.run = [url] { act("url", obj({{"url", Json(url)}})); };
            u.run_hint = t("download");
        } else {
            u.label = upper(beta ? t("updTest", {{"v", ST["version"].str() + " · b" + std::to_string(beta)}}) : t("updLatest"));
            u.detail.push_back(t("updLatestText", {{"v", up["latest"].str().empty() ? "—" : up["latest"].str()}}));
        }
        u.detail_title = u.label;
        c.items.push_back(u);
        const Json &rel = tj("releases");
        if (rel.size()) c.items.push_back(head(t("navNewsTitle")));
        for (size_t i = 0; i < rel.size(); ++i) {
            const Json &r = rel[i];
            Item it;
            it.kind = Item::INFO;
            it.id = "release-" + r[0].str();
            it.label = upper(r[0].str());
            it.value = r[1].str().empty() ? (beta ? "b" + std::to_string(beta) : "") : upper(r[1].str());
            it.detail_title = it.label;
            for (size_t k = 0; k < r[2].size(); ++k) it.detail.push_back("<b>" + upper(r[2][k][1].str()) + "</b>  " + r[2][k][2].str());
            c.items.push_back(it);
        }
    } else {  // the game folder
        std::string path = ST["gameDir"].str();
        Item f = action("folder", t("gameFolder"), path.empty() ? t("notSelected") : path, [] { choose_folder("set_folder"); }, t("folderLede"));
        f.value = path.empty() ? upper(t("notSelected")) : path;
        f.run_hint = t("change");
        c.items.push_back(f);
        const Json &checks = ST["checks"];
        for (size_t i = 0; i < checks.size(); ++i) {
            std::string state = checks[i][1].str();
            c.items.push_back(info(checks[i][0].str(), checks[i][2].str(), state == "bad" ? RED : state == "warn" ? MARKER : QUIET));
        }
        bool busy = !ST["launch"]["busy"].str().empty();
        Item prep = action("prepare", t("prepare"), busy && ST["launch"]["busy"].str() == "prepare" ? t("preparing") : t("g.do"), [] { act("prepare"); });
        prep.enabled = ST["ready"].truthy() && !busy;
        c.items.push_back(prep);
        if (ST["restorable"].truthy())
            c.items.push_back(action("restore", t("restoreOriginals"), t("g.do"), [] { ask(t("restoreOrigTitle"), t("restoreOrigText"), "", "", [] { act("restore_originals"); }); }));
        c.items.push_back(action("clean", t("clean"), t("g.do"), [] {
            Ipc::request("clean_preview", Json::object(), [](const Json &p, const std::string &err) {
                if (!err.empty()) return;
                int n = (int)p["files"].size();
                if (!n) { toast(t("cleanNothing")); return; }
                std::string list;
                for (int i = 0; i < n; ++i) list += (i ? "\n" : "") + p["files"][i].str();
                ask(t("cleanTitle"), t("cleanText", {{"n", std::to_string(n)}, {"files", plural(n, "files")}, {"mb", std::to_string(p["mb"].integer())}}), list, "", [] { act("clean"); });
            });
        }));
        c.items.push_back(action("log", t("openLog"), t("g.open"), [] { open_folder("log"); }));
    }
    return c;
}

float g_glitch_t0 = -10;
void proto_help();
// ---------------------------------------------------------------- where the player is
std::string g_screen = "splash", g_title_text;
float g_screen_t0 = -10, g_title_t0 = -10, g_splash_t0 = -1;
int g_main = 0, g_key_slot = 0;
std::map<std::string, int> g_cat, g_row;
std::map<std::string, float> g_scroll, g_dscroll;

std::vector<Screen> screens() {
    std::vector<Screen> s;
    auto cat = [](const char *id) { return std::make_pair(std::string(id), upper(t((std::string("g.c_") + id).c_str()))); };
    auto own = [](const char *id, const char *r, const char *e) { return std::make_pair(std::string(id), upper(ru() ? r : e)); };
    // The game's own (picture, screen, sound), then the controls, then the launcher's.
    s.push_back({"settings", upper(t("g.settings")), {cat("graphics"), cat("display"), cat("sound"), cat("mouse"), cat("keys"), cat("pad"),
                                                      own("look", "Оформление", "Looks"), own("comfort", "Удобство", "Comfort"), cat("launcher")}});
    s.push_back({"saves", upper(t("g.saves")), {cat("cells"), cat("backups")}});
    s.push_back({"trophies", upper(t("g.trophies")), {cat("all"), cat("got"), cat("locked")}});
    s.push_back({"archive", upper(t("g.archive")), {cat("chronicle"), cat("woi"), cat("bestiary"), cat("powers"), own("marks", "Закладки", "Bookmarks"), own("recent", "Недавнее", "Recent")}});
    Screen m{"music", upper(t("g.music")), {}};
    for (const char *g : {"menu", "ambient", "combat", "suspense", "story"}) {
        bool has = false;
        for (size_t i = 0; i < LORE["tracks"].size() && !has; ++i) has = LORE["tracks"][i]["group"].str() == g;
        if (has || !strcmp(g, "menu")) m.cats.push_back(cat(g));
    }
    if (LORE["tracks"].size())
        for (auto c : {own("fav", "Любимые", "Starred"), own("top", "Частые", "Most played"), own("history", "История", "History"), own("week", "Трек недели", "Of the week")}) m.cats.push_back(c);
    s.push_back(m);
    s.push_back({"profile", upper(t("g.profile")), {cat("profile")}});
    s.push_back({"extras", upper(t("g.extras")), {cat("folder"), cat("updates"), cat("mods")}});
    s.push_back({"lab", upper(ru() ? "Лаборатория" : "Laboratory"), {own("stats", "Статистика", "Statistics"), own("feats", "Достижения", "Achievements"), own("journal", "Дневник", "Journal"),
                                                                     own("arcade", "Аркада", "Arcade"), own("fun", "Развлечения", "Fun"), own("tools", "Инструменты", "Tools"), own("about", "О порте", "About")}});
    return s;
}
Screen screen_of(const std::string &id) {
    for (auto &s : screens())
        if (s.id == id) return s;
    return {};
}
Content lab(const std::string &cat);
Content more_music(const std::string &cat);
Content more_archive(const std::string &cat);
void more_decorate(const std::string &screen, const std::string &cat, Content &c);
Content build_(const std::string &screen, const std::string &cat) {
    if (screen == "settings") return settings(cat);
    if (screen == "saves") return saves(cat);
    if (screen == "trophies") return trophies(cat);
    if (screen == "archive") return cat == "marks" || cat == "recent" ? more_archive(cat) : archive(cat);
    if (screen == "music") return cat == "fav" || cat == "top" || cat == "history" || cat == "week" ? more_music(cat) : music(cat);
    if (screen == "profile") return profile(cat);
    if (screen == "lab") return lab(cat);
    return extras(cat);
}
Content build(const std::string &screen, const std::string &cat) {
    Content c = build_(screen, cat);
    more_decorate(screen, cat, c);
    return c;
}

void enter(const std::string &screen) {
    if (screen == g_screen) return;
    g_screen = screen;
    g_screen_t0 = g_time;
    if (more_on("noAnim", false) || more_on("reduceMotion", false)) g_screen_t0 = g_time - 10;
    g_capture.on = false;
    if (g_editing) { g_editing = false; SDL_StopTextInput(app_window()); }
}

// ---------------------------------------------------------------- the frame: glow, lines, rail
void video(ImRect r, float strength) {
    // The game's ambient film behind its menus: the Web of Intrigue's own films (live wallpaper),
    // red, soft, under scan lines, one after another; without them, pictures, slowly closer,
    // another every 12 seconds.
    const Json &list = art_list();
    bool live = V("live_wallpaper").is_null() || V("live_wallpaper").truthy();
    std::string mode = more_str("wallMode", "films");
    if (mode == "dark") return;
    strength *= 1 - more_int("wallDim", 0) / 100.f;
    float every = (float)more_int("wallEvery", 12);
    if (more_on("parallax", false) && !more_on("reduceMotion", false)) {  // the wallpaper shifts a little after the mouse
        ImVec2 m = ImGui::GetIO().MousePos;
        float dx = (m.x / ImMax(1.f, W_) - 0.5f) * -X(0.02f), dy = (m.y / ImMax(1.f, H_) - 0.5f) * -Y(0.02f);
        r.Min.x += dx, r.Max.x += dx, r.Min.y += dy, r.Max.y += dy;
    }
    static int idx = 0;
    static float t0 = 0, film_t0 = -10;
    static bool film_on = false;
    auto soft = [&](SDL_Texture *tex, float aspect, float a, float zoom) {
        float A = r.GetWidth() / r.GetHeight();
        float uw = (aspect > A ? A / aspect : 1) / zoom, uh = (aspect > A ? 1 : aspect / A) / zoom;
        ImVec2 uv0(0.5f - uw / 2, 0.45f - uh / 2), uv1(0.5f + uw / 2, 0.45f + uh / 2);
        // Soft, as the film behind the game's menus: the picture a few times, a little apart.
        const float ox[] = {0, 1, -1, 0, 0, 0.7f, -0.7f}, oy[] = {0, 0, 0, 1, -1, 0.7f, -0.7f};
        float d = r.GetWidth() * 0.006f;
        DL->PushClipRect(r.Min, r.Max, true);
        for (int i = 0; i < 7; ++i)
            DL->AddImage((ImTextureID)(intptr_t)tex, ImVec2(r.Min.x + ox[i] * d, r.Min.y + oy[i] * d), ImVec2(r.Max.x + ox[i] * d, r.Max.y + oy[i] * d), uv0, uv1,
                         col(rgba(255, 26, 22), a / (i ? 5.f : 2.5f)));
        DL->PopClipRect();
    };
    // The films: the targets' memories and the chapters'.
    static std::vector<std::string> films;
    static size_t films_for = (size_t)-1;
    size_t films_now = LORE["woi"].size() + LORE["days"].size() * 1000 + LORE["wallFilms"].size() * 1000000 + (ST["gameDir"].str().size() << 24);
    if (films_for != films_now) {
        films_for = films_now;
        films.clear();
        for (const char *k : {"woi", "days"})
            for (size_t i = 0; i < LORE[k].size(); ++i)
                if (!LORE[k][i]["video"].str().empty()) films.push_back(film_path(LORE[k][i]["video"].str()));
        // Films without subtitles (or not matched with theirs in an archive) play on the wallpaper too.
        for (size_t i = 0; i < LORE["wallFilms"].size(); ++i) {
            std::string src = film_source(LORE["wallFilms"][i].str());
            if (!src.empty() && std::find(films.begin(), films.end(), src) == films.end()) films.push_back(src);
        }
        films.erase(std::remove(films.begin(), films.end(), std::string()), films.end());
    }
    if (live && mode == "films" && !films.empty() && !ST["launch"]["running"].truthy()) {
        if (g_wall_next) { g_wall_next = false; film_on = false; }
        if (!film_on || !wall_film_tick()) {
            film_on = false;
            for (int tries = 0; tries < 3 && !film_on; ++tries) {
                std::string path = films[(size_t)(rand() % films.size())];
                film_on = !path.empty() && wall_film_open(path);
            }
            film_t0 = g_time;
        }
        int fw, fh;
        if (SDL_Texture *tex = film_on ? wall_film_texture(&fw, &fh) : nullptr) {
            float fade = ImClamp((g_time - film_t0) / 1.5f, 0.f, 1.f);
            soft(tex, fh > 0 ? (float)fw / fh : 2.22f, 0.36f * strength * fade, 1.0f);
            goto edges;
        }
    } else if (film_on) {
        wall_film_close();
        film_on = false;
    }
    if (live && (g_time - t0 > every || g_wall_next)) { t0 = g_time; idx++; }
    if (list.size()) {
        float fade = live ? ImClamp((g_time - t0) / 1.5f, 0.f, 1.f) * ImClamp((every - (g_time - t0)) / 1.5f, 0.f, 1.f) : 1.f;
        Picture *p = picture(art_picture(ST["game"].str() == "p2" ? "p2" : "p1", list[(size_t)(idx % list.size())].str()));
        if (p && p->gray) soft(p->gray, (float)p->w / p->h, 0.26f * strength * fade, 1.08f + 0.04f * (live ? (g_time - t0) / every : 0));
    }
    g_wall_next = false;
edges:
    // The edges fading into black.
    float e = r.GetWidth() * 0.3f;
    ImU32 k = col(rgba(1, 0, 1)), z = col(rgba(1, 0, 1), 0);
    DL->AddRectFilledMultiColor(r.Min, ImVec2(r.Min.x + e, r.Max.y), k, z, z, k);
    DL->AddRectFilledMultiColor(ImVec2(r.Max.x - e, r.Min.y), r.Max, z, k, k, z);
    float v = r.GetHeight() * 0.25f;
    DL->AddRectFilledMultiColor(r.Min, ImVec2(r.Max.x, r.Min.y + v), k, k, z, z);
    DL->AddRectFilledMultiColor(ImVec2(r.Min.x, r.Max.y - v), r.Max, z, z, k, k);
}

void chrome(bool panel, float content_a, bool lines = true) {
    DL->AddRectFilled(ImVec2(0, 0), ImVec2(W_, H_), col(rgba(1, 0, 1)));
    void hundred_skyline();
    if (!panel) { video(ImRect(ImVec2(X(0.24f), Y(0.08f)), ImVec2(X(0.76f), Y(0.90f))), 1.f); if (g_screen == "main") hundred_skyline(); }
    else if (!more_on("contrast", false)) {  // a dull red haze behind the options
        DL->AddRectFilledMultiColor(ImVec2(X(0.31f), Y(0.45f)), ImVec2(X(0.80f), Y(0.89f)), col(rgba(60, 0, 0), 0), col(rgba(60, 0, 0), 0),
                                    col(rgba(90, 4, 6), 0.47f), col(rgba(90, 4, 6), 0.47f));
    }
    // The red glow (the game's protostart pictures, added up), breathing.
    float breathe = 0.82f + 0.18f * sinf(g_time * 0.7f);
    bool red_theme();
    bool contrast = more_on("contrast", false);
    Tex *g1 = red_theme() && !contrast ? fe("glow1", true) : nullptr, *g2 = fe("glow2", true), *g3 = fe("glow3", true);
    if (contrast) {
    } else if (g1) {
        image(g1, ImRect(ImVec2(X(0.02f), Y(0.05f)), ImVec2(X(0.36f), Y(0.95f))), ImVec4(1, 1, 1, 0.85f * breathe));
        if (g2) image(g2, ImRect(ImVec2(X(0.30f), Y(0.12f)), ImVec2(X(0.66f), Y(0.90f))), ImVec4(1, 1, 1, 0.40f * (1.6f - breathe)));
        if (g3) image(g3, ImRect(ImVec2(X(0.70f), Y(0.08f)), ImVec2(X(1.02f), Y(0.92f))), ImVec4(1, 1, 1, 0.22f));
    } else {
        ImU32 r0 = col(rgba(70, 0, 4), 0.55f * breathe), r1 = col(rgba(70, 0, 4), 0);
        DL->AddRectFilledMultiColor(ImVec2(X(0.04f), Y(0.1f)), ImVec2(X(0.2f), Y(0.9f)), r1, r0, r0, r1);
        DL->AddRectFilledMultiColor(ImVec2(X(0.2f), Y(0.1f)), ImVec2(X(0.36f), Y(0.9f)), r0, r1, r1, r0);
    }
    // Scan lines over all of it.
    float step = ImMax(2.f, H_ / 300);
    if (more_on("scanlines", true) && !contrast)
        for (float y = 0; y < H_; y += step) DL->AddRectFilled(ImVec2(0, y), ImVec2(W_, y + step * 0.5f), col(rgba(1, 0, 1), 0.38f));
    if (!lines) return;
    // The frame lines and their orange markers.
    for (float y : {0.043f, 0.055f, 0.092f, 0.889f, 0.929f, 0.94f}) gline(0, Y(y), W_, Y(y), y == 0.092f || y == 0.889f ? RED_LINE : RED_FAINT);
    float m = H_ * 0.005f;
    for (float x : {0.078f, 0.378f, 0.73f, 0.95f}) {
        DL->AddTriangleFilled(ImVec2(X(x) - m, Y(0.046f)), ImVec2(X(x) + m, Y(0.046f)), ImVec2(X(x), Y(0.046f) + m), col(MARKER));
        DL->AddTriangleFilled(ImVec2(X(x) - m, Y(0.937f)), ImVec2(X(x) + m, Y(0.937f)), ImVec2(X(x), Y(0.937f) - m), col(MARKER));
    }
    // The left rail: the game's own (the bent line, 103 to 108, the hatched strip, the data), else drawn.
    Tex *rail = fe("rail"), *rail_glow = fe("rail_glow", true), *data = fe("data");
    if (rail) {
        ImRect rr(ImVec2(X(0.030f), Y(0.092f)), ImVec2(X(0.215f), Y(0.896f)));
        if (rail_glow) image(rail_glow, rr, ImVec4(1, 1, 1, 0.55f));
        image(rail, rr, ImVec4(1, 1, 1, 1));
        if (data) image(data, ImRect(ImVec2(X(0.17f), Y(0.092f)), ImVec2(X(0.33f), Y(0.889f))), ImVec4(1, 1, 1, 0.75f));
    } else {
        const ImVec2 pts[] = {{X(0.079f), Y(0.095f)}, {X(0.079f), Y(0.265f)}, {X(0.092f), Y(0.29f)}, {X(0.092f), Y(0.51f)}, {X(0.085f), Y(0.545f)}, {X(0.085f), Y(0.889f)}};
        DL->AddPolyline(pts, 6, col(RED_LINE), ImMax(1.f, H_ / 560), 0);
        for (int i = 0; i < 6; ++i) gtext(U * 0.0115f, X(0.06f), Y(0.128f + 0.139f * i), RED_DIM, std::to_string(103 + i));
        for (float y = Y(0.6f); y < Y(0.885f); y += H_ * 0.011f) gline(X(0.099f), y + H_ * 0.009f, X(0.109f), y, RED_FAINT, 2);
        static std::vector<ImVec4> dashes = [] {
            std::vector<ImVec4> out;
            Uint32 seed = 0x50524f54;
            auto rnd = [&seed] { seed = seed * 1664525u + 1013904223u; return float(seed >> 8) / 16777216.0f; };
            for (int i = 0; i < 160; ++i) out.push_back(ImVec4(0.19f + rnd() * 0.12f, 0.12f + rnd() * 0.76f, 0.005f + rnd() * 0.04f, rnd()));
            return out;
        }();
        for (auto &d : dashes) gline(X(d.x), Y(d.y), X(d.x + d.z), Y(d.y), rgba(150, 10, 16, (30 + 70 * d.w) / 255.f), 1.5f);
    }
    if (!more_on("clean", false)) {
    // The right column: a scale of numbers and dashes, a dotted line.
    for (int i = 0; i < 17; ++i) {
        char v[16];
        snprintf(v, sizeof v, "%.2f", 4.0f - i * 0.5f);
        gtext(U * 0.0105f, X(0.932f), Y(0.125f + 0.0445f * i), rgba(120, 10, 14, 0.8f), v);
    }
    static std::vector<ImVec4> right = [] {
        std::vector<ImVec4> out;
        Uint32 seed = 0x32524f54;
        auto rnd = [&seed] { seed = seed * 1664525u + 1013904223u; return float(seed >> 8) / 16777216.0f; };
        for (int i = 0; i < 70; ++i) {
            float y = rnd() < 0.5f ? 0.15f + rnd() * 0.12f : 0.55f + rnd() * 0.2f;
            out.push_back(ImVec4(0.885f + rnd() * 0.02f, y, 0.01f + rnd() * 0.025f, rnd()));
        }
        return out;
    }();
    for (auto &d : right) gline(X(d.x), Y(d.y), X(d.x + d.z), Y(d.y), rgba(150, 10, 16, (20 + 60 * d.w) / 255.f), 2);
    for (float y = Y(0.57f); y < Y(0.76f); y += H_ * 0.006f) DL->AddRectFilled(ImVec2(X(0.957f), y), ImVec2(X(0.957f) + ImMax(1.f, H_ / 900), y + H_ * 0.003f), col(RED_FAINT));
    }
    if (panel) {
        float a = ImMax(0.3f, content_a);
        gline(X(0.3125f), Y(0.093f), X(0.3125f), Y(0.889f), rgba(150, 12, 18, 0.78f * a), 1.5f);
        gline(X(0.796f), Y(0.093f), X(0.796f), Y(0.889f), rgba(150, 12, 18, 0.78f * a), 1.5f);
    }
}

// The top band: the version on the left; a greeting or what plays in the middle; the time and the
// player on the right (a click opens the profile, the playing track the music).
std::string greeting() {
    time_t now = time(nullptr);
    struct tm tmv;
#ifdef _WIN32
    localtime_s(&tmv, &now);
#else
    localtime_r(&now, &tmv);
#endif
    int h = tmv.tm_hour;
    const char *k = h < 5 ? "g.night" : h < 12 ? "g.morning" : h < 18 ? "g.day" : h < 23 ? "g.evening" : "g.night";
    std::string name = ST["profile"]["name"].str().empty() ? t("g.agentName") : ST["profile"]["name"].str();
    std::string s = t(k, {{"name", name}});
    const Json &st = ST["profile"]["stats"];
    long long last = (long long)ImMax(st["p1"]["last"].num(), st["p2"]["last"].num());
    long long days = last > 0 ? ((long long)now - last) / 86400 : 0;
    if (days >= 2) s += "  ·  " + t("g.away", {{"n", std::to_string(days)}});
    std::string more_greeting(long long days_away);
    std::string extra = more_greeting(days);
    if (!extra.empty()) s = extra;
    return upper(s);
}
void band() {
    float h = U * 0.02f, y = Y(0.0735f) - h * 0.62f, cy = Y(0.0735f);
    std::string v = game_name() + "  ·  " + upper(t("g.port")) + " " + ST["version"].str() + (ST["beta"].integer() ? " B" + std::to_string(ST["beta"].integer()) : "");
    std::string more_band_left();
    v += more_band_left();
    gtext(h, X(0.098f), y, rgba(170, 30, 30), v);
    const Json &up = ST["update"];
    if (!up.is_null() && up["newer"].truthy()) gtext(h, X(0.098f) + tw(h, v) + h * 1.5f, y, ORANGE, upper(t("updNewer", {{"v", up["latest"].str()}})), true);
    // The middle: the track playing (with its level bars), else a greeting.
    bool playing = g_player.s && !g_player.ended && !g_player_id.empty();
    std::string mid = playing ? track_title(track_info(g_player_id)) : greeting();
    float mw = ImMin(tw(h, mid), X(0.3f)), mx = X(0.5f) - mw / 2;
    if (playing) {
        float bx = mx - h * 1.6f;
        float more_level();
        float real = more_level();
        for (int i = 0; i < 4; ++i) {
            float lv = 0.35f + 0.65f * fabsf(sinf(g_time * (5.f + i * 1.7f) + i));
            if (real > 0) lv = ImClamp(real * (0.55f + 0.45f * fabsf(sinf(g_time * (7.f + i * 2.3f) + i))) * 1.6f, 0.08f, 1.f);  // the track's own level
            DL->AddRectFilled(ImVec2(bx + i * h * 0.32f, cy + h * 0.45f - h * 0.9f * lv), ImVec2(bx + i * h * 0.32f + h * 0.2f, cy + h * 0.45f), col(ORANGE));
        }
        ImRect chip(ImVec2(bx, cy - h * 0.7f), ImVec2(mx + mw, cy + h * 0.7f));
        if (clicked(chip)) { s_ok(); enter("music"); }
    }
    gtext(h, mx, y, playing ? ORANGE : rgba(170, 30, 30), mid, playing, X(0.3f));
    // The right: the clock, the player.
    const Json &p = ST["profile"];
    std::string name = p["name"].str().empty() ? upper(t("g.noName")) : p["name"].str();
    std::string more_band_name(const std::string &);
    name = more_band_name(name);
    float right = X(0.925f), side = Y(0.03f);
    Picture *av = p["avatar"].str().empty() || more_on("streamer", false) ? nullptr : picture(p["avatar"].str());
    float nx = right - tw(h, name);
    if (av) {
        ImRect box(ImVec2(right - side, cy - side / 2), ImVec2(right, cy + side / 2));
        DL->AddImage((ImTextureID)(intptr_t)av->color, box.Min, box.Max);
        DL->AddRect(box.Min, box.Max, col(RED_LINE));
        nx -= side + h * 0.6f;
    }
    ImRect who(ImVec2(nx - h * 0.3f, cy - side / 2), ImVec2(right, cy + side / 2));
    bool hv = mouse_in(who);
    gtext(h, nx, y, hv ? CREAM : ORANGE, name, true);
    if (clicked(who) && g_screen != "profile") { s_ok(); enter("profile"); }
    char clock[16];
    time_t now = time(nullptr);
    struct tm tmv;
#ifdef _WIN32
    localtime_s(&tmv, &now);
#else
    localtime_r(&now, &tmv);
#endif
    (void)clock;
    std::string hundred_clock(const struct tm &tmv, bool blink);
    std::string c = hundred_clock(tmv, fmodf(g_time, 2.f) < 1.f);  // the colon blinks
    gtext(h, nx - h * 1.4f - tw(h, c), y, rgba(170, 30, 30), c);
}

// The title, typed out with a cursor the way the game shows it.
void title(const std::string &s) {
    if (s != g_title_text) { g_title_text = s; g_title_t0 = g_time; }
    std::string style = more_str("titleStyle", "type");
    if (style == "none" || more_on("noAnim", false) || more_on("reduceMotion", false)) g_title_t0 = ImMin(g_title_t0, g_time - 10);
    if (style == "decrypt" && g_time - g_title_t0 < 0.7f) {  // random signs settling into the word, left to right
        float h = U * 0.036f, k = (g_time - g_title_t0) / 0.7f;
        std::string out;
        const char *p = s.c_str(), *end = p + s.size();
        int i = 0, n = 0;
        for (const char *q = p; q < end; ++n) { unsigned c; int kk = ImTextCharFromUtf8(&c, q, end); q += kk ? kk : 1; }
        while (p < end) {
            unsigned c;
            int kk = ImTextCharFromUtf8(&c, p, end);
            if (c == ' ' || i < (int)(k * n)) out.append(p, kk ? kk : 1);
            else out += (char)("#%&@$*+=?/<>01"[rand() % 14]);
            p += kk ? kk : 1;
            ++i;
        }
        gtext(h, X(0.085f), Y(0.222f), RED, out, true);
        return;
    }
    float age = g_time - g_title_t0;
    int n = (int)(age / 0.03f), chars = 0;
    std::string shown;
    const char *p = s.c_str(), *end = p + s.size();
    while (p < end && chars < n) {
        unsigned c;
        int k = ImTextCharFromUtf8(&c, p, end);
        shown.append(p, k ? k : 1);
        p += k ? k : 1;
        ++chars;
    }
    bool typing = p < end;
    float h = U * 0.036f, x = X(0.085f), y = Y(0.222f);
    gtext(h, x, y, RED, shown, true);
    if (typing || (age < 2.2f && fmodf(age, 0.5f) < 0.25f))
        DL->AddRectFilled(ImVec2(x + tw(h, shown) + h * 0.25f, y + h * 0.2f), ImVec2(x + tw(h, shown) + h * 0.25f + ImMax(1.f, h * 0.08f), y + h * 1.1f), col(RED));
}

// ---------------------------------------------------------------- hints at the bottom
struct Hint { int symbol; std::string label; const char *key; std::function<void()> on; };
void hints(const std::vector<Hint> &list) {
    const float xs[] = {0.045f, 0.338f, 0.588f, 0.80f};
    float hy = Y(0.909f), r = U * 0.016f, h = U * 0.026f;
    for (size_t i = 0; i < list.size() && i < 4; ++i) {
        const Hint &k = list[i];
        if (k.label.empty()) continue;
        float x = X(xs[i]) - r;
        ImRect box(ImVec2(x, hy - r), ImVec2(x, hy + r));
        bool hv = mouse_in(ImRect(ImVec2(x, hy - r), ImVec2(x + X(0.2f), hy + r))) && i < 4;
        float bw = button(x, hy, r, k.symbol, hv ? ORANGE : RED, k.key);
        float lx = x + bw + r * 0.55f, w = tw(h, k.label);
        box.Max.x = lx + w;
        gtext(h, lx, hy - h * 0.62f, hv ? ORANGE : RED, k.label, hv);
        if (clicked(box) && k.on) k.on();
    }
}

// ---------------------------------------------------------------- the panel's lists
const float PX0 = 0.3135f, PX1 = 0.7955f, LX = 0.33f, VX = 0.684f, AL = 0.597f, AR = 0.772f;
float rowh() { return Y(0.0444f); }
float ts() { return U * 0.0285f; }
bool selectable(const Item &it, Content::Style style) { return it.kind != Item::HEAD && (style != Content::ROWS || it.kind != Item::INFO || !it.help.empty()); }

std::string key_name(const std::string &k) {
    static const std::map<std::string, const char *> RU = {{"Space", "ПРОБЕЛ"}, {"Mouse Left", "ЛКМ"}, {"Mouse Right", "ПКМ"}, {"Mouse Middle", "СКМ"},
                                                          {"Mouse X1", "МЫШЬ 4"}, {"Mouse X2", "МЫШЬ 5"}, {"Wheel Up", "КОЛЕСО ↑"}, {"Wheel Down", "КОЛЕСО ↓"}};
    static const std::map<std::string, const char *> EN = {{"Mouse Left", "LEFT CLICK"}, {"Mouse Right", "RIGHT CLICK"}, {"Mouse Middle", "MIDDLE CLICK"},
                                                          {"Mouse X1", "MOUSE 4"}, {"Mouse X2", "MOUSE 5"}, {"Wheel Up", "WHEEL ↑"}, {"Wheel Down", "WHEEL ↓"}};
    static const std::map<std::string, const char *> SHORT = {{"Return", "ENTER"}, {"Escape", "ESC"}, {"Left Shift", "L-SHIFT"}, {"Right Shift", "R-SHIFT"},
                                                             {"Left Ctrl", "L-CTRL"}, {"Right Ctrl", "R-CTRL"}, {"Left Alt", "L-ALT"}, {"Right Alt", "R-ALT"}};
    if (k.empty()) return "—";
    auto &m = ru() ? RU : EN;
    if (auto it = m.find(k); it != m.end()) return it->second;
    if (auto it = SHORT.find(k); it != SHORT.end()) return it->second;
    return upper(k);
}

int option_index(const Item &it) {
    for (size_t k = 0; k < it.options.size(); ++k)
        if (same(it.options[k].first, it.current)) return (int)k;
    return -1;
}
// Left (-1) or right (+1) on a row: the next option, a step of a number.
bool change(Item &it, int dir) {
    if (!it.enabled || !it.set) return false;
    if (it.kind == Item::CHOICE && !it.options.empty()) {
        int n = (int)it.options.size(), i = option_index(it);
        i = i < 0 ? 0 : ((i + dir) % n + n) % n;
        it.set(it.options[(size_t)i].first);
        return true;
    }
    if (it.kind == Item::NUMBER || it.kind == Item::CELLS) {
        int v = (int)it.current.num(it.lo), nv = ImClamp((v / it.step + dir) * it.step, it.lo, it.hi);
        if (nv == v) return false;
        it.set(Json(nv));
        return true;
    }
    return false;
}

void arrows(float y, float rh, bool on) {
    float a = rh * 0.22f, cy = y + rh * 0.46f, lx = X(AL), rx = X(AR);
    ImU32 k = col(on ? RED : RED_DIM);
    DL->AddTriangleFilled(ImVec2(lx - a * 0.6f, cy), ImVec2(lx + a * 0.6f, cy - a), ImVec2(lx + a * 0.6f, cy + a), k);
    DL->AddTriangleFilled(ImVec2(rx + a * 0.6f, cy), ImVec2(rx - a * 0.6f, cy - a), ImVec2(rx - a * 0.6f, cy + a), k);
}

void draw_row(const Item &it, float y, bool sel) {
    float rh = rowh(), h = ts(), ty = y + (rh * 0.92f - h * 1.2f) / 2;
    if (it.kind == Item::HEAD) {
        float hh = h * 0.78f, w = gtext(hh, X(LX), y + (rh - hh * 1.2f) * 0.62f, RED, it.label);
        gline(X(LX) + w + hh * 0.6f, y + rh * 0.62f, X(PX1) - X(0.012f), y + rh * 0.62f, RED_LINE);
        return;
    }
    if (sel) DL->AddRectFilled(ImVec2(X(PX0), y), ImVec2(X(PX1), y + rh * 0.92f), col(BAR));
    ImVec4 lc = !it.enabled ? RED_DIM : sel ? CREAM : ORANGE;
    bool value_wide = it.kind == Item::INFO || it.kind == Item::ACTION;
    float label_max = value_wide ? (it.value.empty() ? X(PX1) - X(LX) - X(0.01f) : X(0.53f) - X(LX)) : X(AL) - X(LX) - rh * 0.5f;
    if (it.kind == Item::KEY) label_max = X(0.555f) - X(LX);
    float lw = gtext(h, X(LX), ty, lc, it.label, it.enabled && !sel, label_max);
    if (!it.tag.empty()) gtext(h * 0.55f, X(LX) + lw + h * 0.4f, ty + h * 0.45f, MARKER, upper(it.tag));
    ImVec4 vc = !it.enabled ? RED_DIM : sel ? CREAM : ORANGE;
    if (it.kind == Item::CHOICE) {
        int i = option_index(it);
        if (i < 0 && it.current.is_null() && !it.options.empty()) i = 0;
        std::string v = i >= 0 ? it.options[(size_t)i].second : it.current.str();
        float vw = ImMin(tw(h, v), X(AR) - X(AL) - rh * 0.8f);
        gtext(h, X(VX) - vw / 2, ty, vc, v, it.enabled && !sel, X(AR) - X(AL) - rh * 0.8f);
        if (sel && it.enabled && it.set) arrows(y, rh, true);
    } else if (it.kind == Item::CELLS) {
        float cw = U * 0.0105f, gap = U * 0.0092f, ch = rh * 0.62f, total = 11 * cw + 10 * gap, cx = X(VX) - total / 2, cy = y + (rh * 0.92f - ch) / 2;
        int v = (int)roundf(((float)it.current.num(it.lo) - it.lo) / (float)(it.hi - it.lo) * 10);
        for (int c = 0; c < 11; ++c) {
            ImVec4 cc = !it.enabled ? CELL_OFF : c == v ? CREAM : c < v ? CELL : CELL_OFF;
            DL->AddRectFilled(ImVec2(cx, cy), ImVec2(cx + cw, cy + ch), col(cc), cw * 0.3f);
            cx += cw + gap;
        }
        if (sel && it.enabled) arrows(y, rh, true);
    } else if (it.kind == Item::NUMBER) {
        std::string v = std::to_string((int)it.current.num(it.lo));
        gtext(h, X(VX) - tw(h, v) / 2, ty, vc, v, it.enabled && !sel);
        if (sel && it.enabled) arrows(y, rh, true);
    } else if (it.kind == Item::KEY) {
        for (size_t s = 0; s < it.keys.size(); ++s) {
            float cx = X(0.62f + 0.115f * s), cw = X(0.105f);
            bool waiting = g_capture.on && g_capture.action == it.action && g_capture.slot == (int)s;
            std::string v = waiting ? upper(t("pressKey")) : key_name(it.keys[s]);
            ImRect box(ImVec2(cx - cw / 2, y + rh * 0.08f), ImVec2(cx + cw / 2, y + rh * 0.84f));
            if (waiting) capture_box(box);
            if (sel && (int)s == g_key_slot) DL->AddRect(box.Min, box.Max, col(waiting ? ORANGE : CREAM, waiting ? 0.55f + 0.45f * sinf(g_time * 6) : 0.8f));
            float vw = ImMin(tw(h * 0.9f, v), cw - h * 0.4f);
            gtext(h * 0.9f, cx - vw / 2, y + (rh * 0.92f - h * 1.08f) / 2, it.keys[s].empty() && !waiting ? RED_DIM : waiting ? ORANGE : vc, v, !sel, cw - h * 0.4f);
        }
    } else if (it.kind == Item::INFO || it.kind == Item::ACTION) {
        if (it.danger >= 0) {
            float cw = U * 0.012f, gap = U * 0.008f, ch = rh * 0.5f, cx = X(0.70f), cy = y + (rh * 0.92f - ch) / 2;
            for (int c = 0; c < 5; ++c, cx += cw + gap) DL->AddRectFilled(ImVec2(cx, cy), ImVec2(cx + cw, cy + ch), col(c < it.danger ? CELL : CELL_OFF), cw * 0.3f);
        } else if (!it.value.empty()) {
            float vh = it.kind == Item::INFO ? h * 0.82f : h, maxw = X(0.775f) - X(0.54f);
            float vw = ImMin(tw(vh, it.value), maxw);
            ImVec4 c = it.kind == Item::INFO ? (sel ? CREAM : it.tone) : vc;
            gtext(vh, X(0.775f) - vw, y + (rh * 0.92f - vh * 1.2f) / 2, c, it.value, it.kind == Item::ACTION && it.enabled && !sel, maxw);
        }
    }
}

void draw_entry(const Item &it, float y, float rh, bool sel) {
    if (sel) DL->AddRectFilled(ImVec2(X(PX0), y), ImVec2(X(0.778f), y + rh * 0.97f), col(BAR));
    float h = U * 0.026f, line = Y(0.039f), ty = y + Y(0.008f);
    ImVec4 c = sel ? CREAM : ORANGE;
    gtext(h, X(0.317f), ty, c, it.number, !sel);
    // The picture on the right, grey as the game's (the unlocked trophies in colour), with its ticks.
    float ph = Y(0.107f), pw = ph * it.aspect;
    ImRect pr(ImVec2(X(0.768f) - pw, y + (rh * 0.97f - ph) / 2), ImVec2(X(0.768f), y + (rh * 0.97f + ph) / 2));
    if (Picture *p = it.picture.empty() ? nullptr : picture(it.picture)) {
        draw_picture(p, pr, it.gray, sel ? 1.f : 0.62f, 1);
    } else DL->AddRectFilledMultiColor(pr.Min, pr.Max, col(rgba(30, 6, 8)), col(rgba(18, 2, 4)), col(rgba(10, 1, 2)), col(rgba(18, 2, 4)));
    float tick = pr.GetHeight() * 0.08f;
    ImVec4 tk = sel ? ORANGE : RED_DIM;
    gline(pr.Min.x - tick, pr.Min.y - tick, pr.Min.x + tick * 0.3f, pr.Min.y - tick, tk), gline(pr.Max.x + tick, pr.Min.y - tick, pr.Max.x - tick * 0.3f, pr.Min.y - tick, tk);
    gline(pr.Min.x - tick, pr.Max.y + tick, pr.Min.x + tick * 0.3f, pr.Max.y + tick, tk), gline(pr.Max.x + tick, pr.Max.y + tick, pr.Max.x - tick * 0.3f, pr.Max.y + tick, tk);
    float tx = X(0.395f), maxw = pr.Min.x - tick * 2 - tx;
    gtext(h, tx, ty, c, it.lines[0], !sel, maxw);
    if (!it.lines[1].empty()) gtext(h * 0.86f, tx, ty + line, sel ? CREAM : BODY_TEXT, it.lines[1], false, maxw);
    float gx = tx;
    if (it.aspect == 1) {  // a trophy: its grade's colour first
        float d = h * 0.32f;
        DL->AddCircleFilled(ImVec2(gx + d, ty + line * (it.lines[1].empty() ? 1 : 2) + h * 0.62f), d, col(it.tone));
        gx += d * 3;
    }
    gtext(h * 0.86f, gx, ty + line * (it.lines[1].empty() ? 1 : 2), c, it.lines[2], !sel, maxw - (gx - tx));
}

// A list in the panel: scrolls to keep the selected row in view; the mouse points rows and clicks
// them, the wheel moves the selection. Returns the clicked row or -1.
int list(const std::string &k, std::vector<Item> &items, Content::Style style, float top, float bottom, float rh, int &sel) {
    int n = (int)items.size();
    if (rh > 0 && bottom - top > rh) bottom = top + floorf((bottom - top) / rh + 0.05f) * rh;  // whole rows: none cut in half
    float total = n * rh, view = bottom - top;
    float &target = g_scroll[k];
    std::string sk = k + "#s";
    if (sel >= 0) {
        float a = sel * rh, b = a + rh;
        if (a < target) target = a;
        if (b > target + view) target = b - view;
    }
    target = ImClamp(target, 0.f, ImMax(0.f, total - view));
    float &shown = g_scroll[sk];
    shown += (target - shown) * (1 - expf(-g_dt * 16));
    if (fabsf(shown - target) < 0.5f) shown = target;
    ImRect area(ImVec2(X(PX0), top), ImVec2(X(PX1), bottom));
    if (mouse_in(area)) {
        float wheel = ImGui::GetIO().MouseWheel;
        if (wheel != 0) {
            int dir = wheel > 0 ? -1 : 1;
            for (int i = sel + dir; i >= 0 && i < n; i += dir)
                if (selectable(items[(size_t)i], style)) { sel = i; s_row(); break; }
        }
    }
    int click = -1;
    DL->PushClipRect(area.Min, area.Max, true);
    for (int i = 0; i < n; ++i) {
        float y = top + i * rh - shown;
        if (y + rh < top || y > bottom) continue;
        ImRect r(ImVec2(X(PX0), ImMax(y, top)), ImVec2(X(PX1), ImMin(y + rh * 0.95f, bottom)));
        if (selectable(items[(size_t)i], style) && mouse_in(r)) {
            if (mouse_moved() && sel != i) { sel = i; s_row(); }
            if (ImGui::IsMouseClicked(0)) { g_kbd = true; click = i; sel = i; }
        }
        if (style == Content::ENTRIES) draw_entry(items[(size_t)i], y, rh, i == sel);
        else draw_row(items[(size_t)i], y, i == sel);
    }
    DL->PopClipRect();
    // The load list's scroll marks: up and down at the panel's left edge, a line between.
    if (total > view) {
        float x = X(0.303f), a = U * 0.007f;
        ImVec4 up = shown > 1 ? RED : RED_DIM, dn = shown < total - view - 1 ? RED : RED_DIM;
        DL->AddTriangleFilled(ImVec2(x - a, top + a * 1.6f), ImVec2(x + a, top + a * 1.6f), ImVec2(x, top), col(up));
        DL->AddTriangleFilled(ImVec2(x - a, bottom - a * 1.6f), ImVec2(x + a, bottom - a * 1.6f), ImVec2(x, bottom), col(dn));
        gline(x, top + a * 2.4f, x, bottom - a * 2.4f, RED_FAINT);
        float bar = (bottom - top - a * 4.8f) * view / total, by = top + a * 2.4f + (bottom - top - a * 4.8f - bar) * (shown / (total - view));
        gline(x, by, x, by + bar, RED, 2.5f);
    }
    return click;
}

// The box under a list with the selected entry's text (the archive, the news).
void detail_box(const Item &it, float top, float bottom) {
    ImRect r(ImVec2(X(PX0 + 0.012f), top), ImVec2(X(PX1 - 0.012f), bottom));
    DL->AddRectFilled(r.Min, r.Max, col(rgba(20, 0, 2), 0.55f));
    brackets(r, U * 0.02f, RED_LINE);
    float pad = U * 0.022f, h = U * 0.028f, body = U * 0.025f;
    float x = r.Min.x + pad, w = r.GetWidth() - pad * 2;
    // A picture of the entry (the bestiary's), square on the right, as a surveillance still.
    if (Picture *pic = it.picture.empty() ? nullptr : picture(it.picture)) {
        float side = ImMin(r.GetHeight() - pad * 2, w * 0.42f);
        ImRect pr(ImVec2(r.Max.x - pad - side, r.Min.y + pad), ImVec2(r.Max.x - pad, r.Min.y + pad + side));
        draw_picture(pic, pr, 0.f, 1.f, 1.f, 1.f + 0.015f * sinf(g_time * 0.4f));
        DL->AddRectFilled(pr.Min, pr.Max, col(RED, 0.07f));
        for (float sy = pr.Min.y; sy < pr.Max.y; sy += U * 0.006f) DL->AddLine(ImVec2(pr.Min.x, sy), ImVec2(pr.Max.x, sy), col(rgba(0, 0, 0), 0.18f));
        float sweep = pr.Min.y + fmodf(g_time * 0.25f, 1.f) * pr.GetHeight();
        DL->AddRectFilledMultiColor(ImVec2(pr.Min.x, sweep - U * 0.02f), ImVec2(pr.Max.x, sweep), col(RED, 0), col(RED, 0), col(RED, 0.18f), col(RED, 0.18f));
        DL->AddRect(pr.Min, pr.Max, col(RED_LINE));
        brackets(ImRect(ImVec2(pr.Min.x - U * 0.006f, pr.Min.y - U * 0.006f), ImVec2(pr.Max.x + U * 0.006f, pr.Max.y + U * 0.006f)), U * 0.014f, RED);
        if (fmodf(g_time, 1.2f) < 0.7f) DL->AddCircleFilled(ImVec2(pr.Min.x + U * 0.014f, pr.Min.y + U * 0.014f), U * 0.0045f, col(RED));
        gtext(U * 0.014f, pr.Min.x + U * 0.024f, pr.Min.y + U * 0.006f, CREAM, "REC");
        w -= side + pad;
    }
    float th = gpara(h, x, r.Min.y + pad, w, ORANGE, it.detail_title.empty() ? it.label : it.detail_title, 1.2f, false);
    gpara(h, x, r.Min.y + pad, w, ORANGE, it.detail_title.empty() ? it.label : it.detail_title, 1.2f);
    float y0 = r.Min.y + pad + th + h * 0.5f, view = r.Max.y - pad * 0.6f - y0;
    float total = 0;
    for (auto &p : it.detail) total += gpara(body, 0, 0, w - body, BODY_TEXT, p, 1.45f, false) + body * 0.6f;
    float &s = g_dscroll[it.id];
    if (mouse_in(r)) s -= ImGui::GetIO().MouseWheel * body * 3;
    s += k_scroll() * body * 2;
    s = ImClamp(s, 0.f, ImMax(0.f, total - view));
    DL->PushClipRect(ImVec2(r.Min.x, y0), ImVec2(r.Max.x, y0 + view), true);
    float y = y0 - s;
    for (size_t i = 0; i < it.detail.size(); ++i) {
        const std::string &p = it.detail[i];
        bool question = !p.empty() && p.back() == '?';
        float ph = gpara(body, 0, 0, w - body, BODY_TEXT, p, 1.45f, false);
        if (y + ph > y0 - body && y < y0 + view) {
            DL->AddRectFilled(ImVec2(x, y + body * 0.25f), ImVec2(x + ImMax(1.f, body * 0.12f), y + ph - body * 0.25f), col(question ? RED_DIM : RED_LINE));
            gpara(body, x + body * 0.8f, y, w - body, question ? QUIET : BODY_TEXT, p, 1.45f);
        }
        y += ph + body * 0.6f;
    }
    DL->PopClipRect();
    if (total > view) {
        float bar = view * view / total, by = y0 + (view - bar) * (s / (total - view));
        gline(x + w + pad * 0.6f, by, x + w + pad * 0.6f, by + bar, RED, 2);
    }
}

// Above the rows: a picture (Graphics), the controller (Gamepad) or the player (Profile).
float more_preview(const Content &c);
float preview(const Content &c) {
    if (!c.preview) return Y(0.115f);
    if (c.preview == 4) return more_preview(c);
    ImRect r(ImVec2(X(0.335f), Y(0.112f)), ImVec2(X(0.775f), Y(0.43f)));
    if (c.preview == 1) {
        if (Picture *p = c.picture.empty() ? nullptr : picture(c.picture)) draw_picture(p, r, 0, 1, 1);
        else DL->AddRectFilledMultiColor(r.Min, r.Max, col(rgba(40, 6, 8)), col(rgba(20, 2, 4)), col(rgba(8, 1, 2)), col(rgba(20, 2, 4)));
        for (float yy = r.Min.y; yy < r.Max.y; yy += ImMax(2.f, H_ / 300)) DL->AddRectFilled(ImVec2(r.Min.x, yy), ImVec2(r.Max.x, yy + 1), col(rgba(0, 0, 0), 0.22f));
        float e = r.GetHeight() * 0.18f;
        ImU32 k = col(rgba(0, 0, 0), 0.6f), z = col(rgba(0, 0, 0), 0);
        DL->AddRectFilledMultiColor(r.Min, ImVec2(r.Max.x, r.Min.y + e), k, k, z, z);
        DL->AddRectFilledMultiColor(ImVec2(r.Min.x, r.Max.y - e), r.Max, z, z, k, k);
        DL->AddRect(r.Min, r.Max, col(RED_FAINT));
        brackets(ImRect(ImVec2(r.Min.x - U * 0.008f, r.Min.y - U * 0.008f), ImVec2(r.Max.x + U * 0.008f, r.Max.y + U * 0.008f)), U * 0.015f, RED_LINE);
        // The game's gamma strip under its picture.
        float sy = r.Max.y + Y(0.02f), sh = Y(0.02f), sw = (X(0.79f) - X(0.32f)) / 16;
        for (int i = 0; i < 16; ++i) {
            int v = 8 + i * 15;
            DL->AddRectFilled(ImVec2(X(0.32f) + i * sw, sy), ImVec2(X(0.32f) + (i + 1) * sw, sy + sh), col(rgba(v, v, v)));
        }
        return sy + sh + Y(0.015f);
    }
    if (c.preview == 2) {
        const Json &pad = ST["pad"];
        Tex *img = fe("pad");
        ImRect pic(r.Min, ImVec2(r.Min.x + r.GetHeight() * 1.25f, r.Max.y));
        if (img) image(img, ImRect(ImVec2(pic.Min.x, pic.Min.y - pic.GetHeight() * 0.1f), ImVec2(pic.Max.x, pic.Max.y + pic.GetHeight() * 0.15f)),
                       ImVec4(1, 1, 1, pad.is_null() ? 0.45f : 0.85f + 0.15f * sinf(g_time * 2)), ImVec2(0, 0.12f), ImVec2(1, 0.88f));
        float x = pic.Max.x + U * 0.03f, y = r.Min.y + Y(0.04f), h = U * 0.03f, w = r.Max.x - x;
        if (pad.is_null()) {
            gtext(h, x, y, RED, upper(t("padNone")), true, w);
            gpara(U * 0.021f, x, y + h * 1.8f, w, HELP, t("padNoneHint"));
            return r.Max.y + Y(0.03f);
        }
        std::string kind = pad["kind"].str() == "xbox" ? "XBOX" : upper(pad["type"].str().empty() ? "PLAYSTATION" : pad["type"].str());
        if (kind == "PS5") kind = "DUALSENSE";
        if (kind == "PS4") kind = "DUALSHOCK 4";
        gtext(h, x, y, ORANGE, kind, true, w);
        float ly = y + h * 1.6f, lh = U * 0.022f;
        gtext(lh, x, ly, BODY_TEXT, pad["name"].str(), false, w);
        std::string link = pad["link"].str() == "usb" ? t("padUsb") : pad["link"].str() == "wireless" ? t("padWireless") : "";
        std::string power = pad["power"].str();
        int battery = pad["battery"].is_null() ? -1 : pad["battery"].integer();
        std::string state = upper(link);
        if (battery >= 0) state += (state.empty() ? "" : "  ·  ") + std::to_string(battery) + "%";
        if (power == "charging") state += "  ·  " + upper(t("padCharging"));
        else if (power == "charged") state += "  ·  " + upper(t("padCharged"));
        else if (power == "wired") state += "  ·  " + upper(t("padWired"));
        gtext(lh, x, ly + lh * 1.6f, ORANGE, state, false, w);
        if (battery >= 0) {  // eleven cells, as the game's bars
            float cw = U * 0.0105f, gap = U * 0.0092f, cy = ly + lh * 3.4f;
            int v = (int)roundf(battery / 10.f);
            for (int i = 0; i < 11; ++i) DL->AddRectFilled(ImVec2(x + i * (cw + gap), cy), ImVec2(x + i * (cw + gap) + cw, cy + lh), col(i < v ? CELL : CELL_OFF), cw * 0.3f);
        }
        gtext(lh * 0.85f, x, r.Max.y - lh * 1.4f, QUIET, upper(t("padHint")), false, w);
        return r.Max.y + Y(0.03f);
    }
    // The player.
    const Json &p = ST["profile"];
    float side = r.GetHeight();
    ImRect av(r.Min, ImVec2(r.Min.x + side, r.Max.y));
    Picture *pic = nullptr;
    std::string candidate;
    if (!g_avatar_pics.empty() && g_screen == "profile" && g_row["profile:profile"] == 2) candidate = ST["artDir"].str() + sep() + g_avatar_pics[(size_t)g_avatar_pick];
    if (!candidate.empty()) {
#ifdef _WIN32
        for (auto &ch : candidate) if (ch == '/') ch = '\\';
#endif
        pic = picture(candidate);
    } else if (!p["avatar"].str().empty()) pic = picture(p["avatar"].str());
    if (pic) draw_picture(pic, av, 0, 1, 1);
    else {
        DL->AddRectFilledMultiColor(av.Min, av.Max, col(rgba(40, 6, 8)), col(rgba(20, 2, 4)), col(rgba(8, 1, 2)), col(rgba(20, 2, 4)));
        float q = side * 0.5f;
        gtext(q, av.GetCenter().x - tw(q, "?") / 2, av.GetCenter().y - q * 0.6f, RED_DIM, "?");
    }
    brackets(ImRect(ImVec2(av.Min.x - U * 0.008f, av.Min.y - U * 0.008f), ImVec2(av.Max.x + U * 0.008f, av.Max.y + U * 0.008f)), U * 0.015f, RED_LINE);
    float x = av.Max.x + U * 0.035f, w = r.Max.x - x, h = U * 0.045f;
    std::string name = g_editing ? g_edit : (p["name"].str().empty() ? upper(t("g.noName")) : p["name"].str());
    float nw = gtext(h, x, r.Min.y + Y(0.02f), g_editing ? CREAM : ORANGE, name, !g_editing, w);
    if (g_editing && fmodf(g_time, 0.9f) < 0.5f) DL->AddRectFilled(ImVec2(x + nw + h * 0.1f, r.Min.y + Y(0.02f) + h * 0.15f), ImVec2(x + nw + h * 0.16f, r.Min.y + Y(0.02f) + h * 1.1f), col(CREAM));
    float ly = r.Min.y + Y(0.02f) + h * 1.6f, lh = U * 0.022f;
    // A line too long for the column gets a smaller letter rather than an ellipsis (down to 70 %).
    auto fit = [&](float size, const std::string &text, float width) { float tw_ = tw(size, text); return tw_ > width ? ImMax(size * 0.7f, size * width / tw_) : size; };
    float prog;
    int rk = rank(&prog);
    {
        std::string line = upper(t("g.dossier")) + " " + dossier() + "  ·  " + upper(t((std::string("g.rank") + std::to_string(rk)).c_str()));
        gtext(fit(lh, line, w), x, ly, RED, line, false, w);
    }
    {
        float cw = U * 0.0105f, gap = U * 0.0092f, cy = ly + lh * 5.2f;
        int v = (int)(prog * 11);
        for (int i = 0; i < 11; ++i) DL->AddRectFilled(ImVec2(x + i * (cw + gap), cy), ImVec2(x + i * (cw + gap) + cw, cy + lh * 0.8f), col(i < v ? CELL : CELL_OFF), cw * 0.3f);
        if (rk < 5) {
            std::string to = upper(t("g.toRank", {{"rank", t((std::string("g.rank") + std::to_string(rk + 1)).c_str())}}));
            gtext(fit(lh * 0.8f, to, w), x, cy + lh * 1.2f, QUIET, to, false, w);  // under the cells: the room it needs
        }
    }
    int plat = p["platinum"].integer(), got = 0, all = 0;
    for (const char *g : {"p1", "p2"}) got += ST["trophies"][g]["unlocked"].integer(), all += ST["trophies"][g]["total"].integer();
    {
        std::string line = upper(t("g.trophies")) + "  " + std::to_string(got) + " / " + std::to_string(all) + (plat ? "  ·  " + upper(t("g.platinum")) + " × " + std::to_string(plat) : "");
        gtext(fit(lh, line, w), x, ly + lh * 1.7f, ORANGE, line, false, w);
    }
    long long secs = (long long)(ST["profile"]["played"]["p1"].num(ST["playTime"]["p1"].num()) + ST["profile"]["played"]["p2"].num(ST["playTime"]["p2"].num()));
    {
        std::string line = upper(t("playTime")) + "  " + (secs > 0 ? upper(fmt_time(secs)) : upper(t("never")));
        gtext(fit(lh, line, w), x, ly + lh * 3.4f, ORANGE, line, false, w);
    }
    if (g_editing) gpara(lh * 0.9f, x, r.Max.y - lh * 2.6f, w, HELP, t("g.typing"));
    return r.Max.y + Y(0.035f);
}

// ---------------------------------------------------------------- the main menu
struct MainItem { std::string id, label, help; bool enabled = true; };
std::vector<MainItem> main_items() {
    const Json &l = ST["launch"];
    bool running = l["running"].truthy(), folder = !ST["gameDir"].str().empty();
    std::string busy = l["busy"].str();
    std::vector<MainItem> m;
    MainItem play{"play", t("g.play"), t("g.h_play", {{"game", game_name()}})};
    if (running) play.label = t("g.stopGame"), play.help = t("g.h_stop");
    else if (!folder) play.label = t("g.chooseFolder"), play.help = t("folderLede");
    else if (!busy.empty()) play.label = t("preparing"), play.enabled = false;
    else if (!ST["ready"].truthy()) play.help = t("g.h_notReady");
    else {
        const Json &list = ST["saves"][ST["game"].str()];
        long long best = 0;
        std::string title;
        for (size_t i = 0; i < list.size(); ++i)
            if ((long long)list[i]["time"].num() > best) best = (long long)list[i]["time"].num(), title = list[i]["title"].str();
        if (best) play.help += " " + t("g.h_continue", {{"mission", upper(title)}, {"when", days_ago(best)}});
    }
    m.push_back(play);
    // In groups: the game (what Play starts, its saves and trophies), what the game holds (the
    // archive, the music, the laboratory), the player and the launcher, then Quit.
    m.push_back({"game", t("g.gameIs", {{"game", game_name()}}), t("g.h_game")});
    m.back().enabled = !running;
    auto add = [&m](const char *id) { m.push_back({id, t((std::string("g.") + id).c_str()), t((std::string("g.h_") + id).c_str())}); };
    add("saves");
    add("trophies");
    size_t trophies = m.size() - 1;
    add("archive");
    add("music");
    {  // the trophies: a goal for today (a locked one, the same all day)
        const Json &tr = trophy_set()["trophies"];
        std::vector<size_t> locked;
        for (size_t i = 0; i < tr.size(); ++i)
            if (!(tr[i]["time"].num() > 0) && !tr[i]["hidden"].truthy() && !tr[i]["name"].str().empty()) locked.push_back(i);
        if (!locked.empty()) {
            const Json &g = tr[locked[(size_t)(time(nullptr) / 86400) % locked.size()]];
            std::string name = ru() && !g["nameRu"].str().empty() ? g["nameRu"].str() : g["name"].str();
            std::string what = ru() && !g["detailRu"].str().empty() ? g["detailRu"].str() : g["detail"].str();
            m[trophies].help += " " + t("g.goal", {{"name", upper(name)}, {"what", what}});
        }
    }
    m.push_back({"lab", ru() ? "Лаборатория" : "Laboratory", ru() ? "Статистика, достижения лаунчера, дневник, аркада, палитра команд (Ctrl+K) и консоль (~)."
                                                                 : "Statistics, the launcher's achievements, a journal, an arcade, the command palette (Ctrl+K) and the console (~)."});
    add("profile");
    add("settings");
    add("extras");
    m.push_back({"quit", t("g.quit"), t("g.h_quit")});
    return m;
}
void switch_game(int) {
    std::string g = ST["game"].str() == "p2" ? "p1" : "p2";
    act("game", obj({{"game", Json(g)}}));
    ST.set("game", g);
}
void open_main(const MainItem &it) {
    if (!it.enabled) return;
    sfx("ui_fe_main_select");
    if (it.id == "play") {
        if (ST["launch"]["running"].truthy()) play();
        else if (ST["gameDir"].str().empty()) choose_folder("set_folder");
        else if (!ST["ready"].truthy()) { g_cat["extras"] = 0; enter("extras"); }  // the game folder
        else { g_glitch_t0 = g_time; play(); }
    } else if (it.id == "game") switch_game(1);
    else if (it.id == "quit") {
        void more_quit();
        if (!more_on("confirmQuit", true)) more_quit();
        else ask(t("g.quitTitle"), t("g.quitText"), "", t("g.quit"), [] { more_quit(); });
    }
    else enter(it.id);
}

// What the menu's items hold, beside them: the saves, the trophies, the tracks.
std::string badge(const std::string &id) {
    if (id == "saves") { size_t n = ST["saves"][ST["game"].str()].size(); return n ? std::to_string(n) : ""; }
    if (id == "trophies") { const Json &s = trophy_set(); return s["total"].integer() ? std::to_string(s["unlocked"].integer()) + "/" + std::to_string(s["total"].integer()) : ""; }
    if (id == "music") return LORE["tracks"].size() ? std::to_string(LORE["tracks"].size()) : "";
    if (id == "archive") return LORE["woi"].size() ? std::to_string(LORE["woi"].size()) : "";
    return "";
}
// Under the film: a loading tip of the game's, or a Web of Intrigue target's memory, every 12 s.
int g_tip_shift = 0;
void tips() {
    const Json &hints_ = LORE["hints"], &woi = LORE["woi"];
    int nh = (int)hints_.size(), nw = (int)woi.size();
    if (!nh && !nw) return;
    int slot = (int)(g_time / 12.f) + g_tip_shift + (int)(time(nullptr) / 3600);
    float phase = fmodf(g_time, 12.f), fade = ImClamp(ImMin(phase / 0.5f, (12.f - phase) / 0.5f), 0.f, 1.f);
    ImRect r(ImVec2(X(0.52f), Y(0.735f)), ImVec2(X(0.875f), Y(0.872f)));
    std::string head_, body, pic;
    std::string more_intercept(int slot);
    const Json &beasts = LORE["bestiary"];
    std::string ic = more_on("radio", true) && slot % 4 == 3 ? more_intercept(slot) : "";
    if (!ic.empty()) {
        head_ = upper(ru() ? "Перехват Blackwatch" : "Blackwatch intercept");
        body = ic;
    } else if (beasts.size() && slot % 5 == 4) {  // a page of the bestiary: the enemy and how to fight it
        const Json &b = beasts[(size_t)((slot * 3) % beasts.size())];
        head_ = upper(t("g.c_bestiary")) + " · " + upper(ru() ? b["name"].str() : b["nameEn"].str());
        body = ru() ? b["tactic"].str() : b["tacticEn"].str();
        if (body.empty()) body = ru() ? b["note"].str() : b["noteEn"].str();
        pic = art_picture("beasts", b["id"].str());
    } else if (nw && (slot % 3 == 2 || !nh)) {
        size_t at = (size_t)((slot * 7) % nw);
        for (int k = 0; k < nw && !woi[at]["memory"].size(); ++k) at = (at + 1) % (size_t)nw;  // one with a memory to tell
        const Json &n = woi[at];
        char num[16];
        snprintf(num, sizeof num, "%03d", n["id"].integer());
        head_ = upper(t("g.c_woi")) + " · #" + num + " " + upper(n["name"].str());
        body = n["memory"].size() ? n["memory"][0].str() : t("woiNoMemory");
    } else {
        int i = (slot * 5) % nh;
        head_ = upper(t("tipN", {{"n", std::to_string(i + 1)}, {"total", std::to_string(nh)}}));
        body = hints_[(size_t)i].str();
    }
    float old = g_alpha;
    g_alpha *= fade;
    DL->AddRectFilled(r.Min, r.Max, col(rgba(8, 0, 1), 0.72f));
    brackets(r, U * 0.012f, RED_LINE, 1.5f);
    float pad = U * 0.016f, h = U * 0.019f, left = r.Min.x + pad;
    if (Picture *p = pic.empty() ? nullptr : picture(pic)) {  // the enemy's picture on the left
        float side = r.GetHeight() - pad * 1.2f;
        ImRect pr(ImVec2(r.Min.x + pad * 0.6f, r.Min.y + pad * 0.6f), ImVec2(r.Min.x + pad * 0.6f + side, r.Min.y + pad * 0.6f + side));
        draw_picture(p, pr, 0.f, 1.f, 1.f);
        DL->AddRect(pr.Min, pr.Max, col(RED_LINE));
        left = pr.Max.x + pad * 0.8f;
    }
    float width = r.Max.x - pad - left;
    gtext(h, left, r.Min.y + pad * 0.7f, RED, head_, false, width);
    DL->PushClipRect(r.Min, r.Max, true);
    gpara(U * (pic.empty() ? 0.021f : 0.0195f), left, r.Min.y + pad * 0.7f + h * 1.5f, width, BODY_TEXT, body, 1.3f);
    DL->PopClipRect();
    g_alpha = old;
    if (clicked(r)) { ++g_tip_shift; s_row(); }
}

// The [PROTOTYPE] logo, alive: its glow breathes, a scan line runs down it, and now and then it
// tears into slices with a red and a pale copy beside them, as the game's screens glitch.
void logo(ImRect lr, float alpha) {
    Tex *lg = fe("logo"), *blur = fe("logo_blur", true);
    float old = g_alpha;
    g_alpha *= alpha;
    float lw = lr.GetWidth(), lh = lr.GetHeight();
    float breathe = 0.5f + 0.5f * sinf(g_time * 1.6f);
    float grow = 1 + 0.012f * breathe;
    ImVec2 c = lr.GetCenter();
    lr = ImRect(ImVec2(c.x - lw * grow / 2, c.y - lh * grow / 2), ImVec2(c.x + lw * grow / 2, c.y + lh * grow / 2));
    lw = lr.GetWidth(), lh = lr.GetHeight();
    if (!lg) {
        float h = lh * 0.8f;
        gtext(h, c.x - tw(h, "[PROTOTYPE]") / 2, c.y - h * 0.6f, CREAM, "[PROTOTYPE]", true);
        g_alpha = old;
        return;
    }
    if (blur) image(blur, ImRect(ImVec2(lr.Min.x - lw * 0.05f, lr.Min.y - lh * 0.25f), ImVec2(lr.Max.x + lw * 0.05f, lr.Max.y + lh * 0.25f)),
                    ImVec4(1, 0.3f, 0.22f, 0.35f + 0.45f * breathe));
    // A glitch every few seconds, a quarter of a second long.
    float cycle = fmodf(g_time, 4.3f);
    int often = more_int("logoGlitch", 1);
    bool tear = often && !more_on("reduceMotion", false) && (cycle < 0.25f || (cycle > 2.1f && cycle < 2.18f) || (often == 2 && cycle > 3.2f && cycle < 3.35f));
    ImTextureID id = (ImTextureID)(intptr_t)lg->t;
    if (!tear) DL->AddImage(id, lr.Min, lr.Max, ImVec2(0, 0), ImVec2(1, 1), col(ImVec4(1, 1, 1, 1)));
    else {
        const int n = 9;
        for (int i = 0; i < n; ++i) {
            float v0 = (float)i / n, v1 = (float)(i + 1) / n;
            float dx = ((rand() % 100) / 100.f - 0.5f) * lw * (rand() % 3 == 0 ? 0.08f : 0.015f);
            ImVec2 a(lr.Min.x + dx, lr.Min.y + lh * v0), b(lr.Max.x + dx, lr.Min.y + lh * v1);
            DL->AddImage(id, ImVec2(a.x - lw * 0.012f, a.y), ImVec2(b.x - lw * 0.012f, b.y), ImVec2(0, v0), ImVec2(1, v1), col(rgba(255, 20, 20), 0.6f));
            DL->AddImage(id, ImVec2(a.x + lw * 0.008f, a.y), ImVec2(b.x + lw * 0.008f, b.y), ImVec2(0, v0), ImVec2(1, v1), col(rgba(200, 255, 255), 0.25f));
            DL->AddImage(id, a, b, ImVec2(0, v0), ImVec2(1, v1), col(ImVec4(1, 1, 1, 1)));
        }
    }
    // The scan line.
    float sy = lr.Min.y - lh * 0.2f + fmodf(g_time * 0.45f, 1.f) * lh * 1.4f;
    DL->PushClipRect(lr.Min, lr.Max, true);
    DL->AddRectFilledMultiColor(ImVec2(lr.Min.x, sy - lh * 0.06f), ImVec2(lr.Max.x, sy), col(CREAM, 0), col(CREAM, 0), col(CREAM, 0.16f), col(CREAM, 0.16f));
    DL->PopClipRect();
    g_alpha = old;
    void more_logo_click();
    if (g_attract ? ImGui::IsMouseClicked(0) && ImGui::IsMouseHoveringRect(lr.Min, lr.Max) : clicked(lr)) more_logo_click();  // ten clicks: a secret
}

void main_menu() {
    auto items = main_items();
    int n = (int)items.size();
    g_main = ImClamp(g_main, 0, n - 1);
    if (k_up()) { g_main = (g_main + n - 1) % n; s_move(); }
    if (k_down()) { g_main = (g_main + 1) % n; s_move(); }
    if (items[(size_t)g_main].id == "game" && (k_left() || k_right()) && items[(size_t)g_main].enabled) { switch_game(1); s_value(); }
    bool open = k_ok();
    int more_main(const std::vector<MainItem> &items, int &sel);
    bool more_quit_now();
    int direct = more_main(items, g_main);
    if (direct >= 0) { g_main = direct; open = true; }
    if (k_back()) { s_back(); if (!more_quit_now()) open_main(items.back()); }  // Esc: quit? (twice: at once)
    title(upper(t("g.mainMenu")));
    float h = U * 0.03f, step = n > 10 ? Y(0.035f) : Y(0.0403f), y0 = Y(0.31f), gap = Y(0.012f), shift = 0;
    for (int i = 0; i < n; ++i) {
        const MainItem &it = items[(size_t)i];
        if (i && (it.id == "saves" || it.id == "archive" || it.id == "profile" || it.id == "quit")) shift += gap;  // between the groups
        float appear = ImClamp((g_time - g_screen_t0 - 0.04f * i) / 0.2f, 0.f, 1.f);
        float old = g_alpha;
        g_alpha *= appear;
        bool sel = i == g_main;
        std::string label = upper(it.label);
        if (sel) label = "[" + label + "]";
        ImVec2 p(X(0.098f), y0 + step * i + shift);
        ImRect r(ImVec2(p.x - h * 0.3f, p.y), ImVec2(p.x + ImMax(tw(h, label), X(0.16f)), p.y + step));
        if (sel && more_on("hoverGlitch", false) && !more_on("reduceMotion", false) && fmodf(g_time, 0.9f) < 0.09f) p.x += (rand() % 7 - 3) * h * 0.06f;
        if (mouse_in(r) && mouse_moved() && !sel) { g_main = i; s_move(); }
        if (clicked(r)) { g_main = i; open = true; }
        float lw = gtext(h, p.x, p.y, !it.enabled ? RED_DIM : sel ? ORANGE : RED, label, sel);
        std::string b = badge(it.id);
        if (!b.empty() && it.id != "game") gtext(h * 0.62f, p.x + lw + h * 0.45f, p.y + h * 0.36f, sel ? MARKER : rgba(150, 20, 24), b);
        if (sel && it.id == "game" && it.enabled) {  // the game switches with left and right
            float a = h * 0.22f, x = p.x + tw(h, label) + h * 0.6f, cy = p.y + h * 0.62f;
            DL->AddTriangleFilled(ImVec2(x, cy), ImVec2(x + a * 1.2f, cy - a), ImVec2(x + a * 1.2f, cy + a), col(RED));
            DL->AddTriangleFilled(ImVec2(x + a * 3.6f, cy), ImVec2(x + a * 2.4f, cy - a), ImVec2(x + a * 2.4f, cy + a), col(RED));
        }
        g_alpha = old;
    }
    if (open) open_main(items[(size_t)g_main]);
    // What the item is, under the list, in the game's help colour.
    const std::string &help = items[(size_t)g_main].help;
    if (!help.empty()) {
        // A dark backing: the skyline's lit windows behind it must not eat the letters.
        float hh = gpara(U * 0.022f, X(0.098f), Y(0.745f), X(0.31f), HELP, help, 1.35f, false), m = U * 0.012f;
        ImRect back(ImVec2(X(0.098f) - m, Y(0.745f) - m * 0.6f), ImVec2(X(0.098f) + X(0.31f) + m, Y(0.745f) + hh + m * 0.4f));
        DL->AddRectFilled(back.Min, back.Max, col(rgba(6, 0, 1), 0.72f * g_alpha), m * 0.5f);
        gpara(U * 0.022f, X(0.098f), Y(0.745f), X(0.31f), HELP, help, 1.35f);
    }
    tips();
    hints({{0, upper(t("g.confirm")), "ENTER", [&] { open_main(items[(size_t)g_main]); }}, {1, upper(t("g.quit")), "ESC", [&] { open_main(items.back()); }},
           {}, {2, upper(t("g.keysHelp")), "F1", [] { proto_help(); }}});
}

// ---------------------------------------------------------------- a section: its list and panel
void activate(Item &it, float mouse_x = -1) {
    if (!it.enabled) return;
    if (it.kind == Item::KEY) {
        if (mouse_x >= 0) g_key_slot = mouse_x < X(0.6775f) ? 0 : 1;
        g_key_slot = ImClamp(g_key_slot, 0, (int)it.keys.size() - 1);
        g_capture.on = true;
        g_capture.action = it.action;
        g_capture.slot = g_key_slot;
        g_capture.armed = SDL_GetTicks() / 1000.0;
        s_ok();
        return;
    }
    if (it.run) { s_ok(); it.run(); return; }
    if (it.kind == Item::CELLS && mouse_x >= 0 && it.set) {
        float cw = U * 0.0105f, gap = U * 0.0092f, total = 11 * cw + 10 * gap, x0 = X(VX) - total / 2;
        if (mouse_x >= x0 - gap && mouse_x <= x0 + total + gap) {
            int cell = ImClamp((int)((mouse_x - x0 + gap / 2) / (cw + gap)), 0, 10);
            int v = it.lo + (it.hi - it.lo) * cell / 10;
            if (v != (int)it.current.num(it.lo)) { it.set(Json(v)); s_value(); }
            return;
        }
    }
    if (it.kind == Item::CHOICE || it.kind == Item::NUMBER || it.kind == Item::CELLS) {
        int dir = mouse_x >= 0 && fabsf(mouse_x - X(AL)) < rowh() * 0.6f ? -1 : 1;
        if (change(it, dir)) s_value();
    }
}

void edit_name() {
    ImGuiIO &io = ImGui::GetIO();
    auto chars = [](const std::string &s) { int n = 0; for (unsigned char c : s) n += (c & 0xc0) != 0x80; return n; };
    for (ImWchar ch : io.InputQueueCharacters)
        if (ch >= 32 && chars(g_edit) < 16) {
            char buf[5];
            g_edit.append(buf, ImTextCharToUtf8(buf, ch));
        }
    if (ImGui::IsKeyPressed(ImGuiKey_Backspace) && !g_edit.empty()) {
        size_t i = g_edit.size() - 1;
        while (i > 0 && ((unsigned char)g_edit[i] & 0xc0) == 0x80) --i;
        g_edit.erase(i);
    }
    bool done = ImGui::IsKeyPressed(ImGuiKey_Enter, false) || ImGui::IsKeyPressed(ImGuiKey_KeypadEnter, false);
    bool cancel = ImGui::IsKeyPressed(ImGuiKey_Escape, false);
    if (done) {
        std::string name = g_edit;
        while (!name.empty() && name.back() == ' ') name.pop_back();
        while (!name.empty() && name[0] == ' ') name.erase(0, 1);
        setV("player_name", Json(name));
        Json st = ST, p = st["profile"];
        if (p.is_null()) p = Json::object();
        p.set("name", name);
        st.set("profile", p);
        ST = st;
        s_ok();
    }
    if (done || cancel) {
        if (cancel) s_back();
        g_editing = false;
        SDL_StopTextInput(app_window());
    }
}

void now_playing(float y) {
    float h = U * 0.023f, x = X(LX), w = X(PX1) - X(LX) - X(0.01f);
    if (!g_player_wait.empty()) {
        gtext(h, x, y, ORANGE, upper(t("g.extracting")) + "  " + track_title(track_info(g_player_wait)), true, w);
        return;
    }
    bool playing = !g_player_id.empty() && g_player.s && !g_player.ended;
    std::string id = playing ? g_player_id : (V("menu_track").str().empty() ? "front_end_surround" : V("menu_track").str());
    gtext(h, x, y, RED, upper(playing ? t("g.nowPlaying") : t("g.launcherTrack")), false, w);
    gtext(h * 1.1f, x, y + h * 1.4f, ORANGE, track_title(track_info(id)), true, w);
    if (playing) {
        float total, at = track_seconds(g_player, &total);
        float cw = U * 0.0105f, gap = U * 0.0092f, cy = y + h * 3.1f;
        int v = total > 0 ? (int)(at / total * 11) : 0;
        for (int c = 0; c < 11; ++c) DL->AddRectFilled(ImVec2(x + c * (cw + gap), cy), ImVec2(x + c * (cw + gap) + cw, cy + h * 0.9f), col(c < v ? CELL : c == v ? CREAM : CELL_OFF), cw * 0.3f);
        gtext(h, x + 11 * (cw + gap) + h, cy - h * 0.12f, ORANGE, mmss(at) + " / " + mmss(total));
    }
}

void section() {
    Screen sc = screen_of(g_screen);
    if (sc.cats.empty()) { enter("main"); return; }
    int &ci = g_cat[g_screen];
    ci = ImClamp(ci, 0, (int)sc.cats.size() - 1);
    if (g_editing) edit_name();
    else {
        if (k_back()) { s_back(); enter("main"); return; }
        if (sc.cats.size() > 1 && k_next()) { ci = (ci + 1) % (int)sc.cats.size(); s_move(); }
        if (sc.cats.size() > 1 && k_prev()) { ci = (ci + (int)sc.cats.size() - 1) % (int)sc.cats.size(); s_move(); }
    }
    std::string cat = sc.cats[(size_t)ci].first, k = g_screen + ":" + cat;
    Content c = build(g_screen, cat);
    int n = (int)c.items.size();
    int &sel = g_row[k];
    void more_section(const std::string &cat, Content &c, int &sel);
    if (sel >= n) sel = n - 1;
    if (n && (sel < 0 || !selectable(c.items[(size_t)sel], c.style))) {
        int found = -1;
        for (int i = ImMax(sel, 0); i < n && found < 0; ++i)
            if (selectable(c.items[(size_t)i], c.style)) found = i;
        for (int i = 0; i < n && found < 0; ++i)
            if (selectable(c.items[(size_t)i], c.style)) found = i;
        sel = found;
    }
    if (g_screen == "archive")  // Triangle: a random entry
        for (auto &it : c.items)
            if (!it.alt && it.kind != Item::HEAD) {
                it.alt = [&sel, &c] {
                    std::vector<int> can;
                    for (size_t i = 0; i < c.items.size(); ++i)
                        if (selectable(c.items[i], c.style) && (int)i != sel) can.push_back((int)i);
                    if (!can.empty()) sel = can[(size_t)(rand() % can.size())];
                };
                it.alt_hint = t("g.randomEntry");
            }
    if (!g_editing) more_section(cat, c, sel);
    Item *cur = sel >= 0 && sel < n ? &c.items[(size_t)sel] : nullptr;
    if (!g_editing && cur) {
        auto move = [&](int dir) {
            for (int i = sel + dir; i >= 0 && i < n; i += dir)
                if (selectable(c.items[(size_t)i], c.style)) { sel = i; s_row(); return; }
        };
        if (k_up()) move(-1);
        if (k_down()) move(1);
        cur = &c.items[(size_t)sel];
        if (cur->kind == Item::KEY) {
            if (k_left()) { g_key_slot = ImMax(0, g_key_slot - 1); s_row(); }
            if (k_right()) { g_key_slot = ImMin((int)cur->keys.size() - 1, g_key_slot + 1); s_row(); }
        } else {
            if (k_left() && change(*cur, -1)) s_value();
            if (k_right() && change(*cur, 1)) s_value();
        }
        if (k_ok()) activate(*cur);
        if (k_alt() && cur->alt) { s_ok(); cur->alt(); }
    }
    // The title and the sections.
    float age = g_time - g_screen_t0, a = ease_out(ImClamp(age / 0.25f, 0.f, 1.f));
    title(sc.title);
    if (clicked(ImRect(ImVec2(X(0.08f), Y(0.215f)), ImVec2(X(0.3f), Y(0.27f))))) { s_back(); enter("main"); return; }
    float h = U * 0.03f, step = Y(0.041f);
    if (sc.cats.size() > 1 && mouse_in(ImRect(ImVec2(X(0.08f), Y(0.3f)), ImVec2(X(0.3f), Y(0.3f) + step * sc.cats.size())))) {
        float wheel = ImGui::GetIO().MouseWheel;
        if (wheel != 0) { ci = (ci + (wheel > 0 ? (int)sc.cats.size() - 1 : 1)) % (int)sc.cats.size(); s_move(); }
    }
    for (size_t i = 0; i < sc.cats.size(); ++i) {
        bool on = (int)i == ci;
        std::string label = on ? "[" + sc.cats[i].second + "]" : sc.cats[i].second;
        ImVec2 p(X(0.098f), Y(0.307f) + step * i);
        ImRect r(ImVec2(p.x - h * 0.3f, p.y), ImVec2(p.x + ImMax(tw(h, label), X(0.12f)), p.y + step));
        bool hv = !on && mouse_in(r);
        if (clicked(r) && !on) { ci = (int)i; s_move(); }
        gtext(h, p.x, p.y, on ? ORANGE : hv ? RED : RED_DIM, label, on, X(0.2f));
    }
    // The panel: where it is (the screen and the section), what the section counts.
    {
        float bh = U * 0.0135f;
        std::string crumbs = sc.title + "  ›  " + sc.cats[(size_t)ci].second;
        if (sel >= 0 && sel < n && !c.items[(size_t)sel].label.empty() && c.style != Content::ENTRIES) crumbs += "  ›  " + c.items[(size_t)sel].label;
        gtext(bh, X(LX), Y(0.0955f), RED_DIM, crumbs, false, X(0.3f));
        if (!c.header.empty() && c.style != Content::ENTRIES) gtext(bh, X(PX1) - X(0.012f) - ImMin(tw(bh, c.header), X(0.15f)), Y(0.0955f), MARKER, c.header, false, X(0.15f));
    }
    float old = g_alpha;
    g_alpha *= a;
    if (!n && !c.empty.empty()) gpara(U * 0.024f, X(LX), Y(0.16f), X(PX1) - X(LX) - X(0.02f), ORANGE, c.empty, 1.45f);
    int click = -1;
    std::string help;
    if (c.style == Content::ENTRIES) {
        if (!c.header.empty()) {
            float hh = U * 0.024f, hw = tw(hh, c.header);
            gtext(hh, (X(PX0) + X(PX1)) / 2 - hw / 2, Y(0.104f), ORANGE, c.header, true);
        }
        if (n) click = list(k, c.items, c.style, Y(0.152f), Y(0.872f), Y(0.135f), sel);
    } else if (c.style == Content::DETAIL) {
        // Entries with pictures (the bestiary) get a taller box under a shorter list.
        bool pictures = std::any_of(c.items.begin(), c.items.end(), [](const Item &i) { return !i.picture.empty(); });
        if (n) click = list(k, c.items, c.style, Y(0.112f), pictures ? Y(0.40f) : Y(0.50f), rowh(), sel);
        if (sel >= 0 && sel < n) detail_box(c.items[(size_t)sel], pictures ? Y(0.425f) : Y(0.525f), Y(0.872f));
    } else {
        float top = preview(c);
        if (n) click = list(k, c.items, c.style, top, Y(0.775f), rowh(), sel);
        if (sel >= 0 && sel < n) help = c.items[(size_t)sel].help;
        if (g_screen == "music") now_playing(Y(0.795f));
        else if (!help.empty()) {
            gline(X(LX), Y(0.784f), X(PX1) - X(0.015f), Y(0.784f), RED_FAINT);
            DL->PushClipRect(ImVec2(X(PX0), Y(0.79f)), ImVec2(X(PX1), Y(0.886f)), true);
            gpara(U * 0.0235f, X(LX), Y(0.792f), X(PX1) - X(LX) - X(0.015f), HELP, help, 1.3f);
            DL->PopClipRect();
        }
    }
    g_alpha = old;
    if (click >= 0 && click < n && !g_editing) activate(c.items[(size_t)click], ImGui::GetIO().MousePos.x);
    // The hints.
    cur = sel >= 0 && sel < n ? &c.items[(size_t)sel] : nullptr;
    std::string ok;
    if (cur && cur->enabled) {
        if (!cur->run_hint.empty()) ok = cur->run_hint;
        else if (cur->kind == Item::ACTION && cur->run) ok = t("g.select");
        else if (cur->kind == Item::CHOICE || cur->kind == Item::CELLS || cur->kind == Item::NUMBER) ok = cur->run ? t("g.take") : t("g.change");
    }
    std::vector<Hint> hs = {{1, upper(t("g.back")), "ESC", [] { s_back(); enter("main"); }},
                            {2, cur && cur->alt ? upper(cur->alt_hint) : "", "BACKSPACE", [cur] { if (cur && cur->alt) { s_ok(); cur->alt(); } }},
                            {0, upper(ok), "ENTER", [cur] { if (cur) activate(*cur); }}};
    if (sc.cats.size() > 1) hs.push_back({3, upper(t("g.section")), "TAB", [&ci, &sc] { ci = (ci + 1) % (int)sc.cats.size(); s_move(); }});
    if (g_editing) hs = {{1, upper(t("g.cancel")), "ESC", nullptr}, {0, "", nullptr, nullptr}, {0, upper(t("g.save")), "ENTER", nullptr}};
    hints(hs);
}

// ---------------------------------------------------------------- the splash
void splash() {
    if (g_splash_t0 < 0) g_splash_t0 = g_time;
    float age = g_time - g_splash_t0;
    Tex *glow = fe("glow2", true);
    if (glow) image(glow, ImRect(ImVec2(X(0.30f), Y(0.22f)), ImVec2(X(0.76f), Y(0.80f))), ImVec4(1, 1, 1, 0.9f));
    float flicker = age < 0.9f ? (rand() % 100 < 70 ? 1.f : 0.3f) * ImClamp(age / 0.5f, 0.f, 1.f) : 1.f;
    float lw = X(0.453f), lh = lw * 0.25f, cx = X(0.5f), cy = Y(0.47f);
    ImRect lr(ImVec2(cx - lw / 2, cy - lh / 2), ImVec2(cx + lw / 2, cy + lh / 2));
    float old = g_alpha;
    g_alpha *= flicker;
    logo(lr, 1.f);
    g_alpha = old;
    float h = U * 0.026f, r = U * 0.015f;
    std::string label = upper(t("g.toContinue"));
    float blink = age < 1.2f ? 0 : 0.65f + 0.35f * sinf(g_time * 3);
    g_alpha *= blink;
    float y = Y(0.837f), bw = keyboard_icons() ? r * 2.4f + tw(r * 1.15f, "ENTER") : r * 2;
    float x = X(0.5f) - (bw + r * 0.55f + tw(h, label)) / 2;
    bw = button(x, y, r, 0, RED);
    gtext(h, x + bw + r * 0.55f, y - h * 0.62f, RED, label);
    g_alpha = old;
    bool go = age > 0.4f && free_input() && ((ImGui::IsMouseClicked(0) && !ImGui::IsMouseHoveringRect(lr.Min, lr.Max)) || k_ok() || k_back());  // clicks on the logo: a secret
    for (int k = ImGuiKey_NamedKey_BEGIN; k < ImGuiKey_NamedKey_END && !go && age > 0.4f && free_input(); ++k)
        if (k < ImGuiKey_MouseLeft && ImGui::IsKeyPressed((ImGuiKey)k, false)) go = true;
    if (go) { sfx("ui_fe_main_select"); enter("main"); }
}
std::vector<std::string> wrap(float h, const std::string &s, float width);
void more_film_close();
void more_cinema_stop();
void film_close() {
    more_cinema_stop();
    more_film_close();
    video_close();
    g_film.end_at = -1;
    s_back();
}
void film_frame() {
    video_tick();
    DL->AddRectFilled(ImVec2(0, 0), ImVec2(W_, H_), col(rgba(0, 0, 0)));
    int vw, vh;
    SDL_Texture *tex = video_texture(&vw, &vh);
    ImRect area(ImVec2(X(0.03f), Y(0.085f)), ImVec2(X(0.97f), Y(0.74f)));
    float a = vw > 0 && vh > 0 ? (float)vw / vh : 2.22f, w = area.GetWidth(), h = w / a;
    if (h > area.GetHeight()) h = area.GetHeight(), w = h * a;
    ImVec2 c = area.GetCenter();
    ImRect r(ImVec2(c.x - w / 2, c.y - h / 2), ImVec2(c.x + w / 2, c.y + h / 2));
    if (tex) DL->AddImage((ImTextureID)(intptr_t)tex, r.Min, r.Max);
    brackets(ImRect(ImVec2(r.Min.x - U * 0.01f, r.Min.y - U * 0.01f), ImVec2(r.Max.x + U * 0.01f, r.Max.y + U * 0.01f)), U * 0.03f, RED_LINE, 2);
    float th = U * 0.024f;
    gtext(th, r.Min.x, r.Min.y - U * 0.01f - th * 1.6f, RED, g_film.title, true, r.GetWidth());
    float now = video_position(), d = video_duration();
    // The subtitles at their times (spread over the film where the game gave none).
    if (g_film.subs) {
        std::string line;
        for (size_t i = 0; i < g_film.lines.size(); ++i) {
            float t0 = g_film.times[i].first, t1 = g_film.times[i].second;
            if (t0 < 0 || t1 < 0) t0 = d * i / g_film.lines.size(), t1 = d * (i + 1) / g_film.lines.size();
            if (now >= t0 && now <= t1) line = g_film.lines[i];
        }
        if (!line.empty()) {
            float sh = U * 0.03f * more_int("subSize", 100) / 100.f;
            auto lines = wrap(sh, line, X(0.8f));
            float y = more_str("subPos", "under") == "over" ? r.Max.y - sh * 1.3f * lines.size() - U * 0.02f : r.Max.y + U * 0.025f;
            std::string sc = more_str("subColor", "cream");
            ImVec4 c = sc == "white" ? rgba(255, 255, 255) : sc == "yellow" ? rgba(255, 230, 90) : sc == "red" ? RED : CREAM;
            for (auto &l : lines) {
                if (more_on("subBack", false)) DL->AddRectFilled(ImVec2(X(0.5f) - tw(sh, l) / 2 - sh * 0.3f, y - sh * 0.05f), ImVec2(X(0.5f) + tw(sh, l) / 2 + sh * 0.3f, y + sh * 1.25f), col(rgba(0, 0, 0), 0.7f));
                gtext(sh, X(0.5f) - tw(sh, l) / 2, y, c, l, true);
                y += sh * 1.3f;
            }
        }
    }
    // The time line: a click there goes to that moment.
    float by = Y(0.872f), x0 = X(0.1f), x1 = X(0.86f), bh = ImMax(2.f, U * 0.005f);
    DL->AddRectFilled(ImVec2(x0, by - bh / 2), ImVec2(x1, by + bh / 2), col(CELL_OFF));
    float f = d > 0 ? ImClamp(now / d, 0.f, 1.f) : 0;
    DL->AddRectFilled(ImVec2(x0, by - bh / 2), ImVec2(x0 + (x1 - x0) * f, by + bh / 2), col(RED));
    DL->AddCircleFilled(ImVec2(x0 + (x1 - x0) * f, by), bh * 1.6f, col(CREAM));
    gtext(U * 0.02f, x1 + U * 0.015f, by - U * 0.013f, ORANGE, mmss(now) + " / " + mmss(d));
    ImRect bar(ImVec2(x0, by - U * 0.015f), ImVec2(x1, by + U * 0.015f));
    if (clicked(bar) && d > 0) video_seek((ImGui::GetIO().MousePos.x - x0) / (x1 - x0) * d);
    if (video_paused()) {
        float ph = U * 0.06f;
        std::string p = upper(t("g.paused"));
        DL->AddRectFilled(r.Min, r.Max, col(rgba(0, 0, 0), 0.45f));
        gtext(ph, c.x - tw(ph, p) / 2, c.y - ph * 0.6f, CREAM, p, true);
    }
    if (k_back()) { film_close(); return; }
    if (key(ImGuiKey_F12, false)) g_shot_wanted = true;
    if (k_ok() || clicked(r)) { video_pause(!video_paused()); s_ok(); }
    if (k_left()) { video_seek(now - 5); s_row(); }
    if (k_right()) { video_seek(now + 5); s_row(); }
    if (k_alt() || key(ImGuiKey_S, false)) { g_film.subs = !g_film.subs; s_value(); }
    if (video_ended()) {
        if (g_film.end_at < 0) g_film.end_at = g_time;
        bool more_cinema_next();
        if (g_time - g_film.end_at > 0.8f) {
            if (more_cinema_next()) return;  // the cinema: the next film
            film_close();
            return;
        }
    }
    hints({{1, upper(t("g.back")), "ESC", [] { film_close(); }},
           {0, upper(video_paused() ? t("g.resume") : t("g.pauseAct")), "ENTER", [] { video_pause(!video_paused()); }},
           {4, upper(t("g.rewind")), "← →", nullptr},
           {2, upper(g_film.subs ? t("g.subsOff") : t("g.subsOn")), "S", [] { g_film.subs = !g_film.subs; }}});
}

void proto_help() {
    ask(t("g.keysTitle"), t("g.keysText"), t("g.keysList"), t("g.gotIt"), nullptr);
}

// The screen saver: after a few idle minutes the menu gives way to the logo over the film and the
// game's tips; any key, click or button brings it back (and does nothing else).
void attract() {
    static float t0 = -1;
    if (t0 < 0) t0 = g_time;
    float a = ease_out(ImClamp((g_time - t0) / 1.5f, 0.f, 1.f));
    float old = g_alpha;
    g_alpha = a;
    DL->AddRectFilled(ImVec2(0, 0), ImVec2(W_, H_), col(rgba(1, 0, 1)));
    video(ImRect(ImVec2(X(0.15f), Y(0.05f)), ImVec2(X(0.85f), Y(0.95f))), 0.9f);
    if (Tex *glow = fe("glow2", true)) image(glow, ImRect(ImVec2(X(0.25f), Y(0.12f)), ImVec2(X(0.75f), Y(0.7f))), ImVec4(1, 1, 1, 0.7f));
    float lw = X(0.38f), lh = lw * 0.25f, drift = sinf(g_time * 0.3f) * Y(0.01f);
    ImRect lr(ImVec2(X(0.5f) - lw / 2, Y(0.36f) - lh / 2 + drift), ImVec2(X(0.5f) + lw / 2, Y(0.36f) + lh / 2 + drift));
    if (more_str("saverStyle", "logo") == "clock") {
        char b[16];
        time_t now = time(nullptr);
        struct tm tmv;
#ifdef _WIN32
        localtime_s(&tmv, &now);
#else
        localtime_r(&now, &tmv);
#endif
        strftime(b, sizeof b, "%H:%M", &tmv);
        float ch = U * 0.16f;
        gtext(ch, X(0.5f) - tw(ch, b) / 2, Y(0.3f), CREAM, b, true);
    } else logo(lr, 1.f);
    const Json &hs = LORE["hints"];
    if (hs.size()) {
        int i = (int)(g_time / 10.f) % (int)hs.size();
        float phase = fmodf(g_time, 10.f), fade = ImClamp(ImMin(phase / 0.6f, (10.f - phase) / 0.6f), 0.f, 1.f);
        g_alpha = a * fade;
        std::string head_ = upper(t("tipN", {{"n", std::to_string(i + 1)}, {"total", std::to_string(hs.size())}}));
        float hh = U * 0.02f;
        gtext(hh, X(0.5f) - tw(hh, head_) / 2, Y(0.55f), RED, head_);
        float w = X(0.5f), body = U * 0.026f;
        gpara(body, X(0.25f), Y(0.55f) + hh * 1.8f, w, BODY_TEXT, hs[(size_t)i].str(), 1.4f);
    }
    g_alpha = a * (0.55f + 0.45f * sinf(g_time * 2.5f));
    std::string any = upper(t("g.anyKey"));
    float h = U * 0.024f;
    gtext(h, X(0.5f) - tw(h, any) / 2, Y(0.84f), RED, any);
    g_alpha = old;
    if (!g_attract) t0 = -1;
}

// The game's glitch over the window (starting the game, the secret code).
void glitch() {
    float age = g_time - g_glitch_t0;
    if (age < 0 || age > 1.1f) return;
    float k = 1 - age / 1.1f;
    DL = ImGui::GetForegroundDrawList();
    DL->AddRectFilled(ImVec2(0, 0), ImVec2(W_, H_), col(RED, 0.10f * k));
    for (int i = 0; i < 18; ++i) {
        float y = (rand() % 1000) / 1000.f * H_, hh = (1 + rand() % 14) * H_ / 600, x = (rand() % 1000) / 1000.f * W_ * 0.6f;
        ImVec4 c = i % 3 == 0 ? CREAM : i % 3 == 1 ? RED : rgba(1, 0, 1);
        DL->AddRectFilled(ImVec2(x, y), ImVec2(x + W_ * (0.1f + (rand() % 100) / 160.f), y + hh), col(c, (i % 3 == 2 ? 0.8f : 0.35f) * k));
    }
}

// Keys that work everywhere: F1 the keys, F5 play, F12 a picture of the window, M mute, - and = the
// music's volume, and a code from older games.
bool g_shot_wanted = false;
bool more_hotkeys();
void hotkeys() {
    if (g_editing) return;
    if (more_hotkeys()) return;
    if (key(ImGuiKey_F5, false)) { g_glitch_t0 = g_time; play(); }
    if (key(ImGuiKey_F1, false)) { s_ok(); proto_help(); }
    if (key(ImGuiKey_F12, false)) g_shot_wanted = true;
    if (key(ImGuiKey_F11, false) || (ImGui::GetIO().KeyAlt && key(ImGuiKey_Enter, false))) {  // full screen (borderless) or a window
        bool fs = V("launcher_fullscreen").is_null() || V("launcher_fullscreen").truthy();
        setV("launcher_fullscreen", Json(!fs));
    }
    if (key(ImGuiKey_M, false)) {
        g_muted = !g_muted;
        if (g_muted) more_count("mutes");
        toast(t(g_muted ? "g.muted" : "g.unmuted"));
    }
    int dv = (key(ImGuiKey_Equal) || key(ImGuiKey_KeypadAdd)) ? 10 : (key(ImGuiKey_Minus) || key(ImGuiKey_KeypadSubtract)) ? -10 : 0;
    if (dv) {
        int v = ImClamp((V("music_volume").is_null() ? 60 : (int)V("music_volume").num()) + dv, 0, 100);
        setV("music_volume", Json(v));
        g_muted = false;
        s_value();
        void more_osd(const std::string &, float);
    more_osd(upper(t("g.volumeIs", {{"n", std::to_string(v)}})), v / 100.f);
    }
    // Up, up, down, down, left, right, left, right, B, A.
    static const ImGuiKey code[] = {ImGuiKey_UpArrow, ImGuiKey_UpArrow, ImGuiKey_DownArrow, ImGuiKey_DownArrow, ImGuiKey_LeftArrow,
                                    ImGuiKey_RightArrow, ImGuiKey_LeftArrow, ImGuiKey_RightArrow, ImGuiKey_B, ImGuiKey_A};
    static int at = 0;
    for (ImGuiKey k : {ImGuiKey_UpArrow, ImGuiKey_DownArrow, ImGuiKey_LeftArrow, ImGuiKey_RightArrow, ImGuiKey_B, ImGuiKey_A})
        if (ImGui::IsKeyPressed(k, false)) {
            at = k == code[at] ? at + 1 : k == code[0] ? 1 : 0;
            if (at == 10) {
                at = 0;
                g_glitch_t0 = g_time;
                sfx("ui_fe_main_select");
                toast(t("g.konami"), "ok");
                more_count("konami");
            }
        }
}

#include "proto_more.inc"
#include "proto_cool.inc"
#include "proto_games.inc"
#include "proto_hundred.inc"
}  // namespace

// ================================================================ the window's parts
void proto_quit() { more_closing(); }
void proto_touch() {  // any input: the screen saver goes, the idle time starts again
    if (g_attract) g_wake_until = g_time + 0.35f;
    g_idle_from = g_time;
}
bool proto_screenshot_wanted() {
    bool w = g_shot_wanted;
    if (w) more_count("shots");
    g_shot_wanted = false;
    return w;
}

void proto_go(const std::string &where) {
    static const std::map<std::string, std::string> OLD = {
        {"home", "main"}, {"graphics", "settings:graphics"}, {"display", "settings:display"}, {"controls", "settings:keys"}, {"gamepad", "settings:pad"},
        {"mods", "extras:mods"}, {"news", "extras:updates"}, {"folder", "extras:folder"}};
    std::string w = where;
    if (auto it = OLD.find(w); it != OLD.end()) w = it->second;
    size_t colon = w.find(':');
    std::string screen = w.substr(0, colon);
    if (colon != std::string::npos) {
        Screen sc = screen_of(screen);
        for (size_t i = 0; i < sc.cats.size(); ++i)
            if (sc.cats[i].first == w.substr(colon + 1)) g_cat[screen] = (int)i;
    }
    if (screen == "splash" && !V("splash").is_null() && !V("splash").truthy()) screen = "main";
    if (screen == "attract") { screen = "main"; g_idle_from = -1000; }  // the screen saver now (tests)
    if (screen == "console" || screen == "palette" || screen == "game" || screen == "web") {  // the Laboratory's modals (tests)
        std::string what = screen, arg = colon != std::string::npos ? w.substr(colon + 1) : "";
        screen = "main";
        g_screen.clear();
        enter(screen);
        if (what == "console") { modal(M_CONSOLE); console_run("help"); console_run("version"); }
        else if (what == "palette") palette_open(false);
        else if (what == "web") web_open();
        else game_start(arg);
        return;
    }
    if (screen != "splash" && screen != "main" && screen_of(screen).cats.empty()) screen = "main";
    g_screen.clear();
    enter(screen);
    if (screen == "splash") g_splash_t0 = -1;
}

void proto_frame(float W, float H) {
    W_ = W, H_ = H, U = ImMin(H, W * 0.6f) * more_int("textScale", 100) / 100.f;
    more_begin();
    more_vertices_begin();
    {
        std::string file;
        {
            std::lock_guard<std::mutex> g(g_avatar_lock);
            file.swap(g_avatar_file);
        }
        if (!file.empty()) act("avatar", obj({{"path", Json(file)}}), [](const Json &) { toast(t("g.avatarSet")); });
    }
    if (video_active()) {  // a film: only it
        g_attract = false;
        g_idle_from = g_time;
        film_frame();
        more_pace();
        return;
    }
    int saver = more_int("saverAfter", 150);
    g_attract = saver > 0 && g_screen != "splash" && g_time - g_idle_from > saver && !ST["launch"]["running"].truthy() && !g_block_input && !g_editing &&
                !g_capture.on && !more_modal();
    if (g_attract && more_str("saverStyle", "logo") == "tour") {  // a tour of the sections instead of the logo
        static float next = 0;
        if (g_time > next) {
            next = g_time + 8;
            auto all = screens();
            const Screen &sc = all[(size_t)(rand() % all.size())];
            if (!sc.cats.empty()) g_cat[sc.id] = rand() % (int)sc.cats.size();
            g_screen.clear();
            enter(sc.id);
        }
        g_attract = false;
        more_count("saverSecs");
    }
    hotkeys();
    bool panel = g_screen != "main" && g_screen != "splash";
    float a = ease_out(ImClamp((g_time - g_screen_t0) / 0.25f, 0.f, 1.f));
    chrome(panel, a, g_screen != "splash");
    bool hide = more_on("hideUi", false) && g_screen != "splash";
    if (hide) {  // only the wallpaper: H or a click brings the menus back
        if (panel) video(ImRect(ImVec2(X(0.24f), Y(0.08f)), ImVec2(X(0.76f), Y(0.90f))), 1.f);
    } else {
        if (g_screen != "splash" && !more_on("minimal", false)) band();
        if (g_screen == "splash") splash();
        else if (g_screen == "main") main_menu();
        else section();
    }
    // A screen change: a band of static sweeping down, as the game's menus cut.
    float age = g_time - g_screen_t0;
    if (age < 0.22f) {
        float y = Y(0.09f) + (Y(0.89f) - Y(0.09f)) * (age / 0.22f);
        for (int i = 0; i < 10; ++i) {
            float yy = y + (rand() % 40 - 20) * H_ / 900, xx = X((rand() % 1000) / 1000.f);
            DL->AddRectFilled(ImVec2(xx, yy), ImVec2(xx + X(0.05f + (rand() % 100) / 600.f), yy + ImMax(1.f, H_ / 600)), col(RED, 0.25f));
        }
    }
    if (g_attract) attract();
    glitch();
    DL = ImGui::GetWindowDrawList();
    more_end();
    more_vertices_end();
    more_pace();
}

void proto_audio(bool minimised) {
    bool game = ST["launch"]["running"].truthy();
    bool menu_on = V("menu_music").is_null() || V("menu_music").truthy();
    std::string path = ST["music"].str();
    bool film = video_active();
    bool player = g_player.s && !g_player.ended && !game && !minimised && !film;
    bool menu = menu_on && !path.empty() && !game && !minimised && !player && !film;
    if (menu && g_menu.path != path && !g_audio_failed) track_load(g_menu, path, true);
    float v = 0.62f * volume();
    track_pump(g_menu, menu ? v : 0.f, 0.8f);
    track_pump(g_player, player ? v : 0.f, 4.f);
    if (g_player.s && g_player.ended && !g_user_stop && g_player_wait.empty()) {  // the playlist goes on
        g_user_stop = true;
        std::string next = next_track(g_player_id);
        if (!next.empty()) play_track(next);
    }
    if (g_player.s && g_player.ended && g_player.gain <= 0) { track_free(g_player); g_player_id.clear(); }
}

// ================================================================ the game's dialog («ВНИМАНИЕ») and notices
namespace {
// Lines of at most `width`, broken between words.
std::vector<std::string> wrap(float h, const std::string &s, float width) {
    std::vector<std::string> out;
    std::string line, word;
    auto flush_word = [&] {
        if (word.empty()) return;
        std::string next = line.empty() ? word : line + " " + word;
        if (!line.empty() && tw(h, next) > width) { out.push_back(line); line = word; }
        else line = next;
        word.clear();
    };
    for (char ch : s) {
        if (ch == ' ') flush_word();
        else if (ch == '\n') { flush_word(); out.push_back(line); line.clear(); }
        else word += ch;
    }
    flush_word();
    if (!line.empty()) out.push_back(line);
    return out;
}
}  // namespace

int proto_dialog(float W, float H, float a, const std::string &head, const std::string &body, const std::string &list, const std::string &yes, bool live) {
    W_ = W, H_ = H, U = ImMin(H, W * 0.6f) * more_int("textScale", 100) / 100.f;
    float old = g_alpha;
    g_alpha = a;
    DL->AddRectFilled(ImVec2(0, 0), ImVec2(W, H), col(rgba(1, 0, 1, 0.78f)));
    float w = ImMin(X(0.41f), W - 32 * S), h1 = U * 0.026f, pad = U * 0.03f;
    std::vector<std::string> lines = wrap(h1, upper(body), w - pad * 2);
    int list_lines = list.empty() ? 0 : 1;
    for (char c : list) list_lines += c == '\n';
    float lh = h1 * 1.25f, list_h = list.empty() ? 0 : ImMin(Y(0.42f), list_lines * U * 0.02f * 1.5f + pad * 0.6f);
    float h = pad * 2.2f + lines.size() * lh + (list_h ? pad * 0.6f + list_h : 0) + pad * 2.4f;
    float x = (W - w) / 2, y = (H - h) / 2 + (1 - ease_out(a)) * U * 0.01f;
    ImRect r(ImVec2(x, y), ImVec2(x + w, y + h));
    // The red glow behind it, its scan lines, the frame with its corners.
    for (int i = 1; i <= 10; ++i) {  // a soft red glow around it
        float e = U * 0.007f * i;
        DL->AddRect(ImVec2(x - e, y - e), ImVec2(x + w + e, y + h + e), col(rgba(150, 0, 6), 0.075f * (1 - i / 11.f)), 0, U * 0.007f);
    }
    DL->AddRectFilled(r.Min, r.Max, col(rgba(6, 0, 1), 0.96f));
    for (float yy = y; yy < y + h; yy += ImMax(2.f, H / 300)) DL->AddRectFilled(ImVec2(x, yy), ImVec2(x + w, yy + 1), col(rgba(90, 0, 4), 0.12f));
    DL->AddRect(r.Min, r.Max, col(RED_LINE), 0, ImMax(1.f, H / 700));
    brackets(ImRect(ImVec2(x - U * 0.006f, y - U * 0.006f), ImVec2(x + w + U * 0.006f, y + h + U * 0.006f)), U * 0.025f, RED, 2.5f);
    // The title between two hatched stripes.
    std::string title = upper(head.empty() ? t("g.attention") : head);
    float th = U * 0.022f, tww = tw(th, title), ty = y + pad * 0.45f;
    gtext(th, x + (w - tww) / 2, ty, RED, title, true);
    float sh = th * 0.7f, sy = ty + (th * 1.2f - sh) / 2;
    hatch(ImRect(ImVec2(x + pad * 0.5f, sy), ImVec2(x + (w - tww) / 2 - pad * 0.5f, sy + sh)), sh * 0.5f, RED_LINE);
    hatch(ImRect(ImVec2(x + (w + tww) / 2 + pad * 0.5f, sy), ImVec2(x + w - pad * 0.5f, sy + sh)), sh * 0.5f, RED_LINE);
    float cy = y + pad * 2.2f;
    for (auto &ln : lines) {
        gtext(h1, x + (w - tw(h1, ln)) / 2, cy, ORANGE, ln, true);
        cy += lh;
    }
    if (list_h) {
        cy += pad * 0.6f;
        ImRect lr(ImVec2(x + pad, cy), ImVec2(x + w - pad, cy + list_h));
        DL->AddRectFilled(lr.Min, lr.Max, col(rgba(0, 0, 0, 0.5f)));
        DL->PushClipRect(lr.Min, lr.Max, true);
        float ly = cy + pad * 0.3f, s2 = U * 0.02f;
        size_t from = 0;
        while (from <= list.size()) {
            size_t nl = list.find('\n', from);
            std::string ln = list.substr(from, nl == std::string::npos ? std::string::npos : nl - from);
            text(MONO, s2 / S, lr.Min.x + pad * 0.4f, ly, col(QUIET), ln, 0, lr.GetWidth() - pad * 0.8f);
            ly += s2 * 1.5f;
            if (nl == std::string::npos) break;
            from = nl + 1;
        }
        DL->PopClipRect();
        cy += list_h;
    }
    // The answers: Circle on the left, Cross on the right (as the game's «ДАЛЕЕ ✕»).
    float by = y + h - pad * 1.1f, gr = U * 0.014f, bh = U * 0.024f;
    std::string no = upper(t("g.cancel")), ok = upper(yes.empty() ? t("g.next") : yes);
    int answer = -1;
    float nx = x + pad;
    ImRect nr(ImVec2(nx - gr, by - gr), ImVec2(nx + gr * 5 + tw(bh, no), by + gr));
    bool nh = live && ImGui::IsMouseHoveringRect(nr.Min, nr.Max);
    float nbw = button(nx, by, gr, 1, nh ? ORANGE : RED);
    gtext(bh, nx + nbw + gr * 0.55f, by - bh * 0.62f, nh ? ORANGE : RED, no, nh);
    float kw = keyboard_icons() ? ImMax(gr * 2.4f, tw(gr * 1.15f, "ENTER") + gr * 1.2f) : gr * 2;
    float okw = tw(bh, ok), ox = x + w - pad - kw - gr * 0.55f - okw;
    ImRect orr(ImVec2(ox - gr, by - gr), ImVec2(x + w - pad + gr, by + gr));
    bool oh = live && ImGui::IsMouseHoveringRect(orr.Min, orr.Max);
    gtext(bh, ox, by - bh * 0.62f, oh ? CREAM : ORANGE, ok, true);
    button(x + w - pad - kw, by, gr, 0, oh ? CREAM : ORANGE);
    if (live) {
        if ((nh && ImGui::IsMouseClicked(0)) || ImGui::IsKeyPressed(ImGuiKey_GamepadFaceRight, false)) answer = 0;
        if ((oh && ImGui::IsMouseClicked(0)) || ImGui::IsKeyPressed(ImGuiKey_GamepadFaceDown, false)) answer = 1;
    }
    if (answer == 1) s_ok();
    if (answer == 0) s_back();
    g_alpha = old;
    return answer;
}

void proto_toast(float W, float H, float a, const std::string &msg, const std::string &kind) {
    {
        static std::string last;
        if (msg != last) { last = msg; if (more_on("toastSound", false)) sfx_pitch("ui_fe_ht_nav", 1.3f); }
    }
    W_ = W, H_ = H, U = ImMin(H, W * 0.6f) * more_int("textScale", 100) / 100.f;
    float old = g_alpha;
    g_alpha = a;
    // In the right column, under the frame's top line: the panel stays readable.
    float h = U * 0.02f, pad = U * 0.014f, x0 = X(0.806f), x1 = X(0.985f);
    std::vector<std::string> lines = wrap(h, upper(msg), x1 - x0 - pad * 2);
    float bh = lines.size() * h * 1.3f + pad * 1.4f, y = Y(0.108f) - (1 - a) * U * 0.01f;
    ImRect r(ImVec2(x0, y), ImVec2(x1, y + bh));
    DL->AddRectFilled(r.Min, r.Max, col(rgba(10, 0, 1), 0.95f));
    DL->AddRectFilled(r.Min, ImVec2(r.Min.x + ImMax(2.f, U * 0.004f), r.Max.y), col(kind == "bad" ? RED : kind == "ok" ? CREAM : MARKER));
    brackets(r, U * 0.012f, RED_LINE, 1.5f);
    float cy = y + pad * 0.7f;
    for (auto &l : lines) {
        gtext(h, x0 + pad, cy, kind == "bad" ? RED : kind == "ok" ? CREAM : ORANGE, l);
        cy += h * 1.3f;
    }
    g_alpha = old;
}
