#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Checks scripts/proto_models.py against a real game folder (and real model mods).

A development tool: the tests make their own small packages; this reads the game's. It holds
the module to the game's own data, which nothing made by hand can stand in for:

  - every block texture of Alex's packages, taken to linear blocks and written again, must be
    the game's own texture chunk, byte for byte (the GNF header's fields, the tiles' order, the
    two chunks' heads);
  - every skinned mesh of them, its tangents taken out and its layout written as a mod's
    exporter leaves it, then put right again, must be the game's own mesh but for the tangents,
    which must have the game's handedness (but for the few vertices on a seam of mirrored
    halves) and mostly its direction;
  - with folders of unpacked PC mods: every package made of them must be whole (each chunk's
    children fill it), its meshes in the game's two layouts only, its moved textures the mods'
    blocks.

    python tools/check_models.py <game dir (loose files)> [<mods dir> ...]

Nothing is written. The game folder and the mods' are only read."""
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts')]
import proto_files  # noqa: E402
import proto_models as pm  # noqa: E402
from proto_prompts import chunks, pstring  # noqa: E402


def own_levels(gnf):
    fmt, width, height, levels, tiling, header = pm.gnf_info(gnf)
    size = 8 if fmt == pm.BC1 else 16
    out, at = [], header
    for i in range(levels):
        w, h = max(1, width >> i), max(1, height >> i)
        n = ((w + 31) // 32) * ((h + 31) // 32) * 64 * size
        out.append(pm.untile_level(gnf[at:at + n], w, h, size))
        at += n
    return fmt, width, height, out, header


def check_textures(package):
    same = other = 0
    for cid, name, chunk in package:
        if cid != pm.TEXTURE:
            continue
        kind, gnf, source = pm._image(chunk)
        try:
            fmt, width, height, levels, header = own_levels(gnf)
        except (ValueError, struct.error):
            continue
        if fmt not in (pm.BC1, pm.BC2, pm.BC3) or len(levels) < 2 or pm.gnf_info(gnf)[4] != pm.THIN_TILES:
            continue
        file = bytearray(pm._dds_file(fmt, width, height, b''.join(levels)))
        struct.pack_into('<I', file, 28, len(levels))
        made = pm.texture_chunk(pm._raw_pstring(chunk, 12), bytes(file), source, gnf[:header])
        same += made == chunk
        if made != chunk:
            other += 1
            print(f'    {name}: written again it is not the game\'s chunk')
    return same, other


def bare(mesh):
    """A game's mesh as a mod's exporter would have written it."""
    header, total = struct.unpack_from('<II', mesh, 4)
    out = []
    for cid, pos, h, t in chunks(mesh, header, total):
        kid = mesh[pos:pos + t]
        if cid == pm.GROUP:
            gh, gt = struct.unpack_from('<II', kid, 4)
            kids = []
            for c2, p2, h2, t2 in chunks(kid, gh, gt):
                k = kid[p2:p2 + t2]
                if c2 == pm.LAYOUT and pm._layout(k)[0] == 2:
                    k = pm._layout_chunk(2, struct.unpack_from('<I', k, 20)[0] // 56, 40,
                                         ((pm.POSITION, 0, 0, 0, 0), (pm.NORMAL, 0, 12, 3, 1), (pm.WEIGHTS, 0, 24, 0, 0), (pm.BONES, 0, 36, 0, 0)))
                elif c2 == pm.VERTICES and struct.unpack_from('<I', k, 16)[0] == 2:
                    data = k[24:]
                    made = b''.join(data[i:i + 24] + data[i + 40:i + 56] for i in range(0, len(data), 56))
                    k = pm._chunk(pm.VERTICES, k[12:20] + struct.pack('<I', len(made)) + made)
                kids.append(k)
            kid = pm._chunk(pm.GROUP, kid[12:gh], b''.join(kids))
        out.append(kid)
    return pm._chunk(pm.MESH, mesh[12:header], b''.join(out))


def skin(mesh):
    """[the 56 bytes of each vertex] of a mesh's first group."""
    header, total = struct.unpack_from('<II', mesh, 4)
    for cid, pos, h, t in chunks(mesh, header, total):
        if cid == pm.GROUP:
            gh, gt = struct.unpack_from('<II', mesh, pos + 4)
            for c2, p2, h2, t2 in chunks(mesh, pos + gh, pos + gt):
                if c2 == pm.VERTICES and struct.unpack_from('<I', mesh, p2 + 16)[0] == 2:
                    data = mesh[p2 + 24:p2 + h2]
                    return [data[i:i + 56] for i in range(0, len(data), 56)]
    return []


def check_meshes(package):
    programs = {name.lower(): pm.shader_program(chunk) for cid, name, chunk in package if cid == pm.SHADER}
    good = bad = 0
    for cid, name, chunk in package:
        if cid != pm.MESH:
            continue
        header, total = struct.unpack_from('<II', chunk, 4)
        groups = [chunk[pos:pos + t] for c, pos, h, t in chunks(chunk, header, total) if c == pm.GROUP]
        layouts = [pm._layout(g[p:p + t]) for g in groups for c, p, h, t in chunks(g, *struct.unpack_from('<II', g, 4)) if c == pm.LAYOUT]
        indexed = all(any(c == pm.INDICES for c, p, h, t in chunks(g, *struct.unpack_from('<II', g, 4))) for g in groups)
        if len(groups) != 1 or not indexed or [e[3] for s, els in layouts if s == 2 for e in els[:1]] != [56]:
            continue
        fixed, count = pm.fix_mesh(bare(chunk), programs)
        own, made = skin(chunk), skin(fixed)
        rest = len(fixed) == len(chunk) and all(a[:24] + a[40:] == b[:24] + b[40:] for a, b in zip(own, made)) and \
            fixed.replace(b''.join(made), b''.join(own)) == chunk
        hand = close = 0
        for a, b in zip(own, made):
            ta, tb = struct.unpack_from('<4f', a, 24), struct.unpack_from('<4f', b, 24)
            hand += ta[3] == tb[3]
            close += sum(x * y for x, y in zip(ta[:3], tb[:3])) > 0.9
        # (where a vertex lies on a seam of mirrored halves the two tools may choose either side)
        ok = count == 1 and rest and hand >= len(own) * 0.9 and close >= len(own) * 0.4
        good += ok
        bad += not ok
        print(f'    {name[:48]:48} {len(own):5} vertices: {"the game\'s bytes again but for the tangents" if rest else "NOT the game\'s bytes"}; '
              f'handedness the game\'s for {hand}, direction within 26 degrees for {close}')
    return good, bad


def whole(data, start, end):
    """Whether every chunk's children fill it; returns how many chunks."""
    pos = start
    count = 0
    while pos < end:
        if pos + 12 > end:
            raise ValueError(f'ragged at {pos}')
        cid, header, total = struct.unpack_from('<III', data, pos)
        if header < 12 or total < header or pos + total > end:
            raise ValueError(f'chunk {cid:x} at {pos} is {header}, {total}')
        if total > header and cid != 0x2f00000:
            count += whole(data, pos + header, pos + total)
        pos += total
        count += 1
    return count


def check_result(target, data, base, mod):
    count = whole(data, 12, len(data))
    result, game, theirs = pm._top(data), pm._top(base), pm._top(mod)
    layouts = set()
    for cid, name, chunk in result:
        if cid != pm.MESH:
            continue
        header, total = struct.unpack_from('<II', chunk, 4)
        for c, pos, h, t in chunks(chunk, header, total):
            if c == pm.GROUP:
                group = chunk[pos:pos + t]
                for c2, p2, h2, t2 in chunks(group, *struct.unpack_from('<II', group, 4)):
                    if c2 == pm.LAYOUT and pm._layout(group[p2:p2 + t2])[0] == 2:
                        elements = pm._layout(group[p2:p2 + t2])[1]
                        layouts.add((elements[0][3], tuple((e[0], e[1], e[2], e[4], e[5]) for e in elements)))
    odd = layouts - {(56, pm.SKINNED), (40, pm.SKINNED_PLAIN)}
    moved = 0
    pc = {name.lower(): chunk for cid, name, chunk in theirs if cid == pm.TEXTURE}
    for cid, name, chunk in result:
        if cid == pm.TEXTURE and (cid, name, chunk) not in game:
            fmt, width, height, levels, header = own_levels(pm._image(chunk)[1])
            theirs_fmt, w, h, their_levels = pm.dds_levels(pm._image(pc[name.lower()])[1])
            # (a texture of a shared package comes without its levels larger than the package's own largest)
            skipped = next((k for k in range(4) if (w >> k, h >> k) == (width, height)), None)
            if fmt != theirs_fmt or skipped is None or (skipped and target not in pm.DRAWN) or \
                    len(levels) != pm._level_count(width, height) or any(a != b for a, b in zip(levels, their_levels[skipped:])):
                raise ValueError(f'{name} is not the mod\'s blocks')
            moved += 1
    kept = sum(1 for part in result if part in game)
    print(f'    {Path(target).name:24} {count:6} chunks, each whole; {kept} of its {len(result)} parts the game\'s own bytes; '
          f'{moved} textures the mod\'s blocks; {"its meshes in the game\'s layouts" if not odd else "MESHES IN OTHER LAYOUTS"}')
    return not odd


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    game = proto_files.Game(sys.argv[1])
    failed = 0
    for target, _ in sorted(set(pm.PACKAGES.values())):
        packed = game.read(target)
        if packed is None or 'startup_effects' in target:
            continue
        package = pm._top(proto_files.unrz(packed))
        print(target)
        same, other = check_textures(package)
        print(f'    {same} textures written again are the game\'s own chunks' + (f', {other} ARE NOT' if other else ''))
        good, bad = check_meshes(package)
        failed += other + bad
    roots = sys.argv[2:]
    if roots:
        sources, unused = pm.find_sources(roots)
        print('the mods\' packages:' if sources else 'no model mods in ' + ', '.join(roots))
        for target, (path, only) in sorted(sources.items()):
            packed = game.read(target)
            if packed is None:
                continue
            base, mod = proto_files.unrz(packed), pm.unpacked(path.read_bytes())
            try:
                data, _ = pm.graft(base, mod, only, drawn=target in pm.DRAWN)
                failed += not check_result(target, data, base, mod)
            except (ValueError, struct.error, IndexError, KeyError) as error:
                failed += 1
                print(f'    {Path(target).name}: {error}')
    print('models: ok' if not failed else f'models: {failed} FAILED')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
