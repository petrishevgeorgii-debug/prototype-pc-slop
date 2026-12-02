// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE launcher, the native window: the game's own main menu movie (protomainmenu.gfx, with
// its overlay, buttons and fonts) played by gfx.cpp on a thread of its own and drawn as a picture
// under the launcher's menu. The files are the player's (scripts/launcher_gfx.py makes them ready
// in <artDir>/gfx: the port's own versions of the menus first, so the mods' looks come with them);
// without them the launcher draws its menu itself, as before.
#include "app.h"
#include "gfx.h"

#include <chrono>
#include <condition_variable>
#include <cstring>
#include <fstream>
#include <map>
#include <mutex>
#include <sstream>
#include <thread>

namespace {

std::string slurp(const std::string &path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return {};
    std::stringstream ss;
    ss << f.rdbuf();
    return ss.str();
}

// The alpha mod's menus: what is red in the game's menus is the HUD's bone, the chosen row (orange)
// white, the dim red the evening's gold; as the port's presenter does it in the game (post_process
// .frag, menu_alpha), here on the movie's own picture.
void alpha_colours(std::vector<uint8_t> &px) {
    for (size_t i = 0; i < px.size(); i += 4) {
        const float a = px[i + 3] / 255.f;
        if (a <= 0.f) continue;
        float r = px[i] / 255.f / a, g = px[i + 1] / 255.f / a, b = px[i + 2] / 255.f / a;
        r = r > 1 ? 1 : r, g = g > 1 ? 1 : g, b = b > 1 ? 1 : b;
        const float most = ImMax(r, ImMax(g, b)), span = ImMax(most - ImMin(r, ImMin(g, b)), 1e-4f);
        const float hue = 60.f * (g - b) / span;
        auto smooth = [](float e0, float e1, float x) { float t = ImClamp((x - e0) / (e1 - e0), 0.f, 1.f); return t * t * (3 - 2 * t); };
        const float w = (most - 1e-6f <= r ? 1.f : 0.f) * (1 - smooth(36, 44, hue)) * (1 - smooth(12, 28, -hue)) * smooth(0.18f, 0.45f, span / ImMax(most, 1e-4f));
        if (w <= 0.f) continue;
        const float orange = ImClamp(g / ImMax(r, 1e-4f), 0.f, 1.f);
        const float f = 0.95f * powf(r, 1.45f);
        const float bright = f + (1 - f) * orange * smooth(0.3f, 0.9f, r);
        const float pale[3] = {0.9255f + (0.9804f - 0.9255f) * orange, 0.9020f + (0.9725f - 0.9020f) * orange, 0.8235f + (0.9490f - 0.8235f) * orange};
        const float gold[3] = {1.25f, 0.875f, 0.45f};
        const float k = 1 - smooth(0.18f, 0.5f, bright);
        float c[3] = {r, g, b};
        for (int j = 0; j < 3; ++j) {
            const float to = (pale[j] + (gold[j] - pale[j]) * k) * bright;
            c[j] = ImClamp(c[j] + (to - c[j]) * w, 0.f, 1.f);
            px[i + (size_t)j] = (uint8_t)(c[j] * a * 255.f + 0.5f);
        }
    }
}

struct Menu {
    std::thread th;
    std::mutex m;
    std::condition_variable cv;
    bool quit = false, want = false;
    int w = 0, h = 0;                                       // the picture wanted, in pixels
    std::vector<std::function<void(Gfx::Player &)>> asks;
    std::vector<std::string> watch;                         // the parts whose boxes are wanted
    // from the thread
    int state = 0;                                          // 0 loading, 1 playing, -1 none
    std::vector<uint8_t> front;
    int fw = 0, fh = 0;
    bool fresh = false, alpha = false;
    float stage_w = 1280, stage_h = 720;
    std::map<std::string, ImVec4> boxes;                    // in stage pixels
    // the main thread's
    std::string dir, stamp;
    SDL_Texture *tex = nullptr;
    int tw = 0, th_ = 0;
    ImRect shown;                                           // where the stage was drawn
    double checked = -10;

