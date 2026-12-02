// SPDX-License-Identifier: GPL-2.0-or-later
// PROTOTYPE launcher: a player of the game's own menu movies (Scaleform GFx, which is Flash's SWF
// with a few tags of its own), so the launcher's screens are the game's screens and not drawings
// of them. The movies and their pictures come from the player's game files (or the port's own
// versions of them, with the mods' looks), made ready by scripts/launcher_gfx.py; nothing ships.
//
// What it does: reads the movies (shapes with solid, gradient and bitmap fills and lines, sprites
// and their timelines with labels, edit texts, fonts with their glyphs, the game's external images,
// imports and exports between movies), plays the timelines (the frames' places, moves and removes,
// a frame's stop / play / goto as far as they come without conditions), and draws a frame into a
// picture of its own (a software rasterizer: coverage by signed area, non-zero filling, bitmap
// fills sampled bilinearly, colour transforms, masks, the adding blend). What it does not: the
// movies' ActionScript beyond that (the launcher drives the movies itself: which frame a button
// shows, what a text says), filters (glows, blurs), morph shapes, sounds and video.
#pragma once
#include <cstdint>
#include <functional>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

namespace Gfx {

struct Vec {
    float x = 0, y = 0;
};

/// x' = a x + c y + tx, y' = b x + d y + ty (as SWF's: a, d the scale, b, c the rotation and skew).
struct Matrix {
    float a = 1, b = 0, c = 0, d = 1, tx = 0, ty = 0;
    Vec apply(Vec p) const { return {a * p.x + c * p.y + tx, b * p.x + d * p.y + ty}; }
    /// this, after `o` (o first).
    Matrix operator*(const Matrix& o) const;
    Matrix inverse() const;
    float scale() const; ///< the mean scale it gives lengths
};

/// A colour transform: colour * mul + add (add in 0..255).
struct CxForm {
    float mul[4] = {1, 1, 1, 1};
    float add[4] = {0, 0, 0, 0};
    /// this, applied after `inner` (inner first).
    CxForm operator*(const CxForm& inner) const;
};

/// A picture: RGBA, alpha premultiplied.
struct Image {
    int w = 0, h = 0;
    std::vector<uint8_t> rgba;
};

/// What a frame is drawn into: RGBA floats, alpha premultiplied.
struct Surface {
    int w = 0, h = 0;
    std::vector<float> px;
    void resize(int width, int height);
    void clear(float r = 0, float g = 0, float b = 0, float a = 0);
    /// RGBA bytes (alpha premultiplied, or straight when `straight`).
    void to_bytes(std::vector<uint8_t>& out, bool straight = false) const;
};

class Movie;
struct Library;

/// One placed thing: a shape, a text, a sprite with its own timeline.
struct Instance {
    Movie* movie = nullptr;
    uint16_t id = 0;
    int kind = 0; ///< Movie::Kind
    int depth = 0;
    Matrix matrix;
    CxForm cx;
    std::string name;
    int clip = 0;  ///< the last depth this one masks (0: no mask)
    int blend = 0; ///< SWF's blend mode (8: add)
    bool visible = true;
    // a sprite's
    int frame = -1;
    bool playing = true;
    std::map<int, std::unique_ptr<Instance>> children;
    // a text's (empty: the movie's own)
    std::string text;
    bool text_set = false;
};

/// The movies, their pictures and fonts, loaded once.
struct Library {
    Library();
    ~Library();
    Library(const Library&) = delete;
    Library& operator=(const Library&) = delete;
    /// The bytes of a movie by its file name ("protocontrols.gfx"); empty when there is none.
    std::function<std::vector<uint8_t>(const std::string& name)> read_movie;
    /// A picture by the game's name for it ("protomainmenu__I12.dds"); false when there is none.
    std::function<bool(const std::string& name, Image& out)> read_image;
    /// A text's own words ("$MAIN_MENU") in the player's language; empty: shown as they are.
    std::function<std::string(const std::string& key)> translate;

    Movie* movie(const std::string& name);
    const Image* image(const std::string& name);
    void log(const std::string& line);
    std::vector<std::string> lines; ///< what went wrong, for the launcher's log

private:
    std::recursive_mutex lock_; // (a picture is drawn in bands at once: what is loaded, loaded once)
    std::map<std::string, std::unique_ptr<Movie>> movies_;
    std::map<std::string, std::unique_ptr<Image>> images_;
};

/// A movie playing: its root timeline and what the launcher asks of it.
class Player {
public:
    Player(Library& library, const std::string& movie);
    ~Player();
    bool ok() const { return root_ != nullptr; }
    float fps() const;
    float width() const;  ///< the stage, in pixels
    float height() const;

    /// Plays on: as many frames as the time asks (at the movie's rate).
    void advance(float seconds);
    /// Draws the current frame into `s`, the stage scaled to it by `view` (stage pixels to its pixels);
    /// in `threads` bands at once.
    void render(Surface& s, const Matrix& view, int threads = 1);
    /// Something changed since the last render.
    bool dirty() const { return dirty_; }

    /// What the launcher asks for, by path ("mcBtnNew.mcText.txtLabel": instance names from the
    /// root, or "d27" for a depth without a name). Each holds until asked otherwise, whatever the
    /// timelines do (a sprite made again by its timeline is asked again).
    void show_label(const std::string& path, const std::string& label, bool play = false);
    void show_frame(const std::string& path, int frame, bool play = false);
    void set_text(const std::string& path, const std::string& utf8);
    void set_visible(const std::string& path, bool visible);
    void set_matrix(const std::string& path, const Matrix& m);
    void set_cx(const std::string& path, const CxForm& cx);
    /// One more of what is at `like` (a button, say) under `parent` ("" the root) at `depth`,
    /// called `name` (made again whenever its parent's timeline drops it); asked of by its name.
    void add(const std::string& parent, const std::string& name, const std::string& like, int depth);
    void clear_requests();
    Instance* find(const std::string& path);
    /// A sprite's current frame (from 0) and whether it plays; -1 when there is none.
    int frame(const std::string& path);
    bool playing(const std::string& path);
    /// The screen box of what is at `path` (its bounds through its matrices), in stage pixels.
    bool bounds(const std::string& path, float& x0, float& y0, float& x1, float& y1);
    /// The labels of a sprite at `path`.
    std::vector<std::string> labels(const std::string& path);

private:
    struct Request {
        int frame = -1;
        std::string label;
        bool play = false, has_frame = false;
        std::string text;
        bool has_text = false;
        int visible = -1;
        bool has_matrix = false, has_cx = false;
        Matrix matrix;
        CxForm cx;
    };
    void tick();
    void apply_requests();
    Library& lib_;
    Movie* movie_ = nullptr;
    std::unique_ptr<Instance> root_;
    float time_ = 0;
    bool dirty_ = true;
    std::map<std::string, Request> requests_;
    struct Added {
        std::string parent, name, like;
        Movie* movie = nullptr;
        uint16_t id = 0;
        int depth = 0;
        Matrix matrix;
        CxForm cx;
    };
    std::vector<Added> added_;
};

} // namespace Gfx
