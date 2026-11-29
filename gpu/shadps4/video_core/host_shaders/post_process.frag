// SPDX-FileCopyrightText: Copyright 2024 shadPS4 Emulator Project
// SPDX-License-Identifier: GPL-2.0-or-later

#version 450

layout (location = 0) in vec2 uv;
layout (location = 0) out vec4 color;

layout (binding = 0) uniform sampler2D texSampler;

layout (push_constant) uniform settings {
    float gamma;
    bool hdr;
    bool srgb_input;
    // The port's look (THEORDER_LOOK, e.g. the 2008 beta mod's): identity at 1, 1, 0, 0.
    // lift is a haze on the mid tones; warmth tints by brightness.
    float saturation;
    float contrast;
    float lift;
    float warmth;
    // The 2008 beta mod's menus (0..1): the picture as black and white film; seed moves its grain.
    float menu;
    float seed;
    // The 2008 look (identity at 0, 1, 0): the sky to an overcast white, the picture brighter, the
    // highlights hazy, as the April 2008 build's flat overcast day.
    float sky;
    float exposure;
    float haze;
    // The 2008 glow (0: none): what is bright spreads a soft light round itself.
    float bloom;
    // The tone curve (identity at 1): a power on the shown picture. Above 1 the mid tones go
    // darker and white stays white, where a lower exposure turns white to grey.
    float tone;
    // The 2008 light's grade (identity at 0, 0). peak gives the very brightest back what a
    // tone curve with a low white takes from all the bright: paint and flashes stand out of a
    // grey sky. tint warms the dark and middle tones and leaves the bright ones as they are.
    float peak;
    float tint;
    // The remaster mod's picture (identity at 0, 0, 0, 0). curve: more contrast about the middle,
    // an S, with the blacks set a little deeper. split: the shadows cooler, the lights warmer.
    // sharp: the picture's fine detail raised. vignette: the corners a little darker.
    float curve;
    float split;
    float sharp;
    float vignette;
    // The alpha mod's picture (identity at 0, 0). alpha: the golden evening of the earliest
    // footage (1: made of the game's noon; less over the engine's own evening light). edge: the
    // picture is seen through an opening in red (0..1, the smaller the lower Alex's health:
    // that build shows his health so, and has no bar); seed moves the opening's rim.
    float alpha;
    float edge;
    // The alpha mod's menus (0..1): what is red or orange in the game's menus (they are red on
    // black) in the HUD's pale bone, the dim parts in the evening's gold.
    float menu_alpha;
} pp;

const float cutoff = 0.0031308, a = 1.055, b = 0.055, d = 12.92;
vec3 gamma(vec3 rgb) {
    return mix(
        a * pow(rgb, vec3(1.0 / (2.4 + 1.0 - pp.gamma))) - b,
        d * rgb / pp.gamma,
        lessThan(rgb, vec3(cutoff))
    );
}

// Exact inverse of gamma() at unit gamma, for buffers that are sRGB encoded but must be sampled
// through a UNORM view because Vulkan has no sRGB variant of the 10-bit format.
vec3 degamma(vec3 rgb) {
    return mix(
        pow(max(rgb + b, 0.0) / a, vec3(2.4)),
        rgb / d,
        lessThan(rgb, vec3(d * cutoff))
    );
}

const vec3 weights = vec3(0.2126, 0.7152, 0.0722);

// The alpha minimap's plate on a 16:9 picture, in units of the picture's height: its middle, and
// its eight sides (the way out of each, and how far it is from the middle). From
// scripts/proto_alpha.py (MINIMAP_CENTRE, PLATE; tests/test_proto_alpha.py holds the two together).
const vec2 plate_centre = vec2(0.16667, 0.81667);
const vec3 plate_sides[8] = vec3[8](
    vec3(0.0000, -1.0000, 0.08561), vec3(0.7071, -0.7071, 0.08611),
    vec3(1.0000, 0.0000, 0.08611), vec3(0.7071, 0.7071, 0.08611),
    vec3(0.0000, 1.0000, 0.08611), vec3(-0.7071, 0.7071, 0.08611),
    vec3(-1.0000, 0.0000, 0.09860), vec3(-0.7071, -0.7071, 0.09656));

