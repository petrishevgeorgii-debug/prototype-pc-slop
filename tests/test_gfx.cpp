// SPDX-License-Identifier: GPL-2.0-or-later
// The launcher's player of the game's menu movies (launcher/native/gfx.cpp) on a movie made here:
// a red square (a shape) in a sprite whose second frame ("On") takes it away, placed on the root
// as "btn". Drawn, its frames asked for by label, hidden, faded, made once more elsewhere (add),
// its box. tests/test_launcher_gfx.py builds and runs it.
#include "launcher/native/gfx.h"

#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

namespace {

int failures = 0;
void check(bool ok, const char* what) {
    if (!ok) {
        std::printf("FAIL: %s\n", what);
        ++failures;
    }
}

struct Bits {
    std::vector<uint8_t>& o;
    int n = 0;
    uint32_t cur = 0;
    void put(int64_t v, int bits) {
        for (int i = bits - 1; i >= 0; --i) {
            cur = (cur << 1) | uint32_t((v >> i) & 1);
            if (++n == 8) {
                o.push_back(uint8_t(cur));
                n = 0;
                cur = 0;
            }
        }
    }
    void flush() {
        if (n) put(0, 8 - n);
    }
};

void u16(std::vector<uint8_t>& o, int v) {
    o.push_back(uint8_t(v));
    o.push_back(uint8_t(v >> 8));
}

void tag(std::vector<uint8_t>& o, int code, const std::vector<uint8_t>& body) {
    if (body.size() < 63) {
        u16(o, code << 6 | int(body.size()));
    } else {
        u16(o, code << 6 | 63);
        const uint32_t n = uint32_t(body.size());
        for (int i = 0; i < 4; ++i) o.push_back(uint8_t(n >> (8 * i)));
    }
    o.insert(o.end(), body.begin(), body.end());
}

void rect(std::vector<uint8_t>& o, int x0, int x1, int y0, int y1) {
    Bits b{o};
    b.put(12, 5);
    for (int v : {x0, x1, y0, y1}) b.put(v, 12);
    b.flush();
}

void str(std::vector<uint8_t>& o, const std::string& s) {
    o.insert(o.end(), s.begin(), s.end());
    o.push_back(0);
}

// The movie: 20 x 20 pixels at 30 frames a second.
std::vector<uint8_t> movie() {
    std::vector<uint8_t> tags;
    {  // DefineShape 1: a red square, 10 x 10 pixels at the origin
        std::vector<uint8_t> b;
        u16(b, 1);
        rect(b, 0, 200, 0, 200);
        b.push_back(1);  // one fill: solid red
        b.push_back(0);
        b.push_back(255), b.push_back(0), b.push_back(0);
        b.push_back(0);  // no lines
        Bits r{b};
        r.put(1, 4), r.put(0, 4);              // fill and line index bits
        r.put(0, 1), r.put(0b00101, 5);        // a style change: fill 1, move to
        r.put(5, 5), r.put(0, 5), r.put(0, 5); // to (0, 0)
        r.put(1, 1);                           // fill1 = 1
        const int edges[4][2] = {{200, 0}, {0, 200}, {-200, 0}, {0, -200}};
        for (auto& e : edges) {
            r.put(1, 1), r.put(1, 1), r.put(10 - 2, 4);  // a straight edge, 10 bits
            r.put(0, 1);                                 // not general
            r.put(e[0] == 0 ? 1 : 0, 1);                 // vertical?
            r.put(e[0] == 0 ? e[1] : e[0], 10);
        }
        r.put(0, 1), r.put(0, 5);  // the end
        r.flush();
        tag(tags, 2, b);
    }
    {  // DefineSprite 2: frame 0 "Off" holds the square and stops; frame 1 "On" takes it away and stops
        std::vector<uint8_t> b, in;
        u16(b, 2);
        u16(b, 2);
        std::vector<uint8_t> place{0x06};  // character, matrix
        u16(place, 1);
        u16(place, 1);
        place.push_back(0);  // the identity
        tag(in, 26, place);
        std::vector<uint8_t> label;
        str(label, "Off");
        tag(in, 43, label);
        tag(in, 12, {0x07, 0x00});  // stop
        tag(in, 1, {});
        label.clear();
        str(label, "On");
        tag(in, 43, label);
        std::vector<uint8_t> remove;
        u16(remove, 1);
        tag(in, 28, remove);
        tag(in, 12, {0x07, 0x00});
        tag(in, 1, {});
        tag(in, 0, {});
        b.insert(b.end(), in.begin(), in.end());
        tag(tags, 39, b);
    }
    {  // the root: the sprite as "btn"
        std::vector<uint8_t> place{0x26};  // name, character, matrix
        u16(place, 1);
        u16(place, 2);
        place.push_back(0);
        str(place, "btn");
        tag(tags, 26, place);
        tag(tags, 1, {});
        tag(tags, 0, {});
    }
    std::vector<uint8_t> o{'F', 'W', 'S', 8, 0, 0, 0, 0};
    rect(o, 0, 400, 0, 400);
    u16(o, 30 << 8);
    u16(o, 1);
    o.insert(o.end(), tags.begin(), tags.end());
    const uint32_t n = uint32_t(o.size());
    for (int i = 0; i < 4; ++i) o[4 + i] = uint8_t(n >> (8 * i));
    return o;
}

const float* at(const Gfx::Surface& s, int x, int y) { return &s.px[size_t(y * s.w + x) * 4]; }

}  // namespace

