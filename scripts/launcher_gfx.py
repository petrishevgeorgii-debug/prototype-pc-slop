#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The game's own menu movies for the launcher's player (launcher/native/gfx.cpp), made ready from
the player's game files (nothing ships).

For each movie the launcher plays (MOVIES) and every movie they import (the buttons' protocontrols,
the overlay, the font library), into <out>:

  * <name>.gfx: the movie uncompressed. The port's own version of it comes first when there is one
    (the menus it made at the last start, in the mods' looks: <root>/p1/art/hud/<name>), else the
    game's (p1/art/hud/<name>);
  * img/<texture>.rgba: every picture the movies name (GFx's external images, by the name the
    front end's shared image table gives them), from the front end's packages ("RGBA", width and
    height as 32-bit numbers, then the texels, alpha premultiplied);
  * texts.json: the game's own words for the texts' keys ($MAIN_MENU...) in the game's language;
  * index.json: what was made and the key it was made with (made again when the files change), and
    whether the port's menus were made in the alpha mod's look ("alpha").
"""
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_prompts  # noqa: E402  (RZ, P3D chunks)

VERSION = 2
HUD = Path('p1') / 'art' / 'hud'
MOVIES = ('protomainmenu.gfx', 'fonts_latin.gfx')  # (the fonts: the game's Latin and Cyrillic ones)
PACKAGES = ('fe_frontend', 'fe_permanent', 'fe_pause', 'fe_ingame', 'fe_woi')
RESOURCES = 'fe_resourcetable.p3d.rz'


def _movie_bytes(path):
    import proto_menu
    data, _ = proto_menu.unpack(Path(path).read_bytes())
    return data


def _tags(data):
    """(code, body start, body end) of a movie's tags, sprites' own included."""
    import proto_menu
    out = []

    def walk(lo, hi):
        for code, _, body, end in proto_menu.tags(data, lo, hi):
            out.append((code, body, end))
            if code == 39:
                walk(body + 4, end)
    walk(proto_menu.movie_start(data), len(data))
    return out


def imports(data):
    """The movies a movie imports from (file names, lower case, .gfx)."""
    found = []
    for code, body, end in _tags(data):
        if code in (57, 71):
            url = data[body:data.index(b'\0', body)].decode('latin-1').lower().replace('\\', '/').split('/')[-1]
            found.append(re.sub(r'\.swf$', '.gfx', url))
    return found


def images(data):
    """The pictures a movie names (GFx's DefineExternalImage)."""
    names = []
    for code, body, end in _tags(data):
        if code == 1001:
            p = body + 8
            p += 1 + data[p]
            n = data[p]
            names.append(data[p + 1:p + 1 + n].decode('latin-1'))
    return names


def text_keys(data):
    """The $KEYS the movies' texts start with."""
    keys = set()
    for code, body, end in _tags(data):
        if code == 37:
            keys.update(k.decode('latin-1') for k in re.findall(rb'\$[A-Z0-9_]{2,}', data[body:end]))
    return keys


def decode(gnf):
    """A GNF texture as an RGBA image, any size (launcher_art.decode's way: the PS4's thin tiling
    in tiles of 8 x 8 blocks, the image stored upside down); small and narrow ones are stored
    padded to whole tiles."""
    import io
    import launcher_art
    from PIL import Image
    if gnf[:4] != b'GNF ':
        raise ValueError('not a GNF texture')
    fmt, width, height, tiling, header = proto_prompts.gnf_info(gnf)
    if fmt not in launcher_art.FORMATS or tiling != 13:
        raise ValueError(f'texture format {fmt}/{tiling} not handled')
    fourcc, size = launcher_art.FORMATS[fmt]
    bw, bh = (width + 3) // 4, (height + 3) // 4
    pw, ph = (bw + 7) // 8 * 8, (bh + 7) // 8 * 8          # the stored size: whole tiles
    tiled = gnf[header:header + pw * ph * size]
    if len(tiled) < pw * ph * size:
        raise ValueError('texture shorter than its size')
    linear = bytearray(len(tiled))
    tiles_x = pw // 8
    for ty in range(ph // 8):
        for tx in range(tiles_x):
            base = (ty * tiles_x + tx) * 64
            for i in range(64):
                x = (i & 1) | ((i >> 2) & 1) << 1 | ((i >> 4) & 1) << 2
                y = ((i >> 1) & 1) | ((i >> 3) & 1) << 1 | ((i >> 5) & 1) << 2
                dst = ((ty * 8 + y) * pw + tx * 8 + x) * size
                linear[dst:dst + size] = tiled[(base + i) * size:(base + i + 1) * size]
    dds = struct.pack('<4sIIIIIII44xIII20xI16x', b'DDS ', 124, 0x1007, ph * 4, pw * 4, 0, 0, 1, 32, 4,
                      struct.unpack('<I', fourcc)[0], 0x1000) + bytes(linear)
    with Image.open(io.BytesIO(dds)) as image:
        # stored upside down: the picture is the bottom of the padded one, turned over
        full = image.convert('RGBA').transpose(Image.FLIP_TOP_BOTTOM)
        return full.crop((0, 0, width, height))


def shared_images(game):
    """{a movie's picture name: the texture's} from the front end's shared image table."""
    path = Path(game) / HUD / RESOURCES
    if not path.is_file():
        return {}
    d = proto_prompts.read_rz(path)
    p = 24
    _, p = proto_prompts.pstring(d, p)
    p += 4
    n = struct.unpack_from('<I', d, p)[0]
    p += 4
    names = []
    for _ in range(n):
        s, p = proto_prompts.pstring(d, p)
        names.append(s)
    targets = []
    for _ in range(n):
        s, p = proto_prompts.pstring(d, p)
        targets.append(s)
    return dict(zip(names, targets))


def _key(game, roots):
    files = []
    for base in [*(Path(r) for r in roots), Path(game)]:
        hud = base / HUD
        if hud.is_dir():
            files += sorted(p for p in hud.iterdir() if p.suffix in ('.gfx', '.rz'))
    files += [Path(r) / 'menu.json' for r in roots[:1]]  # (its look)
    stats = [(str(p), p.stat().st_size, int(p.stat().st_mtime)) for p in files if p.is_file()]
    return hashlib.sha256(json.dumps({'v': VERSION, 'movies': MOVIES, 'files': stats}).encode()).hexdigest()


def generate(game, out, roots=(), log=print):
    """Writes the movies, pictures and words into `out` (cached); returns index.json's contents.
    `roots`: folders with the port's own versions of the game's files (THEORDER_FILE_OVERRIDES),
    the first first."""
    out = Path(out)
    key = _key(game, roots)
    try:
        cached = json.loads((out / 'index.json').read_text(encoding='utf-8'))
        if cached.get('key') == key:
            return cached
    except (OSError, ValueError):
        pass
    import launcher_art
    out.mkdir(parents=True, exist_ok=True)
    (out / 'img').mkdir(exist_ok=True)
    # the alpha mod's menus are red in the game's way and recoloured by the launcher, as the port
    # does in the game (its presenter's menu_alpha)
    import proto_menu
    result = {'key': key, 'movies': {}, 'images': [], 'missing': [],
              'alpha': any(proto_menu.made_alpha(r) for r in roots[:1])}
    wanted, done, pictures, keys = list(MOVIES), set(), [], set()
    while wanted:
        name = wanted.pop(0)
        if name in done:
            continue
        done.add(name)
        source = next((Path(r) / HUD / name for r in roots if (Path(r) / HUD / name).is_file()), Path(game) / HUD / name)
        if not source.is_file():
            result['missing'].append(name)
            continue
        data = _movie_bytes(source)
        if data is None:
            result['missing'].append(name)
            continue
        (out / name).write_bytes(data)
        result['movies'][name] = 'port' if source.parents[3] != Path(game) else 'game'
        wanted += [m for m in imports(data) if m not in done]
        pictures += [p for p in images(data) if p not in pictures]
        keys |= text_keys(data)
    shared = shared_images(game)
    textures = {}
    for package in PACKAGES:
        for base in [*(Path(r) for r in roots), Path(game)]:
            path = base / HUD / (package + '.p3d.rz')
            if path.is_file():
                try:
                    textures.update((k, v) for k, v in launcher_art._texture_chunks(proto_prompts.read_rz(path)) if k not in textures)
                except (OSError, ValueError, struct.error) as error:
                    log(f'launcher gfx: {path.name}: {error}')
                break
    for picture in pictures:
        texture = textures.get(picture) or textures.get(shared.get(picture, ''))
        if texture is None:
            result['missing'].append(picture)
            continue
        try:
            image = decode(texture)
        except (ValueError, OSError) as error:
            log(f'launcher gfx: {picture}: {error}')
            result['missing'].append(picture)
            continue
        raw = bytearray(image.tobytes())
        for i in range(0, len(raw), 4):  # alpha premultiplied
            a = raw[i + 3]
            if a != 255:
                raw[i] = raw[i] * a // 255
                raw[i + 1] = raw[i + 1] * a // 255
                raw[i + 2] = raw[i + 2] * a // 255
        (out / 'img' / (picture + '.rgba')).write_bytes(b'RGBA' + struct.pack('<II', image.width, image.height) + bytes(raw))
        result['images'].append(picture)
    texts = {}
    try:
        import launcher_lore
        table, _ = launcher_lore.text_table(game, log)
        for k in sorted(keys):
            if table.get(k[1:]):
                texts[k] = table[k[1:]]
    except (OSError, ValueError, ImportError) as error:
        log(f'launcher gfx: the texts: {error}')
    (out / 'texts.json').write_text(json.dumps(texts, ensure_ascii=False), encoding='utf-8')
    (out / 'index.json').write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
    return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('game', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--root', type=Path, action='append', default=[])
    args = parser.parse_args()
    r = generate(args.game, args.out, args.root)
    print(f"movies {sorted(r['movies'])}, {len(r['images'])} pictures, missing {r['missing']}")
