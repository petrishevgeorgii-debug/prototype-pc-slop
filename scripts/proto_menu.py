#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""PROTOTYPE: the port's settings in the game's own Options > Video and Options > Controller
screens, made from the player's own game files.

The game's menus are Scaleform movies (p1/art/hud/*.gfx, SWF with ActionScript 2). The Video
screen (protovideooption.gfx, and protopausevideo.gfx in the pause menu) still holds the PC
version's rows (resolution, anti-aliasing, V-Sync...) behind `_global.PLATFORM == RAD_WIN32`, so
the PS4 shows only Brightness; the Controller screen (protocontrolleroption.gfx,
protopausecontroller.gfx) ends with the PS3's Rumble row and the PC's rows (mouse sensitivity,
keyboard...), which the PS4 skips too. Here:

  * the screens' code after Brightness (Video) or Target toggle (Controller) is replaced: it asks
    the port for its rows of that page (commonregisters.DoCallBack, the game's own way to call
    native code) and adds one game toggle per row. The port answers those calls itself
    (game/p1/options_menu.cpp, rows in gpu/shim/port_game_menu.cpp); without it the loop adds
    nothing and the screen is the PS4's.
  * protooptionsoverlay.gfx gets the toggles those rows use (tglPort0...), copies of the screens'
    own toggles placed in its VideoOptionsOverlay and ControllerOptionsOverlay.

  * a Display screen for the port's third page (resolution, frame rate...): see "the Display
    screen" below.

The results go to <out>/p1/art/hud/, or for dumps that keep p1 in archives (art.rcf, ...) a patch
per archive, <out>/p1/<archive>.patch (THEORDER_FILE_OVERRIDES, src/runtime_file.c): the same
movies, found by what they hold. The game folder is only read, and nothing written here is part
of a release.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
import zlib

HUD = Path('p1') / 'art' / 'hud'
OVERLAY = 'protooptionsoverlay.gfx'
ROWS = 12          # toggles placed for the port's rows (the port uses as many as it has rows)
VERSION = 77        # of this script's output (part of the cache key)


class Page:
    """A screen the port adds rows to: `page` is the port's page number (port_Count(page)...)."""

    def __init__(self, page, name, screens, after, options, overlay, removed, sprite, toggle):
        self.page, self.name, self.screens = page, name, screens
        self.after = after          # the game database name of the row the port's rows follow
        self.options = options      # the screen's array of rows
        self.overlay = overlay      # the screen's variable for its overlay sprite
        self.removed = removed      # names the replaced (non-PS4) rows must hold
        self.sprite, self.toggle = sprite, toggle  # the overlay sprite and the toggle copied


PAGES = (
    Page(0, 'Video', ('protovideooption.gfx', 'protopausevideo.gfx'), 'SettingVideoGammaCorrection',
         'mVideoOptions', 'mcVideoOverlay', ('SettingVideoVSyncEnabled', 'SettingVideoGraphicQuality'),
         'VideoOptionsOverlay', 'tglResolution'),
    Page(1, 'Controller', ('protocontrolleroption.gfx', 'protopausecontroller.gfx'),
         'Proto_Profile_TargetToggleEnabled', 'mControllerOptions', 'mcControllerOverlay',
         ('Proto_Profile_GamepadRumbleEnabled', 'SettingsMouseSensitivity'),
         'ControllerOptionsOverlay', 'tglInvertX'),
)
SCREENS = tuple(screen for page in PAGES for screen in page.screens)


# ---- SWF structure

def tags(data, pos, end):
    """[(code, header start, body start, body end)] of the tags in data[pos:end]."""
    out = []
    while pos < end:
        code_len = struct.unpack_from('<H', data, pos)[0]
        code, length = code_len >> 6, code_len & 0x3f
        body = pos + 2
        if length == 0x3f:
            length = struct.unpack_from('<I', data, body)[0]
            body += 4
        out.append((code, pos, body, body + length))
        pos = body + length
        if code == 0:
            break
    return out


def tag(code, body):
    """A tag with its long header (any length)."""
    return struct.pack('<HI', (code << 6) | 0x3f, len(body)) + body


def movie_start(data):
    """Offset of the first tag (after the header, frame rect, rate and count)."""
    if data[:3] not in (b'GFX', b'FWS'):
        raise ValueError('not an uncompressed GFX/SWF movie')
    nbits = data[8] >> 3
    return 8 + (5 + 4 * nbits + 7) // 8 + 4


def with_length(data):
    return data[:4] + struct.pack('<I', len(data)) + data[8:]


# ---- ActionScript 2 bytecode

class Reg(int):
    """A register in a Push."""


UNDEF = type('Undefined', (), {'__repr__': lambda self: 'undefined'})()


def actions(code, pos, end, pool):
    """[(offset, op, body offset, body length, values)] (values: Push's, ConstantPool's)."""
    out = []
    while pos < end:
        op = code[pos]
        if op == 0:
            out.append((pos, 0, pos + 1, 0, None))
            pos += 1
            continue
        length = struct.unpack_from('<H', code, pos + 1)[0] if op >= 0x80 else 0
        body = pos + 3 if op >= 0x80 else pos + 1
        values = None
        if op == 0x88:
            n = struct.unpack_from('<H', code, body)[0]
            p, pool[:] = body + 2, []
            for _ in range(n):
                e = code.index(b'\0', p)
                pool.append(code[p:e].decode('utf-8', 'replace'))
                p = e + 1
            values = list(pool)
        elif op == 0x96:
            values, p = [], body
            while p < body + length:
                t = code[p]; p += 1
                if t == 0:
                    e = code.index(b'\0', p); values.append(code[p:e].decode('utf-8', 'replace')); p = e + 1
                elif t == 1:
                    values.append(struct.unpack_from('<f', code, p)[0]); p += 4
                elif t == 7:
                    values.append(struct.unpack_from('<i', code, p)[0]); p += 4
                elif t == 2:
                    values.append(None)
                elif t == 3:
                    values.append(UNDEF)
                elif t == 4:
                    values.append(Reg(code[p])); p += 1
                elif t == 5:
                    values.append(bool(code[p])); p += 1
                elif t == 6:  # a double: its two 32-bit halves swapped
                    values.append(struct.unpack('<d', code[p + 4:p + 8] + code[p:p + 4])[0]); p += 8
                elif t == 8:
                    i = code[p]; p += 1; values.append(pool[i] if i < len(pool) else None)
                elif t == 9:
                    i = struct.unpack_from('<H', code, p)[0]; p += 2; values.append(pool[i] if i < len(pool) else None)
                else:
                    raise ValueError(f'unknown Push type {t}')
        elif op in (0x9B, 0x8E):
            # A function: its body follows the definition; it is walked as part of the code.
            pass
        out.append((pos, op, body, length, values))
        pos = body + length
    return out


class Asm:
    """A tiny ActionScript 2 assembler: Push, plain actions, Jump/If to labels."""
    OPS = {'Pop': 0x17, 'GetVariable': 0x1C, 'SetVariable': 0x1D, 'Not': 0x12, 'Less2': 0x48,
           'Add2': 0x47, 'GetMember': 0x4E, 'SetMember': 0x4F, 'Increment': 0x50, 'CallMethod': 0x52,
           'NewObject': 0x40, 'InitObject': 0x43, 'DefineLocal': 0x3C, 'StrictEquals': 0x66,
           'Equals2': 0x49, 'Return': 0x3E, 'CallFunction': 0x3D, 'InitArray': 0x42,
           'Subtract': 0x0B, 'PushDuplicate': 0x4C}

    def __init__(self):
        self.parts, self.labels, self.fixups = [], {}, []

    def push(self, *values):
        body = b''
        for v in values:
            if isinstance(v, float) and v == int(v) and -2**31 <= v < 2**31:
                v = int(v)
            if isinstance(v, bool):
                body += b'\x05' + bytes([1 if v else 0])
            elif isinstance(v, Reg):
                body += b'\x04' + bytes([int(v)])
            elif v is UNDEF:
                body += b'\x03'
            elif isinstance(v, float):
                d = struct.pack('<d', v)
                body += b'\x06' + d[4:] + d[:4]
            elif isinstance(v, int):
                body += b'\x07' + struct.pack('<i', v)
            elif isinstance(v, str):
                body += b'\x00' + v.encode('utf-8') + b'\0'
            elif v is None:
                body += b'\x02'
            else:
                raise TypeError(v)
        self.parts.append(b'\x96' + struct.pack('<H', len(body)) + body)

    def op(self, *names):
        for name in names:
            self.parts.append(bytes([self.OPS[name]]))

    def label(self, name):
        self.labels[name] = sum(len(p) for p in self.parts)

    def function(self, body):
        """An anonymous function (DefineFunction, no parameters) of `body` (bytes), left on the stack."""
        record = b'\0' + struct.pack('<HH', 0, len(body))
        self.parts.append(b'\x9b' + struct.pack('<H', len(record)) + record + body)

    def branch(self, kind, name):
        self.fixups.append((len(self.parts), name))
        self.parts.append(bytes([0x99 if kind == 'Jump' else 0x9D]) + b'\x02\x00\x00\x00')

    def bytes(self):
        offsets, at = [], 0
        for p in self.parts:
            offsets.append(at)
            at += len(p)
        parts = list(self.parts)
        for index, name in self.fixups:
            after = offsets[index] + 5
            parts[index] = parts[index][:3] + struct.pack('<h', self.labels[name] - after)
        return b''.join(parts)

    # helpers
    def get(self, name):
        self.push(name); self.op('GetVariable')

    def callback(self, function, *args):
        """commonregisters.DoCallBack(function, args...): the value is left on the stack. args are
        variable names (str, pushed with GetVariable) or numbers."""
        for a in reversed(args):
            if isinstance(a, str):
                self.get(a)
            else:
                self.push(a)
        self.push(function, len(args) + 1, 'commonregisters'); self.op('GetVariable')
        self.push('DoCallBack'); self.op('CallMethod')


