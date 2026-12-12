#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""HD textures: the city's textures redrawn at twice their size by a neural network, on the
player's own computer, from the player's own game files (THEORDER_HD_TEXTURES=1, the launcher's
Extras > Mods > HD textures).

The packages done are the ones the game keeps loaded wherever Alex is (PACKAGES): the city's
shared textures (every street, wall and window kit; 194 textures) and its props (55). Of them,
the colour textures (a name in COLOUR, not a normal, specular or other map, and not one that
reads as a normal map) of at most LARGEST pixels a side get SCALE (4, or 2) times their size. Normal
and specular maps, and everything larger, keep the game's own.

The network is Real-ESRGAN (realesrgan-x4plus, BSD-3-Clause, Xintao Wang et al.), run by its
portable Vulkan build (realesrgan-ncnn-vulkan: Intel, AMD and NVIDIA GPUs). It is not part of
the port: the first start with HD textures on downloads the official release (ENGINE_URL) into
the port's folder (out/realesrgan). It draws each texture at four times its size (at SCALE 2
that picture is taken down to twice: cleaner than drawing twice directly). The textures tile: each goes in
with a band of its own opposite edges around it (PAD), so the seams stay seamless. Alpha (window
cut-outs, fences) is scaled smoothly beside it.

A texture keeps its format (BC1 or BC3), gets its full chain of mip levels again (Pillow) and
is written in the PS4's tiled form under its own GNF header (scripts/proto_models.py: make_gnf),
into a copy of its package; everything else of the package is the game's bytes. The copies go
to the overrides (THEORDER_FILE_OVERRIDES, scripts/proto_files.py), for loose dumps and dumps in
archives alike. The game folder is only read. The game needs more video memory for them: run.py
adds the patch "HD Textures - Memory" (the Garlic block and the "PS4 core" heap 1 GiB larger).

Everything is cached: the network's pictures by the texture's own bytes (out/hd/cache), the
packages by the game's files and this script's version.

    python scripts/proto_hd.py <game dir> <out dir> [--engine lanczos]
