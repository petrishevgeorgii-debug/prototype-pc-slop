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
    // 0..1: how much of a strong red-orange cast over the whole picture is taken out.
    float balance;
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
        const vec3 weights = vec3(0.2126, 0.7152, 0.0722);
        // The 2008 build's infected zones: a grey sky and haze, only the goo red. The game tints
        // the whole picture red-orange there; a grey-world balance, from a 5 x 5 grid of samples
        // over the picture, takes that cast out (only a strong red-orange one, and less on the
        // strongly coloured, so the goo and the blood stay red).
        if (pp.balance > 0.0) {
            vec3 m = vec3(0.0);
            for (int i = 0; i < 5; ++i) {
                for (int j = 0; j < 5; ++j) {
                    vec3 s = texture(texSampler, vec2(0.1 + 0.2 * float(i), 0.12 + 0.19 * float(j))).rgb;
                    if (pp.srgb_input) s = degamma(s);
                    m += gamma(s);
                }
            }
            m /= 25.0;
            float ml = dot(m, weights);
            float haze = clamp(((m.r - m.b) / max(ml, 0.05) - 0.18) * 2.5, 0.0, 1.0) * pp.balance;
            vec3 gain = clamp(vec3(ml) / max(m, vec3(0.04)), vec3(0.5), vec3(2.0));
            float chroma = max(c.r, max(c.g, c.b)) - min(c.r, min(c.g, c.b));
            c = mix(c, c * gain, haze * (1.0 - 0.6 * smoothstep(0.3, 0.7, chroma)));
        }
        // The look, on the display-encoded picture as a grade would be.
        float luma = dot(c, weights);
        c = mix(vec3(luma), c, pp.saturation);
        c = (c - 0.5) * pp.contrast + 0.5;
        // A haze on the mid tones only: black stays black (the menus), white stays white.
        c += pp.lift * 4.0 * c * (1.0 - c);
        c += vec3(pp.warmth, 0.0, -pp.warmth) * luma;
        color = vec4(clamp(c, 0.0, 1.0), color_linear.a);
    }
}