def port_rows(page):
    """The code that adds the port's rows of `page` to the screen's rows."""
    a = Asm()
    n = page.page
    # var __pn = commonregisters.DoCallBack("port_Count", page); var __pi = 0;
    a.push('__pn'); a.callback('port_Count', n); a.op('DefineLocal')
    a.push('__pi', 0); a.op('DefineLocal')
    a.label('row')
    a.get('__pi'); a.get('__pn'); a.op('Less2', 'Not'); a.branch('If', 'done')
    # var __pv = new Array(); var __pc = DoCallBack("port_Choices", page, __pi); var __pj = 0;
    a.push('__pv', 0, 'Array'); a.op('NewObject', 'DefineLocal')
    a.push('__pc'); a.callback('port_Choices', n, '__pi'); a.op('DefineLocal')
    a.push('__pj', 0); a.op('DefineLocal')
    a.label('choice')
    a.get('__pj'); a.get('__pc'); a.op('Less2', 'Not'); a.branch('If', 'choices_done')
    # __pv.push({mLabel: DoCallBack("port_Choice", page, __pi, __pj), mValue: __pj});
    a.push('mLabel'); a.callback('port_Choice', n, '__pi', '__pj')
    a.push('mValue'); a.get('__pj')
    a.push(2); a.op('InitObject')
    a.push(1); a.get('__pv'); a.push('push'); a.op('CallMethod', 'Pop')
    a.push('__pj'); a.get('__pj'); a.op('Increment', 'SetVariable')
    a.branch('Jump', 'choice')
    a.label('choices_done')
    # <options>.push(new optionscontainer(<overlay>["tglPort" + __pi], "PortSetting<page>_" + __pi,
    #     optionscontainer.DBTYPE_INT, DoCallBack("port_Label", page, __pi), __pv));
    a.get('__pv')
    a.callback('port_Label', n, '__pi')
    a.get('optionscontainer'); a.push('DBTYPE_INT'); a.op('GetMember')
    a.push(f'PortSetting{n}_'); a.get('__pi'); a.op('Add2')
    a.get(page.overlay); a.push('tglPort'); a.get('__pi'); a.op('Add2', 'GetMember')
    a.push(5, 'optionscontainer'); a.op('NewObject')
    a.push(1); a.get(page.options); a.push('push'); a.op('CallMethod', 'Pop')
    a.push('__pi'); a.get('__pi'); a.op('Increment', 'SetVariable')
    a.branch('Jump', 'row')
    a.label('done')
    return a.bytes()


def splice(code, acts, lo, hi, new):
    """code[lo:hi] replaced by `new` (lo == hi: inserted), with the branches and the function,
    With and Try sizes around it moved to match. A branch from outside into the replaced code
    (or to the insertion point) is an error."""
    delta = len(new) - (hi - lo)
    insert = lo == hi
    out = bytearray(code[:lo] + new + code[hi:])

    def at(offset):  # an offset in the old code -> in the new
        return offset if offset < hi else offset + delta

    for pos, op, body, length, _ in acts:
        if lo <= pos < hi:
            continue
        if op in (0x99, 0x9D):  # Jump, If
            after = pos + 5
            target = after + struct.unpack_from('<h', code, body)[0]
            if lo < target < hi or (insert and target == lo):
                raise ValueError('a branch into the replaced code')
            moved = at(target) - at(after)
            if not -0x8000 <= moved < 0x8000:
                raise ValueError('a branch too far')
            struct.pack_into('<h', out, at(body), moved)
        elif op in (0x9B, 0x8E, 0x94, 0x8F):  # DefineFunction(2), With, Try: sized blocks after them
            if op == 0x8F:  # flags, then the try, catch and finally sizes
                total = sum(struct.unpack_from('<HHH', code, body + 1))
                if body + length < hi and lo < body + length + total:
                    raise ValueError('a Try block around the replaced rows')
                continue
            field = body if op == 0x94 else body + length - 2
            start, size = body + length, struct.unpack_from('<H', code, field)[0]
            if start <= lo and hi <= start + size and (not insert or lo < start + size):
                if not 0 <= size + delta < 0x10000:
                    raise ValueError('a function too large')
                struct.pack_into('<H', out, at(field), size + delta)
            elif start < hi and lo < start + size:
                raise ValueError('a function across the replaced code')
    return bytes(out)


def patch_screen(data, page):
    """A Video or Controller screen: the rows after Brightness / Target toggle come from the port."""
    start = movie_start(data)
    for code, head, body, end in tags(data, start, len(data)):
        if code != 12:  # DoAction
            continue
        pool = []
        acts = actions(data, body, end, pool)
        anchor = next((i for i, a in enumerate(acts) if a[1] == 0x96 and a[4] and page.after in a[4]), None)
        if anchor is None:
            continue
        first = next(i for i in range(anchor, len(acts)) if acts[i][1] == 0x17) + 1   # after the row's Pop
        last = next((i for i in range(first, len(acts)) if acts[i][1] == 0x96 and acts[i][4] and acts[i][4][0] == 'mConfirmParams'), None)
        if last is None:
            raise ValueError(f'the end of the {page.name} rows was not found')
        names = [v for a in acts[first:last] if a[1] == 0x96 and a[4] for v in a[4]]
        if not all(name in names for name in page.removed):
            raise ValueError(f'the {page.name} screen\'s other rows are not where they were expected')
        lo, hi = acts[first][0] - body, acts[last][0] - body
        code_bytes = data[body:end]
        rel = [(pos - body, op, b - body, length, v) for pos, op, b, length, v in acts]
        code_bytes = splice(code_bytes, rel, lo, hi, port_rows(page))
        return with_length(data[:head] + tag(12, code_bytes) + data[end:])
    raise ValueError(f'the {page.name} screen\'s row {page.after} was not found')


def screen_page(data):
    """The page of a screen movie (by the rows it makes), or None."""
    for page in PAGES:
        if page.after.encode() in data and page.options.encode() in data:
            return page
    return None


def matrix(tx, ty):
    """A MATRIX record with a translation only."""
    nbits = max(int(v).bit_length() + 1 for v in (tx, ty, 1))
    bits = '0' + '0' + format(nbits, '05b') + format(tx & ((1 << nbits) - 1), f'0{nbits}b') + \
        format(ty & ((1 << nbits) - 1), f'0{nbits}b')
    bits += '0' * (-len(bits) % 8)
    return bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8))


def place(depth, character, name, tx, ty):
    return tag(26, bytes([0x26]) + struct.pack('<HH', depth, character) + matrix(tx, ty) + name.encode() + b'\0')


def patch_overlay(data):
    """protooptionsoverlay.gfx: toggles tglPort0... in each page's overlay sprite, below its list."""
    start = movie_start(data)
    top = tags(data, start, len(data))
    exported = {}
    for code, head, body, end in top:
        if code == 56:
            n = struct.unpack_from('<H', data, body)[0]
            p = body + 2
            for _ in range(n):
                cid = struct.unpack_from('<H', data, p)[0]
                e = data.index(b'\0', p + 2)
                exported[data[p + 2:e].decode('latin-1')] = cid
                p = e + 1
    for page in PAGES:
        if page.sprite not in exported:
            raise ValueError(f'{page.sprite} not found')
        data = patch_sprite(data, exported[page.sprite], page)
    return data


def patch_sprite(data, sprite, page):
    for code, head, body, end in tags(data, movie_start(data), len(data)):
        if code != 39 or struct.unpack_from('<H', data, body)[0] != sprite:
            continue
        inner = tags(data, body + 4, end)
        toggle = depth_list = None
        out = b''
        for c, h, b, e in inner:
            chunk = data[h:e]
            if c == 26:
                flags, depth = data[b], struct.unpack_from('<H', data, b + 1)[0]
                if flags & 0x02:
                    cid = struct.unpack_from('<H', data, b + 3)[0]
                    text = data[b:e]  # the instance name is the tag's last string
                    if page.toggle.encode() + b'\0' in text:
                        toggle = cid
                    if b'mcList\0' in text:
                        depth_list = depth
                        # The list goes above the new toggles: depth 200.
                        chunk = tag(26, data[b:b + 1] + struct.pack('<H', 200) + data[b + 3:e])
            if c == 1 and toggle is not None:  # before the frame is shown: the port's toggles
                for i in range(ROWS):
                    out += place(100 + i, toggle, f'tglPort{i}', 40, -1418 + 600 * i)
                toggle = None
            out += chunk
        if depth_list is None:
            raise ValueError(f'mcList not found in {page.sprite}')
        if b'tglPort0' not in out:
            raise ValueError(f'{page.toggle} not found in {page.sprite}')
        sprite_body = data[body:body + 4] + out
        return with_length(data[:head] + tag(39, sprite_body) + data[end:])
    raise ValueError(f'{page.sprite} sprite not found')


# ---- the Display screen

# The port's third page gets a screen of its own: "Display", a fourth category of the pause
# menu's options (Video, Audio, Controller: PROTO_PAUSE_GAME) and a fourth button of the main
# menu's Options (PROTO_GAMEOPTION). The game still registers both screens (the PC version's Game
# options) but has no movies for them (protopausegame.swf, protogameoption.swf), and a new file
# could not be added to the archives some dumps keep p1 in. So the movies are made from the
# Controller screens' own (their rows replaced by the port's) in place of two the PS4 game never
# shows, the developers' pause debug screen and menu (protodebug.gfx, protodevmenu.gfx), and
# protomain registers the two screens with those files. The other options screens get the
# category, the button and the way to it.
DISPLAY = Page(2, 'Display', (), 'Proto_Profile_TargetToggleEnabled', 'mControllerOptions', 'mcControllerOverlay',
               ('Proto_Profile_TargetToggleEnabled',), 'ControllerOptionsOverlay', 'tglInvertX')
PAUSE_SCREENS = ('protopausevideo.gfx', 'protopauseaudio.gfx', 'protopausecontroller.gfx')
MAIN_SCREENS = ('protovideooption.gfx', 'protoaudiooption.gfx', 'protocontrolleroption.gfx')
HUB = 'protooptions.gfx'
MAIN = 'protomain.gfx'
# The Display movies: (the file they replace, the Controller screen they are made from).
NEW_SCREENS = {'protopausegame': ('protodebug.gfx', 'protopausecontroller.gfx'),
               'protogameoption': ('protodevmenu.gfx', 'protocontrolleroption.gfx')}
DISPLAY_INPUTS = (*PAUSE_SCREENS, *MAIN_SCREENS, HUB, MAIN, 'protodebug.gfx', 'protodevmenu.gfx')
# Quit to the desktop: the PC version's Quit button of the main menu and Quit to desktop row of
# the pause menu's Quit screen, which the PS4 game hides (patched when found, each on its own).
QUIT_INPUTS = ('protomainmenu.gfx', 'protoquit.gfx')
CONTROLS = 'protocontrols.gfx'
# The trainer (game/p1/trainer.cpp): a screen of the pause menu with the port's page 3, made from
# the pause Controller screen like the Display screen, registered as the developers' pause debug
# screen (PROTO_PAUSE_DEBUG, which the PS4 game never opens) with the file of the promo code
# screen (protopromocode.gfx, which nothing opens either).
TRAINER = Page(3, 'Trainer', (), 'Proto_Profile_TargetToggleEnabled', 'mControllerOptions', 'mcControllerOverlay',
               ('Proto_Profile_TargetToggleEnabled',), 'ControllerOptionsOverlay', 'tglInvertX')
