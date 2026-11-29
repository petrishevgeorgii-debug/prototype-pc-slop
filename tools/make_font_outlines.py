#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Makes data/fonts/<name>.json.gz, the outlines scripts/proto_font.py sets the game's texts in,
from a TrueType font (a developer's tool: it needs Pillow, numpy and scikit-image; the port itself
reads only its result).

    tools/make_font_outlines.py Montserrat-ExtraBold.ttf data/fonts/montserrat-extrabold.json.gz "Montserrat ExtraBold"
    tools/make_font_outlines.py RobotoCondensed-Bold.ttf data/fonts/roboto-condensed-bold.json.gz "Roboto Condensed Bold"

(the fonts: Montserrat[wght].ttf of the Montserrat project at weight 800, and Roboto[wdth,wght].ttf
of the Roboto project at width 75 and weight 700, each by fontTools' instancer)

Each glyph is drawn large by FreeType and its edge traced into closed polygons: a font made from
a variable one keeps the overlapping parts of its letters, which a Flash glyph (filled by the
even-odd rule) would show as holes; the drawn letter has none. The result: {"name", "notice",
"upm": units an em, "cap": the capitals' height, "glyphs": {"<code>": [advance, [[x, y, x, y,
...], ...]]}}, y up from the base line, outer edges and holes turning opposite ways."""
import gzip
import json
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from skimage import measure

UPM = 8000          # the result's units an em
SIZE = 1536         # px an em while tracing
TOLERANCE = 0.9     # px a traced edge may leave the drawn one by
CODES = [*range(0x20, 0x7f), 0xa0, 0xab, 0xbb, *range(0xc0, 0x180), *range(0x400, 0x460), 0x490, 0x491,
         0x2013, 0x2014, 0x2018, 0x2019, 0x201a, 0x201c, 0x201d, 0x201e, 0x2026, 0x2116, 0x20ac]


def area(points):
    return sum(points[i][0] * points[(i + 1) % len(points)][1] - points[(i + 1) % len(points)][0] * points[i][1]
               for i in range(len(points))) / 2


def trace(font, char):
    """(advance, contours) of one character, in UPM units, y up."""
    advance = font.getlength(char)
    box = font.getbbox(char, anchor='ls')
    margin = 8
    if not box or box[2] <= box[0] or box[3] <= box[1]:
        return round(advance * UPM / SIZE), []
    width, height = box[2] - box[0] + 2 * margin, box[3] - box[1] + 2 * margin
    ox, oy = margin - box[0], margin - box[1]          # the origin (the base line's start) on the picture
    image = Image.new('L', (int(width), int(height)), 0)
    ImageDraw.Draw(image).text((ox, oy), char, font=font, fill=255, anchor='ls')
    grid = np.asarray(image, dtype=np.float32) / 255
    out = []
    for contour in measure.find_contours(grid, 0.5):
        poly = measure.approximate_polygon(contour, TOLERANCE)
        if len(poly) < 4:
            continue
        points = [(round((c + 0.5 - ox) * UPM / SIZE), round((oy - (r + 0.5)) * UPM / SIZE)) for r, c in poly[:-1]]
        points = [p for i, p in enumerate(points) if p != points[i - 1]]
        if len(points) >= 3 and abs(area(points)) > (UPM / 400) ** 2:
            out.append(points)
    return round(advance * UPM / SIZE), out


NOTICES = {
    'Montserrat': 'Outlines traced from Montserrat ExtraBold, Copyright 2024 The Montserrat.Git Project Authors '
                  '(https://github.com/JulietaUla/Montserrat.git), SIL Open Font License 1.1 '
                  '(data/fonts/OFL-Montserrat.txt)',
    'Roboto': 'Outlines traced from Roboto Condensed Bold (Roboto at width 75, weight 700), Copyright 2011 The '
              'Roboto Project Authors (https://github.com/googlefonts/roboto-classic), SIL Open Font License 1.1 '
              '(data/fonts/OFL-Roboto.txt)',
}


def main(source, target, name):
    font = ImageFont.truetype(source, SIZE)
    cap = font.getbbox('H', anchor='ls')
    glyphs = {}
    for code in CODES:
        char = chr(code)
        if code not in (0x20, 0xa0) and font.getmask(char).getbbox() is None:
            continue                                   # the font has no such letter
        advance, contours = trace(font, char)
        glyphs[str(code)] = [advance, [[v for p in c for v in p] for c in contours]]
    # (a letter the font lacks comes out as its "missing" box: left out by comparing with one)
    missing = trace(font, '￿')[1]
    glyphs = {k: v for k, v in glyphs.items() if not (missing and v[1] == [[x for p in c for x in p] for c in missing])}
    data = {'name': name, 'upm': UPM, 'cap': round(-cap[1] * UPM / SIZE),
            'notice': NOTICES[name.split()[0]],
            'glyphs': glyphs}
    with gzip.GzipFile(target, 'wb', mtime=0) as f:
        f.write(json.dumps(data, separators=(',', ':'), sort_keys=True).encode())
    points = sum(len(c) // 2 for g in glyphs.values() for c in g[1])
    print(f'{len(glyphs)} glyphs, {points} points, cap {data["cap"]} of {UPM}')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3])
