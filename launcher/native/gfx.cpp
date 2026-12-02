// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE launcher: the game's menu movies played and drawn (gfx.h).

#include "gfx.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <thread>

namespace Gfx {

// ---------------------------------------------------------------- matrices and colours

Matrix Matrix::operator*(const Matrix& o) const {
    Matrix r;
    r.a = a * o.a + c * o.b;
    r.b = b * o.a + d * o.b;
    r.c = a * o.c + c * o.d;
    r.d = b * o.c + d * o.d;
    r.tx = a * o.tx + c * o.ty + tx;
    r.ty = b * o.tx + d * o.ty + ty;
    return r;
}

Matrix Matrix::inverse() const {
    const float det = a * d - b * c;
    Matrix r;
    if (std::fabs(det) < 1e-12f) {
        r.a = r.d = 0;
        return r;
    }
    r.a = d / det;
    r.b = -b / det;
    r.c = -c / det;
    r.d = a / det;
    r.tx = -(r.a * tx + r.c * ty);
    r.ty = -(r.b * tx + r.d * ty);
    return r;
}

float Matrix::scale() const {
    return std::sqrt(std::fabs(a * d - b * c));
}

CxForm CxForm::operator*(const CxForm& inner) const {
    CxForm r;
    for (int i = 0; i < 4; ++i) {
        r.mul[i] = mul[i] * inner.mul[i];
        r.add[i] = add[i] + inner.add[i] * mul[i];
    }
    return r;
}

void Surface::resize(int width, int height) {
    w = width;
    h = height;
    px.assign(size_t(w) * h * 4, 0.0f);
}

void Surface::clear(float r, float g, float b, float a) {
    for (size_t i = 0; i < px.size(); i += 4) {
        px[i] = r * a;
        px[i + 1] = g * a;
        px[i + 2] = b * a;
        px[i + 3] = a;
    }
}

void Surface::to_bytes(std::vector<uint8_t>& out, bool straight) const {
    out.resize(px.size());
    for (size_t i = 0; i < px.size(); i += 4) {
        float a = std::clamp(px[i + 3], 0.0f, 1.0f);
        const float k = straight && a > 1e-4f ? 1.0f / a : 1.0f;
        for (int c = 0; c < 3; ++c) out[i + c] = uint8_t(std::clamp(px[i + c] * k, 0.0f, 1.0f) * 255.0f + 0.5f);
        out[i + 3] = uint8_t(a * 255.0f + 0.5f);
    }
}

// ---------------------------------------------------------------- reading

namespace {

struct Bytes {
    const uint8_t* d = nullptr;
    size_t n = 0, p = 0;
    bool bad = false;
    uint8_t u8() {
        if (p >= n) { bad = true; return 0; }
        return d[p++];
    }
    uint16_t u16() { uint16_t v = u8(); return uint16_t(v | (u8() << 8)); }
    int16_t s16() { return int16_t(u16()); }
    uint32_t u32() { uint32_t v = u16(); return v | (uint32_t(u16()) << 16); }
    float f32() { uint32_t v = u32(); float f; std::memcpy(&f, &v, 4); return f; }
    std::string str() {
        std::string s;
        while (p < n && d[p]) s += char(d[p++]);
        if (p < n) ++p; else bad = true;
        return s;
    }
    void skip(size_t k) {
        if (p + k > n) bad = true;
        p = std::min(n, p + k);
    }
};

struct Bits {
    Bytes* bp;
    uint32_t cur = 0;
    int left = 0;
    explicit Bits(Bytes& bytes) : bp(&bytes) {}
    uint32_t u(int n) {
        uint32_t v = 0;
        for (int i = 0; i < n; ++i) {
            if (!left) { cur = bp->u8(); left = 8; }
            --left;
            v = (v << 1) | ((cur >> left) & 1);
        }
        return v;
    }
    int32_t s(int n) {
        if (!n) return 0;
        uint32_t v = u(n);
        if (v & (1u << (n - 1))) v |= ~((1u << n) - 1);
        return int32_t(v);
    }
    float fixed(int n) { return float(s(n)) / 65536.0f; }
    void align() { left = 0; }
};

struct Rect {
    float x0 = 0, x1 = 0, y0 = 0, y1 = 0;
};

Rect read_rect(Bytes& b) { // in twips
    Bits r(b);
    const int n = int(r.u(5));
    Rect rect;
    rect.x0 = float(r.s(n));
    rect.x1 = float(r.s(n));
    rect.y0 = float(r.s(n));
    rect.y1 = float(r.s(n));
    return rect;
}

Matrix read_matrix(Bytes& b, float unit) { // translation in twips / unit
    Bits r(b);
    Matrix m;
    if (r.u(1)) {
        const int n = int(r.u(5));
        m.a = r.fixed(n);
        m.d = r.fixed(n);
    }
    if (r.u(1)) {
        const int n = int(r.u(5));
        m.b = r.fixed(n);
        m.c = r.fixed(n);
    }
    const int n = int(r.u(5));
    m.tx = float(r.s(n)) / unit;
    m.ty = float(r.s(n)) / unit;
    return m;
}

CxForm read_cxform(Bytes& b, bool alpha) {
    Bits r(b);
    CxForm cx;
    const bool add = r.u(1), mul = r.u(1);
    const int n = int(r.u(4));
    const int k = alpha ? 4 : 3;
    if (mul)
        for (int i = 0; i < k; ++i) cx.mul[i] = float(r.s(n)) / 256.0f;
    if (add)
        for (int i = 0; i < k; ++i) cx.add[i] = float(r.s(n));
    return cx;
}

std::vector<uint32_t> utf8_points(const std::string& s) {
    std::vector<uint32_t> out;
    for (size_t i = 0; i < s.size();) {
        const uint8_t c = uint8_t(s[i]);
        uint32_t v = c;
        int more = 0;
        if (c >= 0xf0) { v = c & 7; more = 3; }
        else if (c >= 0xe0) { v = c & 15; more = 2; }
        else if (c >= 0xc0) { v = c & 31; more = 1; }
        ++i;
        for (int k = 0; k < more && i < s.size(); ++k, ++i) v = (v << 6) | (uint8_t(s[i]) & 63);
        out.push_back(v);
    }
    return out;
}

} // namespace

// ---------------------------------------------------------------- what a movie holds

struct Fill {
    int type = 0; // 0 solid, 0x10 linear, 0x12 radial, 0x13 focal, 0x40-0x43 bitmaps
    float rgba[4] = {0, 0, 0, 1};
    Matrix m;     // gradient: the gradient square to shape pixels; bitmap: texels to shape pixels
    std::vector<std::pair<float, std::array<float, 4>>> stops;
    uint16_t bitmap = 0xffff;
};

struct LineStyle {
    float width = 0; // pixels (0: a hairline)
    Fill fill;
};

struct Path {
    int fill0 = 0, fill1 = 0, line = 0;
    std::vector<Vec> pts;
};

struct Shape {
    std::vector<Fill> fills;
    std::vector<LineStyle> lines;
    std::vector<Path> paths;
    Rect bounds; // pixels
};

struct Glyph {
    std::vector<Path> paths; // in the font's units, filled where fill0 or fill1 is 1
    float advance = 0;
};

struct Font {
    std::string name;
    float em = 1024;  // units an em: 1024 (DefineFont2) or 20480 (DefineFont3)
    float ascent = 0, descent = 0, leading = 0;
    std::vector<Glyph> glyphs;
    std::map<uint32_t, int> codes;
    bool has_glyphs() const { return !glyphs.empty(); }
};

struct EditText {
    Rect bounds; // pixels
    uint16_t font = 0xffff;
    float height = 12; // pixels
    float rgba[4] = {1, 1, 1, 1};
    int align = 0; // 0 left, 1 right, 2 centre, 3 justify
    float left = 0, right = 0, indent = 0, leading = 0;
    bool multiline = false, wrap = false, html = false;
    std::string text;
};

struct FrameTag {
    uint16_t code;
    size_t at, len;
};

struct Timeline {
    std::vector<std::vector<FrameTag>> frames;
    std::map<std::string, int> labels;
};

class Movie {
public:
    enum Kind { None = 0, ShapeK, SpriteK, TextK, FontK, ImageK, ImportK };
    struct Character {
        int kind = None;
        int index = 0;
    };
    struct Import {
        std::string url, name;
    };