    void run(std::string folder) {
        Gfx::Library lib;
        lib.read_movie = [folder](const std::string &name) {
            std::string s = slurp(folder + "/" + name);
            return std::vector<uint8_t>(s.begin(), s.end());
        };
        lib.read_image = [folder](const std::string &name, Gfx::Image &out) {
            std::string s = slurp(folder + "/img/" + name + ".rgba");
            if (s.size() < 12 || s.compare(0, 4, "RGBA") != 0) return false;
            uint32_t w, h;
            memcpy(&w, s.data() + 4, 4);
            memcpy(&h, s.data() + 8, 4);
            if (!w || !h || s.size() < 12 + (size_t)w * h * 4) return false;
            out.w = (int)w, out.h = (int)h;
            out.rgba.assign(s.begin() + 12, s.begin() + 12 + (size_t)w * h * 4);
            return true;
        };
        Json texts = Json::parse(slurp(folder + "/texts.json"));
        lib.translate = [texts](const std::string &key) { return texts[key.c_str()].str(); };
        Gfx::Player player(lib, "protomainmenu.gfx");
        {
            std::lock_guard<std::mutex> g(m);
            state = player.ok() ? 1 : -1;
            stage_w = player.width(), stage_h = player.height();
        }
        if (!player.ok()) {
            for (auto &l : lib.lines) SDL_Log("launcher: menu movie: %s", l.c_str());
            return;
        }
        Gfx::Surface surface;
        std::vector<uint8_t> bytes;
        // in bands on half the processor's threads (the launcher and its film have the rest)
        const int threads = ImClamp((int)std::thread::hardware_concurrency() / 2, 1, 4);
        auto last = std::chrono::steady_clock::now();
        bool tinted;
        {
            std::lock_guard<std::mutex> g(m);
            tinted = alpha;
        }
        while (true) {
            std::vector<std::function<void(Gfx::Player &)>> todo;
            std::vector<std::string> paths;
            int w_ = 0, h_ = 0;
            {
                std::unique_lock<std::mutex> g(m);
                // a picture only when the last one was taken (the window minimised takes none)
                cv.wait(g, [this] { return quit || (want && !fresh) || !asks.empty(); });
                if (quit) return;
                todo.swap(asks);
                paths = watch;
                w_ = w, h_ = h;
                if (!want || fresh) {  // not on the screen: what was asked is done, the clock holds
                    g.unlock();
                    for (auto &f : todo) f(player);
                    if (!want) last = std::chrono::steady_clock::now();
                    continue;
                }
            }
            for (auto &f : todo) f(player);
            auto now = std::chrono::steady_clock::now();
            float dt = std::chrono::duration<float>(now - last).count();
            last = now;
            player.advance(ImMin(dt, 0.25f));
            // The menu's start (MAIN_INTRO) stops at 59 for the game's script, which goes on.
            if (player.frame("") == 59 && !player.playing("")) player.show_frame("", 60, true);
            if (w_ > 0 && h_ > 0) {
                surface.resize(w_, h_);
                surface.clear();
                Gfx::Matrix view;
                view.a = w_ / player.width(), view.d = h_ / player.height();
                player.render(surface, view, threads);
                surface.to_bytes(bytes);
                if (tinted) alpha_colours(bytes);
            }
            std::map<std::string, ImVec4> found;
            for (auto &p : paths) {
                float x0, y0, x1, y1;
                if (player.bounds(p, x0, y0, x1, y1)) found[p] = ImVec4(x0, y0, x1, y1);
            }
            {
                std::lock_guard<std::mutex> g(m);
                if (w_ > 0 && h_ > 0) {
                    front.swap(bytes);
                    fw = w_, fh = h_;
                    fresh = true;
                }
                boxes.swap(found);
            }
            // at most 30 pictures a second: the rest of the time is the launcher's
            auto spent = std::chrono::steady_clock::now() - now;
            auto frame = std::chrono::milliseconds(33);
            if (spent < frame) std::this_thread::sleep_for(frame - spent);
        }
    }

    void stop() {
        if (th.joinable()) {
            {
                std::lock_guard<std::mutex> g(m);
                quit = true;
            }
            cv.notify_all();
            th.join();
        }
        quit = false;
        state = 0;
        asks.clear();
        watch.clear();
        boxes.clear();
        front.clear();
        fresh = false;
        if (tex) SDL_DestroyTexture(tex);
        tex = nullptr;
    }

    // Starts (or starts again, when the files were made anew) the movie's thread.
    void check() {
        if (g_time - checked < 2.0) return;
        checked = g_time;
        std::string art = ST["artDir"].str();
        if (art.empty()) return;
        std::string folder = art + "/gfx", index = slurp(folder + "/index.json");
        Json j = Json::parse(index);
        std::string key = j["key"].str();
        if (key.empty() || !j["movies"]["protomainmenu.gfx"].truthy()) {
            if (!stamp.empty()) { stop(); stamp.clear(); }
            return;
        }
        if (key == stamp && folder == dir) return;
        stop();
        stamp = key, dir = folder;
        alpha = j["alpha"].truthy();
        th = std::thread([this, folder] { run(folder); });
    }
    ~Menu() { quit = true; if (th.joinable()) { cv.notify_all(); th.join(); } }
};

Menu &menu() {
    static Menu m;
    return m;
}

}  // namespace