int main() {
    Gfx::Library lib;
    const std::vector<uint8_t> bytes = movie();
    lib.read_movie = [&](const std::string& name) { return name == "test.gfx" ? bytes : std::vector<uint8_t>(); };
    lib.read_image = [](const std::string&, Gfx::Image&) { return false; };
    Gfx::Player p(lib, "test.gfx");
    check(p.ok(), "the movie plays");
    check(std::fabs(p.width() - 20) < 0.01f && std::fabs(p.height() - 20) < 0.01f, "the stage is 20 x 20");
    check(std::fabs(p.fps() - 30) < 0.01f, "30 frames a second");
    Gfx::Surface s;
    s.resize(20, 20);
    auto draw = [&] {
        s.clear();
        p.render(s, Gfx::Matrix{});
    };
    draw();
    check(at(s, 5, 5)[0] > 0.99f && at(s, 5, 5)[3] > 0.99f && at(s, 5, 5)[1] < 0.01f, "the square is red");
    check(at(s, 15, 15)[3] < 0.01f, "nothing beside it");
    check(p.frame("btn") == 0 && !p.playing("btn"), "the sprite stops at its first frame");
    auto labels = p.labels("btn");
    check(labels.size() == 2, "two labels");

    float x0, y0, x1, y1;
    check(p.bounds("btn", x0, y0, x1, y1) && std::fabs(x0) < 0.01f && std::fabs(x1 - 10) < 0.01f && std::fabs(y1 - 10) < 0.01f, "its box");

    p.set_cx("btn", [] { Gfx::CxForm c; c.mul[3] = 0.5f; return c; }());
    draw();
    check(std::fabs(at(s, 5, 5)[3] - 0.5f) < 0.02f, "faded to half");
    p.set_cx("btn", Gfx::CxForm{});

    p.add("", "copy", "btn", 5);
    Gfx::Matrix m;
    m.tx = 10, m.ty = 10;
    p.set_matrix("copy", m);
    draw();
    check(at(s, 15, 15)[0] > 0.99f, "one more of it, elsewhere");
    check(p.bounds("copy", x0, y0, x1, y1) && std::fabs(x0 - 10) < 0.01f && std::fabs(y1 - 20) < 0.01f, "the copy's box");

    p.show_label("btn", "On");
    p.advance(0.2f);
    draw();
    check(at(s, 5, 5)[3] < 0.01f, "at On the square is gone");
    check(at(s, 15, 15)[0] > 0.99f, "the copy keeps its own frame");
    check(p.frame("btn") == 1, "at frame 1");

    p.show_label("btn", "Off");
    p.set_visible("copy", false);
    p.advance(0.2f);
    draw();
    check(at(s, 5, 5)[0] > 0.99f, "back at Off");
    check(at(s, 15, 15)[3] < 0.01f, "the copy hidden");

    Gfx::Matrix twice;
    twice.a = twice.d = 2;
    s.resize(40, 40);
    s.clear();
    p.render(s, twice);
    check(at(s, 18, 18)[0] > 0.99f && at(s, 22, 22)[3] < 0.01f, "drawn twice as large");

    std::vector<uint8_t> out;
    s.to_bytes(out, true);
    check(out.size() == 40 * 40 * 4 && out[(5 * 40 + 5) * 4] == 255, "as bytes");
    if (!failures) std::printf("gfx: ok\n");
    return failures ? 1 : 0;
}