    Movie(Library& lib, std::string name, std::vector<uint8_t> bytes) : lib_(lib), name_(std::move(name)), data_(std::move(bytes)) {
        parse();
    }
    bool ok() const { return ok_; }
    const std::string& name() const { return name_; }
    float fps() const { return fps_; }
    float width() const { return (stage_.x1 - stage_.x0) / 20.0f; }
    float height() const { return (stage_.y1 - stage_.y0) / 20.0f; }
    const Timeline& root() const { return root_; }
    const uint8_t* data() const { return data_.data(); }
    size_t size() const { return data_.size(); }

    /// A character by id, imports followed into their movie (`final_id`: its id there).
    bool resolve(uint16_t id, Movie*& movie, Character& ch, uint16_t* final_id = nullptr) {
        Movie* m = this;
        uint16_t cid = id;
        for (int hops = 0; hops < 4; ++hops) {
            auto it = m->chars_.find(cid);
            if (it == m->chars_.end()) return false;
            if (it->second.kind != ImportK) {
                movie = m;
                ch = it->second;
                if (final_id) *final_id = cid;
                return true;
            }
            const Import& imp = m->imports_[it->second.index];
            Movie* other = lib_.movie(movie_file(imp.url));
            if (!other) return false;
            auto ex = other->exports_.find(imp.name);
            if (ex == other->exports_.end()) return false;
            m = other;
            cid = ex->second;
        }
        return false;
    }
    const Shape& shape(int i) const { return shapes_[i]; }
    const Timeline& sprite(int i) const { return sprites_[i]; }
    const EditText& text(int i) const { return texts_[i]; }
    const Font& font(int i) const { return fonts_[i]; }
    const std::string& image_name(uint16_t id) const {
        static const std::string none;
        auto it = images_.find(id);
        return it == images_.end() ? none : it->second;
    }
    std::pair<int, int> image_size(uint16_t id) const {
        auto it = image_sizes_.find(id);
        return it == image_sizes_.end() ? std::make_pair(0, 0) : it->second;
    }
    /// The fonts with glyphs for an edit text's font, the first first: the game's font library's
    /// font of its name (fonts_latin.gfx: Latin and Cyrillic, as the game loads it), then its own.
    std::vector<const Font*> glyph_fonts(uint16_t id) {
        std::vector<const Font*> out;
        Movie* m = nullptr;
        Character ch;
        if (!resolve(id, m, ch) || ch.kind != FontK) return out;
        const Font& f = m->fonts_[ch.index];
        if (const Font* lib = lib_font(f.name)) out.push_back(lib);
        if (f.has_glyphs() && (out.empty() || out[0] != &f)) out.push_back(&f);
        return out;
    }
    const Font* lib_font(const std::string& name) {
        auto lower = [](std::string s) {
            for (auto& c : s) c = char(std::tolower(uint8_t(c)));
            return s;
        };
        for (const char* file : {"fonts_latin.gfx", "gfxfontlib.gfx"}) { // the game's Latin and Cyrillic fonts first
            Movie* lib = lib_.movie(file);
            if (!lib) continue;
            const Font* first = nullptr;
            for (const Font& f : lib->fonts_) {
                if (!f.has_glyphs()) continue;
                if (!first) first = &f;
                if (lower(f.name) == lower(name)) return &f;
            }
            // the exported name (BodyFont...) of a font named otherwise
            for (auto& [ex, id] : lib->exports_) {
                if (lower(ex) != lower(name)) continue;
                auto it = lib->chars_.find(id);
                if (it != lib->chars_.end() && it->second.kind == FontK && lib->fonts_[it->second.index].has_glyphs())
                    return &lib->fonts_[it->second.index];
            }
            if (first) return first;
        }
        return nullptr;
    }

    static std::string movie_file(std::string url) {
        for (auto& c : url) c = char(std::tolower(uint8_t(c)));
        const size_t slash = url.find_last_of("/\\");
        if (slash != std::string::npos) url = url.substr(slash + 1);
        if (url.size() > 4 && url.compare(url.size() - 4, 4, ".swf") == 0) url = url.substr(0, url.size() - 4) + ".gfx";
        return url;
    }

private:
    void parse();
    void parse_tags(size_t lo, size_t hi, Timeline& tl);
    void parse_shape(Bytes b, int code, uint16_t& id);
    void parse_font(Bytes b, int code);
    void parse_text(Bytes b);
    std::vector<Path> shape_records(Bytes& b, int code, std::vector<Fill>* fills, std::vector<LineStyle>* lines, float unit);
    void read_styles(Bytes& b, int code, std::vector<Fill>& fills, std::vector<LineStyle>& lines);
    Fill read_fill(Bytes& b, int code);

