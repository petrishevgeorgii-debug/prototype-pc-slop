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
    // The 2008 beta mod: blood on the screen after a consume (0..1) and which splash it is.
    float blood;
    float blood_seed;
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

float hash1(float n) {
    return fract(sin(n) * 43758.5453);
}

// One blot of blood at `centre` (in screen units, x scaled by the aspect), `radius` across, its
// edge wobbling: 1 inside, 0 outside; `core` how far in (1 at its middle).
float blot(vec2 p, vec2 centre, float radius, float id, out float core) {
    vec2 delta = p - centre;
    float angle = atan(delta.y, delta.x);
    float wobble = 1.0 + 0.13 * sin(angle * 3.0 + id * 3.1) + 0.08 * sin(angle * 7.0 + id * 7.7)
                 + 0.05 * sin(angle * 13.0 + id * 1.9) + 0.03 * sin(angle * 23.0 + id * 5.3);
    float dist = length(delta) / (radius * wobble);
    core = clamp(1.0 - dist, 0.0, 1.0);
    return 1.0 - smoothstep(0.9, 1.0, dist);
}

// The 2008 demo's blood on the screen (1:19): big blots toward the edges and corners, smaller
// drops thrown about them, running down as they go. Returns the blood's cover, `shade` its depth.
float blood_on_screen(vec2 uv_, float aspect, float seed, float age, out float shade) {
    vec2 p = vec2(uv_.x * aspect, uv_.y);
    float cover = 0.0;
    shade = 0.0;
    for (int i = 0; i < 12; i++) {
        float id = float(i) + seed * 13.0;
        vec2 c = vec2(hash1(id * 1.7 + 0.3), hash1(id * 2.3 + 1.1)) * 2.0 - 1.0;
        c = sign(c) * pow(abs(c), vec2(0.5)) * 0.5 + 0.5;   // out toward the edges
        c.x *= aspect;
        c.y += age * 0.06 * hash1(id * 5.3);                // running down
        float r = 0.05 + 0.11 * hash1(id * 3.1 + 2.0);
        float core;
        float spot = blot(p, c, r, id, core);
        // its trail, where it ran
        float trail = (1.0 - smoothstep(0.0, r * 0.35, abs(p.x - c.x))) * step(c.y - age * 0.06, p.y) * step(p.y, c.y);
        cover = max(cover, max(spot, trail * 0.8));
        shade = max(shade, core * spot);
        for (int j = 0; j < 4; j++) {                       // its drops
            float jd = id * 9.0 + float(j);
            vec2 o = vec2(hash1(jd * 1.3), hash1(jd * 2.9)) * 2.0 - 1.0;
            vec2 dc = c + o * r * 2.4;
            float dcore;
            float drop = blot(p, dc, r * (0.1 + 0.18 * hash1(jd * 4.1)), jd, dcore);
            cover = max(cover, drop);
        }
    }
    return cover;
}

void main() {
    vec4 color_linear = texture(texSampler, uv);
    if (pp.hdr) {
        color = color_linear;
    } else {
        if (pp.srgb_input) color_linear.rgb = degamma(color_linear.rgb);
        vec3 c = gamma(color_linear.rgb);
        // The look, on the display-encoded picture as a grade would be.
        float luma = dot(c, vec3(0.2126, 0.7152, 0.0722));
        c = mix(vec3(luma), c, pp.saturation);
        c = (c - 0.5) * pp.contrast + 0.5;
        // A haze on the mid tones only: black stays black (the menus), white stays white.
        c += pp.lift * 4.0 * c * (1.0 - c);
        c += vec3(pp.warmth, 0.0, -pp.warmth) * luma;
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
            c = mix(c, film, pp.menu);
        }
        if (pp.blood > 0.0) {
            vec2 size = vec2(textureSize(texSampler, 0));
            float shade;
            float cover = blood_on_screen(uv, size.x / size.y, pp.blood_seed, 1.0 - pp.blood, shade);
            vec3 gore = vec3(0.40, 0.015, 0.02) * (0.6 + 0.55 * shade) + vec3(0.05, 0.0, 0.0) * (1.0 - cover);
            c = mix(c, gore, cover * min(1.0, pp.blood * 1.4) * 0.92);
        }
        color = vec4(clamp(c, 0.0, 1.0), color_linear.a);
    }
}
