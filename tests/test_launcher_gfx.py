# SPDX-License-Identifier: GPL-2.0-or-later
"""The launcher's main menu from the game's own movie: the files made ready for its player
(scripts/launcher_gfx.py) and the player itself (launcher/native/gfx.cpp, tests/test_gfx.cpp)."""
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import launcher_gfx  # noqa: E402


def _tag(code, body):
    if len(body) < 63:
        return struct.pack('<H', code << 6 | len(body)) + body
    return struct.pack('<HI', code << 6 | 63, len(body)) + body


def _movie(tags):
    """An uncompressed movie: an empty stage rect, 30 fps, one frame."""
    body = bytes([0]) + struct.pack('<HH', 30 << 8, 1) + b''.join(tags) + _tag(0, b'')
    return b'GFX' + bytes([8]) + struct.pack('<I', 8 + len(body)) + body


def _external_image(char, name):
    return _tag(1001, struct.pack('<HHHH', char, 0, 64, 64) + bytes([len(name)]) + name.encode() + bytes([len(name)]) + name.encode())


def _edit_text(text):
    # id, bounds (zero rect), flags with HasText (0x80 of the first byte), then the text
    return _tag(37, struct.pack('<H', 7) + bytes([0]) + bytes([0x80, 0x00]) + text.encode() + b'\0')


def test_imports_pictures_and_words():
    data = _movie([_tag(71, b'gfxfontlib.swf\0\x01\x00' + struct.pack('<H', 0)),
                   _tag(57, b'..\\Flash\\protocontrols.swf\0' + struct.pack('<H', 0)),
                   _external_image(3, 'protomainmenu__I3.dds'),
                   _edit_text('$MAIN_MENU')])
    assert launcher_gfx.imports(data) == ['gfxfontlib.gfx', 'protocontrols.gfx']
    assert launcher_gfx.images(data) == ['protomainmenu__I3.dds']
    assert launcher_gfx.text_keys(data) == {'$MAIN_MENU'}


def _gnf(width, height, blocks):
    """A DXT1 GNF texture, thin-tiled, padded to whole tiles: {tile index: block bytes}."""
    words = [0, 35 << 20, (width - 1) | (height - 1) << 14, 13 << 20, 0, 0, 0, 0]
    head = b'GNF ' + struct.pack('<I', 48 - 8) + bytes(8) + struct.pack('<8I', *words)
    bw, bh = (width + 3) // 4, (height + 3) // 4
    pw, ph = (bw + 7) // 8 * 8, (bh + 7) // 8 * 8
    data = bytearray(pw * ph * 8)
    for i, block in blocks.items():
        data[i * 8:i * 8 + 8] = block
    return head + bytes(data)


def test_decode_small_and_padded():
    red = struct.pack('<HHI', 0xF800, 0, 0)
    green = struct.pack('<HHI', 0x07E0, 0, 0)
    # A 4 x 8 picture in a tile of 8 x 8 blocks, stored upside down: its top is the tile's last row
    # of blocks (y 7: index 42), its bottom the row above (y 6: index 40).
    image = launcher_gfx.decode(_gnf(4, 8, {42: red, 40: green}))
    assert image.size == (4, 8)
    assert image.getpixel((1, 1))[:3] == (255, 0, 0)
    assert image.getpixel((2, 6))[:3] == (0, 255, 0)
    with pytest.raises(ValueError):
        launcher_gfx.decode(b'DDS ' + bytes(60))


def _game(tmp_path, root=None, alpha=False):
    game = tmp_path / 'game'
    hud = game / 'p1' / 'art' / 'hud'
    hud.mkdir(parents=True)
    (hud / 'protomainmenu.gfx').write_bytes(_movie([_tag(57, b'stdoverlay.swf\0' + struct.pack('<H', 0)),
                                                     _external_image(3, 'protomainmenu__I3.dds')]))
    (hud / 'stdoverlay.gfx').write_bytes(_movie([]))
    (hud / 'fonts_latin.gfx').write_bytes(_movie([]))
    roots = []
    if root:
        mine = tmp_path / 'menu'
        (mine / 'p1' / 'art' / 'hud').mkdir(parents=True)
        (mine / 'p1' / 'art' / 'hud' / 'protomainmenu.gfx').write_bytes(_movie([_tag(1, b'')]))
        (mine / 'menu.json').write_text(json.dumps({'alpha': alpha}))
        roots = [mine]
    return game, roots


def test_generate_the_port_menus_first(tmp_path):
    game, roots = _game(tmp_path, root=True, alpha=True)
    out = tmp_path / 'out'
    made = launcher_gfx.generate(game, out, roots, log=lambda m: None)
    assert made['movies'] == {'protomainmenu.gfx': 'port', 'fonts_latin.gfx': 'game'}
    assert made['alpha'] is True
    # the port's movie, uncompressed as it is, imports nothing: the game's overlay is not needed
    assert (out / 'protomainmenu.gfx').read_bytes() == (roots[0] / 'p1' / 'art' / 'hud' / 'protomainmenu.gfx').read_bytes()
    assert json.loads((out / 'index.json').read_text())['key'] == made['key']
    assert json.loads((out / 'texts.json').read_text()) == {}


def test_generate_the_game_alone(tmp_path):
    game, _ = _game(tmp_path)
    out = tmp_path / 'out'
    made = launcher_gfx.generate(game, out, (), log=lambda m: None)
    assert set(made['movies']) == {'protomainmenu.gfx', 'stdoverlay.gfx', 'fonts_latin.gfx'}
    assert set(made['movies'].values()) == {'game'}
    assert made['alpha'] is False
    assert 'protomainmenu__I3.dds' in made['missing']  # no front end packages here
    # made once: the same files, the same key, nothing made again
    (out / 'stdoverlay.gfx').unlink()
    assert launcher_gfx.generate(game, out, (), log=lambda m: None)['key'] == made['key']
    assert not (out / 'stdoverlay.gfx').exists()


def test_no_game_files(tmp_path):
    made = launcher_gfx.generate(tmp_path, tmp_path / 'out', (), log=lambda m: None)
    assert made['movies'] == {} and 'protomainmenu.gfx' in made['missing']


def test_the_player(tmp_path):
    compiler = shutil.which('clang++') or shutil.which('g++')
    if not compiler:
        pytest.skip('no C++ compiler')
    exe = tmp_path / 'test_gfx'
    subprocess.run([compiler, '-std=c++17', '-O1', '-Wall', '-Wextra', '-Werror', f'-I{ROOT}', str(ROOT / 'tests' / 'test_gfx.cpp'),
                    str(ROOT / 'launcher' / 'native' / 'gfx.cpp'), '-o', str(exe)], check=True)
    result = subprocess.run([str(exe)], stdout=subprocess.PIPE, text=True)
    assert result.returncode == 0, result.stdout
    assert 'gfx: ok' in result.stdout


def test_the_window_plays_it():
    native = ROOT / 'launcher' / 'native'
    cmake = (native / 'CMakeLists.txt').read_text()
    assert 'gfx.cpp gfx_menu.cpp' in cmake and 'Threads::Threads' in cmake
    proto = (native / 'proto.cpp').read_text()
    assert 'main_menu_movie(items, open)' in proto and '"gameMenu"' in proto
    web = (ROOT / 'launcher' / 'prototype_web.py').read_text()
    assert "launcher_gfx.generate(game, self.art_dir / 'gfx'" in web