// How far this pixel is out of the plate: 0 on it, 1 from three thousandths of the picture's
// height off it.
float off_plate() {
    vec2 at = vec2(uv.x * 16.0 / 9.0, uv.y) - plate_centre;
    float out_of = -1.0;
    for (int i = 0; i < 8; ++i) out_of = max(out_of, dot(at, plate_sides[i].xy) - plate_sides[i].z);
    return smoothstep(0.0, 0.003, out_of);
}

// The look, on the display-encoded picture as a grade would be.
vec3 look(vec3 c) {
    float luma = dot(c, weights);
    if (pp.sky > 0.0) {
        // The 2008 build's overcast: what is bright and leans blue (the sky, its clouds, glass
        // that shows it) goes a pale grey-white.
        float w = smoothstep(-0.01, 0.08, c.b - c.r) * smoothstep(0.30, 0.55, luma) * pp.sky;
        c = mix(c, (luma * 0.55 + 0.45) * vec3(0.97, 0.975, 0.98), w);
        luma = dot(c, weights);
    }
    if (pp.alpha > 0.0) {
        // The footage's picture, worked out beside its frames set straight (b81; b80's was one
        // cast over a lifted picture: a flat orange wash). The brightness: more contrast about
        // the middle with the dark parts left deep, a little lighter above. The colour: a cast
        // that follows the brightness, a strong orange in the dark and middle tones (the
        // footage's ground and walls) going to a pale yellow in the lights (its sky, its
        // paint); a colour keeps half of its own hue under it. Both casts leave the brightness
        // as it is. At 1 this makes the footage's evening of the game's noon; over the engine's
        // own evening light (game/p1/console.cpp, THEORDER_BETA with e) it is laid on thinner.
        vec3 k = clamp(c, 0.0, 1.0);
        float l = dot(k, weights);
        float y = mix(l, l * l * (3.0 - 2.0 * l), 0.75);
        y = 1.0 - pow(1.0 - y, 1.25);
        vec3 hue = mix(vec3(1.0), k / max(l, 1e-4), 0.5 * smoothstep(0.0, 0.02, l));
        vec3 warm = mix(vec3(1.62, 0.83, 0.34), vec3(1.20, 0.98, 0.60), smoothstep(0.45, 1.0, y));
        c = mix(c, y * hue * warm, pp.alpha);
        luma = dot(c, weights);
    }
    if (pp.curve > 0.0) {
        vec3 k = clamp(c, 0.0, 1.0);
        c = mix(k, k * k * (3.0 - 2.0 * k), pp.curve);
        c = (c - 0.04 * pp.curve) / (1.0 - 0.04 * pp.curve);
        luma = dot(c, weights);
    }
    if (pp.split > 0.0) {
        float l = clamp(luma, 0.0, 1.0);
        c += pp.split * (vec3(-0.012, 0.0, 0.022) * (1.0 - l) * (1.0 - l) + vec3(0.022, 0.008, -0.020) * l * l);
        luma = dot(c, weights);
    }
    // Above 1 the saturation is a vibrance: the greyer a colour, the more it gains, so a pale
    // street gets its colour back and the HUD's full red is not pushed out of range.
    float spread = max(c.r, max(c.g, c.b)) - min(c.r, min(c.g, c.b));
    float sat = pp.saturation > 1.0 ? 1.0 + (pp.saturation - 1.0) * (1.0 - clamp(spread, 0.0, 1.0)) : pp.saturation;
    c = mix(vec3(luma), c, sat);
    vec3 plain = clamp(c, 0.0, 1.0);
    c *= pp.exposure;
    c = (c - 0.5) * pp.contrast + 0.5;
    if (pp.tone != 1.0) c = pow(max(c, vec3(0.0)), vec3(pp.tone));
    if (pp.peak > 0.0) c += pp.peak * pow(plain, vec3(14.0));
    // A haze on the mid tones only: black stays black (the menus), white stays white.
    c += pp.lift * 4.0 * c * (1.0 - c);
    // ... and on the highlights, toward a pale grey-white.
    c += pp.haze * smoothstep(0.45, 0.95, dot(c, weights)) * (vec3(0.93, 0.94, 0.95) - c);
    c += vec3(pp.warmth, 0.0, -pp.warmth) * luma;
    if (pp.tint != 0.0) {
        float now = dot(c, weights);
        c += vec3(pp.tint, 0.0, -pp.tint) * (1.0 - smoothstep(0.5, 0.85, now)) * smoothstep(0.0, 0.08, now);
    }
    return c;
}