TRAINER_FILE = 'protopromocode.gfx'
TRAINER_SOURCE = 'protopausecontroller.gfx'
# The bundle's game menu (PROTOTYPE or PROTOTYPE 2, "press X to continue") before PROTOTYPE's own
# start: the first frame of the legal screen. The launcher starts either game itself, so the movie
# goes straight on to PROTOTYPE's legal text, as choosing PROTOTYPE there does.
LEGAL = 'protolegalscreen.gfx'
# The 2008 beta mod's HUD (scripts/proto_beta.py), when the launcher has it on.
BETA_HUD = 'protohud.gfx'
BETA_PAUSE = 'protoingamepause.gfx'   # the pause menu's list (proto_beta.patch_pause)
ALPHA_MAP = 'protomap.gfx'            # the pause's map (proto_alpha.patch_map)
ALPHA_SHOP = 'protopowerpurchase.gfx' # the pause's upgrades (proto_alpha.patch_shop)
ALPHA_EVENTS = 'protoevents.gfx'      # the pause's events and its statistics (proto_alpha.patch_rows)
ALPHA_STATISTICS = 'protostatistics.gfx'
ALPHA_SCREENS = (ALPHA_MAP, ALPHA_SHOP, ALPHA_EVENTS, ALPHA_STATISTICS)
BETA_MAIN = 'protomainmenu.gfx'       # the main menu's layout (proto_beta.patch_main_menu)


def main_pointer(data):
    """protomain.gfx: the PC version's mouse cursor (mMouseCursor) for the mouse in the menus:
    _global.gMouseCursor, which the menus' controls light up (its 'enable' frame) while the mouse
    is over them. game/p1/menu_mouse.cpp shows it and moves it with the mouse (SetVariable), from
    the screen on top of the screen manager's stack (read with GetVariable)."""
    return on_pc(data, lambda v: 'gMouseCursor' in v, 'the PC cursor')


def button_hit_boxes(data):
    """protocontrols.gfx: the menus' buttons (protoButton: the main menu's, Extras', the
    difficulty's...) only have their label to be pointed at, a text box twice as tall as a line,
    so it covers the top of the next button down, and the one above is on top: pointing at
    Options lit up Continue. The labels' boxes get the AutoSize flag: as tall as their text."""
    start = movie_start(data)
    top = tags(data, start, len(data))
    button = None
    for code, _, body, end in top:
        if code == 56:  # ExportAssets
            r, count = body + 2, struct.unpack_from('<H', data, body)[0]
            for _ in range(count):
                cid = struct.unpack_from('<H', data, r)[0]
                name_end = data.index(b'\0', r + 2)
                if data[r + 2:name_end] == b'protoButton':
                    button = cid
                r = name_end + 1
    if button is None:
        raise ValueError('no protoButton')

    sprites = {struct.unpack_from('<H', data, body)[0]: (body + 4, end) for code, _, body, end in top if code == 39}

    def placed(cid):
        """The characters a sprite places."""
        if cid not in sprites:
            return set()
        out = set()
        for code, _, body, _ in tags(data, *sprites[cid]):
            if code == 26 and data[body] & 0x02:  # PlaceObject2 with a character
                out.add(struct.unpack_from('<H', data, body + 3)[0])
            elif code == 70 and data[body] & 0x02:  # PlaceObject3
                flags2, r = data[body + 1], body + 4
                if flags2 & 0x08 or (flags2 & 0x10):  # a class name
                    r = data.index(b'\0', r) + 1
                out.add(struct.unpack_from('<H', data, r)[0])
        return out

    labels = {t for child in placed(button) for t in placed(child)}
    out = bytearray(data)
    done = 0
    for code, _, body, end in top:
        if code != 37 or struct.unpack_from('<H', data, body)[0] not in labels:
            continue
        nbits = data[body + 2] >> 3
        flags = body + 2 + (5 + 4 * nbits + 7) // 8
        out[flags + 1] |= 0x40  # AutoSize
        done += 1
    if not done:
        raise ValueError('no protoButton labels')
    return bytes(out)


def patch_main(data):
    """protomain.gfx: the Display screens' files are the debug screens' (see above)."""
    for screen, (target, _) in NEW_SCREENS.items():
        old, new = f'{screen}.swf', target.replace('.gfx', '.swf')
        data = replace_push(data, lambda a, old=old: is_push(a, old),
                            lambda v, old=old, new=new: [new if x == old else x for x in v], f'the {old} screen')
    return data


# What identifies each movie (in an archive, names are only hashes): strings it holds.
MARKERS = {
    'protovideooption.gfx': (b'SettingVideoGammaCorrection', b'mLocalButtonStrings'),
    'protopausevideo.gfx': (b'SettingVideoGammaCorrection', b'mCategoryNames'),
    'protocontrolleroption.gfx': (b'Proto_Profile_TargetToggleEnabled', b'mLocalButtonStrings'),
    'protopausecontroller.gfx': (b'Proto_Profile_TargetToggleEnabled', b'mCategoryNames'),
    'protoaudiooption.gfx': (b'AudioOptionSelection', b'mLocalButtonStrings'),
    'protopauseaudio.gfx': (b'PauseAudioOptionSelection', b'mCategoryNames'),
    'protooptions.gfx': (b'GotoGame', b'GotoController', b'mWidgets'),
    'protomain.gfx': (b'protopausegame.swf', b'protogameoption.swf', b'RegisterScreen'),
    'protodebug.gfx': (b'MakeAlexInvulnerable', b'ActivatePowerList'),
    'protodevmenu.gfx': (b'GotoMissionSelect', b'SELECT MISSION'),
    'protomainmenu.gfx': (b'mcBtnQuit', b'GotoQuit', b'mcBtnSwitchProfile'),
    'protoquit.gfx': (b'QuitToDesktop', b'DetermineQuitOptions'),
    LEGAL: (b'InitializeLauncher', b'LauncherContinue', b'fe_LaunchP2'),
    BETA_HUD: (b'SetAwarenessWatched', b'minimapHUD', b'mWatchedStateLabels'),
    BETA_PAUSE: (b'woi_GetIsWebInterfaceAvailable', b'fe_GetIsUpgradesStoreAvailable', b'mc_inPauseTransition'),
    ALPHA_MAP: (b'mcInfectedLayer', b'mcMilitaryLayer', b'AddZoneMarkersToPauseMap'),
    ALPHA_SHOP: (b'protoupgradeentry2', b'mcUpgradeList', b'mcCategoryList'),
    ALPHA_EVENTS: (b'evententry', b'mcEventList', b'mcMarkedEventIcon'),
    ALPHA_STATISTICS: (b'statentry', b'mcStatList', b'txtStatName'),
    CONTROLS: (b'StdTypeWriter', b'protoPlainListButton', b'UpdateTypeWriter'),
    TRAINER_FILE: (b'$PROMOCODE', b'CODE_LENGTH', b'mcEntry'),
    OVERLAY: (b'VideoOptionsOverlay', b'ControllerOptionsOverlay', b'tglResolution'),
}


def identify(movie):
    """The name of a movie this script patches, or None."""
    found = [name for name, marks in MARKERS.items() if all(m in movie for m in marks)]
    if len(found) == 1 and found[0] == OVERLAY:
        try:
            patch_overlay(movie)
        except ValueError:
            return None  # a screen importing the overlay
    return found[0] if len(found) == 1 else None


def patch_all(movies, label, trainer=None, beta_hud=False, alpha_hud=False, beta_font=False, mods=None):
    """{name: patched movie} from {name: movie}: the Video and Controller rows, the overlay's
    toggles and, with `label` and every movie it needs, the Display screen."""
    out = {}
    for name in (*SCREENS, OVERLAY):
        movie = movies[name]
        out[name] = patch_overlay(movie) if name == OVERLAY else patch_screen(movie, screen_page(movie))
    if label:
        for name in PAUSE_SCREENS:
            out[name] = pause_categories(out.get(name) or movies[name], label)
        for name in MAIN_SCREENS:
            out[name] = main_buttons(out.get(name) or movies[name], label)
        out[HUB] = patch_hub(movies[HUB], label)
        out[MAIN] = patch_main(movies[MAIN])
        for screen, (target, source) in NEW_SCREENS.items():
            out[target] = display_screen(movies[source], screen == 'protopausegame', label)
    if MAIN in movies:
        try:
            out[MAIN] = main_pointer(out.get(MAIN) or movies[MAIN])
            out['.cursor'] = b'1'
        except (ValueError, StopIteration, IndexError):
            pass  # another build of protomain: no mouse cursor
    if MAIN in out and TRAINER_SOURCE in movies and TRAINER_FILE in movies and trainer:
        try:
            screen = trainer_screen(movies[TRAINER_SOURCE], trainer)
            out[MAIN] = main_trainer(out[MAIN])
            out[TRAINER_FILE] = screen
            out['.trainer'] = b'1'
        except (ValueError, StopIteration, IndexError):
            pass  # another build: no trainer
    if CONTROLS in movies:
        try:
            out[CONTROLS] = button_hit_boxes(movies[CONTROLS])
        except (ValueError, struct.error, IndexError):
            pass  # another build: the buttons stay as they are
    if alpha_hud and BETA_HUD in movies:      # the alpha mod's HUD (it takes the HUD from the 2008 mod's)
        try:
            import proto_alpha
            made = proto_alpha.alpha_hud(movies[BETA_HUD])
            if made:     # all of it or none: the map's zoom goes with it (made_alpha)
                out[BETA_HUD] = made
        except (ValueError, StopIteration, IndexError, KeyError, struct.error):
            pass  # another build of the HUD: it stays as it is
    elif beta_hud and BETA_HUD in movies:
        try:
            import proto_beta
            out[BETA_HUD] = proto_beta.patch_hud(movies[BETA_HUD])
            if proto_beta.has_minimap(out[BETA_HUD]):
                out['.minimap'] = b'1'      # the map's zoom goes with the 2008 minimap (minimap_zoom)
        except (ValueError, StopIteration, IndexError, KeyError, struct.error):
            pass  # another build of the HUD: it stays as it is
    if beta_hud and BETA_PAUSE in movies:
        try:
            import proto_beta
            out[BETA_PAUSE] = proto_beta.patch_pause(movies[BETA_PAUSE], heavy_font=beta_font)
            if out[BETA_PAUSE] != movies[BETA_PAUSE]:
                out['.pause'] = b'1'
        except (ValueError, StopIteration, IndexError, struct.error):
            pass  # another build of the pause menu: it stays as it is
    if beta_hud and BETA_MAIN in movies:
        try:
            import proto_beta
            out[BETA_MAIN] = proto_beta.patch_main_menu(out.get(BETA_MAIN) or movies[BETA_MAIN])
        except (ValueError, StopIteration, IndexError, KeyError, struct.error):
            pass  # another build of the main menu: it keeps its layout
    if alpha_hud and not beta_hud and BETA_MAIN in movies:      # the alpha mod's main menu: the logo, the list on a plate
        try:
            import proto_alpha
            out[BETA_MAIN] = proto_alpha.patch_main_menu(out.get(BETA_MAIN) or movies[BETA_MAIN], movies.get(ALPHA_MAP))
        except (ValueError, StopIteration, IndexError, KeyError, struct.error):
            pass  # another build of the main menu: it keeps its layout
    if alpha_hud and not beta_hud:      # ... its pause list, in the HUD's hand
        import proto_alpha
        if BETA_PAUSE in movies:
            try:
                made = proto_alpha.patch_pause(movies[BETA_PAUSE])
                if made != movies[BETA_PAUSE]:
                    out[BETA_PAUSE] = made
            except (ValueError, StopIteration, IndexError, KeyError, struct.error):
                pass  # another build of the pause menu: it stays as it is
        for name in ALPHA_SCREENS:          # ... its map, its upgrades, its events and statistics
            if name in movies:
                made = proto_alpha.patch_screen(name, movies[name])
                if made != movies[name]:
                    out[name] = made
    if beta_hud:  # every menu's chosen control in the mod's red (the HUD is not a menu: no film there)
        import proto_beta
        for name, movie in movies.items():
            if name == BETA_HUD:
                continue
            for mark in (proto_beta.patch_highlight, proto_beta.patch_selection):
                try:
                    current = out.get(name) or movie
                    marked = mark(current)
                    if marked != current:
                        out[name] = marked
                except (ValueError, StopIteration, IndexError, KeyError, struct.error):
                    pass  # another build of the control: it stays as it is
    if LEGAL in movies:
        try:
            out[LEGAL] = skip_bundle_menu(out.get(LEGAL) or movies[LEGAL])
        except (ValueError, StopIteration, IndexError):
            pass  # another build of the screen: the bundle menu stays
    for name in QUIT_INPUTS:
        if name in movies:
            try:
                out[name] = (main_menu_quit if name == 'protomainmenu.gfx' else pause_quit)(out.get(name) or movies[name])
            except (ValueError, StopIteration, IndexError):
                pass  # another build of the screen: it stays as it is
    # The main menu's Mods (the launcher's mods in the game's menu): with the trainer's screen,
    # which shows them, and the Quit button it takes the place of.
    if '.trainer' in out and 'protomainmenu.gfx' in out and mods:
        try:
            out['protomainmenu.gfx'] = main_mods(out['protomainmenu.gfx'], mods)
            out['.mods'] = b'1'
        except (ValueError, StopIteration, IndexError):
            pass  # another build of the main menu: no Mods button
    return out


