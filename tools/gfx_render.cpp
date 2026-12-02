// SPDX-License-Identifier: GPL-2.0-or-later
// The launcher's movie player (launcher/native/gfx.cpp) without a window: a movie of a cache that
// scripts/launcher_gfx.py made, played some frames and drawn into a picture (raw RGBA, straight
// alpha, after an 8-byte header of width and height), for tests and previews.
//   gfx_render <cache> <movie> <frames> <out.rgba> [width height] [path=text | path@label | path!hide] ...
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <functional>
#include <fstream>
#include <iterator>
#include <string>

#include "launcher/native/gfx.h"

static std::vector<uint8_t> slurp(const std::string& path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return {};
    return std::vector<uint8_t>(std::istreambuf_iterator<char>(f), {});
}

int main(int argc, char** argv) {
    if (argc < 5) {
        std::fprintf(stderr, "usage: gfx_render <cache> <movie> <frames> <out.rgba> [w h] [path=text|path@label|path!hide]...\n");
        return 2;
    }
    const std::string cache = argv[1];
    Gfx::Library lib;
    lib.read_movie = [&](const std::string& name) { return slurp(cache + "/" + name); };
    lib.read_image = [&](const std::string& name, Gfx::Image& out) {
        auto d = slurp(cache + "/img/" + name + ".rgba");
        if (d.size() < 12 || std::memcmp(d.data(), "RGBA", 4)) return false;
        std::memcpy(&out.w, d.data() + 4, 4);
        std::memcpy(&out.h, d.data() + 8, 4);
        if (d.size() < 12 + size_t(out.w) * out.h * 4) return false;
        out.rgba.assign(d.begin() + 12, d.begin() + 12 + size_t(out.w) * out.h * 4);
        return true;
    };
    Gfx::Player player(lib, argv[2]);
    if (!player.ok()) {
        std::fprintf(stderr, "could not play %s\n", argv[2]);
        for (auto& l : lib.lines) std::fprintf(stderr, "  %s\n", l.c_str());
        return 1;
    }
    int w = 1280, h = 720, arg = 5;
    if (argc >= 7 && std::atoi(argv[5]) > 0) {
        w = std::atoi(argv[5]);
        h = std::atoi(argv[6]);
        arg = 7;
    }
    const int frames = std::atoi(argv[3]);
    auto requests = [&] {
        for (int i = arg; i < argc; ++i) {
            std::string a = argv[i];
            size_t k;
            if ((k = a.find('=')) != std::string::npos) player.set_text(a.substr(0, k), a.substr(k + 1));
            else if ((k = a.find('@')) != std::string::npos) player.show_label(a.substr(0, k), a.substr(k + 1));
            else if ((k = a.find('!')) != std::string::npos) player.set_visible(a.substr(0, k), false);
        }
    };
    // the main menu's way in, as the game's script plays it: from MAIN_INTRO, and on from its
    // stop at the EULA's check
    if (std::string(argv[2]) == "protomainmenu.gfx") player.show_label("", "MAIN_INTRO", true);
    requests();
    for (int f = 0; f < frames; ++f) {
        player.advance(1.0f / player.fps());
        if (std::string(argv[2]) == "protomainmenu.gfx" && !player.playing("") && player.frame("") == 59)
            player.show_frame("", 60, true);
    }
    requests();
    std::printf("root frame %d%s\n", player.frame(""), player.playing("") ? " (playing)" : "");
    if (const char* tree = std::getenv("GFX_TREE")) {
        std::function<void(Gfx::Instance&, int)> dump = [&](Gfx::Instance& in, int ind) {
            std::printf("%*s%s d%d id%d kind%d frame%d%s vis%d a%.2f+%.0f m(%.2f %.2f %.1f %.1f)%s\n", ind, "", in.name.c_str(), in.depth, in.id, in.kind,
                        in.frame, in.playing ? " playing" : "", int(in.visible), in.cx.mul[3], in.cx.add[3], in.matrix.a, in.matrix.d,
                        in.matrix.tx, in.matrix.ty, in.text_set ? (" text=" + in.text).c_str() : "");
            for (auto& [d, c] : in.children) dump(*c, ind + 2);
        };
        if (Gfx::Instance* in = player.find(tree)) dump(*in, 0);
    }
    Gfx::Surface s;
    s.resize(w, h);
    Gfx::Matrix view;
    view.a = float(w) / player.width();
    view.d = float(h) / player.height();
    const auto t0 = std::chrono::steady_clock::now();
    player.render(s, view, std::getenv("GFX_THREADS") ? std::atoi(std::getenv("GFX_THREADS")) : 1);
    const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    std::vector<uint8_t> px;
    s.to_bytes(px, true);
    std::ofstream o(argv[4], std::ios::binary);
    o.write(reinterpret_cast<const char*>(&w), 4);
    o.write(reinterpret_cast<const char*>(&h), 4);
    o.write(reinterpret_cast<const char*>(px.data()), std::streamsize(px.size()));
    std::printf("rendered %dx%d in %.1f ms (stage %.0fx%.0f, %.0f fps)\n", w, h, ms, player.width(), player.height(), player.fps());
    for (auto& l : lib.lines) std::printf("  %s\n", l.c_str());
    return 0;
}