"""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_files  # noqa: E402  (the game's files, loose or in archives, and the overrides)
import proto_models as models  # noqa: E402  (Pure3D textures: GNF, tiles, mip levels)

VERSION = 1  # of this script's output (part of the cache key)

PACKAGES = ('art/locations/manhattan/textures.p3d.rz', 'art/locations/manhattan/props.p3d.rz')
# Twice or four times the size (THEORDER_HD_SCALE: 2 or 4; 4 by default: about 250 MB more
# texture memory for the two packages, well inside what the memory patch adds).
SCALE = 2 if os.environ.get('THEORDER_HD_SCALE') == '2' else 4
LARGEST = 512           # a texture larger than this a side keeps its size
PAD = 16                # pixels of the opposite edges around a texture for the network
COLOUR = ('_diffuse.dds', '_dm.dds', '_color.dds', '_colour.dds')
MODEL = 'realesrgan-x4plus'
ENGINE_URL = ('https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/'
              'realesrgan-ncnn-vulkan-20220424-windows.zip')
ENGINE_EXE = 'realesrgan-ncnn-vulkan.exe' if os.name == 'nt' else 'realesrgan-ncnn-vulkan'


# ---- textures

def picture(texture):
    """(format, width, height, GNF header, the top level as an RGBA picture, rows as stored) of a
    PS4 block texture chunk, or None for any other kind."""
    from PIL import Image
    kind, payload, _ = models._image(texture)
    if kind != models.PS4_IMAGE:
        return None
    fmt, width, height, levels, tiling, header = models.gnf_info(payload)
    if fmt not in (models.BC1, models.BC3) or tiling != models.THIN_TILES or levels < 2:
        return None
    size = 8 if fmt == models.BC1 else 16
    stored = ((width + 31) // 32) * ((height + 31) // 32) * 64 * size
    blocks = models.untile_level(payload[header:header + stored], width, height, size)
    blocks = blocks[:max(1, (width + 3) // 4) * max(1, (height + 3) // 4) * size]
    with Image.open(io.BytesIO(models._dds_file(fmt, width, height, blocks))) as opened:
        return fmt, width, height, payload[:header], opened.convert('RGBA')


def wanted(name, image, width, height):
    """Whether a texture is one this mod redraws: a colour texture, small enough, not a normal map."""
    lower = name.lower()
    if not lower.endswith(COLOUR) or max(width, height) > LARGEST or min(width, height) < 16:
        return False
    # A normal map under a colour map's name: mostly light blue (x and y about half, z high).
    from PIL import ImageStat
    r, g, b = (c / 255.0 for c in ImageStat.Stat(image.convert('RGB').resize((16, 16))).mean)
    return not (b > 0.7 and abs(r - 0.5) < 0.12 and abs(g - 0.5) < 0.12)


def blocks(image, fmt):
    """`image` (RGBA, sides of whole blocks) as BC1 or BC3 blocks. The colour never depends on
    the alpha: in this game's colour maps the alpha is often a mask (the glass of a window), not
    a cut-out, and an encoder that weighs colour by alpha blackens what is under alpha 0. So BC3
    takes its colour half from the picture made opaque and its alpha half from the picture; BC1
    is opaque unless the original has pixels under half alpha."""
    alpha = image.getchannel('A')
    opaque = image.convert('RGB').convert('RGBA')
    if fmt == models.BC1:
        return models._blocks(opaque if alpha.getextrema()[0] >= 128 else image, fmt)
    colour = bytearray(models._blocks(opaque, fmt))
    if alpha.getextrema()[0] < 255:
        mixed = models._blocks(image, fmt)
        for k in range(8):  # each block's first 8 bytes: its alpha
            colour[k::16] = mixed[k::16]
    return bytes(colour)


def levels(image, fmt):
    """The full chain of mip levels of `image` (RGBA), each as blocks. Colour and alpha are made
    smaller each on its own (a resize of RGBA would weigh the colour by the alpha)."""
    from PIL import Image
    rgb, alpha = image.convert('RGB'), image.getchannel('A')
    width, height = image.size
    out = []
    for i in range(max(width, height).bit_length()):
        w, h = max(1, width >> i), max(1, height >> i)
        level = rgb.resize((w, h), Image.BOX) if i else rgb
        level.putalpha(alpha.resize((w, h), Image.BOX) if i else alpha)
        # a level under a block's size is the corner of one block
        out.append(blocks(level if w >= 4 and h >= 4 else level.resize((max(4, w), max(4, h)), Image.NEAREST), fmt))
    return out


def texture_chunk(original, fmt, width, height, template, image):
    """`original` (a texture chunk) with `image` (RGBA, width x height) as its picture: the same
    name, format and source, its full chain of mip levels, in the PS4's tiled form."""
    name_bytes = models._raw_pstring(original, 12)
    _, _, source = models._image(original)
    levels_ = levels(image, fmt)
    gnf = models.make_gnf(template, fmt, width, height, levels_)
    depth = 1 if fmt == models.BC1 else 8
    head = struct.unpack_from('<9I', original, 12 + len(name_bytes))
    image_chunk = models._chunk(models.PS4_IMAGE, name_bytes + struct.pack('<7I', 1, width, height, 8, depth, len(levels_), 0x1e),
                                models._chunk(models.IMAGE_DATA, struct.pack('<I', len(gnf)) + gnf) + source)
    return models._chunk(models.TEXTURE, name_bytes + struct.pack('<9I', head[0], width, height, head[3], depth, *head[5:]),
                         image_chunk)


# ---- the network

def engine_dir(out, log):
    """The folder of realesrgan-ncnn-vulkan (THEORDER_HD_ENGINE_DIR, else out/../realesrgan,
    downloaded once from the official release), or None."""
    named = os.environ.get('THEORDER_HD_ENGINE_DIR')
    folders = [Path(named)] if named else [Path(out).parent / 'realesrgan']
    for folder in folders:
        found = list(folder.rglob(ENGINE_EXE)) if folder.is_dir() else []
        if found:
            return found[0].parent
    if named or os.name != 'nt':
        log(f'HD textures: no {ENGINE_EXE} in {folders[0]}')
        return None
    folder = folders[0]
    log(f'HD textures: downloading Real-ESRGAN (ncnn Vulkan, about 45 MB) from {ENGINE_URL} ...')
    try:
        folder.mkdir(parents=True, exist_ok=True)
        archive = folder / 'realesrgan.zip.part'
        with urllib.request.urlopen(ENGINE_URL, timeout=60) as response, open(archive, 'wb') as f:
            shutil.copyfileobj(response, f, 1 << 20)
        with zipfile.ZipFile(archive) as z:
            for member in z.infolist():
                target = (folder / member.filename).resolve()
                if folder.resolve() not in target.parents and target != folder.resolve():
                    raise ValueError(f'unsafe path in the archive: {member.filename}')
            z.extractall(folder)
        archive.unlink(missing_ok=True)
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        log(f'HD textures: Real-ESRGAN could not be downloaded ({error})')
        return None
    found = list(folder.rglob(ENGINE_EXE))
    if not found:
        log(f'HD textures: the download has no {ENGINE_EXE}')
        return None
    return found[0].parent