def on_pc(data, follows, what, within=4):
    """The movie with one `if (_global.PLATFORM == _global.RAD_WIN32)` made always true: the
    first one whose next `within` actions have a Push whose values `follows` takes."""
    def locate(acts):
        for i in range(4, len(acts) - 3):
            if acts[i][1] != 0x49 or acts[i + 1][1] != 0x12 or acts[i + 2][1] != 0x9D:
                continue
            before = [v for a in acts[max(0, i - 6):i] if a[1] == 0x96 and a[4] for v in a[4]]
            if 'PLATFORM' in before and 'RAD_WIN32' in before and \
                    any(a[1] == 0x96 and a[4] and follows(a[4]) for a in acts[i + 3:i + 3 + within]):
                lo, hi = whole(acts[i + 2])
                return lo, hi, bytes([0x17])  # Pop the condition instead of branching on it
        return None
    return edit_code(data, locate, what)


def main_menu_quit(data):
    """protomainmenu.gfx: the PC version's Quit button (fe_ExitGame, game/p1/options_menu.cpp)
    after Extras, named Quit game, asking "Quit to desktop?"."""
    quit_button = lambda v: 'mcBtnQuit' in v or 'GotoQuit' in v
    for what in ('the Quit button', 'the Quit button\'s label', 'the Quit button\'s action'):
        data = on_pc(data, quit_button, what)
    data = replace_push(data, lambda a: is_push(a, exact=['$QUIT', 1, 'mcBtnQuit']),
                        lambda v: ['$QUIT_GAME', 1, 'mcBtnQuit'], 'the Quit button\'s label')
    # The PC text $QUITTODESKTOP is not in the PS4's text bible; $QUITDESKTOP (the pause menu's) is.
    return replace_push(data, lambda a: is_push(a, '$QUITTODESKTOP'),
                        lambda v: ['$QUITDESKTOP' if x == '$QUITTODESKTOP' else x for x in v], 'the Quit question')


def skip_bundle_menu(data):
    """protolegalscreen.gfx: the first frame ends with InitializeLauncher() and stop(), the bundle's
    game menu, which a choice of PROTOTYPE leaves by LauncherContinue() (to the START frame, the
    legal text). Here LauncherContinue() follows InitializeLauncher() at once, and the timeline plays."""
    def locate(acts):
        for i, a in enumerate(acts[:-3]):
            if (is_push(a, exact=[0, 'InitializeLauncher']) and acts[i + 1][1] == 0x3D and acts[i + 2][1] == 0x17
                    and acts[i + 3][1] == 0x07):
                asm = Asm()
                for function in ('InitializeLauncher', 'LauncherContinue'):
                    asm.push(0, function)
                    asm.op('CallFunction', 'Pop')
                return a[0], whole(acts[i + 3])[1], asm.bytes()
        return None
    return edit_code(data, locate, 'the bundle menu')


def pause_quit(data):
    """protoquit.gfx (pause menu > Quit): Quit to desktop after Quit to main menu."""
    return on_pc(data, lambda v: '$QUITDESKTOP' in v, 'the Quit to desktop row', within=16)


def trainer_label(language):
    return 'ТРЕЙНЕР' if str(language) == '8' else 'TRAINER'


def trainer_screen(data, label):
    """The trainer's screen from the pause Controller screen's movie: its rows are the port's page
    3, its one category the trainer (no Video, Audio, Controller tabs to switch to)."""
    def rows(acts):
        for i, a in enumerate(acts):
            if is_push(a, exact=['mControllerOptions', 0, 'Array']) and acts[i + 1][1] == 0x40 \
                    and acts[i + 2][1] in (0x3C, 0x1D):
                lo = whole(acts[i + 2])[1]
                last = next(k for k in range(i, len(acts)) if acts[k][1] == 0x96 and acts[k][4]
                            and acts[k][4][0] == 'mConfirmParams')
                return lo, acts[last][0], port_rows(TRAINER)
        return None
    data = edit_code(data, rows, 'the Controller rows')
    rename = {'protopausecontroller': 'protopausetrainer', '$PAUSE_CONTROLLER': label,
              'PauseControllerOptionSelection': 'PauseTrainerOptionSelection'}
    data = replace_push(data, lambda a: is_push(a, 'protopausecontroller', 'InitializeOptions'),
                        lambda v: [rename.get(x, x) if isinstance(x, str) else x for x in v], 'the screen\'s name')
    data = replace_push(data, lambda a: is_push(a, 'PauseControllerOptionSelection'),
                        lambda v: [rename.get(x, x) if isinstance(x, str) else x for x in v], 'the selection\'s name')
    # Its one category's name is the port's (port_Title): the trainer's, or the mods' when the main
    # menu's Mods button opened the screen (main_mods); the trainer's label without the port.
    def categories(acts):
        for a in acts:
            if is_push(a, 'mCategoryNames', '$PAUSE_CONTROLLER', '$AUDIO', '$VIDEO'):
                asm = Asm()
                asm.push('mCategoryNames')
                asm.callback('port_Title', 3)       # the title, else (no port) the label
                asm.op('PushDuplicate')
                asm.branch('If', 'named')
                asm.op('Pop')
                asm.push(label)
                asm.label('named')
                asm.push(1)
                lo, hi = whole(a)
                return lo, hi, asm.bytes()
        return None
    data = edit_code(data, categories, 'the categories')
    try:
        data = replace_push(data, lambda a: is_push(a, exact=['mGamepadAvailable', True]),
                            lambda v: ['mGamepadAvailable', False], 'the gamepad button')
    except ValueError:
        pass

    def index(params):  # if (screenName === "protopausetrainer") return 0;
        a = Asm()
        a.push(params.get('screenName', Reg(1)), 'protopausetrainer'); a.op('StrictEquals', 'Not')
        a.branch('If', 'skip'); a.push(0); a.op('Return'); a.label('skip')
        return a.bytes()
    data = insert_at_function(data, 'GetCategoryIndexFromScreenName', index)

    def stay(params):  # one category: nothing to switch to
        a = Asm()
        a.push(UNDEF); a.op('Return')
        return a.bytes()
    data = insert_at_function(data, 'OnCategoryChange', stay)

    # Its rows act as they change (OnChange writes them: db_SetInt, the port's). Leaving it never
    # asks to save, and nothing saves the profile: action() at once in PromptLeaveScreen, and
    # SaveSettings (the Apply hint's) only goes on with what was next.
    def leave(params):  # action(); return;
        a = Asm()
        a.push('mMaybeDirty', False); a.op('SetVariable')
        reg = params.get('action')
        a.push(0)
        if reg is not None and int(reg):
            a.push(reg)
        else:
            a.get('action')
        a.push(UNDEF); a.op('CallMethod', 'Pop')
        a.push(UNDEF); a.op('Return')
        return a.bytes()
    data = insert_at_function(data, 'PromptLeaveScreen', leave)

    def no_save(params):  # mMaybeDirty = false; if (mNextAction) mNextAction(); return;
        a = Asm()
        a.push('mMaybeDirty', False); a.op('SetVariable')
        a.get('mNextAction'); a.op('Not'); a.branch('If', 'done')
        a.push(0); a.get('mNextAction'); a.push(UNDEF); a.op('CallMethod', 'Pop')
        a.label('done')
        a.push(UNDEF); a.op('Return')
        return a.bytes()
    return insert_at_function(data, 'SaveSettings', no_save)


def main_trainer(data):
    """protomain.gfx: PROTO_PAUSE_DEBUG is the trainer's screen (its file protopromocode.swf), and
    _root.PortTrainerPush / PortTrainerSwitch / PortTrainerBack (Invoked by game/p1/trainer.cpp)
    open it over the pause menu, in place of another pause screen, or leave it."""
    data = replace_push(data, lambda a: is_push(a, 'protodebug.swf', 'PROTO_PAUSE_DEBUG'),
                        lambda v: ['protopromocode.swf' if x == 'protodebug.swf' else x for x in v],
                        'the pause debug screen')
    # The main menu's developer menu (PROTO_DEVMENU, its Mods button: main_mods) opens the same
    # screen, which then shows the port's mods (game/p1/options_menu.cpp).
    data = replace_push(data, lambda a: is_push(a, 'protodevmenu.swf', 'PROTO_DEVMENU'),
                        lambda v: ['protopromocode.swf' if x == 'protodevmenu.swf' else x for x in v],
                        'the developer menu screen')

    def call(method, screen=True):  # _global.managers.screen.<method>(_global.PROTO_PAUSE_DEBUG)
        body = Asm()
        if screen:
            body.get('_global'); body.push('PROTO_PAUSE_DEBUG'); body.op('GetMember'); body.push(1)
        else:
            body.push(0)
        body.get('_global'); body.push('managers'); body.op('GetMember'); body.push('screen'); body.op('GetMember')
        body.push(method); body.op('CallMethod', 'Pop')
        return body.bytes()

    def define(acts):
        for i, a in enumerate(acts):
            if is_push(a, exact=['gMouseCursor', 'mMouseCursor']):
                j = next(k for k in range(i, len(acts)) if acts[k][1] == 0x4F)
                at = whole(acts[j])[1]
                code = Asm()
                for name, method, screen in (('PortTrainerPush', 'PushScreen', True),
                                             ('PortTrainerSwitch', 'SwitchScreen', True),
                                             ('PortTrainerBack', 'PopScreen', False)):
                    code.push(name); code.function(call(method, screen)); code.op('SetVariable')
                return at, at, code.bytes()
        return None
    return edit_code(data, define, 'the trainer\'s functions')