// The picture at a place as it is shown: display encoded, with the look.
vec3 shown(vec2 at) {
    vec3 rgb = texture(texSampler, at).rgb;
    if (pp.srgb_input) rgb = degamma(rgb);
    return clamp(look(gamma(rgb)), 0.0, 1.0);
}

// The glow at this pixel: the bright parts of the shown picture around it (what is brighter
// than 0.70, by its brightest channel, so fire counts as a lamp does), from 24 places on a
// spiral of 4% of the picture's height, nearer ones more. The spiral is turned by another angle
// at each pixel (interleaved gradient noise): the few samples show as a fine dither, not as
// rings. (b63-b67 took the picture before the look: with the look darkening it, the glow put the
// undarkened sky back over everything, the HUD too, in blotches.)
vec3 glow() {
    const int taps = 24;
    vec2 size = vec2(textureSize(texSampler, 0));
    vec2 reach = 0.040 * vec2(size.y / size.x, 1.0);
    float turn = 6.2831853 * fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    vec3 sum = vec3(0.0);
    float total = 0.0;
    for (int i = 0; i < taps; ++i) {
        float t = (float(i) + 0.5) / float(taps);
        float angle = float(i) * 2.39996323 + turn;
        vec3 s = shown(uv + vec2(cos(angle), sin(angle)) * sqrt(t) * reach);
        float w = 1.0 - 0.6 * t;
        sum += s * smoothstep(0.70, 1.0, max(s.r, max(s.g, s.b))) * w;
        total += w;
    }
    return sum / total;
}

