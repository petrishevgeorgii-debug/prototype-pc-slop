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
    // The alpha mod's picture (identity at 0): the golden evening of the earliest footage (1:
    // made of the game's noon; less the later the engine's own hour is).
    float alpha;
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
        // GamePro daylight: cool charcoal shade, dusty midtones and pearl sky.
        // Ease the highlights into white while retaining the red of the HUD.
        vec3 k = clamp(c, 0.0, 1.0);
        float l = dot(k, weights);
        float sun = smoothstep(0.17, 0.64, l);
        float sky = smoothstep(0.30, 0.68, l) * smoothstep(0.025, 0.16, k.b - k.r);
        float chroma = max(k.r, max(k.g, k.b)) - min(k.r, min(k.g, k.b));
        float y = l * (1.16 - 0.16 * l) + 0.033 * (1.0 - l);
        vec3 light = mix(vec3(0.99, 0.985, 1.05), vec3(1.13, 1.025, 0.855), sun);
        light = mix(light, vec3(1.035, 1.02, 0.94), smoothstep(0.64, 0.98, l));
        float pigment = smoothstep(0.27, 0.74, chroma);
        vec3 g = (vec3(y) + (k - l) * mix(0.63, 0.96, pigment)) * light;
        g = mix(g, vec3(1.0, 0.985, 0.926) * (0.50 + 0.50 * y), sky);
        g = mix(g, k, smoothstep(0.84, 0.99, min(k.r, min(k.g, k.b))));
        c = mix(c, g, pp.alpha);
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
    vec2 reach = (pp.alpha > 0.0 ? 0.056 : 0.040) * vec2(size.y / size.x, 1.0);
    float turn = 6.2831853 * fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    vec3 sum = vec3(0.0);
    float total = 0.0;
    for (int i = 0; i < taps; ++i) {
        float t = (float(i) + 0.5) / float(taps);
        float angle = float(i) * 2.39996323 + turn;
        vec3 s = shown(uv + vec2(cos(angle), sin(angle)) * (pp.alpha > 0.0 ? t * (0.25 + 0.75 * t) : sqrt(t)) * reach);
        float w = 1.0 - 0.6 * t;
        // Concentrate alpha taps near the source. Weight by brightness so
        // saturated signs and damage flashes do not fog the entire street.
        float energy = pp.alpha > 0.0 ? 1.20 * dot(s, weights) : max(s.r, max(s.g, s.b));
        sum += s * smoothstep(0.70, 1.0, energy) * w;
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
        if (pp.alpha > 0.0) {
            // Blend along diagonal edges only. Opposite samples of similar
            // brightness describe thin strokes and should stay sharp.
            vec2 px = 1.0 / vec2(textureSize(texSampler, 0));
            vec3 e = texture(texSampler, uv + vec2(px.x, 0)).rgb;
            vec3 w = texture(texSampler, uv - vec2(px.x, 0)).rgb;
            vec3 n = texture(texSampler, uv - vec2(0, px.y)).rgb;
            vec3 s = texture(texSampler, uv + vec2(0, px.y)).rgb;
            vec2 grad = abs(vec2(dot(e-w, weights), dot(n-s, weights)));
            float diagonal = smoothstep(0.045, 0.32, min(grad.x, grad.y));
            vec3 mean = (e + w + n + s) * 0.25;
            if (pp.srgb_input) mean = degamma(mean);
            c = mix(c, gamma(mean), (0.09 + 0.30 * diagonal) * pp.alpha);
        }
        c = look(c);
        // The glow lights only what is darker than it: the light of a bright part spills on to
        // its darker surroundings, and a bright surface is not made brighter by itself (b63-b66
        // laid the glow over everything as a screen, which washed a bright scene out to white).
        if (pp.bloom > 0.0) {
            vec3 halo = glow();
            vec3 base = clamp(c, 0.0, 1.0);
            // Soft light from the bright sky reaches midtones too.
            vec3 spill = max(halo - base, vec3(0.0));
            if (pp.alpha > 0.0)
                spill = mix(spill, halo * (1.0 - base), 0.70 * pp.alpha);
            c += pp.bloom * spill;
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