def mods_label(language):
    return 'МОДЫ' if str(language) == '8' else 'MODS'


def main_mods(data, label):
    """protomainmenu.gfx (after main_menu_quit): the developers' button (mcBtnDev, shown only in
    the game's development builds) is the port's Mods, which opens the trainer's screen with the
    port's mods in it (port_OpenMods first: game/p1/options_menu.cpp, gpu/shim/port_mods.cpp).
    Prototype.exe goes straight into the game: its main menu is the launcher. The developers'
    button is the last of the list, under Quit: the two swap their parts, so Mods comes before
    Quit (the Quit button's place, its label and what it does are the Mods'; the last place is
    Quit's). Found by what the code holds, as every patch here: another build of the movie gets no
    Mods (ValueError)."""
    # The game's development builds only (_global.BUILD < _global.RAD_FINAL): here every build.
    done = 0
    while True:
        def locate(acts):
            for i in range(2, len(acts) - 1):
                if acts[i][1] != 0x48 or acts[i + 1][1] != 0x12:   # Less2, Not
                    continue
                before = [v for b in acts[max(0, i - 4):i] if b[1] == 0x96 and b[4] for v in b[4]]
                if 'BUILD' in before and 'RAD_FINAL' in before:
                    a = Asm()
                    a.op('Pop')
                    a.push(False)                   # not the final build
                    lo, hi = whole(acts[i + 1])
                    return lo, hi, a.bytes()
            return None
        try:
            data = edit_code(data, locate, 'the developers\' button')
        except ValueError:
            break
        done += 1
    if done < 2:
        raise ValueError('the developers\' button\'s checks are not where they were expected')

    def opening(params):  # commonregisters.DoCallBack("port_OpenMods");
        a = Asm()
        a.callback('port_OpenMods')
        a.op('Pop')
        return a.bytes()
    data = insert_at_function(data, 'GotoDevMenu', opening)
    data = replace_push(data, lambda a: is_push(a, exact=['$QUIT_GAME', 1, 'mcBtnQuit']),
                        lambda v: [label, 1, 'mcBtnQuit'], 'the Quit button\'s label')
    data = replace_push(data, lambda a: is_push(a, exact=['DEV MENU', 1, 'mcBtnDev']),
                        lambda v: ['$QUIT_GAME', 1, 'mcBtnDev'], 'the developers\' button\'s label')

    # What the two buttons do: their functions' names swapped (every call of one is the other's).
    def rename(old, new):
        def locate(acts):
            for a in acts:
                if a[1] == 0x8E:
                    end = data.index(b'\0', a[2])
                    if data[a[2]:end] == old.encode():
                        rest = data[end + 1:a[2] + a[3]]
                        body = new.encode() + b'\0' + rest
                        return a[0], a[2] + a[3], bytes([0x8E]) + struct.pack('<H', len(body)) + body
            return None
        return locate
    data = edit_code(data, rename('GotoQuit', '__PortQuit'), 'GotoQuit')
    data = edit_code(data, rename('GotoDevMenu', 'GotoQuit'), 'GotoDevMenu')
    return edit_code(data, rename('__PortQuit', 'GotoDevMenu'), 'GotoQuit')


def display_label(language):
    return 'ДИСПЛЕЙ' if str(language) == '8' else 'DISPLAY'


def edit_code(data, locate, what):
    """The movie with one change to the code of one of its DoAction tags: locate(acts) gives
    (lo, hi, new bytes) in the movie's offsets, or None for another tag."""
    for code, head, body, end in tags(data, movie_start(data), len(data)):
        if code != 12:
            continue
        acts = actions(data, body, end, [])
        found = locate(acts)
        if not found:
            continue
        lo, hi, new = found
        rel = [(pos - body, op, b - body, length, v) for pos, op, b, length, v in acts]
        code_bytes = splice(data[body:end], rel, lo - body, hi - body, new)
        return with_length(data[:head] + tag(12, code_bytes) + data[end:])
    raise ValueError(f'{what} not found')


def is_push(a, *strings, exact=None):
    if a[1] != 0x96 or not a[4]:
        return False
    if exact is not None:
        return list(a[4]) == list(exact)
    return all(s in a[4] for s in strings)


def push_bytes(*values):
    asm = Asm()
    asm.push(*values)
    return asm.bytes()


def whole(a):
    """(start, end) of an action."""
    return a[0], a[2] + a[3]


def function_body(acts, data, name):
    """(body start, {parameter: register}) of DefineFunction2 `name`, or None."""
    for a in acts:
        if a[1] != 0x8E:
            continue
        p = a[2]
        e = data.index(b'\0', p)
        if data[p:e].decode('latin-1') != name:
            continue
        p = e + 1
        n = struct.unpack_from('<H', data, p)[0]
        p += 5
        params = {}
        for _ in range(n):
            reg = data[p]
            e = data.index(b'\0', p + 1)
            params[data[p + 1:e].decode('latin-1')] = Reg(reg)
            p = e + 1
        return a[2] + a[3], params
    return None


def replace_push(data, match, values, what):
    def locate(acts):
        for a in acts:
            if match(a):
                lo, hi = whole(a)
                return lo, hi, push_bytes(*values(a[4]))
        return None
    return edit_code(data, locate, what)


def insert_at_function(data, name, build):
    def locate(acts):
        found = function_body(acts, data, name)
        if not found:
            return None
        at, params = found
        return at, at, build(params)
    return edit_code(data, locate, f'function {name}')


def insert_after_pop(data, match, build, what):
    """`build()` inserted after the statement (the Pop) that follows the first Push `match` takes."""
    def locate(acts):
        for i, a in enumerate(acts):
            if match(a):
                j = next(k for k in range(i, len(acts)) if acts[k][1] == 0x17)
                at = whole(acts[j])[1]
                return at, at, build()
        return None
    return edit_code(data, locate, what)


def pause_categories(data, label):
    """A pause options screen: Display as its fourth category."""
    data = replace_push(data, lambda a: is_push(a, 'mCategoryNames', '$PAUSE_CONTROLLER', '$AUDIO', '$VIDEO'),
                        lambda v: ['mCategoryNames', label, '$PAUSE_CONTROLLER', '$AUDIO', '$VIDEO', 4],
                        'the pause categories')

    def index(params):  # if (screenName === "protopausegame") return 3;
        a = Asm()
        a.push(params.get('screenName', Reg(1)), 'protopausegame'); a.op('StrictEquals', 'Not')
        a.branch('If', 'skip'); a.push(3); a.op('Return'); a.label('skip')
        return a.bytes()
    data = insert_at_function(data, 'GetCategoryIndexFromScreenName', index)

    def change(params):  # the fourth category: SwitchScreen(PROTO_PAUSE_GAME)
        a = Asm()
        a.push(0, 'mcCategoryList'); a.op('GetVariable'); a.push('GetSelectIndex'); a.op('CallMethod')
        a.push(3); a.op('Equals2', 'Not'); a.branch('If', 'skip')
        a.get('mCategoryIndex'); a.push(3); a.op('Equals2'); a.branch('If', 'skip')
        a.push('mCategoryIndex', 3); a.op('SetVariable')
        a.get('_global'); a.push('PROTO_PAUSE_GAME'); a.op('GetMember')
        a.push(1); a.get('_global'); a.push('managers'); a.op('GetMember'); a.push('screen'); a.op('GetMember')
        a.push('SwitchScreen'); a.op('CallMethod', 'Pop')
        a.push(UNDEF); a.op('Return')
        a.label('skip')
        return a.bytes()
    return insert_at_function(data, 'OnCategoryChange', change)


def show_fourth_button(data, widgets):
    """mcOptionBtn3, hidden on the PS4, goes into `widgets` like the other three."""
    def locate(acts):
        for i in range(len(acts) - 3):
            if is_push(acts[i], 'mcOptionBtn3') and acts[i + 1][1] == 0x4E and \
                    is_push(acts[i + 2], exact=['_visible', False]) and acts[i + 3][1] == 0x4F:
                a = Asm()
                a.push(1, widgets); a.op('GetVariable'); a.push('push'); a.op('CallMethod', 'Pop')
                return acts[i + 2][0], whole(acts[i + 3])[1], a.bytes()
        return None
    return edit_code(data, locate, 'the hidden fourth button')


def main_buttons(data, label):
    """A main menu options screen: Display as the fourth button of its list."""
    data = show_fourth_button(data, 'mButtons')
    data = replace_push(data, lambda a: is_push(a, 'mLocalButtonStrings', '$PAUSE_CONTROLLER', '$AUDIO', '$VIDEO'),
                        lambda v: ['mLocalButtonStrings', label, '$PAUSE_CONTROLLER', '$AUDIO', '$VIDEO', 4, 'Array'],
                        'the button names')

    def names(acts):
        for i, a in enumerate(acts):
            if is_push(a, exact=['mOptionScreenNames', '_global']):
                j = next(k for k in range(i + 1, len(acts)) if is_push(acts[k], exact=[3, 'Array']))
                lo, hi = whole(acts[j])
                return lo, hi, push_bytes(4, 'Array')
        return None
    data = edit_code(data, names, 'the screen names')

    def first(acts):  # _global.PROTO_GAMEOPTION, the new last one, goes in first
        for a in acts:
            if is_push(a, exact=['mOptionScreenNames', '_global']):
                asm = Asm()
                asm.push('mOptionScreenNames', '_global'); asm.op('GetVariable'); asm.push('PROTO_GAMEOPTION')
                asm.op('GetMember'); asm.push('_global')
                lo, hi = whole(a)
                return lo, hi, asm.bytes()
        return None
    return edit_code(data, first, 'the screen names')


def patch_hub(data, label):
    """protooptions.gfx (Options in the main menu): a fourth button, Display, to PROTO_GAMEOPTION
    through its GotoGame (the PC version's Game options)."""
    data = show_fourth_button(data, 'mWidgets')

    def set_label():
        a = Asm()
        a.push(label, 1, 'mcOptionButtons'); a.op('GetVariable'); a.push('mcOptionBtn3'); a.op('GetMember')
        a.push('SetLabel'); a.op('CallMethod', 'Pop')
        return a.bytes()
    data = insert_after_pop(data, lambda a: is_push(a, '$PAUSE_CONTROLLER', 'mcOptionButtons'), set_label,
                            'the Controller button\'s label')

    def on_select():
        a = Asm()
        a.get('GotoGame'); a.get('mcOptionButtons'); a.push('mcOptionBtn3'); a.op('GetMember')
        a.push(2); a.get('_global'); a.push('managers'); a.op('GetMember'); a.push('focus'); a.op('GetMember')
        a.push('SetOnSelect'); a.op('CallMethod', 'Pop')
        return a.bytes()
    data = insert_after_pop(data, lambda a: is_push(a, exact=['GotoController']), on_select,
                            'the Controller button\'s action')

    def confirm(params):  # the confirm hint on the fourth button
        a = Asm()
        a.push(0); a.get('_global'); a.push('managers'); a.op('GetMember'); a.push('focus'); a.op('GetMember')
        a.push('GetSelectedIndex'); a.op('CallMethod'); a.push(3); a.op('Equals2', 'Not'); a.branch('If', 'skip')
        a.push(None, 'A', None, 3, 'GotoGame'); a.op('CallFunction', 'Pop')
        a.push(UNDEF); a.op('Return')
        a.label('skip')
        return a.bytes()
    return insert_at_function(data, 'OnButtonHintConfirm', confirm)