def padded(image):
    """`image` (RGB) with PAD pixels of its opposite edges around it (a tiling texture's own)."""
    from PIL import Image
    w, h = image.size
    out = Image.new('RGB', (w + 2 * PAD, h + 2 * PAD))
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            out.paste(image, (PAD + dx * w, PAD + dy * h))
    return out


def upscale(jobs, engine, cache, log):
    """{key: RGB picture 4x the size} of `jobs` ({key: RGB picture}), each from the cache or the
    network (engine: a folder with realesrgan-ncnn-vulkan, or 'lanczos' for a plain resize, a
    stand-in for tests). Missing keys failed."""
    from PIL import Image
    cache.mkdir(parents=True, exist_ok=True)
    done, todo = {}, {}
    for key, image in jobs.items():
        path = cache / f'{key}.png'
        if path.is_file():
            try:
                with Image.open(path) as opened:
                    done[key] = opened.convert('RGB')
                continue
            except OSError:
                path.unlink(missing_ok=True)
        todo[key] = image
    if not todo:
        return done
    if engine == 'lanczos':
        for key, image in todo.items():
            big = padded(image).resize((image.width * 4 + PAD * 8, image.height * 4 + PAD * 8), Image.LANCZOS)
            big.save(cache / f'{key}.png')
            done[key] = big
        return done
    with tempfile.TemporaryDirectory(prefix='proto-hd-') as work:
        source, result = Path(work) / 'in', Path(work) / 'out'
        source.mkdir()
        result.mkdir()
        for key, image in todo.items():
            padded(image).save(source / f'{key}.png')
        log(f'HD textures: Real-ESRGAN draws {len(todo)} textures at 4x (a minute or a few, once) ...')
        command = [str(Path(engine) / ENGINE_EXE), '-i', str(source), '-o', str(result), '-n', MODEL,
                   '-s', '4', '-f', 'png', '-m', str(Path(engine) / 'models')]
        try:
            run = subprocess.run(command, cwd=str(engine), capture_output=True, text=True, timeout=3600,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except (OSError, subprocess.TimeoutExpired) as error:
            log(f'HD textures: Real-ESRGAN did not run ({error})')
            return done
        if run.returncode:
            tail = (run.stderr or run.stdout or '').strip().splitlines()[-3:]
            log(f'HD textures: Real-ESRGAN failed (exit {run.returncode}): ' + ' | '.join(tail))
        for key, image in todo.items():
            path = result / f'{key}.png'
            try:
                with Image.open(path) as opened:
                    big = opened.convert('RGB')
            except OSError:
                continue
            if big.size != (image.width * 4 + PAD * 8, image.height * 4 + PAD * 8):
                continue
            shutil.copyfile(path, cache / f'{key}.png')
            done[key] = big
    return done


def finished(original, big, width, height):
    """The texture at SCALE: the network's 4x picture without its band (at SCALE 2 taken down to
    twice), and the original's alpha scaled smoothly."""
    from PIL import Image
    w, h = width * SCALE, height * SCALE
    colour = big.crop((PAD * 4, PAD * 4, PAD * 4 + width * 4, PAD * 4 + height * 4))
    if colour.size != (w, h):
        colour = colour.resize((w, h), Image.LANCZOS)
    alpha = original.getchannel('A').resize((w, h), Image.BICUBIC)
    colour.putalpha(alpha)
    return colour


# ---- packages

def generate(game_dir, out, base_roots=(), log=print, engine=None):
    """Writes the HD packages into `out` (cached) and returns it, or None when there is nothing
    to write. `out` comes first in THEORDER_FILE_OVERRIDES: a package another override changed
    is the one read here (base_roots), and an archive's patch here includes theirs."""
    out = Path(out)
    stamp = out / 'hd.json'
    game = proto_files.Game(game_dir, base_roots)
    overrides = proto_files.Overrides(game, out)
    engine_name = engine or os.environ.get('THEORDER_HD_ENGINE', 'realesrgan')
    key = hashlib.sha256(json.dumps({
        'v': VERSION, 'scale': SCALE, 'largest': LARGEST, 'pad': PAD, 'model': MODEL, 'engine': engine_name,
        'files': {target: models._base_print(game, target) for target in PACKAGES}}, sort_keys=True).encode()).hexdigest()
    try:
        made = json.loads(stamp.read_text(encoding='utf-8'))
        if made.get('key') == key and made.get('files') and all((out / f).is_file() for f in made['files']):
            for line in made.get('log', []):
                log(line)
            return str(out)
    except (OSError, ValueError, AttributeError):
        pass
    stamp.unlink(missing_ok=True)

    # The colour textures of every package, by the hash of their bytes.
    packages, jobs = {}, {}
    for target in PACKAGES:
        packed = game.read(target)
        if packed is None:
            log(f'HD textures: the game has no {target}')
            continue
        try:
            top = models._top(proto_files.unrz(packed))
        except (ValueError, zlib.error, struct.error) as error:
            log(f'HD textures: {Path(target).name} could not be read ({error})')
            continue
        found = []
        for index, (cid, name, chunk) in enumerate(top):
            if cid != models.TEXTURE:
                continue
            try:
                got = picture(chunk)
            except (ValueError, OSError, struct.error):
                continue
            if not got or not wanted(name, got[4], got[1], got[2]):
                continue
            digest = hashlib.sha1(chunk).hexdigest()
            jobs[digest] = got[4].convert('RGB')
            found.append((index, digest, got))
        packages[target] = (top, found)
    if not jobs:
        overrides.finish()
        log('HD textures: no texture to redraw')
        return None

    if engine_name == 'lanczos':
        engine = 'lanczos'
    else:
        engine = engine_dir(out, log)
        if engine is None:
            overrides.finish()
            log('HD textures: off (no Real-ESRGAN): the game\'s own textures')
            return None
    big = upscale(jobs, engine, out / 'cache', log)

    lines, written, added = [], 0, 0
    for target, (top, found) in packages.items():
        parts = [chunk for _, _, chunk in top]
        changed = 0
        for index, digest, (fmt, width, height, template, image) in found:
            if digest not in big:
                continue
            try:
                parts[index] = texture_chunk(top[index][2], fmt, width * SCALE, height * SCALE, template,
                                             finished(image, big[digest], width, height))
            except (ValueError, OSError, struct.error) as error:
                lines.append(f'HD textures: {top[index][1]} kept ({error})')
                continue
            added += len(parts[index]) - len(top[index][2])
            changed += 1
        if not changed:
            continue
        data = models._package(parts)
        if not overrides.put(target, proto_files.rz(data)):
            continue
        written += 1
        lines.append(f'HD textures: {Path(target).name}: {changed} of {len(found)} colour textures at {SCALE}x '
                     f'({"Real-ESRGAN" if engine != "lanczos" else "Lanczos, a test"})')
    if lines and added:
        lines.append(f'HD textures: {added / 1048576:.0f} MB more texture memory')
    count = overrides.finish()
    for line in lines:
        log(line)
    if not written or not count:
        return None
    files = [line for line in (out / 'files.txt').read_text(encoding='utf-8').splitlines() if line]
    # Kept only when every texture was drawn: a run that missed some tries them again next start.
    if all(digest in big for _, found in packages.values() for _, digest, _ in found):
        stamp.write_text(json.dumps({'key': key, 'files': files, 'log': lines}), encoding='utf-8')
    return str(out)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(args) < 2:
        print(__doc__)
        return 2
    engine = 'lanczos' if '--engine' in sys.argv and 'lanczos' in sys.argv else None
    return 0 if generate(args[0], args[1], engine=engine) else 1


if __name__ == '__main__':
    sys.exit(main())