bool menu_movie_ready() {
    Menu &M = menu();
    M.check();
    std::lock_guard<std::mutex> g(M.m);
    return M.state == 1;
}

bool menu_movie_alpha() { return menu().alpha; }

void menu_movie(std::function<void(Gfx::Player &)> f) {
    Menu &M = menu();
    {
        std::lock_guard<std::mutex> g(M.m);
        M.asks.push_back(std::move(f));
    }
    M.cv.notify_all();
}

void menu_movie_show(bool on) {
    Menu &M = menu();
    {
        std::lock_guard<std::mutex> g(M.m);
        if (M.want == on) return;
        M.want = on;
    }
    M.cv.notify_all();
}

// The stage (16:9) in `area`, as large as it goes, in the middle; the latest picture there.
ImRect menu_movie_draw(ImRect area, float alpha) {
    Menu &M = menu();
    float sw, sh;
    {
        std::lock_guard<std::mutex> g(M.m);
        sw = M.stage_w, sh = M.stage_h;
        float s = ImMin(area.GetWidth() / sw, area.GetHeight() / sh);
        ImVec2 c = area.GetCenter();
        M.shown = ImRect(ImVec2(floorf(c.x - sw * s / 2), floorf(c.y - sh * s / 2)), ImVec2(floorf(c.x - sw * s / 2) + floorf(sw * s), floorf(c.y - sh * s / 2) + floorf(sh * s)));
        int w = (int)M.shown.GetWidth(), h = (int)M.shown.GetHeight();
        if (w != M.w || h != M.h) { M.w = w, M.h = h; }
        if (M.fresh && M.fw > 0 && M.fh > 0) {
            if (!M.tex || M.tw != M.fw || M.th_ != M.fh) {
                if (M.tex) SDL_DestroyTexture(M.tex);
                M.tex = SDL_CreateTexture(g_renderer, SDL_PIXELFORMAT_ABGR8888, SDL_TEXTUREACCESS_STREAMING, M.fw, M.fh);
                if (M.tex) {
                    SDL_SetTextureBlendMode(M.tex, SDL_BLENDMODE_BLEND_PREMULTIPLIED);
                    SDL_SetTextureScaleMode(M.tex, SDL_SCALEMODE_LINEAR);
                }
                M.tw = M.fw, M.th_ = M.fh;
            }
            if (M.tex) SDL_UpdateTexture(M.tex, nullptr, M.front.data(), M.fw * 4);
            M.fresh = false;
        }
    }
    M.cv.notify_all();
    if (M.tex) {
        float a = ImClamp(alpha * g_alpha, 0.f, 1.f);
        DL->AddImage((ImTextureID)(intptr_t)M.tex, M.shown.Min, M.shown.Max, ImVec2(0, 0), ImVec2(1, 1),
                     ImGui::GetColorU32(ImVec4(a, a, a, a)));
    }
    return M.shown;
}

// A part's box on the window (from the last picture made); asked for from now on.
bool menu_movie_box(const std::string &path, ImRect &out) {
    Menu &M = menu();
    std::lock_guard<std::mutex> g(M.m);
    if (std::find(M.watch.begin(), M.watch.end(), path) == M.watch.end()) M.watch.push_back(path);
    auto it = M.boxes.find(path);
    if (it == M.boxes.end() || M.shown.GetWidth() <= 0) return false;
    float kx = M.shown.GetWidth() / M.stage_w, ky = M.shown.GetHeight() / M.stage_h;
    out = ImRect(ImVec2(M.shown.Min.x + it->second.x * kx, M.shown.Min.y + it->second.y * ky),
                 ImVec2(M.shown.Min.x + it->second.z * kx, M.shown.Min.y + it->second.w * ky));
    return true;
}

// From a point on the window to the stage's pixels.
ImVec2 menu_movie_stage(ImVec2 p) {
    Menu &M = menu();
    std::lock_guard<std::mutex> g(M.m);
    if (M.shown.GetWidth() <= 0) return p;
    return ImVec2((p.x - M.shown.Min.x) * M.stage_w / M.shown.GetWidth(), (p.y - M.shown.Min.y) * M.stage_h / M.shown.GetHeight());
}

void menu_movie_quit() { menu().stop(); }