def display_screen(data, pause, label):
    """The Display screen from a Controller screen's movie: its rows are the port's page 2."""
    def rows(acts):
        for i, a in enumerate(acts):
            if is_push(a, exact=['mControllerOptions', 0, 'Array']) and acts[i + 1][1] == 0x40 \
                    and acts[i + 2][1] in (0x3C, 0x1D):
                lo = whole(acts[i + 2])[1]
                last = next(k for k in range(i, len(acts)) if acts[k][1] == 0x96 and acts[k][4]
                            and acts[k][4][0] == 'mConfirmParams')
                names = [v for b in acts[i:last] if b[1] == 0x96 and b[4] for v in b[4]]
                if 'Proto_Profile_TargetToggleEnabled' not in names:
                    raise ValueError('the Controller rows are not where they were expected')
                return lo, acts[last][0], port_rows(DISPLAY)
        return None
    data = edit_code(data, rows, 'the Controller rows')
    old = 'protopausecontroller' if pause else 'protocontrolleroption'
    new = 'protopausegame' if pause else 'protogameoption'
    rename = {old: new, '$PAUSE_CONTROLLER': label,
              'PauseControllerOptionSelection': 'PauseDisplayOptionSelection',
              'ControllerOptionSelection': 'DisplayOptionSelection'}
    data = replace_push(data, lambda a: is_push(a, old, 'InitializeOptions'),
                        lambda v: [rename.get(x, x) if isinstance(x, str) else x for x in v], 'the screen\'s name')
    data = replace_push(data, lambda a: is_push(a, 'PauseControllerOptionSelection' if pause else 'ControllerOptionSelection'),
                        lambda v: [rename.get(x, x) if isinstance(x, str) else x for x in v], 'the selection\'s name')
    if not pause:  # no "view the controller" button on it
        data = replace_push(data, lambda a: is_push(a, exact=['mGamepadAvailable', True]),
                            lambda v: ['mGamepadAvailable', False], 'the gamepad button')
    return pause_categories(data, label) if pause else main_buttons(data, label)


# ---- archives

# Dumps straight from the PS4 package keep p1's files in Radical's archives (art.rcf,
# art_play_go.rcf, ...): "ATG CORE CEMENT LIBRARY", u32 directory offset at 0x24 and its length at
# 0x28, entries of u32 name hash, u32 offset, u32 length (as scripts/proto_prompts.py). The
# patched movies are added past the archive's end and their entries point there: a G3PATCH1 file
# the runtime lays over the archive (src/runtime_file.c). The keyboard prompts may have patched
# the same archive: their patch is taken into this one, which the runtime then reads first.
RCF_MAGIC = b'ATG CORE CEMENT LIBRARY'


def rcf_entries(f):
    head = f.read(0x3c)
    if not head.startswith(RCF_MAGIC) or head[0x22] != 0:  # little-endian archives only
        return []
    offset, length = struct.unpack_from('<II', head, 0x24)
    if length % 12 or length > 64 << 20:
        return []
    f.seek(offset)
    table = f.read(length)
    return [(offset + i, *struct.unpack_from('<III', table, i)) for i in range(0, len(table), 12)]


def read_patch(path, base_size):
    """[(offset, length, bytes)] and the new size of a G3PATCH1 made for `base_size`, or ([], 0)."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return [], 0
    if len(data) < 32 or not data.startswith(b'G3PATCH1'):
        return [], 0
    size, vsize, count = struct.unpack_from('<QQI', data, 8)
    if size != base_size:
        return [], 0
    regions = []
    for i in range(count):
        offset, length, at = struct.unpack_from('<QQQ', data, 32 + 24 * i)
        regions.append((offset, length, data[at:at + length]))
    return regions, vsize


def unpack(member):
    """(movie bytes, packed) of an archive member, or (None, False) when it is not a movie."""
    packed = member.startswith(b'RZ\0\0')
    if packed:
        try:
            member = zlib.decompress(member[16:])
        except zlib.error:
            return None, False
    if member[:3] in (b'CFX', b'CWS'):  # a zlib-compressed movie: stored uncompressed after patching
        try:
            member = (b'GFX' if member[:3] == b'CFX' else b'FWS') + member[3:8] + zlib.decompress(member[8:])
        except zlib.error:
            return None, False
    return (member, packed) if member[:3] in (b'GFX', b'FWS') else (None, False)


def archive_movies(archives, others=False):
    """{name: [(archive, entry offset, movie, packed)]} of the movies this script patches in
    `archives` (a movie can be in more than one). With `others`, every other movie too, under a
    name of its place ('@art.rcf:1234'): an archive's members have no names, and the 2008 mod
    marks the chosen control of every menu movie (patch_all tries each and keeps what changed)."""
    found = {}
    for path in archives:
        size = path.stat().st_size
        with open(path, 'rb') as f:
            for entry_at, _, offset, length in rcf_entries(f):
                if length < 64 or offset + length > size:
                    continue
                f.seek(offset)
                head = f.read(16)
                if not (head.startswith(b'RZ\0\0') or head[:3] in (b'GFX', b'FWS', b'CFX', b'CWS')):
                    continue
                f.seek(offset)
                data, packed = unpack(f.read(length))
                if data is None:
                    continue
                name = identify(data) or (f'@{path.name}:{entry_at}' if others else None)
                if name:
                    found.setdefault(name, []).append((path, entry_at, data, packed))
    return found


# The packages the 2008 mod draws pictures into, told among an archive's unnamed members by a
# picture each one holds, and the first picture of each (a member's first bytes say whether it
# is worth unpacking: an archive has thousands of members). CUSA06545 1.00.
PACKAGE_MARKS = {
    'fe_ingame': b'protohud__I109.dds', 'fe_pause': b'protomap__I33.dds',
    'fe_frontend': b'protomainmenu__I28.dds', 'fe_permanent': b'hud_minimap_event_kill_diffuse.dds',
    'alex': b'alex_body_dm.dds',
}
PACKAGE_FIRST = (b'__I', b'hud_', b'alex_')


def archive_view(path, base_patch):
    """(entries, read) of archive `path` as the game will see it under `base_patch` (another
    override's patch of it, the keyboard prompts': a member that patch replaced is read from
    the patch). entries: [(entry offset, hash, offset, length)]; read(offset, length): bytes."""
    size = path.stat().st_size
    regions, _ = read_patch(base_patch, size) if base_patch else ([], 0)
    moved = {offset - 4: struct.unpack('<II', data) for offset, length, data in regions if length == 8}
    added = {offset: data for offset, length, data in regions if length != 8}
    with open(path, 'rb') as f:
        entries = [(at, h, *moved.get(at, (offset, length))) for at, h, offset, length in rcf_entries(f)]

    handle = []

    def read(offset, length):
        if offset in added:
            return added[offset][:length]
        if offset >= size:
            return b''
        if not handle:
            handle.append(open(path, 'rb'))     # one for the whole scan: thousands of members
        handle[0].seek(offset)
        return handle[0].read(min(length, size - offset))
    return entries, read


def archive_packages(archives, bases):
    """{kind: [(archive, entry offset, package bytes, packed)]} of the PACKAGE_MARKS packages in
    `archives`, each as the game will see it under the other overrides' patches (`bases`)."""
    found = {}
    for path in archives:
        entries, read = archive_view(path, bases.get(path.name))
        for entry_at, _, offset, length in entries:
            if length < 64:
                continue
            head = read(offset, 2048)
            packed = head.startswith(b'RZ\0\0')
            try:
                start = zlib.decompressobj().decompress(head[16:], 256) if packed else head[:256]
            except zlib.error:
                continue
            if not start.startswith(b'P3D\xff') or len(start) < 40 or struct.unpack_from('<I', start, 12)[0] != 0x19000:
                continue
            first = start[25:25 + start[24]]
            if not any(mark in first for mark in PACKAGE_FIRST):
                continue
            member = read(offset, length)
            try:
                data = zlib.decompress(member[16:]) if packed else member
            except zlib.error:
                continue
            for kind, mark in PACKAGE_MARKS.items():
                if mark in data:
                    found.setdefault(kind, []).append((path, entry_at, data, packed))
                    break
    return found


def write_archive_patch(path, target, base_patch, patched):
    """Writes `target` for archive `path`: `patched` [(entry offset, member bytes)] added past
    its end, with `base_patch`'s regions."""
    size = path.stat().st_size
    regions, vsize = read_patch(base_patch, size) if base_patch else ([], 0)
    # A member replaced here that the base patch replaced too (the HUD package: the prompts'
    # button pictures, then the 2008 mod's): the base's entry and its bytes are left out.
    again = {entry_at + 4 for entry_at, _ in patched}
    gone = {struct.unpack('<II', data)[0] for offset, length, data in regions if length == 8 and offset in again}
    regions = [r for r in regions if not (r[1] == 8 and r[0] in again) and not (r[1] != 8 and r[0] in gone)]
    end = (max(size, vsize) + 0x7ff) & ~0x7ff
    for entry_at, data in patched:
        if end + len(data) > 0xffffffff:
            raise ValueError(f'{path.name} is too large to add to')
        regions.append((entry_at + 4, 8, struct.pack('<II', end, len(data))))
        regions.append((end, len(data), data))
        end = (end + len(data) + 0x7ff) & ~0x7ff
    header = 32 + 24 * len(regions)
    table, payload, at = [], b'', header
    for offset, length, data in regions:
        table.append(struct.pack('<QQQ', offset, length, at))
        payload += data
        at += len(data)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix('.tmp')
    tmp.write_bytes(b'G3PATCH1' + struct.pack('<QQII', size, end, len(regions), 0) + b''.join(table) + payload)
    tmp.replace(target)


def fingerprint(path):
    try:
        st = Path(path).stat()
        return [Path(path).name, st.st_size, int(st.st_mtime)]
    except OSError:
        return None


def loose_movie(path):
    movie, _ = unpack(path.read_bytes())
    if movie is None:
        raise ValueError(f'{path.name} is not a movie')
    return movie


def hud_pictures(alpha_hud):
    """(pictures, filters) of the HUD's package: the alpha mod's, or the 2008 mod's (None: its own)."""
    if not alpha_hud:
        return None, None
    import proto_alpha
    return proto_alpha.ALPHA_PICTURES, proto_alpha.ALPHA_FILTERS


