#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A file mod for PROTOTYPE: Alex in play with his cutscene model (the NIS one), made from the
player's own game files (nothing of the game ships).

The cutscenes' Alex (p1/art/nis/NIS_*.p3d.rz: skins alex_bodyShape, alex_headShape,
alex_jacketShape and alex_armsShape on nis_alexSkeleton) is the same rig as the one in play
(alex_reg_body_skeleton: the same 72 joints in the same rest pose) with 22 more in the face.
So his meshes go onto the play skeleton as they are: each skin's matrix palette (chunk 0x1000d)
is renamed joint by joint (a face joint the play skeleton lacks becomes its nearest parent that it
has: the lips the jaw, the cheeks the head...). The shaders stay the play ones (char_alex,
char_alex_cloth: they carry the consume and morph effects), copied under new names with the
cutscene textures, which come along. The arms that change with the powers (the left arm alone)
keep the play model.

  python scripts/proto_nis_alex.py <game folder> --out <mods folder>/"NIS Alex"

writes <out>/p1/art/alex/alex.p3d.rz: a mod folder (scripts/mods.py lays it over the game).
"""
import argparse
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_prompts as pp  # noqa: E402

ALEX = Path('p1') / 'art' / 'alex' / 'alex.p3d.rz'
NIS = Path('p1') / 'art' / 'nis'
PREFERRED = ['NIS_2_1.p3d.rz', 'NIS_2_3.p3d.rz', 'NIS_1_3_b.p3d.rz', 'MB_3_1_1.p3d.rz']
# play skin <- cutscene skin, the play skeleton, the play shader its copy is made from
SKINS = [
    ('alex_reg_body_alex_headShape', 'alex_headShape', 'alex_reg_body_skeleton', 'head'),
    ('alex_reg_body_alex_bodyShape', 'alex_bodyShape', 'alex_reg_body_skeleton', 'body'),
    ('alex_reg_body_AlexVestShape', 'alex_jacketShape', 'alex_reg_body_skeleton', 'body'),
    ('alex_reg_arms_alex_armsShape', 'alex_armsShape', 'alex_reg_arms_skeleton', 'arms'),
]
# the copies of the play shaders: their texture parameters -> the cutscene textures
TEXTURES = {
    'head': {'color': 'nis_alex_head_dm.dds', 'normal': 'nis_alex_head_nm.dds', 'specular': 'nis_alex_head_sm.dds'},
    'body': {'color': 'nis_alex_body_dm.dds', 'normal': 'nis_alex_body_nm.dds', 'specular': 'nis_alex_body_sm.dds'},
    'arms': {'color': 'nis_alex_body_dm.dds', 'normal': 'nis_alex_body_nm.dds', 'specular': 'nis_alex_body_sm.dds'},
}
PREFIX = 'nisx_'
SKIN, PRIM, PALETTE, SHADER, SHADER_TEX, TEXTURE, IMAGE, SKELETON, JOINT = (
    0x10001, 0x10020, 0x1000d, 0x11015, 0x11016, 0x19000, 0x19001, 0x23000, 0x23001)


# ---- a chunk tree that can be changed and written again

class Chunk:
    def __init__(self, cid, data, children):
        self.id, self.data, self.children = cid, bytearray(data), children

    def bytes(self):
        kids = b''.join(c.bytes() for c in self.children)
        return struct.pack('<III', self.id, 12 + len(self.data), 12 + len(self.data) + len(kids)) + bytes(self.data) + kids

    def name(self):
        return pp.pstring(self.data, 0)[0] if self.data else ''


def parse(data, start, end):
    out = []
    for cid, pos, header, total in pp.chunks(data, start, end):
        out.append(Chunk(cid, data[pos + 12:pos + header], parse(data, pos + header, pos + total) if header < total else []))
    return out


def pstr(text):
    """A Pure3D string: a length byte and the text, zero-padded to a multiple of four."""
    raw = text.encode('latin-1')
    n = (len(raw) + 3) // 4 * 4
    return bytes([n]) + raw + b'\0' * (n - len(raw))


def replace_pstring(data, at, text):
    """data with the string at `at` replaced; (new data, the length change)."""
    n = data[at]
    new = pstr(text)
    return data[:at] + new + data[at + 1 + n:], len(new) - (1 + n)


# ---- the parts

def skeleton(chunks, name):
    """[(joint name, parent index)] of a skeleton."""
    for c in chunks:
        if c.id == SKELETON and c.name() == name:
            joints = []
            for j in c.children:
                if j.id == JOINT:
                    jn, o = pp.pstring(j.data, 0)
                    joints.append((jn, struct.unpack_from('<I', j.data, o)[0]))
            return joints
    raise ValueError(f'no skeleton {name}')


def joint_map(src, dst):
    """src joint index -> dst joint index: the same name, else the nearest parent dst has."""
    where = {}
    for i, (n, _) in enumerate(dst):
        where.setdefault(n, i)
    out = {}
    for i in range(len(src)):
        j = i
        for _ in range(len(src)):
            if src[j][0] in where:
                out[i] = where[src[j][0]]
                break
            if src[j][1] == j:
                break
            j = src[j][1]
        out.setdefault(i, where.get('Head', 0))
    return out


def find(chunks, cid, name):
    for c in chunks:
        if c.id == cid and c.name() == name:
            return c
    return None


def nis_package(game):
    """A cutscene package with Alex's four skins."""
    folder = Path(game) / NIS
    names = PREFERRED + sorted(p.name for p in folder.glob('*.p3d.rz') if p.name not in PREFERRED)
    for name in names:
        path = folder / name
        if not path.is_file() or path.stat().st_size < 1_000_000:
            continue
        data = pp.read_rz(path)
        if all(n.encode() in data for _, n, _, _ in SKINS) and b'nis_alexSkeleton' in data:
            return path, data
    raise ValueError('no cutscene package with Alex in p1/art/nis')


