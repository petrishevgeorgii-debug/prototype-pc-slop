# SPDX-License-Identifier: GPL-2.0-or-later
"""scripts/proto_models.py: PC model mods for the PS4 game. Every package here is made by the
test (no game data, no mod's)."""
import io
import json
import math
from pathlib import Path
import struct
import sys
import tempfile
import zlib
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'scripts'))
import proto_files as pf  # noqa: E402
import proto_models as pm  # noqa: E402
from proto_prompts import chunks, pstring  # noqa: E402


def ps(text, pad=True):
    """A Pure3D string: padded to four bytes as the game's tools write it, or bare as a mod's."""
    raw = text.encode('latin-1')
    if pad:
        raw += b'\0' * (-len(raw) % 4)
    return bytes([len(raw)]) + raw


def picture(size, colour, mark=None):
    image = Image.new('RGBA', size, colour)
    if mark:
        image.paste(mark, (0, 0, size[0] // 2, size[1] // 2))
    return image


def dds(image, fourcc='DXT5', levels=None):
    """A DDS file of `image` with its whole mip chain (or `levels` of it)."""
    fmt = {'DXT1': pm.BC1, 'DXT3': pm.BC2, 'DXT5': pm.BC3}[fourcc]
    count = pm._level_count(*image.size) if levels is None else levels
    body = b''
    for i in range(count):
        w, h = max(1, image.width >> i), max(1, image.height >> i)
        body += pm._blocks(image.resize((max(4, w), max(4, h)), Image.BOX), fmt)
    file = bytearray(pm._dds_file(fmt, image.width, image.height, body))
    struct.pack_into('<I', file, 28, count if levels != 1 else 0)
    return bytes(file)


def gnf_header(fmt=pm.BC3, width=64, height=64, levels=7):
    """A GNF header as the game's mipmapped block textures have it, with marks in the bits and
    bytes make_gnf must leave alone."""
    words = [0, fmt << 20 | 8, (width - 1) | (height - 1) << 14, 0x96d00fac | (levels - 1) << 16,
             (max(width, 32) - 1) << 13, 0, 0, 0]
    return b'GNF ' + struct.pack('<I', 0xf8) + bytes((2, 1, 8, 0)) + struct.pack('<I', 0) + \
        struct.pack('<8I', *words) + bytes(range(16, 224))


def pc_texture(name, file, source=True, inner=None):
    kid = pm._chunk(pm.IMAGE_DATA, struct.pack('<I', len(file)) + file)
    if source:
        kid += pm._chunk(pm.IMAGE_SOURCE, ps('.\\art\\' + name))
    fmt, width, height, levels = pm.dds_levels(file)
    image = pm._chunk(pm.PC_IMAGE, ps(inner or name, pad=False) + struct.pack('<6I4s', 1, width, height, 8, 1, len(levels), file[84:88]), kid)
    return pm._chunk(pm.TEXTURE, ps(name, pad=False) + struct.pack('<9I', 14000, width, height, 8, 8, 1, 0, 0, 0), image)


def ps4_texture(name, image, fourcc='DXT5'):
    return pm.texture_chunk(ps(name), dds(image, fourcc), pm._chunk(pm.IMAGE_SOURCE, ps('.\\art\\' + name)), gnf_header())


def material(name, program, textures=(('color', 'skin.dds'),), pad=True):
    kids = b''.join(pm._chunk(0x11016, ps(param, pad) + ps(texture, pad) + bytes(13)) for param, texture in textures)
    return pm._chunk(pm.SHADER, ps(name, pad) + struct.pack('<I', 0x100) + ps(program, pad) + struct.pack('<I', len(textures)), kids)


QUAD = (((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)), (0, 1, 2, 0, 2, 3))


def mesh(name, shader, layout='mod', uv_flip=False, positions=QUAD[0], indices=QUAD[1], pad=True):
    """A skinned quad facing +z: as a mod's exporter writes it ('mod': 40 bytes a vertex, half
    of the layout's fields zero), as the game does ('game': 56 with tangents), or the game's
    plain one ('plain')."""
    count = len(positions)
    vertices = b''
    for i, p in enumerate(positions):
        vertices += struct.pack('<3f3f', *p, 0, 0, 1)
        if layout == 'game':
            vertices += struct.pack('<4f', 1, 0, 0, -1)
        vertices += struct.pack('<3f', 1 - i * 0.1, i * 0.1, 0) + bytes((i, 0, 0, 0))
    if layout == 'game':
        skin = pm._layout_chunk(2, count, 56, pm.SKINNED)
    elif layout == 'plain':
        skin = pm._layout_chunk(2, count, 40, pm.SKINNED_PLAIN)
    else:
        skin = pm._layout_chunk(2, count, 40, ((pm.POSITION, 0, 0, 0, 0), (pm.NORMAL, 0, 12, 3, 1),
                                                 (pm.WEIGHTS, 0, 24, 0, 0), (pm.BONES, 0, 36, 0, 0)))
    other = pm._layout_chunk(1, count, 12, ((0x3898fc04, 7, 0, 4, 1), (pm.TEXCOORD, 0, 4, 2, 0)))
    colours = b''.join(bytes((255, 255, 255, 255)) + struct.pack('<2f', p[0], -p[1] if uv_flip else p[1]) for p in positions)
    kids = skin + other + \
        pm._chunk(pm.VERTICES, struct.pack('<III', 0x00020001, 2, len(vertices)) + vertices) + \
        pm._chunk(pm.VERTICES, struct.pack('<III', 0x00020001, 1, len(colours)) + colours) + \
        pm._chunk(pm.INDICES, struct.pack('<III', 0x00020001, 0, len(indices) * 2) + struct.pack(f'<{len(indices)}H', *indices)) + \
        pm._chunk(0x1000d, struct.pack('<3I', 2, 5, 6))
    group = pm._chunk(pm.GROUP, struct.pack('<I', 0) + ps(shader, pad) + struct.pack('<5I', 0xb1b1, count, len(indices), 2, 1), kids)
    return pm._chunk(pm.MESH, ps(name, pad) + struct.pack('<I', 3) + ps('skeleton') + struct.pack('<I', 1),
                     pm._chunk(0x10021, bytes(32)) + group + pm._chunk(0x10017, struct.pack('<I', 1)))


def animation(name, frames, keys=b'\1\2\3\4', pad=True):
    return pm._chunk(pm.ANIMATION, struct.pack('<I', 0) + ps(name, pad) + b'PTRN' + struct.pack('<ffI', frames, 30.0, 0),
                     pm._chunk(0x121001, keys))


def package(*parts):
    return pm._package(parts)


def top(data):
    return [(cid, name) for cid, name, _ in pm._top(data)]


def part(data, cid, name):
    return next(chunk for c, n, chunk in pm._top(data) if c == cid and n == name)


def group_of(mesh_chunk):
    header, total = struct.unpack_from('<II', mesh_chunk, 4)
    at = next(pos for cid, pos, h, t in chunks(mesh_chunk, header, total) if cid == pm.GROUP)
    group = mesh_chunk[at:at + struct.unpack_from('<I', mesh_chunk, at + 8)[0]]
    header, total = struct.unpack_from('<II', group, 4)
    kids = {}
    for cid, pos, h, t in chunks(group, header, total):
        key = (cid, struct.unpack_from('<I', group, pos + 16)[0]) if cid in (pm.LAYOUT, pm.VERTICES) else cid
        kids[key] = group[pos:pos + t]
    return group, kids


RED, GREY, BLUE = (200, 30, 30, 255), (128, 128, 128, 255), (20, 40, 200, 255)


class TextureTests(unittest.TestCase):
    def test_a_dds_gives_its_levels(self):
        fmt, width, height, levels = pm.dds_levels(dds(picture((64, 32), RED), 'DXT1'))
        self.assertEqual((fmt, width, height, len(levels)), (pm.BC1, 64, 32, 7))
        self.assertEqual([len(level) for level in levels], [16 * 8 * 8, 8 * 4 * 8, 4 * 2 * 8, 2 * 8, 8, 8, 8])
        self.assertEqual(pm.dds_levels(dds(picture((64, 64), RED), 'DXT3'))[0], pm.BC2)

    def test_what_is_not_a_block_dds_is_refused(self):
        good = dds(picture((64, 64), RED))
        for bad in (b'', good[:100], b'XXXX' + good[4:], good[:84] + b'DX10' + good[88:],
                    good[:12] + struct.pack('<II', 48, 64) + good[20:], good[:128]):
            with self.assertRaises(ValueError):
                pm.dds_levels(bad)

    def test_a_level_is_stored_in_whole_tiles_in_morton_order(self):
        blocks = b''.join(bytes([i]) * 8 for i in range(64))      # 32 x 32: one tile
        tiled = pm.tile_level(blocks, 32, 32, 8)
        order = [tiled[i * 8] for i in range(64)]
        self.assertEqual(order[:8], [0, 1, 8, 9, 2, 3, 10, 11])    # x, y, x, y ... of a block's place
        self.assertEqual(pm.untile_level(tiled, 32, 32, 8), blocks)
        # a level smaller than a tile sits in the corner of one, the rest clear
        small = pm.tile_level(bytes([7]) * 16, 4, 4, 16)
        self.assertEqual((len(small), small[:16], small[16:].strip(b'\0')), (64 * 16, bytes([7]) * 16, b''))
        wide = b''.join(bytes([i % 251]) * 16 for i in range(32 * 8))  # 128 x 32
        self.assertEqual(pm.untile_level(pm.tile_level(wide, 128, 32, 16), 128, 32, 16), wide)

    def test_a_gnf_keeps_the_games_header_but_for_its_own_fields(self):
        template = gnf_header(pm.BC3, 64, 64, 7)
        fmt, width, height, levels = pm.dds_levels(dds(picture((128, 32), RED), 'DXT1'))
        gnf = pm.make_gnf(template, fmt, width, height, levels)
        self.assertEqual(pm.gnf_info(gnf), (pm.BC1, 128, 32, 8, pm.THIN_TILES, 256))
        words = struct.unpack_from('<8I', gnf, 16)
        payload = (4 + 2 + 6) * 64 * 8      # 128 x 32, 64 x 16, then six levels of a tile each
        self.assertEqual((words[7], len(gnf), struct.unpack_from('<I', gnf, 12)[0]), (payload, 256 + payload, 256 + payload))
        self.assertEqual((words[4] >> 13) & 0x3fff, 127)
        self.assertEqual(words[3] & ~(0xf << 16), 0x96d00fac & ~(0xf << 16))
        self.assertEqual((gnf[:12], gnf[48:256]), (template[:12], template[48:256]))

    def test_a_dds_without_its_mip_levels_is_given_them(self):
        fmt, width, height, levels = pm.dds_levels(dds(picture((64, 64), RED), 'DXT5', levels=1))
        self.assertEqual(len(levels), 1)
        full = pm.full_levels(fmt, width, height, levels)
        self.assertEqual([len(level) for level in full], [4096, 1024, 256, 64, 16, 16, 16])
        self.assertIs(full[0], levels[0])
        with Image.open(io.BytesIO(pm._dds_file(fmt, 16, 16, full[2]))) as small:
            r, g, b, a = small.convert('RGBA').getpixel((8, 8))
        self.assertTrue(abs(r - 200) < 12 and g < 45 and b < 45 and a == 255)

    def test_a_texture_chunk_is_the_ps4s(self):
        file = dds(picture((64, 64), RED, picture((32, 32), BLUE)), 'DXT3')
        made = pm.texture_chunk(ps('skin.dds', pad=False), file, b'', gnf_header())
        name, at = pstring(made, 12)
        self.assertEqual((name, struct.unpack_from('<9I', made, at)), ('skin.dds', (14000, 64, 64, 8, 8, 1, 1, 0, 0)))
        kind, gnf, source = pm._image(made)
        self.assertEqual((kind, source, pm.gnf_info(gnf)[:4]), (pm.PS4_IMAGE, b'', (pm.BC2, 64, 64, 7)))
        # the blocks are the DDS's own, moved
        self.assertEqual(pm.untile_level(gnf[256:256 + 4096], 64, 64, 16), pm.dds_levels(file)[3][0])
        self.assertTrue(pm.same_picture(made, pc_texture('skin.dds', file)))

    def test_pictures_are_told_apart_whatever_their_size(self):
        one = ps4_texture('a.dds', picture((128, 128), RED, picture((64, 64), BLUE)))
        same = pc_texture('a.dds', dds(picture((64, 64), RED, picture((32, 32), BLUE)), 'DXT5'))
        other = pc_texture('a.dds', dds(picture((64, 64), (150, 60, 30, 255), picture((32, 32), BLUE)), 'DXT5'))
        self.assertTrue(pm.same_picture(one, same))
        self.assertFalse(pm.same_picture(one, other))
        self.assertFalse(pm.same_picture(one, b'not a texture at all'))


class MeshTests(unittest.TestCase):
    def test_tangents_are_the_games(self):
        positions, indices = QUAD
        normals = [(0, 0, 1)] * 4
        made = pm.tangents(positions, normals, [(p[0], p[1]) for p in positions], indices)
        for t in made:      # along u; v up the picture's stored rows: the game's -1
            self.assertEqual([round(x, 6) for x in t], [1, 0, 0, -1])
        flipped = pm.tangents(positions, normals, [(p[0], -p[1]) for p in positions], indices)
        self.assertEqual([round(x, 6) for x in flipped[0]], [1, 0, 0, 1])
        # a tilted normal: the tangent stays at right angles to it and of length one
        n = (0.6, 0, 0.8)
        t = pm.tangents(positions, [n] * 4, [(p[0], p[1]) for p in positions], indices)[0]
        self.assertAlmostEqual(sum(a * b for a, b in zip(n, t[:3])), 0, places=6)
        self.assertAlmostEqual(math.hypot(*t[:3]), 1, places=6)

    def test_a_vertex_no_triangle_reaches_still_has_a_tangent(self):
        made = pm.tangents([(0, 0, 0)] * 3, [(0, 0, 1)] * 3, [(0, 0)] * 3, (0, 1, 2))
        for t in made:      # some direction square to the normal, with the game's sign for such a vertex
            self.assertAlmostEqual(math.hypot(*t[:3]), 1, places=6)
            self.assertAlmostEqual(t[2], 0, places=6)
            self.assertEqual(t[3], -1.0)
        self.assertEqual(len(pm.tangents([(0, 0, 0)], [(0, 1, 0)], [(0, 0)], (0, 5, 9))), 1)   # an index out of range

    def test_a_mods_mesh_is_written_in_the_games_layout(self):
        mod = mesh('arms', 'cloth', 'mod')
        fixed, count = pm.fix_mesh(mod, {'cloth': 'char_alex_cloth'})
        self.assertEqual(count, 1)
        # the same mesh as the game's tools would have written it
        self.assertEqual(fixed, mesh('arms', 'cloth', 'game'))
        group, kids = group_of(fixed)
        self.assertEqual(pm._layout(kids[(pm.LAYOUT, 2)])[1], [(h, k, o, 56, n, f) for h, k, o, n, f in pm.SKINNED])
        self.assertEqual(struct.unpack_from('<I', kids[(pm.VERTICES, 2)], 20)[0], 4 * 56)
        # what the mesh had besides is untouched
        _, before = group_of(mod)
        for key in ((pm.LAYOUT, 1), (pm.VERTICES, 1), pm.INDICES, 0x1000d):
            self.assertEqual(kids[key], before[key])

    def test_a_mesh_of_the_plain_program_gets_the_games_plain_layout(self):
        fixed, count = pm.fix_mesh(mesh('spikes', 'spike', 'mod'), {'spike': 'char_spike'})
        self.assertEqual((count, fixed), (1, mesh('spikes', 'spike', 'plain')))

    def test_the_games_own_layouts_are_left_alone(self):
        for layout, program in (('game', 'char_alex'), ('plain', 'char_spike')):
            own = mesh('body', 'm', layout)
            fixed, count = pm.fix_mesh(own, {'m': program})
            self.assertEqual(count, 0)
            self.assertIs(fixed, own)

    def test_a_broken_mesh_is_refused(self):
        mod = mesh('arms', 'cloth', 'mod')
        with self.assertRaises(ValueError):
            pm.fix_mesh(mod[:8] + struct.pack('<I', len(mod) + 4) + mod[12:] + bytes(4), {})
        # vertices that do not fill whole strides
        group, kids = group_of(mod)
        vertices = kids[(pm.VERTICES, 2)]
        kids[(pm.VERTICES, 2)] = pm._chunk(pm.VERTICES, vertices[12:20] + struct.pack('<I', len(vertices) - 27) + vertices[24:-3])
        header = struct.unpack_from('<I', group, 4)[0]
        with self.assertRaises(ValueError):
            pm._fix_group(pm._chunk(pm.GROUP, group[12:header], b''.join(kids.values())), {})


def base_package():
    return package(
        ps4_texture('skin.dds', picture((64, 64), RED, picture((32, 32), BLUE))),
        ps4_texture('normal.dds', picture((128, 128), GREY)),
        material('cloth', 'char_alex_cloth'),
        material('head', 'char_alex'),
        animation('idle', 40), animation('stand', 57, b'STAND-KEYS'), animation('run', 20),
        pm._chunk(0x23000, ps('skeleton') + bytes(8)),
        mesh('arms', 'cloth', 'game'), mesh('body', 'cloth', 'game'))


def mod_package():
    return package(
        pc_texture('shirt.dds', dds(picture((64, 64), (230, 230, 230, 255)), 'DXT3'), inner='skin.dds'),
        pc_texture('skin.dds', dds(picture((64, 64), (90, 60, 30, 255)), 'DXT3')),      # repainted
        pc_texture('normal.dds', dds(picture((64, 64), GREY), 'DXT5', levels=1)),       # the game's, smaller
        material('shirt', 'char_alex_cloth', (('color', 'shirt.dds'),), pad=False),
        material('cloth', 'char_alex_cloth'),
        material('head', 'char_alex', (('color', 'skin.dds'), ('normal', 'normal.dds'))),
        animation('idle', 57, b'stand-keys', pad=False),             # the standing one under its name
        animation('stand', 57, b'stand-keys'), animation('run', 20, b'\1\2\3\5'),     # the PC's rounding
        pm._chunk(0x23000, ps('skeleton') + bytes(8)),
        mesh('arms', 'shirt', 'mod', pad=False),
        mesh('body', 'cloth', 'game'),
        mesh('hood', 'shirt', 'mod'))


class GraftTests(unittest.TestCase):
    def test_only_what_the_mod_changed_comes_from_it(self):
        base, mod = base_package(), mod_package()
        data, report = pm.graft(base, mod)
        self.assertEqual(report, {'textures': ['shirt.dds', 'skin.dds'], 'materials': 2, 'meshes': 2, 'fixed': 2,
                                  'animations': ['idle (the game\'s stand)']})
        self.assertEqual(struct.unpack_from('<I', data, 8)[0], len(data))
        # the game's order, the mod's new parts after the game's last of their kind
        self.assertEqual(top(data), [
            (pm.TEXTURE, 'skin.dds'), (pm.TEXTURE, 'normal.dds'), (pm.TEXTURE, 'shirt.dds'),
            (pm.SHADER, 'cloth'), (pm.SHADER, 'head'), (pm.SHADER, 'shirt'),
            (pm.ANIMATION, 'idle'), (pm.ANIMATION, 'stand'), (pm.ANIMATION, 'run'), (0x23000, 'skeleton'),
            (pm.MESH, 'arms'), (pm.MESH, 'body'), (pm.MESH, 'hood')])
        # textures: the repainted and the new one are PS4 textures of the mod's blocks; the one
        # the mod did not repaint is the game's own bytes
        for name in ('skin.dds', 'shirt.dds'):
            kind, gnf, _ = pm._image(part(data, pm.TEXTURE, name))
            self.assertEqual((kind, pm.gnf_info(gnf)[:4]), (pm.PS4_IMAGE, (pm.BC2, 64, 64, 7)))
            self.assertTrue(pm.same_picture(part(data, pm.TEXTURE, name), part(mod, pm.TEXTURE, name)))
        self.assertEqual(part(data, pm.TEXTURE, 'normal.dds'), part(base, pm.TEXTURE, 'normal.dds'))
        # materials: the mod's where they differ
        self.assertEqual(part(data, pm.SHADER, 'head'), part(mod, pm.SHADER, 'head'))
        self.assertEqual(part(data, pm.SHADER, 'cloth'), part(base, pm.SHADER, 'cloth'))
        # meshes: the mod's in the game's layout, the untouched one the game's
        self.assertEqual(part(data, pm.MESH, 'arms'), mesh('arms', 'shirt', 'game', pad=False))
        self.assertEqual(part(data, pm.MESH, 'hood'), mesh('hood', 'shirt', 'game'))
        self.assertEqual(part(data, pm.MESH, 'body'), part(base, pm.MESH, 'body'))
        # animations: one of another length is the game's own copy of the one the mod put there,
        # under the game's name; the others are the game's
        self.assertEqual(part(data, pm.ANIMATION, 'idle'), animation('idle', 57, b'STAND-KEYS'))
        self.assertEqual(part(data, pm.ANIMATION, 'run'), part(base, pm.ANIMATION, 'run'))
        self.assertEqual(part(data, 0x23000, 'skeleton'), part(base, 0x23000, 'skeleton'))

    def test_a_new_animation_that_is_no_copy_is_the_mods(self):
        base = base_package()
        mod = package(animation('idle', 99, b'new-keys'))
        data, report = pm.graft(base, mod)
        self.assertEqual(report['animations'], ['idle'])
        self.assertEqual(part(data, pm.ANIMATION, 'idle'), animation('idle', 99, b'new-keys'))

    def test_only_the_named_textures_of_a_package(self):
        base, mod = base_package(), mod_package()
        data, report = pm.graft(base, mod, only=('SKIN.dds', 'absent.dds'))
        self.assertEqual(report, {'textures': ['skin.dds'], 'materials': 0, 'meshes': 0, 'fixed': 0, 'animations': []})
        self.assertEqual(top(data), top(base))
        for cid, name, chunk in pm._top(data):
            if (cid, name) != (pm.TEXTURE, 'skin.dds'):
                self.assertEqual(chunk, part(base, cid, name))

    def test_of_a_shared_package_only_what_the_changed_meshes_draw(self):
        # the hunter's package is the drone's too: the PC's copy of the drone's picture is another
        # (half the size), its material another; the mod's author changed the hunter alone
        base = package(
            ps4_texture('hunter.dds', picture((128, 128), RED)), ps4_texture('drone.dds', picture((128, 128), BLUE)),
            material('skin', 'char_infected', (('color', 'hunter.dds'),)), material('metal', 'env_vehicle', (('camo', 'drone.dds'),)),
            mesh('hunter', 'skin', 'game'), mesh('drone', 'metal', 'game'))
        large = picture((256, 256), (200, 190, 150, 255), picture((128, 128), (120, 20, 10, 255)))
        mod = package(
            pc_texture('hunter.dds', dds(picture((64, 64), (120, 30, 20, 255)), 'DXT3')),
            pc_texture('drone.dds', dds(picture((64, 64), (10, 80, 10, 255)), 'DXT1')),
            pc_texture('bones.dds', dds(large, 'DXT3')), pc_texture('spare.dds', dds(picture((64, 64), GREY), 'DXT1')),
            material('skin', 'char_alex', (('color', 'hunter.dds'), ('normal', ''))), material('bone', 'char_alex', (('color', 'bones.dds'),)),
            material('metal', 'env_vehicle_military', (('camo', 'drone.dds'),)), material('prop', 'fx_add_soft', (('add_color', 'spare.dds'),)),
            mesh('hunter', 'bone', 'mod'), mesh('drone', 'metal', 'game'))
        self.assertEqual(pm.mesh_materials(part(mod, pm.MESH, 'hunter')), {'bone'})
        self.assertEqual(pm.material_textures(part(mod, pm.SHADER, 'skin')), {'hunter.dds'})
        whole, all_of_it = pm.graft(base, mod)
        self.assertEqual((all_of_it['textures'], all_of_it['materials']), (['hunter.dds', 'drone.dds', 'bones.dds', 'spare.dds'], 4))
        data, report = pm.graft(base, mod, drawn=True)
        # the hunter's mesh is drawn with the bones' material alone: that, and its picture
        self.assertEqual(report, {'textures': ['bones.dds'], 'materials': 1, 'meshes': 1, 'fixed': 1, 'animations': []})
        self.assertEqual(top(data), [(pm.TEXTURE, 'hunter.dds'), (pm.TEXTURE, 'drone.dds'), (pm.TEXTURE, 'bones.dds'),
                                     (pm.SHADER, 'skin'), (pm.SHADER, 'metal'), (pm.SHADER, 'bone'),
                                     (pm.MESH, 'hunter'), (pm.MESH, 'drone')])
        for cid, name in ((pm.TEXTURE, 'hunter.dds'), (pm.TEXTURE, 'drone.dds'), (pm.SHADER, 'skin'), (pm.SHADER, 'metal'), (pm.MESH, 'drone')):
            self.assertEqual(part(data, cid, name), part(base, cid, name))
        self.assertEqual(part(data, pm.MESH, 'hunter'), mesh('hunter', 'bone', 'game'))
        # no picture larger than the package's own largest: the mod's 256 comes as its own 128
        kind, gnf, _ = pm._image(part(data, pm.TEXTURE, 'bones.dds'))
        self.assertEqual(pm.gnf_info(gnf)[:4], (pm.BC2, 128, 128, 8))
        self.assertEqual(pm.gnf_info(pm._image(part(whole, pm.TEXTURE, 'bones.dds'))[1])[:4], (pm.BC2, 256, 256, 9))
        theirs = pm.dds_levels(dds(large, 'DXT3'))[3]
        self.assertEqual(pm.untile_level(gnf[pm.gnf_info(gnf)[5]:][:len(pm.tile_level(theirs[1], 128, 128, 16))], 128, 128, 16), theirs[1])
        # a mesh drawn with a material the mod left alone: the game's material names its pictures
        both = package(*(chunk for _, _, chunk in pm._top(mod)[:-2]), mesh('hunter', 'skin', 'mod'), mesh('drone', 'metal', 'game'))
        data, report = pm.graft(base, both, drawn=True)
        self.assertEqual((report['textures'], report['materials']), (['hunter.dds'], 1))
        self.assertEqual(pm.gnf_info(pm._image(part(data, pm.TEXTURE, 'hunter.dds'))[1])[:4], (pm.BC2, 64, 64, 7))
        self.assertEqual(pm.DRAWN, (pm.PACKAGES['permanentcharacterspackage.p3d'][0],))

    def test_a_packed_package_is_unpacked_and_not_past_its_size(self):
        base = base_package()
        self.assertEqual(pm.unpacked(pf.rz(base)), base)
        self.assertEqual(pm.unpacked(base), base)
        old = pm.LARGEST
        try:
            pm.LARGEST = len(base) - 1
            with self.assertRaises(ValueError):
                pm.unpacked(pf.rz(base))
        finally:
            pm.LARGEST = old
        with self.assertRaises(zlib.error):
            pm.unpacked(b'RZ\0\0' + bytes(12) + b'not packed')

    def test_the_games_own_package_grafted_on_itself_is_itself(self):
        base = base_package()
        data, report = pm.graft(base, base)
        self.assertEqual((data, report['textures'], report['meshes']), (base, [], 0))

    def test_what_is_no_package_is_refused(self):
        base = base_package()
        for bad in (b'', b'P3D\xff' + bytes(40), base[:-5], b'RZ\0\0' + base):
            with self.assertRaises((ValueError, struct.error)):
                pm.graft(base, bad)
        self.assertEqual(pm.graft(base, b'P3D\xff' + struct.pack('<II', 12, 12))[0], base)      # an empty one changes nothing
        with self.assertRaises(ValueError):     # no texture of the game's to take a header from
            pm.graft(package(material('cloth', 'char_alex_cloth')), mod_package())


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, *paths):
        for path in paths:
            file = self.root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b'x')

    def test_the_variants_are_chosen_by_their_folders(self):
        self.put('alphaalex/unzipped  white sweater + powers/ALPHA blue jeans/alex.p3d',
                 'alphaalex/unzipped  white sweater + powers/ALPHA black jeans/alex.p3d',
                 'alphaalex/unzipped  white sweater + powers/ALPHA blue jeans/alex_parasite.p3d',
                 'alphaalex/unzipped  white sweater + powers/ALPHA black jeans/alex_parasite.p3d',
                 'alphaalex/unzipped  white sweater + powers/powers/alex_claws.p3d',
                 'alphaalex/unzipped  white sweater + powers/powers/startup_effects.p3d',
                 'alphaalex/unzipped  white sweater + powers/alexshotbody_disguise.p3d',
                 'alphaclaws/alpha claws dark brown/alex_claws.p3d',
                 'alphaclaws/alpha claws dark brown/unzipped sweater/original alpha idle claw pose/alex.p3d',
                 'alphaclaws/alpha claws dark brown/unzipped sweater/vanilla idle claw pose/alex.p3d',
                 'alphaclaws/alpha claws dark brown/zipped sweater/original alpha idle claw pose/alex.p3d',
                 'alphaclaws/alpha claws dark brown/zipped sweater/vanilla idle claw pose/alex.p3d')
        roots = [self.root / 'alpha-models', self.root / 'alphaalex', self.root / 'alphaclaws']

        def chosen(**options):
            found, unused = pm.find_sources(roots, options)
            self.assertEqual(unused, ['alexshotbody_disguise.p3d'])
            return {target: str(path.relative_to(self.root)).replace('\\', '/') for target, (path, _) in found.items()}
        first = chosen()
        claws = 'alphaclaws/alpha claws dark brown/'
        self.assertEqual(first['art/alex/alex.p3d.rz'], claws + 'unzipped sweater/original alpha idle claw pose/alex.p3d')
        self.assertEqual(first['art/packages/powers/alex_claws/alex_claws.p3d.rz'], claws + 'alex_claws.p3d')
        self.assertIn('blue jeans', first['art/packages/powers/alex_parasite/alex_parasite.p3d.rz'])
        self.assertEqual(pm.find_sources(roots)[0]['art/startup_effects.p3d.rz'][1], ('tendril_color.dds', 'whip_spike_c.dds'))
        self.assertEqual(chosen(sweater='zipped')['art/alex/alex.p3d.rz'], claws + 'zipped sweater/original alpha idle claw pose/alex.p3d')
        self.assertEqual(chosen(pose='vanilla')['art/alex/alex.p3d.rz'], claws + 'unzipped sweater/vanilla idle claw pose/alex.p3d')
        self.assertIn('black jeans', chosen(jeans='black')['art/packages/powers/alex_parasite/alex_parasite.p3d.rz'])
        # the same mods unpacked into one folder, whatever it is called
        (self.root / 'alphaalex').rename(self.root / 'mods-a')
        (self.root / 'mods-a').rename(self.root / 'alpha-models')
        (self.root / 'alphaclaws').rename(self.root / 'alpha-models' / 'alphaclaws')
        again = chosen()
        self.assertEqual(again['art/alex/alex.p3d.rz'], 'alpha-models/' + first['art/alex/alex.p3d.rz'])

    def test_the_hunters_mod_is_found_packed_its_old_version_passed_over(self):
        hunters = pm.PACKAGES['permanentcharacterspackage.p3d'][0]
        self.assertEqual(hunters, 'art/packages/missions/PermanentCharactersPackage/PermanentCharactersPackage.p3d.rz')
        self.put('Alpha Brawler Mod 2.0.1/PermanentCharactersPackage.p3d.rz', 'Alpha Brawler Mod 2.0.1/Readme.lua',
                 'Alpha Brawler Mod 2.0.1/2.0 old version/Early Brawler mod/PermanentCharactersPackage.p3d.rz',
                 'Alpha Brawler Mod 2.0.1/other.p3d.rz', 'alphaalex/alex.p3d')
        roots = [self.root / 'Alpha Brawler Mod 2.0.1', self.root / 'alphaalex']
        found, unused = pm.find_sources(roots)
        self.assertEqual(unused, ['other.p3d.rz'])
        self.assertEqual(sorted(found), ['art/alex/alex.p3d.rz', hunters])
        self.assertEqual(found[hunters], (self.root / 'Alpha Brawler Mod 2.0.1' / 'PermanentCharactersPackage.p3d.rz', None))
        # the old version alone is still a version; whatever the folder is called
        (self.root / 'Alpha Brawler Mod 2.0.1' / 'PermanentCharactersPackage.p3d.rz').unlink()
        self.assertIn('old version', str(pm.find_sources(roots)[0][hunters][0]))
        self.put('alpha-models/new/PermanentCharactersPackage.p3d')
        self.assertEqual(pm.find_sources([*roots, self.root / 'alpha-models'])[0][hunters][0].name, 'PermanentCharactersPackage.p3d')
        # the player's choice: the game's own hunters, Alex's models all the same
        self.assertEqual(sorted(pm.find_sources(roots, {'hunters': 'game'})[0]), ['art/alex/alex.p3d.rz'])
        self.assertEqual((pm.OPTIONS['hunters'], pm.CHOSEN), ('alpha', {hunters: ('hunters', 'alpha')}))

    def test_the_other_mod_alone_gives_its_alex(self):
        self.put('m/unzipped  white sweater + powers/ALPHA blue jeans/alex.p3d',
                 'm/unzipped  white sweater + powers/ALPHA black jeans/alex.p3d')
        found, _ = pm.find_sources([self.root / 'm'], {'jeans': 'black'})
        self.assertIn('black jeans', str(found['art/alex/alex.p3d.rz'][0]))
        self.assertEqual(pm.find_sources([self.root / 'none', self.root / 'm' / 'x.txt']), ({}, []))


class GenerateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.game = self.root / 'game'
        self.mods = self.root / 'mods'
        self.out = self.root / 'out' / 'models'
        self.target = 'art/alex/alex.p3d.rz'
        file = self.game / 'p1' / self.target
        file.parent.mkdir(parents=True)
        file.write_bytes(pf.rz(base_package()))
        (self.mods / 'alpha claws').mkdir(parents=True)
        (self.mods / 'alpha claws' / 'alex.p3d').write_bytes(mod_package())
        self.lines = []

    def tearDown(self):
        self.tmp.cleanup()

    def run_it(self, **kwargs):
        self.lines = []
        return pm.generate(self.game, self.out, [self.mods], log=self.lines.append, **kwargs)

    def test_a_loose_dump_gets_the_package_as_a_file(self):
        self.assertEqual(self.run_it(), str(self.out))
        made = self.out / 'p1' / self.target
        self.assertEqual(pf.unrz(made.read_bytes()), pm.graft(base_package(), mod_package())[0])
        self.assertEqual(len(self.lines), 1)
        self.assertIn('alex.p3d.rz with the PC mod\'s 2 textures, 2 materials, 2 meshes (2 parts put in the game\'s vertex layout), '
                      'animation idle (the game\'s stand)', self.lines[0])
        # the game's file and the mod's are as they were
        self.assertEqual(pf.unrz((self.game / 'p1' / self.target).read_bytes()), base_package())
        self.assertEqual((self.mods / 'alpha claws' / 'alex.p3d').read_bytes(), mod_package())

    def test_the_second_run_is_the_first_ones_files(self):
        self.run_it()
        made = self.out / 'p1' / self.target
        stamp, first = made.stat().st_mtime_ns, list(self.lines)
        self.assertEqual(self.run_it(), str(self.out))
        self.assertEqual((made.stat().st_mtime_ns, self.lines), (stamp, first))
        # ... until the mod's file changes
        (self.mods / 'alpha claws' / 'alex.p3d').write_bytes(package(animation('idle', 99, b'new-keys')))
        self.assertEqual(self.run_it(), str(self.out))
        self.assertIn('animation idle', self.lines[0])
        self.assertNotIn('texture', self.lines[0])

    def test_without_mods_the_games_models_stay(self):
        self.run_it()
        (self.mods / 'alpha claws' / 'alex.p3d').unlink()
        self.assertIsNone(self.run_it())
        self.assertFalse((self.out / 'p1' / self.target).exists())
        self.assertFalse((self.out / 'models.json').exists())
        self.assertIn('no model mods found', self.lines[0])

    def test_a_mod_that_cannot_be_read_leaves_the_games_package(self):
        (self.mods / 'alpha claws' / 'alex.p3d').write_bytes(b'P3D\xff' + bytes(40))
        (self.mods / 'alex_claws.p3d').write_bytes(mod_package())      # the game here has no such package
        (self.mods / 'readme.p3d').write_bytes(b'x')
        self.assertIsNone(self.run_it())
        self.assertFalse((self.out / 'p1' / self.target).exists())
        text = '\n'.join(self.lines)
        self.assertIn('alex.p3d is not used (', text)
        self.assertIn('alex_claws.p3d is not used (the game has no art/packages/powers/alex_claws/alex_claws.p3d.rz)', text)
        self.assertIn('not used, the game keeps its own: readme.p3d', text)

    def test_another_overrides_copy_of_the_package_is_the_one_changed(self):
        other = self.root / 'out' / 'menu'
        copy = other / 'p1' / self.target
        copy.parent.mkdir(parents=True)
        changed = package(*[chunk for _, _, chunk in pm._top(base_package())], material('extra', 'char_alex'))
        copy.write_bytes(pf.rz(changed))
        self.assertEqual(pm.generate(self.game, self.out, [self.mods], base_roots=[other], log=self.lines.append), str(self.out))
        made = pf.unrz((self.out / 'p1' / self.target).read_bytes())
        self.assertIn((pm.SHADER, 'extra'), top(made))
        self.assertEqual(made, pm.graft(changed, mod_package())[0])

    def test_a_dump_in_archives_gets_the_package_as_a_patch(self):
        import proto_menu
        files = {'art/alex/alex.p3d.rz': pf.rz(base_package()), 'art/hud/protohud.gfx': b'GFX hud',
                 'art/hud/fe_ingame.p3d.rz': pf.rz(b'ingame'), 'art/startup.p3d.rz': pf.rz(b'startup')}
        body, entries = bytearray(), []
        for name, data in files.items():
            entries.append((pf.name_hash(pf.spelled(name, pf.FORMS[0])), 0x800 + len(body), len(data)))
            body += data + b'\0' * (-len(data) % 0x800)
        head = bytearray(proto_menu.RCF_MAGIC.ljust(0x800, b'\0'))
        head[0x20:0x24] = bytes((2, 1, 0, 1))
        table = b''.join(struct.pack('<III', *e) for e in sorted(entries))
        struct.pack_into('<II', head, 0x24, 0x800 + len(body), len(table))
        packed = self.root / 'packed'
        (packed / 'p1').mkdir(parents=True)
        (packed / 'p1' / 'art.rcf').write_bytes(bytes(head) + bytes(body) + table)
        before = (packed / 'p1' / 'art.rcf').read_bytes()
        self.assertEqual(pm.generate(packed, self.out, [self.mods], log=self.lines.append), str(self.out))
        self.assertTrue((self.out / 'p1' / 'art.rcf.patch').is_file())
        self.assertFalse((self.out / 'p1' / 'art').exists())
        seen = pf.Game(packed, [self.out])
        self.assertEqual(pf.unrz(seen.read(self.target)), pm.graft(base_package(), mod_package())[0])
        self.assertEqual(seen.read('art/hud/protohud.gfx'), b'GFX hud')
        self.assertEqual((packed / 'p1' / 'art.rcf').read_bytes(), before)
        self.assertEqual(pm.generate(packed, self.out, [self.mods], log=self.lines.append), str(self.out))    # cached

    def test_the_stamp_names_what_was_written(self):
        self.run_it()
        stamp = json.loads((self.out / 'models.json').read_text(encoding='utf-8'))
        self.assertEqual(stamp['files'], ['p1/' + self.target])
        (self.out / 'p1' / self.target).unlink()        # a file gone: made again
        self.assertEqual(self.run_it(), str(self.out))
        self.assertTrue((self.out / 'p1' / self.target).is_file())


if __name__ == '__main__':
    unittest.main()