def made_alpha(out):
    """Whether the last generate() into `out` made the alpha mod's HUD."""
    try:
        return bool(json.loads((Path(out) / 'menu.json').read_text(encoding='utf-8')).get('alpha'))
    except (OSError, ValueError):
        return False


def minimap_zoom(out):
    """The minimap's zooms that go with the HUD the last generate() into `out` made (standing,
    running, at speed, in hundredths: game/p1/minimap.cpp), or None for the game's own."""
    try:
        made = json.loads((Path(out) / 'menu.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if made.get('alpha'):
        import proto_alpha
        return proto_alpha.ALPHA_ZOOM
    if made.get('beta'):
        import proto_beta
        return proto_beta.BETA_ZOOM
    return None


def permanent_pictures(beta_hud, alpha_hud):
    """(pictures, filters) of the permanent package (fe_permanent): the 2008 mod's (its emblem, its
    minimap marks), or with the alpha mod's HUD alone the alpha's (the zones' colours clear, the
    minimap's marks drawn anew on its plate)."""
    import proto_beta
    if beta_hud:
        return proto_beta.PERMANENT_PICTURES, None
    if alpha_hud:
        import proto_alpha
        return proto_alpha.PERMANENT_PICTURES, proto_alpha.PERMANENT_FILTERS
    return None, None


def made_display(out):
    """Whether the last generate() into `out` made the Display screen."""
    try:
        return bool(json.loads((Path(out) / 'menu.json').read_text(encoding='utf-8')).get('display'))
    except (OSError, ValueError):
        return False


def generate(game, out, log=print, base_roots=(), language=None, beta_hud=False, alpha_hud=False, beta_font=False):
    """Writes the patched menu movies into `out` (cached); returns `out`, or None when they could
    not be made. Loose files (p1/art/hud/*.gfx) become files; archives get a patch each, which
    includes the patch of the same archive in the first of `base_roots` that has one (the
    keyboard prompts'): `out` must then come first in THEORDER_FILE_OVERRIDES. The Display screen
    is made when every movie it needs is there (made_display). `language`: the game's
    (THEORDER_LANGUAGE), for the screen's name."""
    hud = Path(game) / HUD
    sources = [hud / n for n in (*SCREENS, OVERLAY)]
    display_sources = [hud / n for n in DISPLAY_INPUTS]
    quit_sources = [hud / n for n in (*QUIT_INPUTS, MAIN, CONTROLS, TRAINER_FILE, LEGAL, *((BETA_HUD, BETA_PAUSE) if beta_hud else ()),
                                      *((BETA_HUD, BETA_PAUSE, *ALPHA_SCREENS) if alpha_hud and not beta_hud else ()))]
    archives = sorted(p for p in (Path(game) / 'p1').glob('*.rcf') if p.is_file())
    loose = all(s.is_file() for s in sources)
    if not loose and not archives:
        log('Menu: neither p1/art/hud/*.gfx nor p1/*.rcf in the game folder: the game\'s screens stay')
        return None
    bases = {}
    for archive in archives:
        for root in base_roots:
            candidate = Path(root) / 'p1' / (archive.name.lower() + '.patch')
            if candidate.is_file():
                bases[archive.name] = candidate
                break
    label = display_label(language)
    inputs = sorted(set(sources + [d for d in (*display_sources, *quit_sources) if d.is_file()]))
    # The 2008 HUD's pictures go into the HUD package (fe_ingame): the prompts' copy of it when
    # they made one (its button pictures stay), else the game's.
    hud_package = None
    if (beta_hud or alpha_hud) and loose:
        hud_package = next((Path(r) / str(HUD).replace('\\', '/').lower() / 'fe_ingame.p3d.rz' for r in base_roots
                            if (Path(r) / str(HUD).replace('\\', '/').lower() / 'fe_ingame.p3d.rz').is_file()), hud / 'fe_ingame.p3d.rz')
        if not hud_package.is_file():
            hud_package = None
        else:
            inputs.append(hud_package)
    # ... and every other menu movie (their chosen controls take the mod's red).
    menu_movies = sorted(f for f in hud.glob('*.gfx') if f.name.lower().startswith(('proto', 'stdframe', 'objectives', 'storage'))) \
        if beta_hud and loose else []
    inputs.extend(menu_movies)
    # ... and the pause menu's into its package (fe_pause), the front end's into its own
    # (fe_frontend); the prompts' copy of either when they made one, as for the HUD's.
    def package(name, alpha=False):
        if not ((beta_hud or (alpha and alpha_hud)) and loose):
            return None
        found = next((Path(r) / str(HUD).replace('\\', '/').lower() / name for r in base_roots
                      if (Path(r) / str(HUD).replace('\\', '/').lower() / name).is_file()), hud / name)
        return found if found.is_file() else None
    pause_package, front_package = package('fe_pause.p3d.rz', alpha=True), package('fe_frontend.p3d.rz')
    permanent_package = package('fe_permanent.p3d.rz', alpha=True)
    # ... and Alex's model (his jacket's 2008 print): another override's copy first (a mod's)
    alex_package = None
    if beta_hud and loose:
        import proto_beta
        alex_package = next((Path(r) / 'p1' / proto_beta.ALEX_PACKAGE for r in base_roots
                             if (Path(r) / 'p1' / proto_beta.ALEX_PACKAGE).is_file()), Path(game) / 'p1' / proto_beta.ALEX_PACKAGE)
        if not alex_package.is_file():
            alex_package = None
    inputs.extend(p for p in (pause_package, front_package, permanent_package, alex_package) if p)
    key = hashlib.sha256(json.dumps({
        'v': VERSION, 'loose': loose, 'label': label, 'beta_hud': bool(beta_hud), 'alpha_hud': bool(alpha_hud), 'beta_font': bool(beta_font and beta_hud),
        'files': [fingerprint(s) for s in (inputs if loose else archives)],
        'bases': {name: fingerprint(p) for name, p in bases.items()}},
        sort_keys=True).encode()).hexdigest()
    out = Path(out)
    stamp = out / 'menu.json'
    try:
        if json.loads(stamp.read_text(encoding='utf-8')).get('key') == key:
            return out
    except (OSError, ValueError):
        pass
    target = out / str(HUD).replace('\\', '/').lower()
    names = [*(f.name for f in hud.glob('*.gfx') if f.name.lower().startswith(('proto', 'stdframe', 'objectives', 'storage'))),
             *SCREENS, OVERLAY, *DISPLAY_INPUTS, *QUIT_INPUTS, CONTROLS, TRAINER_FILE, LEGAL, BETA_HUD, BETA_PAUSE, *ALPHA_SCREENS, 'fe_ingame.p3d.rz', 'fe_pause.p3d.rz', 'fe_frontend.p3d.rz', 'fe_permanent.p3d.rz', 'protopausegame.gfx',
             'protogameoption.gfx']

    alex_target = out / 'p1' / 'art' / 'alex' / 'alex.p3d.rz'

    def clean():
        stamp.unlink(missing_ok=True)
        for old in [*(target / n.lower() for n in names), *(out / 'p1').glob('*.rcf.patch'), alex_target]:
            old.unlink(missing_ok=True)
    clean()
    try:
        if loose:
            movies = {s.name: loose_movie(s) for s in sources}
            display = all(d.is_file() for d in display_sources)
            if display:
                movies.update({d.name: loose_movie(d) for d in display_sources})
            movies.update({q.name: loose_movie(q) for q in quit_sources if q.is_file() and q.name not in movies})
            for extra in menu_movies:
                if extra.name not in movies:
                    try:
                        movie = loose_movie(extra)
                    except ValueError:
                        continue
                    movies[extra.name] = movie
            target.mkdir(parents=True, exist_ok=True)
            patched = patch_all(movies, label if display else None, trainer_label(language), beta_hud, alpha_hud, beta_font,
                                mods_label(language))
            cursor = patched.pop('.cursor', None)
            trainer = patched.pop('.trainer', None)
            mods = patched.pop('.mods', None)
            pause_bar = patched.pop('.pause', None)
            beta_minimap = patched.pop('.minimap', None)
            for name, data in patched.items():
                (target / name.lower()).write_bytes(data)
            if hud_package:
                import proto_beta
                import proto_prompts
                package, pictures = proto_beta.patch_pictures(proto_prompts.read_rz(hud_package), *hud_pictures(alpha_hud))
                if pictures:
                    proto_prompts.write_rz(target / 'fe_ingame.p3d.rz', package)
                log(f'Alpha: {pictures} HUD pictures as the alpha\'s' if alpha_hud else f'Beta 2008: {pictures} HUD pictures in the 2008 style')
            if pause_package and pause_bar:
                import proto_beta
                import proto_prompts
                front = proto_prompts.read_rz(front_package) if front_package else None
                package, pictures = proto_beta.patch_pictures(proto_prompts.read_rz(pause_package),
                                                              proto_beta.pause_pictures(front), proto_beta.PAUSE_FILTERS)
                if pictures:
                    proto_prompts.write_rz(target / 'fe_pause.p3d.rz', package)
                    log('Beta 2008: the pause menu\'s list, its chosen button on a bar of barbed wire')
                else:  # without the bar's picture the list stays the game's
                    (target / BETA_PAUSE.lower()).unlink(missing_ok=True)
            elif pause_package and alpha_hud and not beta_hud:
                import proto_alpha
                import proto_beta
                import proto_prompts
                package, pictures = proto_beta.patch_pictures(proto_prompts.read_rz(pause_package), {}, proto_alpha.PAUSE_FILTERS)
                if pictures:
                    proto_prompts.write_rz(target / 'fe_pause.p3d.rz', package)
                    log(f'Alpha: {pictures} of the pause map\'s marks drawn anew on the HUD\'s plate, in its bone')
            if front_package:
                import proto_beta
                import proto_prompts
                front = proto_prompts.read_rz(front_package)
                package, pictures = proto_beta.patch_pictures(front, proto_beta.FRONT_PICTURES,
                                                              proto_beta.front_filters(front))
                if pictures:
                    proto_prompts.write_rz(target / 'fe_frontend.p3d.rz', package)
                    log('Beta 2008: barbed wire down the front end\'s menus')
            if alex_package:
                import proto_beta
                import proto_prompts
                model, changed = proto_beta.patch_alex(proto_prompts.read_rz(alex_package))
                if changed:
                    proto_prompts.write_rz(alex_target, model)
                    log('Beta 2008: Alex\'s jacket with the 2008 print across the shoulders')
                else:
                    log('Beta 2008: Alex\'s jacket stays (its picture was not found or not recognised)')
            if permanent_package:
                import proto_beta
                import proto_prompts
                package, pictures = proto_beta.patch_pictures(proto_prompts.read_rz(permanent_package),
                                                              *permanent_pictures(beta_hud, alpha_hud))
                if pictures:
                    proto_prompts.write_rz(target / 'fe_permanent.p3d.rz', package)
                    log('Beta 2008: the 2008 emblem behind the pause screens, the minimap\'s icons as the 2008 build\'s marks'
                        if beta_hud else 'Alpha: the minimap without the zones\' colours over its map, its marks drawn anew on the HUD\'s plate')
        else:
            found = archive_movies(archives, others=beta_hud)
            missing = [n for n in (*SCREENS, OVERLAY) if n not in found]
            if missing:
                log(f'Menu: {", ".join(missing)} not found in the archives: the game\'s options screens stay')
                clean()
                return None
            display = all(n in found for n in DISPLAY_INPUTS)
            patched = patch_all({n: places[0][2] for n, places in found.items()}, label if display else None,
                                trainer_label(language), beta_hud, alpha_hud, beta_font, mods_label(language))
            cursor = patched.pop('.cursor', None)
            trainer = patched.pop('.trainer', None)
            mods = patched.pop('.mods', None)
            pause_bar = patched.pop('.pause', None)
            beta_minimap = patched.pop('.minimap', None)
            per_archive = {}

            def member_of(path, entry_at, data, packed):
                member = b'RZ\0\0' + struct.pack('<III', 0, len(data), 0) + zlib.compress(data, 6) if packed else data
                per_archive.setdefault(path, []).append((entry_at, member))
            # The 2008 mod's pictures: the packages are members of the archives as the movies
            # are (b22-b77 drew them for loose files only: with the game in archives the HUD
            # had the 2008 layout over the game's own pictures, seen in a player's game).
            if alpha_hud and not beta_hud:      # the alpha mod's HUD alone: its pictures in the HUD's package
                import proto_beta
                count = 0
                for path, entry_at, data, packed in archive_packages(archives, bases).get('fe_ingame', []):
                    package, n = proto_beta.patch_pictures(data, *hud_pictures(True))
                    if n:
                        member_of(path, entry_at, package, packed)
                        count += n
                log(f'Alpha: {count} HUD pictures as the alpha\'s' if count else
                    'Alpha: the HUD keeps the game\'s pictures (its package was not found in the archives)')
                areas = 0
                for path, entry_at, data, packed in archive_packages(archives, bases).get('fe_permanent', []):
                    package, n = proto_beta.patch_pictures(data, *permanent_pictures(False, True))
                    if n:
                        member_of(path, entry_at, package, packed)
                        areas += n
                if areas:
                    log('Alpha: the minimap without the zones\' colours over its map, its marks drawn anew on the HUD\'s plate')
                marks = 0
                import proto_alpha
                for path, entry_at, data, packed in archive_packages(archives, bases).get('fe_pause', []):
                    package, n = proto_beta.patch_pictures(data, {}, proto_alpha.PAUSE_FILTERS)
                    if n:
                        member_of(path, entry_at, package, packed)
                        marks += n
                if marks:
                    log(f'Alpha: {marks} of the pause map\'s marks drawn anew on the HUD\'s plate, in its bone')
            if beta_hud:
                import proto_beta
                packages = archive_packages(archives, bases)
                fronts = packages.get('fe_frontend', [])
                front = fronts[0][2] if fronts else None
                made = {}
                for kind, pictures, filters in (
                        ('fe_ingame', *hud_pictures(alpha_hud)),
                        ('fe_pause', proto_beta.pause_pictures(front), proto_beta.PAUSE_FILTERS) if pause_bar else ('', None, None),
                        ('fe_frontend', proto_beta.FRONT_PICTURES, proto_beta.front_filters(front) if front else None),
                        ('fe_permanent', proto_beta.PERMANENT_PICTURES, None)):
                    for path, entry_at, data, packed in packages.get(kind, []):
                        package, count = proto_beta.patch_pictures(data, pictures, filters)
                        if count:
                            member_of(path, entry_at, package, packed)
                            made[kind] = made.get(kind, 0) + count
                for path, entry_at, data, packed in packages.get('alex', []):
                    model, changed = proto_beta.patch_alex(data)
                    if changed:
                        member_of(path, entry_at, model, packed)
                        made['alex'] = 1
                if pause_bar and not made.get('fe_pause'):   # without the bar's picture the list stays the game's
                    patched.pop(BETA_PAUSE, None)
                log(f'Alpha: {made.get("fe_ingame", 0)} HUD pictures as the alpha\'s' if made.get('fe_ingame') and alpha_hud else
                    f'Beta 2008: {made.get("fe_ingame", 0)} HUD pictures in the 2008 style' if made.get('fe_ingame') else
                    'Beta 2008: the HUD keeps the game\'s pictures (its package was not found in the archives)')
                if made.get('fe_pause'):
                    log('Beta 2008: the pause menu\'s list, its chosen button on a bar of barbed wire')
                if made.get('fe_frontend'):
                    log('Beta 2008: barbed wire down the front end\'s menus')
                if made.get('fe_permanent'):
                    log('Beta 2008: the 2008 emblem behind the pause screens, the minimap\'s icons as the 2008 build\'s marks')
                log('Beta 2008: Alex\'s jacket with the 2008 print across the shoulders' if made.get('alex') else
                    'Beta 2008: Alex\'s jacket stays (its picture was not found or not recognised)')
            for name, data in patched.items():
                for path, entry_at, _, packed in found[name]:
                    member_of(path, entry_at, data, packed)
            for path, members in per_archive.items():
                write_archive_patch(path, out / 'p1' / (path.name.lower() + '.patch'), bases.get(path.name), members)
                log(f'Menu: {path.name}: {len(members)} menu movies and packages')
    except (ValueError, OSError, struct.error, StopIteration, IndexError, KeyError, zlib.error) as error:
        log(f'Menu: the game\'s options screens stay ({error})')
        clean()
        return None
    stamp.write_text(json.dumps({'key': key, 'display': display, 'alpha': bool(alpha_hud and BETA_HUD in patched),
                                 'beta': bool(beta_minimap), 'mods': bool(mods)}), encoding='utf-8')
    log(f'Menu: the port\'s settings in Options > Video and Controller{" and a Display screen" if display else ""} '
        f'({"loose files" if loose else "archive patches"})')
    log('Menu: the mouse in the menus, with the PC cursor' if cursor else
        'Menu: no mouse in the menus (protomain.gfx not found or not recognised)')
    log('Menu: Mods in the main menu' if mods else 'Menu: no Mods in the main menu (its button or the trainer\'s screen was not found)')
    log('Menu: the trainer (F1, or hold the touchpad)' if trainer else
        'Menu: no trainer (its screens were not found or not recognised)')
    quits = [n for n in QUIT_INPUTS if n in patched]
    log(f'Menu: quit to the desktop from {" and ".join({"protomainmenu.gfx": "the main menu", "protoquit.gfx": "the pause menu"}[n] for n in quits)}'
        if quits else 'Menu: no quit to the desktop (the main menu and quit screens were not found or not recognised)')
    if alpha_hud:
        import proto_alpha
        log(('Alpha: the HUD is the alpha\'s: the map in a star of four arms in the corner, '
             + ('the health bar in the same hand' if proto_alpha.has_bar(patched[BETA_HUD]) else
                'the game\'s own health bar (it is not laid out as expected)')
             + ('; the power wheel and the quick select on its plates' if proto_alpha.has_wheel(patched[BETA_HUD]) else
                '; the game\'s own power wheel (it is not laid out as expected)')) if BETA_HUD in patched else
            'Alpha: the HUD stays (protohud.gfx not found or not recognised)')
        if BETA_HUD in patched:
            log('Alpha: the objectives on a plate of the HUD\'s at the bottom, set from the left; the rest of the HUD in the alpha\'s colours'
                if proto_alpha.has_popup(patched[BETA_HUD]) else
                'Alpha: the game\'s own objective popup (it is not laid out as expected); the rest of the HUD in the alpha\'s colours')
        if not beta_hud:
            log('Alpha: the main menu in the alpha\'s layout: the logo, the list on a plate between two lines'
                if BETA_MAIN in patched and proto_alpha.has_main_menu(patched[BETA_MAIN]) else
                'Alpha: the main menu keeps its layout (it is not laid out as expected)')
            log('Alpha: the pause list on plates: every button on a dark plate with a pale edge, the chosen one on a white plate'
                if BETA_PAUSE in patched and proto_alpha.has_pause(patched[BETA_PAUSE]) else
                'Alpha: the pause list stays the game\'s (protoingamepause.gfx not found or not laid out as expected)')
            log('Alpha: the pause\'s map in the minimap\'s hand: grey streets with a pale edge, the two sides\' ground a gold and a steel film, the districts\' names white'
                if ALPHA_MAP in patched and proto_alpha.has_map(patched[ALPHA_MAP]) else
                'Alpha: the pause\'s map stays the game\'s (protomap.gfx not found or not laid out as expected)')
            log('Alpha: the upgrades on plates: every row a dark plate with a pale edge, a bought one\'s name gold, the chosen row white'
                if ALPHA_SHOP in patched and proto_alpha.has_shop(patched[ALPHA_SHOP]) else
                'Alpha: the upgrades\' list stays the game\'s (protopowerpurchase.gfx not found or not laid out as expected)')
            lists = [what for name, what in ((ALPHA_EVENTS, 'the events'), (ALPHA_STATISTICS, 'the statistics'))
                     if name in patched and proto_alpha.has_rows(patched[name], proto_alpha.LISTS[name][0])]
            log(f'Alpha: {" and ".join(lists)} on the same plates' if lists else
                'Alpha: the events\' and the statistics\' lists stay the game\'s (their movies were not found or are not laid out as expected)')
            windows = [what for name, what in ((ALPHA_SHOP, 'the upgrades'), (ALPHA_EVENTS, 'the events'), (ALPHA_MAP, 'the map'))
                       if name in patched and proto_alpha.has_boxes(patched[name])]
            log(f'Alpha: the windows of {", ".join(windows)} between two pale lines, without the game\'s outlines' if windows else
                'Alpha: the pause\'s windows keep the game\'s outlines (none was found laid out as expected)')
    elif beta_hud:
        log('Beta 2008: the HUD is the 2008 build\'s: its minimap a grid of streets in a ring that takes the alert\'s colour, the objective between two brackets' if BETA_HUD in patched else
            'Beta 2008: the HUD stays (protohud.gfx not found or not recognised)')
    log('Menu: PROTOTYPE starts without the bundle\'s game menu' if LEGAL in patched else
        'Menu: the bundle\'s game menu stays (protolegalscreen.gfx not found or not recognised)')
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('game', type=Path, help='the game folder')
    parser.add_argument('out', type=Path, help='the overrides folder')
    parser.add_argument('--language', default=None, help='the game\'s language (THEORDER_LANGUAGE; 8: Russian)')
    parser.add_argument('--beta-hud', action='store_true', help='the 2008 beta mod\'s HUD (scripts/proto_beta.py)')
    args = parser.parse_args()
    return 0 if generate(args.game, args.out, language=args.language, beta_hud=args.beta_hud) else 1


if __name__ == '__main__':
    sys.exit(main())