def retarget(skin, name, skel_name, shader, palette_map):
    """The cutscene skin as a play one: its name, skeleton, shader and palette."""
    data = bytes(skin.data)
    data, _ = replace_pstring(data, 0, name)
    at = pp.pstring(data, 0)[1] + 4  # name, version
    data, _ = replace_pstring(data, at, skel_name)
    skin.data = bytearray(data)
    for prim in skin.children:
        if prim.id != PRIM:
            continue
        d = bytes(prim.data)
        d, _ = replace_pstring(d, 4, shader)  # version, shader
        prim.data = bytearray(d)
        for part in prim.children:
            if part.id == PALETTE:
                n = struct.unpack_from('<I', part.data, 0)[0]
                for k in range(n):
                    src = struct.unpack_from('<I', part.data, 4 + 4 * k)[0]
                    struct.pack_into('<I', part.data, 4 + 4 * k, palette_map[src])
    return skin


def shader_copy(play, name, textures):
    """A play shader under a new name, its textures the cutscene ones."""
    c = Chunk(play.id, play.data, [Chunk(k.id, k.data, k.children) for k in play.children])
    c.data = bytearray(replace_pstring(bytes(c.data), 0, name)[0])
    for k in c.children:
        if k.id == SHADER_TEX:
            param, o = pp.pstring(k.data, 0)
            if param in textures:
                k.data = bytearray(replace_pstring(bytes(k.data), o, PREFIX + textures[param])[0])
    return c


def texture_copy(tex):
    """A cutscene texture under the mod's name (its Image too)."""
    c = Chunk(tex.id, tex.data, [Chunk(k.id, k.data, k.children) for k in tex.children])
    c.data = bytearray(replace_pstring(bytes(c.data), 0, PREFIX + tex.name())[0])
    for k in c.children:
        if k.id == IMAGE and k.data:
            k.data = bytearray(replace_pstring(bytes(k.data), 0, PREFIX + k.name())[0])
    return c


def build(game, out, log=print):
    game = Path(game)
    play_data = pp.read_rz(game / ALEX)
    nis_path, nis_data = nis_package(game)
    play = parse(play_data, 12, len(play_data))
    nis = parse(nis_data, 12, len(nis_data))
    src_joints = skeleton(nis, 'nis_alexSkeleton')
    maps = {s: joint_map(src_joints, skeleton(play, s)) for s in {sk for _, _, sk, _ in SKINS}}
    # The play shaders each part used, copied with the cutscene textures.
    shaders, needed = {}, set()
    for play_name, _, _, part in SKINS:
        skin = find(play, SKIN, play_name)
        if not skin:
            raise ValueError(f'no {play_name} in {ALEX}')
        if part in shaders:
            continue
        prim = next(c for c in skin.children if c.id == PRIM)
        base = find(play, SHADER, pp.pstring(prim.data, 4)[0])
        shaders[part] = shader_copy(base, f'{PREFIX}{part}', TEXTURES[part])
        needed.update(TEXTURES[part].values())
    textures = []
    for name in sorted(needed):
        tex = find(nis, TEXTURE, name)
        if not tex:
            raise ValueError(f'no texture {name} in {nis_path.name}')
        textures.append(texture_copy(tex))
    # The skins replaced where they were; the new textures and shaders before the first skin.
    replaced = 0
    for play_name, nis_name, skel_name, part in SKINS:
        src = find(nis, SKIN, nis_name)
        if not src:
            raise ValueError(f'no {nis_name} in {nis_path.name}')
        new = retarget(Chunk(src.id, src.data, src.children), play_name, skel_name, f'{PREFIX}{part}', maps[skel_name])
        for i, c in enumerate(play):
            if c.id == SKIN and c.name() == play_name:
                play[i] = new
                replaced += 1
    first = next(i for i, c in enumerate(play) if c.id == SKIN)
    play[first:first] = textures + list(shaders.values())
    body = b''.join(c.bytes() for c in play)
    data = struct.pack('<III', 0xFF443350, 12, 12 + len(body)) + body
    target = Path(out) / ALEX
    pp.write_rz(target, data)
    log(f'NIS Alex: {replaced} skins from {nis_path.name}, {len(textures)} textures, written to {target}')
    return target


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('game', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        build(args.game, args.out)
    except (OSError, ValueError) as error:
        sys.exit(f'NIS Alex: {error}')