    Library& lib_;
    std::string name_;
    std::vector<uint8_t> data_;
    bool ok_ = false;
    Rect stage_;
    float fps_ = 30;
    Timeline root_;
    std::map<uint16_t, Character> chars_;
    std::vector<Shape> shapes_;
    std::vector<Timeline> sprites_;
    std::vector<EditText> texts_;
    std::vector<Font> fonts_;
    std::vector<Import> imports_;
    std::map<uint16_t, std::string> images_;
    std::map<uint16_t, std::pair<int, int>> image_sizes_;
    std::map<std::string, uint16_t> exports_;
};

void Movie::parse() {
    if (data_.size() < 12) return;
    const bool ours = (data_[0] == 'G' && data_[1] == 'F' && data_[2] == 'X') || (data_[0] == 'F' && data_[1] == 'W' && data_[2] == 'S');
    if (!ours) {
        lib_.log(name_ + ": not an uncompressed movie");
        return;
    }
    Bytes b{data_.data(), data_.size(), 8};
    stage_ = read_rect(b);
    fps_ = float(b.u16()) / 256.0f;
    if (fps_ <= 0) fps_ = 30;
    b.u16();
    parse_tags(b.p, data_.size(), root_);
    ok_ = !b.bad;
}

void Movie::parse_tags(size_t lo, size_t hi, Timeline& tl) {
    tl.frames.assign(1, {});
    size_t p = lo;
    while (p + 2 <= hi) {
        const uint16_t head = uint16_t(data_[p] | (data_[p + 1] << 8));
        p += 2;
        const uint16_t code = head >> 6;
        size_t len = head & 63;
        if (len == 63) {
            if (p + 4 > hi) break;
            len = size_t(data_[p]) | (size_t(data_[p + 1]) << 8) | (size_t(data_[p + 2]) << 16) | (size_t(data_[p + 3]) << 24);
            p += 4;
        }
        if (p + len > hi) break;
        Bytes body{data_.data(), p + len, p};
        switch (code) {
        case 0: // end
            if (tl.frames.size() > 1 && tl.frames.back().empty()) tl.frames.pop_back();
            return;
        case 1: tl.frames.emplace_back(); break;
        case 4: case 5: case 26: case 28: case 70: case 12: tl.frames.back().push_back({code, p, len}); break;
        case 43: tl.labels[body.str()] = int(tl.frames.size()) - 1; break;
        case 2: case 22: case 32: case 83: {
            uint16_t id = 0;
            parse_shape(body, code, id);
            break;
        }
        case 39: {
            const uint16_t id = body.u16();
            body.u16();
            Timeline sub;
            parse_tags(body.p, p + len, sub);
            chars_[id] = {SpriteK, int(sprites_.size())};
            sprites_.push_back(std::move(sub));
            break;
        }
        case 37: parse_text(body); break;
        case 48: case 75: parse_font(body, code); break;
        case 1001: { // GFx's DefineExternalImage: id, format, the size it was made at, names
            const uint16_t id = body.u16();
            body.u16();
            const int w = body.u16(), h = body.u16();
            const int en = body.u8();
            body.skip(size_t(en));
            const int fn = body.u8();
            std::string file;
            for (int i = 0; i < fn && body.p < body.n; ++i) file += char(body.u8());
            images_[id] = file;
            image_sizes_[id] = {w, h};
            chars_[id] = {ImageK, 0};
            break;
        }
        case 57: case 71: {
            Import base;
            base.url = body.str();
            if (code == 71) body.skip(2);
            const int n = body.u16();
            for (int i = 0; i < n && !body.bad; ++i) {
                const uint16_t id = body.u16();
                Import imp{base.url, body.str()};
                chars_[id] = {ImportK, int(imports_.size())};
                imports_.push_back(imp);
            }
            break;
        }
        case 56: {
            const int n = body.u16();
            for (int i = 0; i < n && !body.bad; ++i) {
                const uint16_t id = body.u16();
                exports_[body.str()] = id;
            }
            break;
        }
        default: break;
        }
        p += len;
    }
    if (tl.frames.size() > 1 && tl.frames.back().empty()) tl.frames.pop_back();
}

Fill Movie::read_fill(Bytes& b, int code) {
    Fill f;
    f.type = b.u8();
    const bool alpha = code >= 32;
    auto colour = [&](float* out) {
        out[0] = b.u8() / 255.0f;
        out[1] = b.u8() / 255.0f;
        out[2] = b.u8() / 255.0f;
        out[3] = alpha ? b.u8() / 255.0f : 1.0f;
    };
    if (f.type == 0) {
        colour(f.rgba);
    } else if (f.type == 0x10 || f.type == 0x12 || f.type == 0x13) {
        f.m = read_matrix(b, 20.0f);
        // the gradient square is -16384..16384 twips: to pixels as the shape's coordinates are
        f.m.a /= 20.0f, f.m.b /= 20.0f, f.m.c /= 20.0f, f.m.d /= 20.0f;
        const int n = b.u8() & 15;
        for (int i = 0; i < n; ++i) {
            const float ratio = b.u8() / 255.0f;
            std::array<float, 4> c{};
            colour(c.data());
            f.stops.push_back({ratio, c});
        }
        if (f.type == 0x13) b.u16();
        if (!f.stops.empty()) std::memcpy(f.rgba, f.stops[f.stops.size() / 2].second.data(), sizeof(f.rgba));
    } else if (f.type >= 0x40 && f.type <= 0x43) {
        f.bitmap = b.u16();
        f.m = read_matrix(b, 20.0f);
        // texels are twentieths of a pixel in the matrix's scale
        f.m.a /= 20.0f, f.m.b /= 20.0f, f.m.c /= 20.0f, f.m.d /= 20.0f;
    } else {
        b.bad = true;
    }
    return f;
}

void Movie::read_styles(Bytes& b, int code, std::vector<Fill>& fills, std::vector<LineStyle>& lines) {
    int n = b.u8();
    if (n == 0xff && code != 2) n = b.u16();
    for (int i = 0; i < n && !b.bad; ++i) fills.push_back(read_fill(b, code));
    n = b.u8();
    if (n == 0xff) n = b.u16();
    for (int i = 0; i < n && !b.bad; ++i) {
        LineStyle l;
        l.width = b.u16() / 20.0f;
        if (code == 83) {
            const uint8_t f1 = b.u8(), f2 = b.u8();
            const int join = (f1 >> 4) & 3;
            if (join == 2) b.u16();
            if (f2 & 0x08) { // HasFill (the second byte's)
                l.fill = read_fill(b, code);
            } else {
                for (int k = 0; k < 4; ++k) l.fill.rgba[k] = b.u8() / 255.0f;
            }
        } else {
            for (int k = 0; k < 3; ++k) l.fill.rgba[k] = b.u8() / 255.0f;
            l.fill.rgba[3] = code >= 32 ? b.u8() / 255.0f : 1.0f;
        }
        lines.push_back(l);
    }
}

std::vector<Path> Movie::shape_records(Bytes& b, int code, std::vector<Fill>* fills, std::vector<LineStyle>* lines, float unit) {
    std::vector<Path> paths;
    Bits r(b);
    int fbits = int(r.u(4)), lbits = int(r.u(4));
    int fbase = 0, lbase = 0;
    float x = 0, y = 0;
    int f0 = 0, f1 = 0, ln = 0;
    Path* cur = nullptr;
    auto start = [&]() {
        if (!cur) {
            paths.push_back({f0, f1, ln, {{x / unit, y / unit}}});
            cur = &paths.back();
        }
    };
    for (int guard = 0; guard < 1 << 22 && !b.bad; ++guard) {
        if (r.u(1)) { // edge
            start();
            if (r.u(1)) {
                const int n = int(r.u(4)) + 2;
                if (r.u(1)) {
                    x += float(r.s(n));
                    y += float(r.s(n));
                } else if (r.u(1)) {
                    y += float(r.s(n));
                } else {
                    x += float(r.s(n));
                }
                cur->pts.push_back({x / unit, y / unit});
            } else {
                const int n = int(r.u(4)) + 2;
                const float cx = x + float(r.s(n)), cy = y + float(r.s(n));
                const float ax = cx + float(r.s(n)), ay = cy + float(r.s(n));
                const float len = (std::hypot(cx - x, cy - y) + std::hypot(ax - cx, ay - cy)) / unit;
                const int steps = std::clamp(int(len / 1.5f), 2, 24);
                for (int i = 1; i <= steps; ++i) {
                    const float t = float(i) / float(steps), u = 1 - t;
                    cur->pts.push_back({(u * u * x + 2 * t * u * cx + t * t * ax) / unit, (u * u * y + 2 * t * u * cy + t * t * ay) / unit});
                }
                x = ax;
                y = ay;
            }
        } else {
            const uint32_t flags = r.u(5);
            if (!flags) break;
            if (flags & 1) {
                const int n = int(r.u(5));
                x = float(r.s(n));
                y = float(r.s(n));
            }
            if (flags & 2) { const int v = int(r.u(fbits)); f0 = v ? v + fbase : 0; }
            if (flags & 4) { const int v = int(r.u(fbits)); f1 = v ? v + fbase : 0; }
            if (flags & 8) { const int v = int(r.u(lbits)); ln = v ? v + lbase : 0; }
            if ((flags & 16) && fills && lines) {
                r.align();
                fbase = int(fills->size());
                lbase = int(lines->size());
                read_styles(b, code, *fills, *lines);
                r = Bits(b);
                fbits = int(r.u(4));
                lbits = int(r.u(4));
                f0 = f1 = ln = 0;
            }
            cur = nullptr;
        }
    }
    return paths;
}

void Movie::parse_shape(Bytes b, int code, uint16_t& id) {
    id = b.u16();
    Shape s;
    Rect r = read_rect(b);
    s.bounds = {r.x0 / 20.0f, r.x1 / 20.0f, r.y0 / 20.0f, r.y1 / 20.0f};
    if (code == 83) {
        read_rect(b);
        b.u8();
    }
    read_styles(b, code, s.fills, s.lines);
    s.paths = shape_records(b, code, &s.fills, &s.lines, 20.0f);
    chars_[id] = {ShapeK, int(shapes_.size())};
    shapes_.push_back(std::move(s));
}

void Movie::parse_font(Bytes b, int code) {
    const uint16_t id = b.u16();
    Font f;
    const uint8_t flags = b.u8();
    b.u8();
    const int nl = b.u8();
    for (int i = 0; i < nl; ++i) f.name += char(b.u8());
    while (!f.name.empty() && f.name.back() == 0) f.name.pop_back();
    f.em = code == 75 ? 20480.0f : 1024.0f;
    const int n = b.u16();
    const bool wide_offsets = flags & 0x08, wide_codes = flags & 0x04, layout = flags & 0x80;
    const size_t table = b.p;
    std::vector<uint32_t> offsets(size_t(n) + 1);
    for (int i = 0; i <= n; ++i) offsets[i] = wide_offsets ? b.u32() : b.u16();
    if (n == 0) {
        // no glyphs: a font the library supplies by name
        chars_[id] = {FontK, int(fonts_.size())};
        fonts_.push_back(std::move(f));
        return;
    }
    f.glyphs.resize(n);
    for (int i = 0; i < n; ++i) { // glyph i: from its offset to the next (the last's: the code table's)
        Bytes g{b.d, std::min(b.n, table + offsets[i + 1]), table + offsets[i]};
        f.glyphs[i].paths = shape_records(g, code, nullptr, nullptr, 1.0f);
    }
    b.p = table + offsets[n];
    for (int i = 0; i < n; ++i) f.codes[wide_codes ? b.u16() : b.u8()] = i;
    if (layout) {
        f.ascent = b.u16();
        f.descent = b.u16();
        f.leading = b.s16();
        for (int i = 0; i < n; ++i) f.glyphs[i].advance = b.s16();
    } else {
        for (auto& g : f.glyphs) g.advance = f.em * 0.6f;
        f.ascent = f.em * 0.8f;
        f.descent = f.em * 0.2f;
    }
    chars_[id] = {FontK, int(fonts_.size())};
    fonts_.push_back(std::move(f));
}

void Movie::parse_text(Bytes b) {
    const uint16_t id = b.u16();
    EditText t;
    Rect r = read_rect(b);
    t.bounds = {r.x0 / 20.0f, r.x1 / 20.0f, r.y0 / 20.0f, r.y1 / 20.0f};
    const uint8_t f1 = b.u8(), f2 = b.u8();
    if (f1 & 0x01) t.font = b.u16();
    if (f2 & 0x80) b.str();
    if (f1 & 0x01) t.height = b.u16() / 20.0f;
    if (f1 & 0x04)
        for (float& c : t.rgba) c = b.u8() / 255.0f;
    if (f1 & 0x02) b.u16();
    if (f2 & 0x20) {
        t.align = b.u8();
        t.left = b.u16() / 20.0f;
        t.right = b.u16() / 20.0f;
        t.indent = b.u16() / 20.0f;
        t.leading = b.s16() / 20.0f;
    }
    b.str(); // the variable's name
    if (f1 & 0x80) t.text = b.str();
    t.wrap = f1 & 0x40;
    t.multiline = f1 & 0x20;
    t.html = f2 & 0x02;
    chars_[id] = {TextK, int(texts_.size())};
    texts_.push_back(std::move(t));
}

// ---------------------------------------------------------------- the library

Library::Library() = default;
Library::~Library() = default;

Movie* Library::movie(const std::string& name) {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    auto it = movies_.find(name);
    if (it != movies_.end()) return it->second.get();
    std::vector<uint8_t> bytes = read_movie ? read_movie(name) : std::vector<uint8_t>{};
    std::unique_ptr<Movie> m;
    if (!bytes.empty()) {
        m = std::make_unique<Movie>(*this, name, std::move(bytes));
        if (!m->ok()) {
            log(name + ": could not be read");
            m.reset();
        }
    } else {
        log(name + ": not there");
    }
    Movie* raw = m.get();
    movies_[name] = std::move(m);
    return raw;
}

const Image* Library::image(const std::string& name) {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    auto it = images_.find(name);
    if (it != images_.end()) return it->second.get();
    auto img = std::make_unique<Image>();
    if (!read_image || !read_image(name, *img) || img->w <= 0 || img->h <= 0) {
        log(name + ": no picture");
        img.reset();
    }
    const Image* raw = img.get();
    images_[name] = std::move(img);
    return raw;
}

void Library::log(const std::string& line) {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    if (lines.size() < 200) lines.push_back(line);
}

// ---------------------------------------------------------------- timelines

namespace {

struct Place {
    bool move = false, has_char = false, has_matrix = false, has_cx = false, has_name = false, has_clip = false, has_blend = false;
    int depth = 0;
    uint16_t id = 0;
    Matrix matrix;
    CxForm cx;
    std::string name;
    int clip = 0, blend = 0;
};

void skip_filters(Bytes& b) {
    const int n = b.u8();
    for (int i = 0; i < n && !b.bad; ++i) {
        const int type = b.u8();
        switch (type) {
        case 0: b.skip(23); break;
        case 1: b.skip(9); break;
        case 2: b.skip(15); break;
        case 3: b.skip(27); break;
        case 4: case 7: {
            const int k = b.u8();
            b.skip(size_t(k) * 5 + 19);
            break;
        }
        case 5: {
            const int mx = b.u8(), my = b.u8();
            b.skip(8 + size_t(mx) * my * 4 + 5);
            break;
        }
        case 6: b.skip(80); break;
        default: b.bad = true; return;
        }
    }
}

Place read_place(const uint8_t* d, size_t at, size_t len, uint16_t code) {
    Bytes b{d, at + len, at};
    Place pl;
    if (code == 4) { // PlaceObject
        pl.has_char = true;
        pl.id = b.u16();
        pl.depth = b.u16();
        pl.has_matrix = true;
        pl.matrix = read_matrix(b, 20.0f);
        if (b.p < b.n) {
            pl.has_cx = true;
            pl.cx = read_cxform(b, false);
        }
        return pl;
    }
    const uint8_t f = b.u8();
    const uint8_t f3 = code == 70 ? b.u8() : 0;
    pl.depth = b.u16();
    pl.move = f & 0x01;
    if (code == 70 && ((f3 & 0x08) || ((f3 & 0x10) && (f & 0x02)))) b.str();
    if (f & 0x02) { pl.has_char = true; pl.id = b.u16(); }
    if (f & 0x04) { pl.has_matrix = true; pl.matrix = read_matrix(b, 20.0f); }
    if (f & 0x08) { pl.has_cx = true; pl.cx = read_cxform(b, true); }
    if (f & 0x10) b.u16();
    if (f & 0x20) { pl.has_name = true; pl.name = b.str(); }
    if (f & 0x40) { pl.has_clip = true; pl.clip = b.u16(); }
    if (code == 70) {
        if (f3 & 0x01) skip_filters(b);
        if (f3 & 0x02) { pl.has_blend = true; pl.blend = b.u8(); }
    }
    return pl;
}

std::unique_ptr<Instance> make_instance(Movie* movie, uint16_t id, int depth);
void goto_frame(Instance& in, int frame);
const Timeline* timeline_of(Instance& in);

void apply_frame(Instance& in, const Timeline& tl, int frame, std::vector<std::pair<Instance*, FrameTag>>* actions) {
    if (frame < 0 || frame >= int(tl.frames.size())) return;
    const uint8_t* d = in.movie->data();
    for (const FrameTag& t : tl.frames[frame]) {
        if (t.code == 4 || t.code == 26 || t.code == 70) {
            Place pl = read_place(d, t.at, t.len, t.code);
            auto it = in.children.find(pl.depth);
            Instance* target = it == in.children.end() ? nullptr : it->second.get();
            const bool replace = pl.has_char && (!pl.move || !target || target->id != pl.id);
            if (replace) {
                auto made = make_instance(in.movie, pl.id, pl.depth);
                if (!made) continue;
                if (pl.move && target) { // a move with a new character keeps the old one's place
                    made->matrix = target->matrix;
                    made->cx = target->cx;
                    made->name = target->name;
                    made->clip = target->clip;
                    made->blend = target->blend;
                }
                target = made.get();
                in.children[pl.depth] = std::move(made);
            }
            if (!target) continue;
            if (pl.has_matrix) target->matrix = pl.matrix;
            if (pl.has_cx) target->cx = pl.cx;
            if (pl.has_name) target->name = pl.name;
            if (pl.has_clip) target->clip = pl.clip;
            if (pl.has_blend) target->blend = pl.blend;
        } else if (t.code == 5 || t.code == 28) {
            Bytes b{d, t.at + t.len, t.at};
            if (t.code == 5) b.u16();
            in.children.erase(b.u16());
        } else if (t.code == 12 && actions) {
            actions->push_back({&in, t});
        }
    }
}

/// A frame's actions as far as they go without a condition: stop, play, go to a frame or label.
void run_actions(Instance& in, const FrameTag& t) {
    const uint8_t* d = in.movie->data();
    size_t p = t.at;
    const size_t end = t.at + t.len;
    // a branch anywhere: only what comes before the first one
    int go = -1;
    int play = -1;
    std::string pushed;
    while (p < end) {
        const uint8_t op = d[p++];
        if (!op) break;
        size_t len = 0;
        if (op >= 0x80) {
            if (p + 2 > end) break;
            len = size_t(d[p] | (d[p + 1] << 8));
            p += 2;
        }
        const size_t body = p;
        p += len;
        if (op == 0x99 || op == 0x9d) { // jump, if: forward over what depends on a condition
            if (len < 2) break;
            const int16_t off = int16_t(d[body] | (d[body + 1] << 8));
            if (off < 0) break; // a loop: no further
            p += size_t(off);
            continue;
        }
        if (op == 0x9b || op == 0x8e) { // a function: its body skipped
            if (len < 2) break;
            const uint16_t size = uint16_t(d[body + len - 2] | (d[body + len - 1] << 8));
            p += size;
            continue;
        }
        if (op == 0x07) play = 0;
        else if (op == 0x06) play = 1;
        else if (op == 0x81 && len >= 2) go = int(d[body] | (d[body + 1] << 8));
        else if (op == 0x8c) {
            pushed.assign(reinterpret_cast<const char*>(d + body), strnlen(reinterpret_cast<const char*>(d + body), len));
            go = -2;
        } else if (op == 0x9f && len >= 1) { // GotoFrame2 (frame on the stack): not followed
            break;
        }
    }
    if (go != -1) {
        if (const Timeline* tl = timeline_of(in)) {
            int f = go;
            if (go == -2) {
                auto it = tl->labels.find(pushed);
                f = it == tl->labels.end() ? -1 : it->second;
            }
            if (f >= 0) goto_frame(in, f);
        }
    }
    if (play == 0) in.playing = false;
    if (play == 1) in.playing = true;
}

const Timeline* timeline_of(Instance& in) {
    if (in.id == 0) return &in.movie->root();
    Movie* owner = nullptr;
    Movie::Character ch;
    if (!in.movie->resolve(in.id, owner, ch) || ch.kind != Movie::SpriteK) return nullptr;
    return &owner->sprite(ch.index);
}

std::unique_ptr<Instance> make_instance(Movie* movie, uint16_t id, int depth) {
    Movie* owner = nullptr;
    Movie::Character ch;
    if (!movie->resolve(id, owner, ch)) return nullptr;
    auto in = std::make_unique<Instance>();
    uint16_t own = id;
    movie->resolve(id, owner, ch, &own);
    in->movie = owner; // an imported character plays in its own movie, by its id there
    in->id = own;
    in->kind = ch.kind;
    in->depth = depth;
    if (ch.kind == Movie::SpriteK) {
        in->frame = -1;
        goto_frame(*in, 0);
    }
    return in;
}

void goto_frame(Instance& in, int frame) {
    const Timeline* tl = timeline_of(in);
    if (!tl || tl->frames.empty()) return;
    frame = std::clamp(frame, 0, int(tl->frames.size()) - 1);
    if (frame == in.frame) return;
    std::vector<std::pair<Instance*, FrameTag>> actions;
    if (frame < in.frame || in.frame < 0) {
        // from the start: what stays at the same depth with the same character is kept
        std::map<int, std::unique_ptr<Instance>> old = std::move(in.children);
        in.children.clear();
        for (int f = 0; f <= frame; ++f) apply_frame(in, *tl, f, f == frame ? &actions : nullptr);
        for (auto& [depth, child] : in.children) {
            auto it = old.find(depth);
            if (it != old.end() && it->second->id == child->id && it->second->movie == child->movie && it->second->kind == Movie::SpriteK) {
                Matrix m = child->matrix;
                CxForm cx = child->cx;
                std::string name = child->name;
                int clip = child->clip, blend = child->blend;
                child = std::move(it->second);
                child->matrix = m;
                child->cx = cx;
                child->name = name;
                child->clip = clip;
                child->blend = blend;
            }
        }
    } else {
        for (int f = in.frame + 1; f <= frame; ++f) apply_frame(in, *tl, f, f == frame ? &actions : nullptr);
    }
    in.frame = frame;
    for (auto& [who, tag] : actions) run_actions(*who, tag);
}

void advance_tree(Instance& in) {
    if (in.kind != Movie::SpriteK && in.id != 0) return;
    // the children first made this frame do not advance in it
    std::vector<Instance*> kids;
    for (auto& [depth, child] : in.children) kids.push_back(child.get());
    if (in.playing) {
        const Timeline* tl = timeline_of(in);
        if (tl && tl->frames.size() > 1) {
            const int next = in.frame + 1 >= int(tl->frames.size()) ? 0 : in.frame + 1;
            goto_frame(in, next);
        }
    }
    for (auto& [depth, child] : in.children)
        if (std::find(kids.begin(), kids.end(), child.get()) != kids.end()) advance_tree(*child);
}

// ---------------------------------------------------------------- drawing

/// Signed-area coverage (as font-rs): lines accumulate, a row's running sum is its coverage.
struct Raster {
    int x0 = 0, y0 = 0, w = 0, h = 0;
    std::vector<float> acc;
    void reset(int bx0, int by0, int bw, int bh) {
        x0 = bx0, y0 = by0, w = bw, h = bh;
        acc.assign(size_t(w + 2) * h, 0.0f);
    }
    void line(Vec p0, Vec p1) {
        p0.x -= float(x0), p0.y -= float(y0), p1.x -= float(x0), p1.y -= float(y0);
        if (p0.y == p1.y) return;
        float dir = 1;
        if (p0.y > p1.y) {
            std::swap(p0, p1);
            dir = -1;
        }
        if (p1.y <= 0 || p0.y >= float(h)) return;
        const float dxdy = (p1.x - p0.x) / (p1.y - p0.y);
        float x = p0.x;
        if (p0.y < 0) {
            x -= p0.y * dxdy;
            p0.y = 0;
        }
        const float ymax = std::min(p1.y, float(h));
        const int stride = w + 2;
        for (int y = int(p0.y); y < int(std::ceil(ymax)) && y < h; ++y) {
            const float dy = std::min(float(y + 1), ymax) - std::max(float(y), p0.y);
            float xnext = x + dxdy * dy;
            const float d = dy * dir;
            float xa = std::clamp(x, 0.0f, float(w)), xb = std::clamp(xnext, 0.0f, float(w));
            float lo = std::min(xa, xb), hi = std::max(xa, xb);
            float* row = acc.data() + size_t(y) * stride;
            const float lof = std::floor(lo);
            const int loi = int(lof);
            const float hic = std::ceil(hi);
            const int hii = int(hic);
            if (hii <= loi + 1) {
                const float xmf = 0.5f * (xa + xb) - lof;
                row[loi] += d - d * xmf;
                row[loi + 1] += d * xmf;
            } else {
                const float s = 1.0f / (hi - lo);
                const float x0f = lo - lof;
                const float a0 = 0.5f * s * (1 - x0f) * (1 - x0f);
                const float x1f = hi - hic + 1;
                const float am = 0.5f * s * x1f * x1f;
                row[loi] += d * a0;
                if (hii == loi + 2) {
                    row[loi + 1] += d * (1 - a0 - am);
                } else {
                    const float a1 = s * (1.5f - x0f);
                    row[loi + 1] += d * (a1 - a0);
                    for (int xi = loi + 2; xi < hii - 1; ++xi) row[xi] += d * s;
                    const float a2 = a1 + float(hii - loi - 3) * s;
                    row[hii - 1] += d * (1 - a2 - am);
                }
                row[hii] += d * am;
            }
            x = xnext;
        }
    }
};

struct Painter {
    Surface* s = nullptr;
    std::vector<float>* mask = nullptr; // coverage 0..1 per pixel of the surface, or none
    Library* lib = nullptr;
    Raster r;
};

void edges_box(const std::vector<std::pair<Vec, Vec>>& edges, const Surface& s, int& x0, int& y0, int& x1, int& y1) {
    float a = 1e30f, b = 1e30f, c = -1e30f, d = -1e30f;
    for (auto& [p, q] : edges) {
        a = std::min({a, p.x, q.x});
        b = std::min({b, p.y, q.y});
        c = std::max({c, p.x, q.x});
        d = std::max({d, p.y, q.y});
    }
    x0 = std::max(0, int(std::floor(a)) - 1);
    y0 = std::max(0, int(std::floor(b)) - 1);
    x1 = std::min(s.w, int(std::ceil(c)) + 1);
    y1 = std::min(s.h, int(std::ceil(d)) + 1);
}

/// Fills `edges` (screen pixels, directed: non-zero) with `paint(x, y, out rgba premultiplied)`.
template <class F>
void fill(Painter& p, const std::vector<std::pair<Vec, Vec>>& edges, bool add, F&& paint) {
    if (edges.empty()) return;
    int x0, y0, x1, y1;
    edges_box(edges, *p.s, x0, y0, x1, y1);
    if (x1 <= x0 || y1 <= y0) return;
    p.r.reset(x0, y0, x1 - x0, y1 - y0);
    for (auto& [a, b] : edges) p.r.line(a, b);
    const int stride = p.r.w + 2;
    float rgba[4];
    for (int y = 0; y < p.r.h; ++y) {
        float sum = 0;
        const float* row = p.r.acc.data() + size_t(y) * stride;
        const int sy = y + y0;
        float* dst = p.s->px.data() + (size_t(sy) * p.s->w + x0) * 4;
        const float* mrow = p.mask ? p.mask->data() + size_t(sy) * p.s->w + x0 : nullptr;
        for (int x = 0; x < p.r.w; ++x, dst += 4) {
            sum += row[x];
            float cov = std::min(1.0f, std::fabs(sum));
            if (mrow) cov *= mrow[x];
            if (cov < 1.0f / 512.0f) continue;
            paint(float(x + x0) + 0.5f, float(sy) + 0.5f, rgba);
            const float a = rgba[3] * cov;
            if (a <= 0) continue;
            if (add) {
                dst[0] += rgba[0] * cov;
                dst[1] += rgba[1] * cov;
                dst[2] += rgba[2] * cov;
                dst[3] = dst[3] + a - dst[3] * a;
            } else {
                const float k = 1 - a;
                dst[0] = rgba[0] * cov + dst[0] * k;
                dst[1] = rgba[1] * cov + dst[1] * k;
                dst[2] = rgba[2] * cov + dst[2] * k;
                dst[3] = a + dst[3] * k;
            }
        }
    }
}

/// Coverage into a mask (the clip layers): what `edges` cover, at most 1.
void fill_mask(Painter& p, const std::vector<std::pair<Vec, Vec>>& edges, std::vector<float>& mask) {
    if (edges.empty()) return;
    int x0, y0, x1, y1;
    edges_box(edges, *p.s, x0, y0, x1, y1);
    if (x1 <= x0 || y1 <= y0) return;
    p.r.reset(x0, y0, x1 - x0, y1 - y0);
    for (auto& [a, b] : edges) p.r.line(a, b);
    const int stride = p.r.w + 2;
    for (int y = 0; y < p.r.h; ++y) {
        float sum = 0;
        const float* row = p.r.acc.data() + size_t(y) * stride;
        float* m = mask.data() + size_t(y + y0) * p.s->w + x0;
        for (int x = 0; x < p.r.w; ++x) {
            sum += row[x];
            m[x] = std::min(1.0f, m[x] + std::min(1.0f, std::fabs(sum)));
        }
    }
}

void colour(const float* in, const CxForm& cx, float* out) { // straight in, premultiplied out
    float c[4];
    for (int i = 0; i < 4; ++i) c[i] = std::clamp(in[i] * cx.mul[i] + cx.add[i] / 255.0f, 0.0f, 1.0f);
    out[0] = c[0] * c[3];
    out[1] = c[1] * c[3];
    out[2] = c[2] * c[3];
    out[3] = c[3];
}

void sample(const Image& img, float u, float v, bool clamp_edges, float* out) { // premultiplied
    u -= 0.5f;
    v -= 0.5f;
    const int x0 = int(std::floor(u)), y0 = int(std::floor(v));
    const float fx = u - float(x0), fy = v - float(y0);
    float acc[4] = {0, 0, 0, 0};
    for (int k = 0; k < 4; ++k) {
        int x = x0 + (k & 1), y = y0 + (k >> 1);
        if (clamp_edges) {
            x = std::clamp(x, 0, img.w - 1);
            y = std::clamp(y, 0, img.h - 1);
        } else {
            x = ((x % img.w) + img.w) % img.w;
            y = ((y % img.h) + img.h) % img.h;
        }
        const float wgt = ((k & 1) ? fx : 1 - fx) * ((k >> 1) ? fy : 1 - fy);
        const uint8_t* t = img.rgba.data() + (size_t(y) * img.w + x) * 4;
        for (int c = 0; c < 4; ++c) acc[c] += wgt * t[c];
    }
    for (int c = 0; c < 4; ++c) out[c] = acc[c] / 255.0f;
}

void gradient_at(const Fill& f, float t, float* out) {
    t = std::clamp(t, 0.0f, 1.0f);
    if (f.stops.empty()) {
        std::memcpy(out, f.rgba, sizeof(float) * 4);
        return;
    }
    if (t <= f.stops.front().first) {
        std::memcpy(out, f.stops.front().second.data(), sizeof(float) * 4);
        return;
    }
    for (size_t i = 1; i < f.stops.size(); ++i) {
        if (t <= f.stops[i].first) {
            const float span = f.stops[i].first - f.stops[i - 1].first;
            const float k = span > 0 ? (t - f.stops[i - 1].first) / span : 1;
            for (int c = 0; c < 4; ++c) out[c] = f.stops[i - 1].second[c] * (1 - k) + f.stops[i].second[c] * k;
            return;
        }
    }
    std::memcpy(out, f.stops.back().second.data(), sizeof(float) * 4);
}

void paint_fill(Painter& p, Movie* movie, const Fill& f, const std::vector<std::pair<Vec, Vec>>& edges, const Matrix& m,
                const CxForm& cx, bool add) {
    if (f.type == 0) {
        float c[4];
        colour(f.rgba, cx, c);
        if (c[3] <= 0 && !add) return;
        fill(p, edges, add, [&](float, float, float* out) { std::memcpy(out, c, sizeof(c)); });
    } else if (f.type == 0x10 || f.type == 0x12 || f.type == 0x13) {
        const Matrix inv = (m * f.m).inverse();
        const bool radial = f.type != 0x10;
        fill(p, edges, add, [&](float x, float y, float* out) {
            const Vec g = inv.apply({x, y});
            const float t = radial ? std::sqrt(g.x * g.x + g.y * g.y) / 16384.0f * 20.0f : (g.x * 20.0f + 16384.0f) / 32768.0f;
            float c[4];
            gradient_at(f, t, c);
            colour(c, cx, out);
        });
    } else if (f.type >= 0x40 && f.type <= 0x43) {
        const std::string& name = movie->image_name(f.bitmap);
        if (name.empty()) return; // (65535: a fill with no picture)
        const Image* img = p.lib->image(name);
        if (!img) return;
        // the texture may not be the size the movie was made with: its texels scaled to it
        auto [tw, th] = movie->image_size(f.bitmap);
        Matrix scale;
        if (tw > 0 && th > 0) {
            scale.a = float(tw) / float(img->w);
            scale.d = float(th) / float(img->h);
        }
        const Matrix inv = (m * f.m * scale).inverse();
        const bool clamp_edges = f.type == 0x41 || f.type == 0x43;
        fill(p, edges, add, [&](float x, float y, float* out) {
            const Vec t = inv.apply({x, y});
            float c[4];
            sample(*img, t.x, t.y, clamp_edges, c);
            // premultiplied texel through the transform: mul on the colour and alpha, add by alpha
            const float a = std::clamp(c[3] * cx.mul[3] + cx.add[3] / 255.0f, 0.0f, 1.0f);
            const float k = c[3] > 1e-5f ? a / c[3] : 0.0f;
            for (int i = 0; i < 3; ++i) out[i] = std::clamp(c[i] * cx.mul[i] * k + cx.add[i] / 255.0f * a, 0.0f, a);
            out[3] = a;
        });
    }
}

void path_edges(const std::vector<Path>& paths, int style, const Matrix& m, std::vector<std::pair<Vec, Vec>>& out) {
    for (const Path& pa : paths) {
        const bool right = pa.fill1 == style, left = pa.fill0 == style;
        if (!right && !left) continue;
        for (size_t i = 1; i < pa.pts.size(); ++i) {
            const Vec a = m.apply(pa.pts[i - 1]), b = m.apply(pa.pts[i]);
            if (right) out.push_back({a, b});
            if (left) out.push_back({b, a});
        }
    }
}

void stroke_edges(const std::vector<Path>& paths, int style, float width, const Matrix& m, std::vector<std::pair<Vec, Vec>>& out) {
    const float hw = std::max(0.5f, width * m.scale() * 0.5f);
    auto poly = [&](const Vec* v, int n) {
        for (int i = 0; i < n; ++i) out.push_back({v[i], v[(i + 1) % n]});
    };
    for (const Path& pa : paths) {
        if (pa.line != style || pa.pts.size() < 2) continue;
        std::vector<Vec> s;
        for (const Vec& v : pa.pts) s.push_back(m.apply(v));
        for (size_t i = 1; i < s.size(); ++i) {
            const float dx = s[i].x - s[i - 1].x, dy = s[i].y - s[i - 1].y;
            const float len = std::sqrt(dx * dx + dy * dy);
            if (len < 1e-4f) continue;
            const float nx = -dy / len * hw, ny = dx / len * hw;
            const Vec q[4] = {{s[i - 1].x + nx, s[i - 1].y + ny}, {s[i].x + nx, s[i].y + ny}, {s[i].x - nx, s[i].y - ny},
                              {s[i - 1].x - nx, s[i - 1].y - ny}};
            // all in one turn: the quad's own
            const float area = (q[1].x - q[0].x) * (q[2].y - q[0].y) - (q[2].x - q[0].x) * (q[1].y - q[0].y);
            if (area < 0) {
                const Vec r[4] = {q[3], q[2], q[1], q[0]};
                poly(r, 4);
            } else {
                poly(q, 4);
            }
        }
        if (hw > 1.0f) { // round joins and caps
            for (const Vec& c : s) {
                Vec o[8];
                for (int k = 0; k < 8; ++k) {
                    const float t = float(k) * 0.785398f;
                    o[k] = {c.x + std::cos(t) * hw, c.y + std::sin(t) * hw};
                }
                poly(o, 8);
            }
        }
    }
}

// The texts' words: html taken out, entities made characters.
std::string plain_text(const std::string& in, bool html) {
    if (!html) return in;
    std::string out;
    for (size_t i = 0; i < in.size(); ++i) {
        if (in[i] == '<') {
            const size_t e = in.find('>', i);
            if (e == std::string::npos) break;
            std::string tag = in.substr(i + 1, e - i - 1);
            for (auto& c : tag) c = char(std::tolower(uint8_t(c)));
            if ((tag == "br" || tag == "br/" || tag == "/p") && !out.empty()) out += '\n';
            i = e;
        } else if (in[i] == '&') {
            const size_t e = in.find(';', i);
            const std::string ent = e == std::string::npos ? "" : in.substr(i + 1, e - i - 1);
            if (ent == "amp") out += '&';
            else if (ent == "lt") out += '<';
            else if (ent == "gt") out += '>';
            else if (ent == "quot") out += '"';
            else if (ent == "apos") out += '\'';
            else if (ent == "nbsp") out += ' ';
            else { out += '&'; continue; }
            i = e;
        } else {
            out += in[i];
        }
    }
    while (!out.empty() && out.back() == '\n') out.pop_back();
    return out;
}

void draw_text(Painter& p, Instance& in, const EditText& t, const Matrix& m, const CxForm& cx, bool add) {
    std::string words = in.text_set ? in.text : plain_text(t.text, t.html);
    if (!in.text_set && p.lib->translate && !words.empty() && words[0] == '$') {
        const std::string tr = p.lib->translate(words);
        if (!tr.empty()) words = tr;
    }
    if (words.empty()) return;
    const std::vector<const Font*> fonts = in.movie->glyph_fonts(t.font);
    if (fonts.empty()) return;
    const Font* font = fonts[0];
    // a character's glyph: from the first font that has it
    auto glyph = [&](uint32_t c, float& scale) -> const Glyph* {
        for (const Font* f : fonts) {
            auto it = f->codes.find(c);
            if (it != f->codes.end()) {
                scale = t.height / f->em;
                return &f->glyphs[it->second];
            }
        }
        return nullptr;
    };
    const float k = t.height / font->em; // font units to the text's pixels
    const float ascent = font->ascent * k, descent = font->descent * k;
    const float leading = t.leading + font->leading * k;
    const float left = t.bounds.x0 + 2 + t.left, right = t.bounds.x1 - 2 - t.right;
    const float space = font->codes.count(' ') ? font->glyphs[font->codes.at(' ')].advance * k : t.height * 0.3f;
    // lines (wrapped at spaces when the text wraps)
    std::vector<std::vector<uint32_t>> lines(1);
    std::vector<uint32_t> cps = utf8_points(words);
    auto width_of = [&](const std::vector<uint32_t>& l) {
        float w = 0;
        for (uint32_t c : l) {
            float gk = k;
            const Glyph* g = glyph(c, gk);
            w += g ? g->advance * gk : space;
        }
        return w;
    };
    for (size_t i = 0; i < cps.size(); ++i) {
        const uint32_t c = cps[i];
        if (c == '\n' || c == '\r') {
            if (t.multiline || t.wrap) lines.emplace_back();
            continue;
        }
        lines.back().push_back(c);
        if (t.wrap && width_of(lines.back()) > right - left) {
            // back to the last space
            auto& l = lines.back();
            auto sp = std::find(l.rbegin(), l.rend(), uint32_t(' '));
            if (sp != l.rend() && sp.base() - l.begin() > 1) {
                std::vector<uint32_t> rest(sp.base(), l.end());
                l.erase(sp.base() - 1, l.end());
                lines.push_back(rest);
            }
        }
    }
    CxForm tc = cx;
    float base[4];
    std::memcpy(base, t.rgba, sizeof(base));
    float y = t.bounds.y0 + 2 + ascent;
    std::vector<std::pair<Vec, Vec>> edges;
    for (const auto& l : lines) {
        const float w = width_of(l);
        float x = left + t.indent;
        if (t.align == 1) x = right - w;
        else if (t.align == 2) x = left + (right - left - w) * 0.5f;
        for (uint32_t c : l) {
            float gk = k;
            const Glyph* g = glyph(c, gk);
            if (!g) {
                x += space;
                continue;
            }
            Matrix gm;
            gm.a = gm.d = gk;
            gm.tx = x;
            gm.ty = y;
            const Matrix full = m * gm;
            path_edges(g->paths, 1, full, edges);
            x += g->advance * gk;
        }
        y += ascent + descent + leading;
    }
    float col[4];
    colour(base, tc, col);
    fill(p, edges, add, [&](float, float, float* out) { std::memcpy(out, col, sizeof(col)); });
}

void draw_instance(Painter& p, Instance& in, const Matrix& parent, const CxForm& pcx, bool add, std::vector<float>* mask_out);

void draw_children(Painter& p, Instance& in, const Matrix& m, const CxForm& cx, bool add) {
    struct Clip {
        int until;
        std::vector<float> mask;
        std::vector<float>* outer;
    };
    std::vector<Clip> clips;
    for (auto& [depth, child] : in.children) {
        while (!clips.empty() && depth > clips.back().until) {
            p.mask = clips.back().outer;
            clips.pop_back();
            if (!clips.empty()) p.mask = &clips.back().mask;
        }
        if (!child->visible) continue;
        if (child->clip > 0) {
            Clip c;
            c.until = child->clip;
            c.outer = p.mask;
            c.mask.assign(size_t(p.s->w) * p.s->h, 0.0f);
            draw_instance(p, *child, m, cx, false, &c.mask);
            if (p.mask)
                for (size_t i = 0; i < c.mask.size(); ++i) c.mask[i] *= (*p.mask)[i];
            clips.push_back(std::move(c));
            p.mask = &clips.back().mask;
            continue;
        }
        draw_instance(p, *child, m, cx, add, nullptr);
    }
    while (!clips.empty()) {
        p.mask = clips.back().outer;
        clips.pop_back();
    }
}

void draw_instance(Painter& p, Instance& in, const Matrix& parent, const CxForm& pcx, bool add, std::vector<float>* mask_out) {
    const Matrix m = parent * in.matrix;
    const CxForm cx = pcx * in.cx;
    add = add || in.blend == 8;
    if (!mask_out && cx.mul[3] <= 0.0f && cx.add[3] <= 0.0f) return;
    Movie* owner = nullptr;
    Movie::Character ch;
    if (in.id == 0) {
        draw_children(p, in, m, cx, add);
        return;
    }
    if (!in.movie->resolve(in.id, owner, ch)) return;
    if (ch.kind == Movie::ShapeK) {
        const Shape& s = owner->shape(ch.index);
        for (size_t i = 0; i < s.fills.size(); ++i) {
            std::vector<std::pair<Vec, Vec>> edges;
            path_edges(s.paths, int(i) + 1, m, edges);
            if (mask_out) fill_mask(p, edges, *mask_out);
            else paint_fill(p, owner, s.fills[i], edges, m, cx, add);
        }
        if (!mask_out) {
            for (size_t i = 0; i < s.lines.size(); ++i) {
                std::vector<std::pair<Vec, Vec>> edges;
                stroke_edges(s.paths, int(i) + 1, s.lines[i].width, m, edges);
                paint_fill(p, owner, s.lines[i].fill, edges, m, cx, add);
            }
        }
    } else if (ch.kind == Movie::TextK) {
        if (!mask_out) draw_text(p, in, owner->text(ch.index), m, cx, add);
    } else if (ch.kind == Movie::SpriteK) {
        if (mask_out) {
            // a sprite as a mask: what its shapes cover
            for (auto& [depth, child] : in.children) draw_instance(p, *child, m, cx, false, mask_out);
        } else {
            draw_children(p, in, m, cx, add);
        }
    }
}

bool box_of(Instance& in, const Matrix& m, float& x0, float& y0, float& x1, float& y1) {
    Movie* owner = nullptr;
    Movie::Character ch;
    bool any = false;
    auto add_rect = [&](float a, float b, float c, float d) {
        const Vec pts[4] = {m.apply({a, b}), m.apply({c, b}), m.apply({c, d}), m.apply({a, d})};
        for (const Vec& v : pts) {
            x0 = std::min(x0, v.x);
            y0 = std::min(y0, v.y);
            x1 = std::max(x1, v.x);
            y1 = std::max(y1, v.y);
        }
        any = true;
    };
    if (in.id != 0 && in.movie->resolve(in.id, owner, ch)) {
        if (ch.kind == Movie::ShapeK) {
            const Rect& r = owner->shape(ch.index).bounds;
            add_rect(r.x0, r.y0, r.x1, r.y1);
        } else if (ch.kind == Movie::TextK) {
            const Rect& r = owner->text(ch.index).bounds;
            add_rect(r.x0, r.y0, r.x1, r.y1);
        }
    }
    for (auto& [depth, child] : in.children)
        if (child->visible && !child->clip) any = box_of(*child, m * child->matrix, x0, y0, x1, y1) || any;
    return any;
}

} // namespace

// ---------------------------------------------------------------- the player

Player::Player(Library& library, const std::string& movie) : lib_(library) {
    movie_ = lib_.movie(movie);
    if (!movie_) return;
    root_ = std::make_unique<Instance>();
    root_->movie = movie_;
    root_->id = 0;
    root_->kind = Movie::SpriteK;
    goto_frame(*root_, 0);
    apply_requests();
}

Player::~Player() = default;

float Player::fps() const { return movie_ ? movie_->fps() : 30.0f; }
float Player::width() const { return movie_ ? movie_->width() : 1280.0f; }
float Player::height() const { return movie_ ? movie_->height() : 720.0f; }

void Player::tick() {
    advance_tree(*root_);
    apply_requests();
    dirty_ = true;
}

void Player::advance(float seconds) {
    if (!root_) return;
    time_ += seconds;
    const float step = 1.0f / fps();
    int n = 0;
    while (time_ >= step && n < 8) {
        time_ -= step;
        tick();
        ++n;
    }
    if (time_ > step) time_ = 0; // far behind: not caught up
}

void Player::render(Surface& s, const Matrix& view, int threads) {
    if (!root_) return;
    threads = std::clamp(threads, 1, std::max(1, s.h / 32));
    if (threads == 1) {
        Painter p;
        p.s = &s;
        p.lib = &lib_;
        draw_instance(p, *root_, view, CxForm{}, false, nullptr);
        dirty_ = false;
        return;
    }
    // In bands, each a picture of its own (a row's coverage is its own: the same picture)
    std::vector<std::thread> workers;
    const int rows = (s.h + threads - 1) / threads;
    for (int t = 0; t < threads; ++t) {
        const int y0 = t * rows, y1 = std::min(s.h, y0 + rows);
        if (y0 >= y1) break;
        workers.emplace_back([this, &s, view, y0, y1] {
            Surface band;
            band.w = s.w;
            band.h = y1 - y0;
            band.px.assign(s.px.begin() + ptrdiff_t(size_t(y0) * s.w * 4), s.px.begin() + ptrdiff_t(size_t(y1) * s.w * 4));
            Matrix shifted = view;
            shifted.ty -= float(y0);
            Painter p;
            p.s = &band;
            p.lib = &lib_;
            draw_instance(p, *root_, shifted, CxForm{}, false, nullptr);
            std::copy(band.px.begin(), band.px.end(), s.px.begin() + ptrdiff_t(size_t(y0) * s.w * 4));
        });
    }
    for (auto& w : workers) w.join();
    dirty_ = false;
}

Instance* Player::find(const std::string& path) {
    if (!root_) return nullptr;
    if (path.empty()) return root_.get();
    Instance* cur = root_.get();
    size_t i = 0;
    while (cur && i <= path.size()) {
        const size_t e = path.find('.', i);
        const std::string part = path.substr(i, e == std::string::npos ? std::string::npos : e - i);
        if (part.empty()) break;
        Instance* next = nullptr;
        for (auto& [depth, child] : cur->children) {
            if (child->name == part || (child->name.empty() && part == "d" + std::to_string(depth))) {
                next = child.get();
                break;
            }
        }
        cur = next;
        if (e == std::string::npos) break;
        i = e + 1;
    }
    return cur;
}

void Player::apply_requests() {
    for (Added& a : added_) {
        if (!a.movie) {
            if (Instance* like = find(a.like)) {
                a.movie = like->movie;
                a.id = like->id;
                a.matrix = like->matrix;
                a.cx = like->cx;
            }
        }
        Instance* parent = a.movie ? find(a.parent) : nullptr;
        if (!parent || parent->children.count(a.depth)) continue;
        std::unique_ptr<Instance> in = make_instance(a.movie, a.id, a.depth);
        if (!in) continue;
        in->name = a.name;
        in->matrix = a.matrix;
        in->cx = a.cx;
        parent->children[a.depth] = std::move(in);
    }
    for (auto& [path, r] : requests_) {
        Instance* in = find(path);
        if (!in) continue;
        if (r.has_frame) {
            const Timeline* tl = timeline_of(*in);
            int f = r.frame;
            if (tl && !r.label.empty()) {
                auto it = tl->labels.find(r.label);
                f = it == tl->labels.end() ? -1 : it->second;
            }
            if (tl && f >= 0) {
                if (!r.play || in->frame < 0) goto_frame(*in, f);
                in->playing = r.play;
                if (r.play) r.has_frame = false; // played from there once
            }
        }
        if (r.has_text) {
            in->text = r.text;
            in->text_set = true;
        }
        if (r.visible >= 0) in->visible = r.visible != 0;
        if (r.has_matrix) in->matrix = r.matrix;
        if (r.has_cx) in->cx = r.cx;
    }
}

void Player::show_label(const std::string& path, const std::string& label, bool play) {
    Request& r = requests_[path];
    r.has_frame = true;
    r.label = label;
    r.frame = -1;
    r.play = play;
    if (Instance* in = find(path); in && play) {
        const Timeline* tl = timeline_of(*in);
        if (tl) {
            auto it = tl->labels.find(label);
            if (it != tl->labels.end()) goto_frame(*in, it->second);
        }
    }
    apply_requests();
    dirty_ = true;
}

void Player::show_frame(const std::string& path, int frame, bool play) {
    Request& r = requests_[path];
    r.has_frame = true;
    r.label.clear();
    r.frame = frame;
    r.play = play;
    if (Instance* in = find(path); in && play) goto_frame(*in, frame);
    apply_requests();
    dirty_ = true;
}

void Player::set_text(const std::string& path, const std::string& utf8) {
    Request& r = requests_[path];
    if (r.has_text && r.text == utf8) return;
    r.has_text = true;
    r.text = utf8;
    apply_requests();
    dirty_ = true;
}

void Player::set_visible(const std::string& path, bool visible) {
    Request& r = requests_[path];
    if (r.visible == int(visible)) return;
    r.visible = visible ? 1 : 0;
    apply_requests();
    dirty_ = true;
}

void Player::set_matrix(const std::string& path, const Matrix& m) {
    Request& r = requests_[path];
    r.has_matrix = true;
    r.matrix = m;
    apply_requests();
    dirty_ = true;
}

void Player::set_cx(const std::string& path, const CxForm& cx) {
    Request& r = requests_[path];
    r.has_cx = true;
    r.cx = cx;
    apply_requests();
    dirty_ = true;
}

void Player::add(const std::string& parent, const std::string& name, const std::string& like, int depth) {
    for (const Added& a : added_)
        if (a.parent == parent && a.depth == depth) return;
    Added a;
    a.parent = parent;
    a.name = name;
    a.like = like;
    a.depth = depth;
    added_.push_back(a);
    apply_requests();
    dirty_ = true;
}

void Player::clear_requests() {
    requests_.clear();
    added_.clear();
}

bool Player::bounds(const std::string& path, float& x0, float& y0, float& x1, float& y1) {
    // the matrices from the root down to it
    if (!root_) return false;
    Matrix m;
    Instance* cur = root_.get();
    size_t i = 0;
    while (true) {
        const size_t e = path.find('.', i);
        const std::string part = path.substr(i, e == std::string::npos ? std::string::npos : e - i);
        Instance* next = nullptr;
        for (auto& [depth, child] : cur->children)
            if (child->name == part || (child->name.empty() && part == "d" + std::to_string(depth))) {
                next = child.get();
                break;
            }
        if (!next) return false;
        m = m * next->matrix;
        cur = next;
        if (e == std::string::npos) break;
        i = e + 1;
    }
    x0 = y0 = 1e30f;
    x1 = y1 = -1e30f;
    return box_of(*cur, m, x0, y0, x1, y1);
}

int Player::frame(const std::string& path) {
    Instance* in = find(path);
    return in ? in->frame : -1;
}

bool Player::playing(const std::string& path) {
    Instance* in = find(path);
    return in && in->playing;
}

std::vector<std::string> Player::labels(const std::string& path) {
    std::vector<std::string> out;
    Instance* in = path.empty() ? root_.get() : find(path);
    if (!in) return out;
    const Timeline* tl = timeline_of(*in);
    if (!tl) return out;
    for (auto& [name, frame] : tl->labels) out.push_back(name);
    return out;
}

} // namespace Gfx
