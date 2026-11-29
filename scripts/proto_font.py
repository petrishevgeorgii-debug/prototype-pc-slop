#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The mods' fonts: the game's texts set in a wide, heavy grotesque, as the April 2008 build's
were (the 2008 beta mod's), or in a narrow, heavy one, as the earliest footage's objectives
(the alpha mod's: Roboto Condensed Bold, data/fonts/roboto-condensed-bold.json.gz; STYLES).

The game's three text fonts (PrototypeTitlePS4, PrototypeSubtitle, PrototypeBodyPS4: Flash fonts
in p1/art/hud/fonts_latin.gfx and gfxfontlib.gfx) keep their names, sizes, line heights and
every symbol the game draws as a button; their letters, digits and punctuation take the outlines
of data/fonts/montserrat-extrabold.json.gz (traced from Montserrat ExtraBold, SIL Open Font
License: tools/make_font_outlines.py). The new letters are much wider than the game's narrow
ones, so each font is set a little smaller and a little narrower than its capitals' height
would have it, to keep its texts about as long as they were (FIT).

The results go to <out>/<game path in lower case>, read instead of the game's files
(THEORDER_FILE_OVERRIDES); the prompts' copy of a font file (the Xbox or keyboard buttons) is the
one changed when there is one. The game folder is only read."""
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_menu  # noqa: E402  (SWF tags)
import proto_xbox as px  # noqa: E402  (Flash fonts: read_font, write_font, glyph shapes)

VERSION = 3  # of this script's output (part of the cache key)
HUD = px.HUD
FONT_FILES = px.FONT_FILES
FONTS = ('PrototypeTitlePS4', 'PrototypeSubtitle', 'PrototypeBodyPS4')
OUTLINES = Path(__file__).resolve().parent.parent / 'data' / 'fonts' / 'montserrat-extrabold.json.gz'
# The alpha mod's font (THEORDER_ALPHA_FONT=1): the earliest footage's only text, its objectives'
# boxes, is a small, heavy, narrow grotesque: Roboto Condensed Bold (SIL Open Font License).
ALPHA_OUTLINES = OUTLINES.with_name('roboto-condensed-bold.json.gz')
# A style: its outlines, whose it is in the log, and what the log calls it.
STYLES = {'beta': (OUTLINES, 'Beta 2008', 'the 2008 font'), 'alpha': (ALPHA_OUTLINES, 'Alpha', 'the alpha\'s font')}
EM = 1024 * 20           # a Flash font's em
FIT = 1.06               # a text may come out this much longer than it was
SMALLEST = 0.86          # ... by setting the font no smaller than this of its capitals' height
NARROWEST = 0.88         # ... and no narrower than this
# The codes a font's letters are measured by (capitals and small letters, Latin and Cyrillic).
MEASURE = (*range(0x41, 0x5b), *range(0x61, 0x7b), *range(0x410, 0x450))


BUTTON_FONTS = ('PrototypeTitlePS4', 'PrototypeBodyPS4')   # their 0xA1..0xBF are the PS4 buttons


def replaced(code, name=''):
    """Whether a code is a letter, digit or punctuation mark (set anew), not one of the symbols
    the game's fonts draw as buttons (0xA1..0xBF, the lozenge) or anything else of their own.
    The subtitles' font draws no buttons: its guillemets are set anew too."""
    return 0x21 <= code <= 0x7e or 0xc0 <= code <= 0x17f or 0x400 <= code <= 0x4ff or \
        code in (0x2013, 0x2014, 0x2018, 0x2019, 0x201a, 0x201c, 0x201d, 0x201e, 0x2026, 0x2116, 0x20ac) or \
        (code in (0xab, 0xbb) and name not in BUTTON_FONTS)


def load(path=OUTLINES):
    """{'cap': the capitals' height, 'upm': units an em, 'glyphs': {code: (advance, [[(x, y), ...],
    ...])}} of an outlines file, y up."""
    data = json.loads(gzip.decompress(Path(path).read_bytes()))
    glyphs = {int(code): (advance, [list(zip(c[0::2], c[1::2])) for c in contours])
              for code, (advance, contours) in data['glyphs'].items()}
    return {'cap': data['cap'], 'upm': data['upm'], 'name': data.get('name', ''), 'glyphs': glyphs}


def _area(points):
    return sum(points[i][0] * points[(i + 1) % len(points)][1] - points[(i + 1) % len(points)][0] * points[i][1]
               for i in range(len(points))) / 2


def _shape(contours):
    """A glyph's SHAPE: straight closed contours, filled as the game's own glyphs are (fill 0,
    outer edges of positive area in the font's y-down units, holes negative)."""
    if not contours:
        return px.encode_shape(1, 0, [])
    biggest = max(contours, key=lambda c: abs(_area(c)))
    if _area(biggest) < 0:
        contours = [c[::-1] for c in contours]
    recs = []
    for i, points in enumerate(contours):
        recs.append(['style', 3 if i == 0 else 1, 1 if i == 0 else None, None, None, points[0]])
        recs.extend(['l', x, y] for x, y in points[1:])
        recs.append(['l', *points[0]])
    return px.encode_shape(1, 0, recs)


def _layout(f):
    """(ascent, descent, leading, advances, bounds (each RECT's bytes), kerning [(a, b, by)])."""
    n, rest = f['n'], f['rest']
    ascent, descent, leading = struct.unpack_from('<hhh', rest, 0)
    advances = list(struct.unpack_from(f'<{n}h', rest, 6))
    pos, bounds = 6 + 2 * n, []
    for _ in range(n):
        start = pos
        _, pos = px._rect(rest, pos)
        bounds.append(rest[start:pos])
    count = struct.unpack_from('<H', rest, pos)[0] if pos + 2 <= len(rest) else 0
    if len(rest) != pos + 2 + 6 * count:
        raise ValueError('a font layout of another shape')
    kerning = [struct.unpack_from('<HHh', rest, pos + 2 + 6 * i) for i in range(count)]
    return ascent, descent, leading, advances, bounds, kerning


def fit(f, new):
    """(size, squeeze): the new letters' scale (of the font's own capitals' height) and their
    further narrowing, for the font's texts to come out no more than FIT longer than they were."""
    index = {c: i for i, c in enumerate(f['codes'])}
    advances = _layout(f)[3]
    if 0x48 not in index:
        return None
    h = px.parse_shape(f['shapes'][index[0x48]])[2]
    if not h:
        return None
    cap = -px.bbox(h)[1]
    codes = [c for c in MEASURE if c in index and c in new['glyphs']]
    if cap <= 0 or not codes:
        return None
    k = cap / new['cap']
    wider = sum(new['glyphs'][c][0] * k for c in codes) / max(1, sum(advances[index[c]] for c in codes))
    size = min(1.0, max(SMALLEST, (FIT / wider) ** 0.5))
    squeeze = min(1.0, max(NARROWEST, FIT / (wider * size)))
    return k * size, squeeze


def restyle(f, new):
    """The font with its letters set in the new outlines; how many were. Unchanged (0) when it
    has no capital H to size them by."""
    scale = fit(f, new)
    if scale is None:
        return f, 0
    k, squeeze = scale
    ascent, descent, leading, advances, bounds, kerning = _layout(f)
    shapes = list(f['shapes'])
    done = set()
    name = f['name'].rstrip(b'\0').decode('latin-1')
    for i, code in enumerate(f['codes']):
        if not replaced(code, name) or code not in new['glyphs']:
            continue
        advance, contours = new['glyphs'][code]
        shapes[i] = _shape([[(round(x * k * squeeze), round(-y * k)) for x, y in c] for c in contours])
        advances[i] = max(-32768, min(32767, round(advance * k * squeeze)))
        bounds[i] = px._encode_rect((0, 0, 0, 0))
        done.add(code)
    if not done:
        return f, 0
    # (a pair's kerning was made for the old letters' shapes)
    kerning = [(a, b, by) for a, b, by in kerning if a not in done and b not in done]
    rest = struct.pack('<hhh', ascent, descent, leading) + struct.pack(f'<{f["n"]}h', *advances) + \
        b''.join(bounds) + struct.pack('<H', len(kerning)) + b''.join(struct.pack('<HHh', *k3) for k3 in kerning)
    return {**f, 'shapes': shapes, 'rest': rest}, len(done)


def patch_fonts(data, new, log=lambda m: None, who='Beta 2008'):
    """A font movie with the game's text fonts restyled; unchanged when it has none of them."""
    start = proto_menu.movie_start(data)
    out, last, changed = bytearray(data[:start]), start, 0
    for header, body, end, f in px.fonts_in(data):
        name = f['name'].rstrip(b'\0').decode('latin-1')
        if name not in FONTS:
            continue
        try:
            styled, count = restyle(f, new)
        except (ValueError, struct.error, IndexError) as error:
            log(f'{who}: the font {name} stays ({error})')
            continue
        if not count:
            continue
        out += data[last:header] + proto_menu.tag(px.DEFINE_FONT3, px.write_font(styled))
        last = end
        changed += count
    if not changed:
        return data
    out += data[last:]
    return proto_menu.with_length(bytes(out))


def _fingerprint(path):
    s = Path(path).stat()
    return [str(path), s.st_size, s.st_mtime_ns]


def _generate_archives(archives, out, stamp, base_roots, log, style='beta'):
    """generate() for a game in archives (p1/*.rcf): the font movies are members of them, told by
    the fonts they hold. Each archive with one gets a patch in `out`, which includes the patch of
    the same archive in the first of `base_roots` that has one (the menus', which includes the
    prompts'): the runtime reads one patch an archive, the first override's."""
    outlines, who, what = STYLES[style]
    bases = {}
    for archive in archives:
        for root in base_roots:
            candidate = Path(root) / 'p1' / (archive.name.lower() + '.patch')
            if candidate.is_file():
                bases[archive.name] = candidate
                break
    key = hashlib.sha256(json.dumps({'v': VERSION, 'outlines': _fingerprint(outlines),
                                     'archives': [_fingerprint(a) for a in archives],
                                     'bases': {n: _fingerprint(p) for n, p in sorted(bases.items())}},
                                    sort_keys=True).encode()).hexdigest()
    try:
        if json.loads(stamp.read_text(encoding='utf-8')).get('key') == key:
            return str(out)
    except (OSError, ValueError):
        pass
    stamp.unlink(missing_ok=True)
    for old in (out / 'p1').glob('*.rcf.patch'):
        old.unlink(missing_ok=True)
    new = load(outlines)
    names = [name.encode('latin-1') for name in FONTS]
    made = 0
    for archive in archives:
        entries, read = proto_menu.archive_view(archive, bases.get(archive.name))
        members = []
        for entry_at, _, offset, length in entries:
            if length < 64:
                continue
            head = read(offset, 16)
            if not (head.startswith(b'RZ\0\0') or head[:3] in (b'GFX', b'FWS', b'CFX', b'CWS')):
                continue
            data, packed = proto_menu.unpack(read(offset, length))
            if data is None or not any(name in data for name in names):
                continue
            try:
                styled = patch_fonts(data, new, log, who)
            except (ValueError, struct.error, IndexError) as error:
                log(f'{who}: a font movie in {archive.name} keeps its font ({error})')
                continue
            if styled != data:
                members.append((entry_at, b'RZ\0\0' + struct.pack('<III', 0, len(styled), 0) + zlib.compress(styled, 6)
                                if packed else styled))
        if members:
            proto_menu.write_archive_patch(archive, out / 'p1' / (archive.name.lower() + '.patch'),
                                           bases.get(archive.name), members)
            made += len(members)
    if not made:
        log(f'{who}: the game\'s own font (no font movies found in the archives)')
        return None
    stamp.write_text(json.dumps({'key': key}), encoding='utf-8')
    log(f'{who}: the game\'s texts in {what} ({new["name"]}, {made} font movies in the archives)')
    return str(out)


def generate(game, out, base_roots=(), log=print, style='beta'):
    """Writes the restyled font movies into `out` (cached) and returns it, or None when the game
    folder has no loose font movies (an archive dump) or nothing could be changed. A font movie
    in one of `base_roots` (the prompts' overrides) is the one changed: `out` must then come
    before them in THEORDER_FILE_OVERRIDES. `style`: whose font (STYLES)."""
    outlines, who, what = STYLES[style]
    relative = str(HUD).replace('\\', '/').lower()
    sources = {}
    for name in FONT_FILES:
        own = Path(game) / HUD / name
        if not own.is_file():
            continue
        sources[name] = next((Path(r) / relative / name.lower() for r in base_roots
                              if (Path(r) / relative / name.lower()).is_file()), own)
    out = Path(out)
    stamp = out / 'font.json'
    archives = [] if sources else sorted(p for p in (Path(game) / 'p1').glob('*.rcf') if p.is_file())
    if archives and outlines.is_file():
        return _generate_archives(archives, out, stamp, base_roots, log, style)
    for old in (out / 'p1').glob('*.rcf.patch'):
        old.unlink(missing_ok=True)
    if not sources or not outlines.is_file():
        stamp.unlink(missing_ok=True)
        for name in FONT_FILES:
            (out / relative / name.lower()).unlink(missing_ok=True)
        log(f'{who}: the game\'s own font (no loose font movies in the game folder)' if outlines.is_file()
            else f'{who}: the game\'s own font (the port\'s outlines are missing)')
        return None
    key = hashlib.sha256(json.dumps({'v': VERSION, 'outlines': _fingerprint(outlines),
                                     'files': {n: _fingerprint(p) for n, p in sorted(sources.items())}},
                                    sort_keys=True).encode()).hexdigest()
    try:
        if json.loads(stamp.read_text(encoding='utf-8')).get('key') == key:
            return str(out)
    except (OSError, ValueError):
        pass
    new = load(outlines)
    made = 0
    for name, source in sources.items():
        target = out / relative / name.lower()
        try:
            data = proto_menu.loose_movie(source)
            styled = patch_fonts(data, new, log, who)
        except (OSError, ValueError, struct.error, IndexError) as error:
            log(f'{who}: {name} keeps its font ({error})')
            styled = data = None
        if styled is None or styled == data:
            target.unlink(missing_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(styled)
        made += 1
    if not made:
        stamp.unlink(missing_ok=True)
        log(f'{who}: the game\'s own font (its font movies are not as expected)')
        return None
    stamp.write_text(json.dumps({'key': key}), encoding='utf-8')
    log(f'{who}: the game\'s texts in {what} ({new["name"]}, {made} font movies)')
    return str(out)