void main() {
    vec4 color_linear = texture(texSampler, uv);
    if (pp.hdr) {
        color = color_linear;
    } else {
        if (pp.srgb_input) color_linear.rgb = degamma(color_linear.rgb);
        vec3 c = gamma(color_linear.rgb);
        if (pp.sharp > 0.0) {
            // the picture against its four neighbours: what differs from them is raised
            vec2 px = 1.0 / vec2(textureSize(texSampler, 0));
            vec3 near = vec3(0.0);
            for (int i = 0; i < 4; ++i) {
                vec2 off = vec2(i == 0 ? px.x : i == 1 ? -px.x : 0.0, i == 2 ? px.y : i == 3 ? -px.y : 0.0);
                vec3 n = texture(texSampler, uv + off).rgb;
                if (pp.srgb_input) n = degamma(n);
                near += gamma(n);
            }
            c += pp.sharp * (c - near * 0.25);
        }
        c = look(c);
        // The glow lights only what is darker than it: the light of a bright part spills on to
        // its darker surroundings, and a bright surface is not made brighter by itself (b63-b66
        // laid the glow over everything as a screen, which washed a bright scene out to white).
        if (pp.bloom > 0.0) c += pp.bloom * max(glow() - clamp(c, 0.0, 1.0), vec3(0.0));
        if (pp.edge > 0.0) {
            // The footage's health: the picture is seen through an opening in flat, full red
            // that closes in from the sides as Alex is hurt, and is an oval inside the screen
            // when he is near death. The opening's rim is uneven and drifts a little (seed);
            // faint rays run out from the middle through the red; the picture's own light shows
            // through it slightly. The alpha minimap's plate (plate_sides) stays clear, as the
            // footage's map lies over the red.
            vec2 p = (uv - 0.5) * 2.0;
            float turn = atan(p.y, p.x);
            float r = length(p / vec2(mix(1.16, 0.66, pp.edge), mix(1.95, 0.93, pp.edge)));
            r += 0.048 * sin(2.0 * turn + 0.7 + 0.25 * sin(pp.seed * 0.05)) + 0.038 * sin(3.0 * turn + 1.9 + pp.seed * 0.021)
               + 0.028 * sin(7.0 * turn + 4.1 - pp.seed * 0.017) + 0.014 * sin(13.0 * turn + 0.3);
            float w = smoothstep(1.0, 1.15, r) * min(1.0, pp.edge * 2.5);
            float rays = 0.6 * pow(0.5 + 0.5 * sin(turn * 23.0 + 3.0 * sin(turn * 7.0 + 1.3)), 4.0)
                       + 0.4 * pow(0.5 + 0.5 * sin(turn * 41.0 + 2.0 * sin(turn * 11.0)), 6.0);
            float light = dot(clamp(c, 0.0, 1.0), weights);
            vec3 red = vec3(0.88, 0.05, 0.09) * (0.86 + 0.22 * light) + vec3(0.09, 0.10, 0.09) * rays * w;
            w *= off_plate();
            c = mix(c, red, w * (0.80 + 0.16 * w));
        }
        if (pp.vignette > 0.0) {
            float far = clamp(length((uv - 0.5) * vec2(1.0, 0.9)) - 0.25, 0.0, 1.0);
            c *= 1.0 - pp.vignette * far * sqrt(far);
        }
        if (pp.menu_alpha > 0.0) {
            // The alpha menus: the game's menus in the hand of the mod's HUD (a dark plate, pale
            // lines, a white fill). The game's menus are red on black, the chosen row orange:
            // what is red or orange (red the largest, the hue from 28 degrees toward magenta to
            // 36 toward yellow, with some colour to it) is set anew by its red: the brighter the
            // paler, text in the HUD's bone, and the more orange the whiter, so the chosen row is
            // white; what is dim (the film behind the menus, a row's bar, the frame's lines)
            // keeps the evening's gold. Every other colour stays: a picture in a menu, the
            // map's gold mark. Worked out on the game's own menus' frames (the main menu,
            // Video, Load, Controller); the HUD is not a menu.
            vec3 k = clamp(c, 0.0, 1.0);
            float most = max(k.r, max(k.g, k.b)), span = max(most - min(k.r, min(k.g, k.b)), 1e-4);
            float hue = 60.0 * (k.g - k.b) / span;
            float w = step(most - 1e-6, k.r) * (1.0 - smoothstep(36.0, 44.0, hue)) * (1.0 - smoothstep(12.0, 28.0, -hue))
                    * smoothstep(0.18, 0.45, span / max(most, 1e-4));
            float orange = clamp(k.g / max(k.r, 1e-4), 0.0, 1.0);
            float f = 0.95 * pow(k.r, 1.45);
            float bright = f + (1.0 - f) * orange * smoothstep(0.3, 0.9, k.r);
            vec3 pale = mix(vec3(0.9255, 0.9020, 0.8235), vec3(0.9804, 0.9725, 0.9490), orange);
            vec3 colour = mix(pale, vec3(1.25, 0.875, 0.45), 1.0 - smoothstep(0.18, 0.5, bright));
            c = mix(c, colour * bright, w * pp.menu_alpha);
        }
        if (pp.menu > 0.0) {
            // The 2008 menus: the game's menus, and the game behind the pause, in black and white
            // with grain and scan lines. A red glow reads as bright as white (the menus are red
            // on black). What the port draws in magenta is its red: the selection's bar.
            float value = max(c.r, max(c.g, c.b));
            float grey = mix(dot(c, vec3(0.2126, 0.7152, 0.0722)), value, 0.75);
            vec3 film = vec3(grey) * vec3(0.95, 0.95, 0.92);
            float mark = clamp((min(c.r, c.b) - c.g) * 4.0 - 0.4, 0.0, 1.0);
            vec3 red = vec3(max(c.r, c.b) * 0.9, c.g * 0.4 + 0.03, c.g * 0.4 + 0.03);
            film = mix(film, red, mark);
            float n = fract(sin(dot(gl_FragCoord.xy + vec2(pp.seed, pp.seed * 1.7), vec2(12.9898, 78.233))) * 43758.5453);
            film += (n - 0.5) * 0.07;
            film *= 1.0 - 0.07 * step(0.5, fract(gl_FragCoord.y / 3.0));
            // Old stock through a projector (b63): the corners fall off, and now and then a
            // scratch runs down the film for a few frames, at another place each time.
            film *= 1.0 - 0.30 * smoothstep(0.42, 0.90, length((uv - 0.5) * vec2(1.0, 0.82)));
            float reel = floor(pp.seed / 6.0);
            float lane = fract(sin(reel * 78.233) * 43758.5453);
            float there = step(0.62, fract(sin(reel * 3.7 + 1.3) * 9431.17));
            float wobble = 0.0012 * sin(uv.y * 23.0 + reel);
            film += there * 0.11 * smoothstep(0.0011, 0.0, abs(uv.x - lane - wobble));
            c = mix(c, film, pp.menu);
        }
        color = vec4(clamp(c, 0.0, 1.0), color_linear.a);
    }
}
