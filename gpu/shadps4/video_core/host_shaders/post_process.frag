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

void main() {
    vec4 color_linear = texture(texSampler, uv);
    if (pp.hdr) {
        color = color_linear;
    } else {
        if (pp.srgb_input) color_linear.rgb = degamma(color_linear.rgb);
        vec3 c = gamma(color_linear.rgb);
        // The look, on the display-encoded picture as a grade would be.
        const vec3 weights = vec3(0.2126, 0.7152, 0.0722);
        float luma = dot(c, weights);
        if (pp.sky > 0.0) {
            // The 2008 build's overcast: what is bright and leans blue (the sky, its clouds, glass
            // that shows it) goes a pale grey-white.
            float w = smoothstep(-0.01, 0.08, c.b - c.r) * smoothstep(0.30, 0.55, luma) * pp.sky;
            c = mix(c, (luma * 0.55 + 0.45) * vec3(0.97, 0.975, 0.98), w);
            luma = dot(c, weights);
        }
        c = mix(vec3(luma), c, pp.saturation);
        c *= pp.exposure;
        c = (c - 0.5) * pp.contrast + 0.5;
        // A haze on the mid tones only: black stays black (the menus), white stays white.
        c += pp.lift * 4.0 * c * (1.0 - c);
        // ... and on the highlights, toward a pale grey-white.
        c += pp.haze * smoothstep(0.45, 0.95, dot(c, weights)) * (vec3(0.93, 0.94, 0.95) - c);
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
        color = vec4(clamp(c, 0.0, 1.0), color_linear.a);
    }
}
