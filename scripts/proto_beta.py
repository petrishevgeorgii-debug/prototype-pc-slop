#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""PROTOTYPE, the 2008 beta mod: what the April 2008 build shown on GameSpot's "On the Spot"
did differently, rebuilt from the player's own game files (nothing of the game ships).

The HUD (protohud.gfx, through scripts/proto_menu.py's pipeline, so loose files and archive
dumps alike):

  * the minimap's ring takes the alert's colour, as in 2008: grey while nobody watches, yellow
    when Alex is being watched, red when his cover is blown. The game tells its awareness meter
    the state (SetAwarenessWatched: 0 IDLE, 1 WATCHED, 2 BLOWN); the patched function also
    tints the minimap's overlay (minimapHUD.minimapOverlay, the ring's picture).

and its pictures (fe_ingame.p3d.rz, patch_pictures): the ring drawn again thick and thorny, the
N without its badge, no scan lines behind the map and no awareness arc, the map's ground grey,
the alert icon a red disc with a hooded head, the health bar's emblem a black and white target.

The camera, the cinematic camera on consumes and the picture are the port's own (game/p1/beta.cpp,
the post-process shader); the launcher's Extras > Mods switches each part.
"""
import re
import struct

import proto_menu as pm
from proto_menu import Asm, Reg

HUD = 'protohud.gfx'
MARKERS = (b'SetAwarenessWatched', b'minimapHUD', b'mWatchedStateLabels')
# The minimap overlay's colour per alert state (IDLE, WATCHED, BLOWN): Flash colour transforms,
# multipliers in percent and offsets in 0..255. Idle is the overlay's own colour, a little greyer.
RING = (
    {'ra': 80, 'ga': 80, 'ba': 80, 'rb': 30, 'gb': 30, 'bb': 30},
    {'ra': 100, 'ga': 85, 'ba': 15, 'rb': 70, 'gb': 55, 'bb': 0},
    {'ra': 100, 'ga': 15, 'ba': 15, 'rb': 90, 'gb': 0, 'bb': 0},
)


def is_hud(movie):
    return all(m in movie for m in MARKERS)


def edit_deep(data, locate, what):
    """The movie with one change to the code of one DoAction tag, at the top level or inside a
    sprite (DefineSprite); locate(acts) gives (lo, hi, new bytes) in the movie's offsets, or None."""

    def walk(pos, end):
        """(new bytes of data[pos:end], changed) for a run of tags."""
        out, changed = bytearray(), False
        for code, head, body, tag_end in pm.tags(data, pos, end):
            if changed:
                out += data[head:tag_end]
                continue
            if code == 12:
                acts = pm.actions(data, body, tag_end, [])
                found = locate(acts)
                if found:
                    lo, hi, new = found
                    rel = [(p - body, op, b - body, length, v) for p, op, b, length, v in acts]
                    out += pm.tag(12, pm.splice(data[body:tag_end], rel, lo - body, hi - body, new))
                    changed = True
                    continue
            elif code == 39:
                inner, inner_changed = walk(body + 4, tag_end)
                if inner_changed:
                    out += pm.tag(39, data[body:body + 4] + inner)
                    changed = True
                    continue
            out += data[head:tag_end]
        return bytes(out), changed

    start = pm.movie_start(data)
    rest, changed = walk(start, len(data))
    if not changed:
        raise ValueError(f'{what} not found')
    return pm.with_length(data[:start] + rest)


def ring_colour(state):
    """Code that tints the minimap's overlay for the alert state in register `state` (0..2): the
    HUD's root is the awareness clip's parent (_parent.minimapHUD), or, loaded into the main
    movie, _level0.mcAnchor; both are tried (a missing clip takes the call as a no-op)."""
    return b''.join(_ring_colour(state, path) for path in (('_parent',), ('_level0', 'mcAnchor')))


def _ring_colour(state, path):
    asm = Asm()
    # The transform object: {ra: [..][state], ...}, each value picked from a three-entry array.
    keys = list(RING[0])
    for key in keys:
        asm.push(key)
        asm.push(RING[2][key], RING[1][key], RING[0][key], 3)
        asm.op('InitArray')
        asm.push(state)
        asm.op('GetMember')
    asm.push(len(keys))
    asm.op('InitObject')
    asm.push(1)  # setTransform's one argument (the object, below it)
    # new Color(_level0.mcAnchor.minimapHUD.minimapOverlay)
    asm.push(path[0])
    asm.op('GetVariable')
    for member in (*path[1:], 'minimapHUD', 'minimapOverlay'):
        asm.push(member)
        asm.op('GetMember')
    asm.push(1, 'Color')
    asm.op('NewObject')
    asm.push('setTransform')
    asm.op('CallMethod', 'Pop')
    return asm.bytes()


def patch_hud(data):
    """protohud.gfx with the 2008 minimap ring."""
    def locate(acts):
        found = pm.function_body(acts, data, 'SetAwarenessWatched')
        if not found:
            return None
        at, params = found
        state = next(iter(params.values()), Reg(2))
        return at, at, ring_colour(state)
    data = edit_deep(data, locate, 'SetAwarenessWatched')
    data = patch_health(data)
    data = patch_powers(data)
    data = patch_quick_select(data)
    data = patch_popup(data)
    return patch_minimap(data)


def patch_quick_select(data):
    """protohud.gfx with the quick select's slots (keys 1-4) in the power wheel's style: the
    power's icon keeps its gold (the wheel's, BETA_FILTERS) as it flashes and fades, where the
    game washed it cream and white, and the flash under it is the wheel's red smoke throughout
    (it went white, then red). Its pictures (smoke, no outline): BETA_PICTURES."""
    slot = _sprite_placing(data, b'slot0')     # the slot's sprite (all four are the same)
    icon = next((f['depth'] for f in _places(data, slot) if f.get('name') == b'iconWrapper'), None) \
        if slot is not None else None
    if icon is None:
        return data

    flash = next((f['depth'] for f in _places(data, slot) if f.get('char') in _shapes_with(data, image_ids(data).get('protohud__I25.dds', -1))), None)

    def gold(f):
        if 'cx' not in f:
            return False
        mul, add = f['cx']
        if f['depth'] == icon:
            f['cx'] = ((256, 256, 256, mul[3] if mul else 256), None)
            return True
        if f['depth'] == flash and add is not None:   # the flash: the wheel's red smoke, no white
            f['cx'] = (mul, (175, 14, 10, add[3]))
            return True
        return False
    return edit_places(data, slot, gold)


# The minimap as in the April 2008 build (measured on its frames, in the HUD's 1280 x 720): a
# bigger ring further left, the disguise's disc beside it on the right at its middle height,
# one disc only, and no awareness eye.
MINIMAP_CENTRE = (139.0, 591.0)    # the ring's middle (the game's: 178, 589)
# The map's zoom in hundredths, standing, running and at speed (the game's: 220, 160, 75;
# game/p1/minimap.cpp): the 2008 build's map is a grid, four to five streets across the ring
# (their pitch 34 of the HUD's units: 17 of the footage's 640), where the game's shows one crossing.
BETA_ZOOM = (130, 104, 64)
# Its size. Measured again on the footage's calm (white) ring, enlarged under a grid: 172 across
# outside, 152 inside. (1.25 in b22-b81: 190 and 172 in the game, a tenth too large. The yellow
# and red rings of the footage are drawn heavier, 168 and 128; the movie only tints ours.)
MINIMAP_SCALE = 1.12
MINIMAP_RING = (8.55, -3.0)        # the ring's middle from the minimap's own origin
DISGUISE_CENTRE = (262.0, 599.0)   # the disc's middle: against the ring's right side, a little below its middle (the footage's: 262, 600)
DISGUISE_SCALE = 1.05              # 70 across (the game's current disc: 50, at 0.75)


def edit_root_places(data, edit):
    """The movie with the PlaceObject2/3 tags of its main timeline changed: edit(fields) as for
    edit_places."""
    start = pm.movie_start(data)
    out = bytearray(data[:start])
    changed = False
    for code, head, body, end in pm.tags(data, start, len(data)):
        if code in (26, 70):
            fields = _parse_place(data, body, code, end)
            if edit(fields) is not False:
                out += pm.tag(code, _build_place(fields))
                changed = True
                continue
        out += data[head:end]
    return pm.with_length(bytes(out)) if changed else data


def has_minimap(data):
    """Whether a HUD movie has the 2008 minimap's layout (patch_minimap): the map's zoom goes
    with it (BETA_ZOOM)."""
    found = []

    def look(f):
        if f.get('name') == b'minimapHUD' and 'matrix' in f and not f['move']:
            found.append(f['matrix'][0])
        return False
    edit_root_places(data, look)
    return bool(found) and abs(found[0] / 65536 - MINIMAP_SCALE) < 0.01


def patch_minimap(data):
    """protohud.gfx with the 2008 minimap: the minimap bigger and to the left (MINIMAP_*), the
    current disguise's disc (mcDisguise0) beside its ring on the right, the other one (the
    faded mcDisguise1) and the awareness eye (awarenessHUD's mcAwareness) hidden. Unchanged
    when the HUD is not laid out as the game's."""
    found = {}

    def look(f):
        if f.get('name') in (b'minimapHUD', b'perceptionHUD', b'awarenessHUD') and 'matrix' in f and not f['move']:
            found[f['name']] = f
        return False
    edit_root_places(data, look)
    if len(found) != 3:
        return data
    perception = found[b'perceptionHUD']['matrix']
    awareness = found[b'awarenessHUD'].get('char')
    disguises = {f.get('name'): f for f in _places(data, found[b'perceptionHUD'].get('char'))}
    lens = {f.get('name'): f for f in _places(data, awareness)}
    if b'mcDisguise0' not in disguises or b'mcDisguise1' not in disguises or b'mcAwareness' not in lens \
            or perception[0] != 65536 or perception[1] != 65536:
        return data
    k = MINIMAP_SCALE

    def minimap(f):
        if f.get('name') != b'minimapHUD' or f['move']:
            return False
        sx, sy, r0, r1, tx, ty = f['matrix']
        x = MINIMAP_CENTRE[0] - k * MINIMAP_RING[0]
        y = MINIMAP_CENTRE[1] - k * MINIMAP_RING[1]
        f['matrix'] = (round(sx * k), round(sy * k), r0, r1, round(x * 20), round(y * 20))
        return True
    data = edit_root_places(data, minimap)
    px, py = perception[4] / 20, perception[5] / 20

    def discs(f):
        if f.get('name') == b'mcDisguise0' and not f['move']:
            f['matrix'] = (round(65536 * DISGUISE_SCALE), round(65536 * DISGUISE_SCALE), 0, 0,
                           round((DISGUISE_CENTRE[0] - px) * 20), round((DISGUISE_CENTRE[1] - py) * 20))
            return True
        if f.get('name') == b'mcDisguise1' and not f['move']:
            mul, add = f.get('cx') or ((256, 256, 256, 256), None)
            f['cx'] = ((mul[0], mul[1], mul[2], 0), add)
            return True
        return False
    data = edit_places(data, found[b'perceptionHUD']['char'], discs)

    def eye(f):
        if f.get('name') != b'mcAwareness' or f['move']:
            return False
        mul, add = f.get('cx') or ((256, 256, 256, 256), None)
        f['cx'] = ((mul[0], mul[1], mul[2], 0), add)
        return True
    data = edit_places(data, awareness, eye)

    # The map itself denser, and the player's mark red, as on the 2008 frames (the mark's own
    # picture is made white by its sprite: the place's colour turns that white red).
    def inside(f):
        if f['move']:
            return False
        if f.get('name') == b'map':
            f['cx'] = ((256, 256, 256, MINIMAP_MAP_ALPHA), None)
            return True
        if f.get('name') == b'player':
            c = MINIMAP_RED
            f['cx'] = ((c >> 16) + 1, ((c >> 8) & 255) + 1, (c & 255) + 1, 256), None
            return True
        return False
    data = edit_places(data, found[b'minimapHUD']['char'], inside)
    # The N's picture bigger about its own middle, for the threads beside the letter (_north).
    north = {f.get('name'): f for f in _places(data, found[b'minimapHUD']['char'])}.get(b'north')
    if north is None or 'char' not in north:
        return data
    done = []

    def bigger(f):
        if done or f['move'] or 'char' not in f or 'matrix' not in f:
            return False
        sx, sy, r0, r1, tx, ty = f['matrix']
        if (sx, sy, r0, r1) != (65536, 65536, 0, 0):
            return False
        half = NORTH_HALF                       # the picture's half size, in the HUD's units
        cx, cy = tx / 20 + NORTH_ORIGIN[0] + half, ty / 20 + NORTH_ORIGIN[1] + half
        k2 = NORTH_SCALE
        f['matrix'] = (round(65536 * k2), round(65536 * k2), 0, 0,
                       round((cx - k2 * (NORTH_ORIGIN[0] + half)) * 20), round((cy - k2 * (NORTH_ORIGIN[1] + half)) * 20))
        done.append(1)
        return True
    data = edit_places(data, north['char'], bigger)
    # The threads further along the ring: the health bar's strip shape once more (patch_health
    # has filled it with the atlas), with the atlas's threads, in the N's sprite, which turns
    # about the ring's middle.
    atlas = image_ids(data).get(ATLAS)
    health = _sprite_placing(data, b'normHealth')
    strip = {f['char'] for f in _places(data, health) if f['depth'] == 8 and 'char' in f} if health is not None else set()
    if atlas is None or len(strip) != 1 or not strip <= set(_shapes_with(data, atlas)):
        return data
    threads = max(_char_ids(data)) + 1
    row, rows = ATLAS_THREADS
    data = add_shape_copy(data, strip.pop(), threads, north['char'], atlas, atlas, 0x40,
                          _matrix(600 * 20 / 512, 160 / rows, 0, int(round(140 - 160 / rows * row))))
    if threads not in _char_ids(data):
        return data
    half, top, tall = NORTH_ARC
    return add_place(data, north['char'], {'move': 0, 'depth': NORTH_LAYER, 'char': threads,
                                           'matrix': (int(round(2 * half / 600 * 65536)), int(round(tall / 8 * 65536)), 0, 0,
                                                      -half * 20, int(round((top - 7 * tall / 8) * 20)))})


# The objective's popup as the April 2008 build shows it: a dark see-through box at the bottom
# middle of the screen between two large worn white brackets, the text in white, centred. The
# game's own (popupHUD) is the title and the text set to the right over red scan lines that slide
# in. Measured on the footage, in the HUD's 1280 x 720:
POPUP_BOX = (572.0, 140.0)         # the box, from bracket to bracket and its height
POPUP_AT = (0.0, 10.0)             # its middle from the popup's own origin (640, 590 on the screen)
POPUP_DARK = 118                   # how dark the box is, of 256
POPUP_BRACKET = 30.0               # a bracket's width (its arms' length); it is as tall as the box
POPUP_TEXT = 500.0                 # the text's width
POPUP_PICTURE = 'protohud__I10B.dds'    # the bracket's picture: the game's piece by its health bar
POPUP_FADE = 8                     # frames the box takes to come and to go
POPUP_RISE = {b'mcTitle': 9.0, b'mcMessage': 10.0}   # the title and the text this much higher: both lie in the box


def add_frames(data, sprite_id, frames):
    """The movie with PlaceObject2 tags added along one sprite's timeline: `frames` is {frame:
    [fields as _parse_place gives]}, each put before that frame's end."""

    def walk(pos, end):
        out, changed = bytearray(), False
        for code, head, body, tag_end in pm.tags(data, pos, end):
            if code == 39 and not changed and struct.unpack_from('<H', data, body)[0] == sprite_id:
                inner, frame = bytearray(), 0
                for c2, h2, b2, e2 in pm.tags(data, body + 4, tag_end):
                    if c2 == 1:
                        for fields in frames.get(frame, ()):
                            inner += pm.tag(26, _build_place(fields))
                        frame += 1
                    inner += data[h2:e2]
                out += pm.tag(39, data[body:body + 4] + bytes(inner))
                changed = True
                continue
            out += data[head:tag_end]
        return bytes(out), changed

    start = pm.movie_start(data)
    rest, changed = walk(start, len(data))
    return pm.with_length(data[:start] + rest) if changed else data


def _sprite_frames(data, sprite_id):
    """(how many frames, {label: frame}) of a sprite, or (0, {})."""
    for code, _, body, tag_end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 39 and struct.unpack_from('<H', data, body)[0] == sprite_id:
            count, labels = 0, {}
            for c2, _, b2, _ in pm.tags(data, body + 4, tag_end):
                if c2 == 43:
                    labels[data[b2:data.index(b'\0', b2)].decode('latin-1')] = count
                elif c2 == 1:
                    count += 1
            return count, labels
    return 0, {}


def _define_at(data, before_sprite, tags):
    """The movie with `tags` (whole tags) put before the definition of sprite `before_sprite`."""
    start = pm.movie_start(data)
    out, done = bytearray(data[:start]), False
    for code, head, body, tag_end in pm.tags(data, start, len(data)):
        if code == 39 and not done and struct.unpack_from('<H', data, body)[0] == before_sprite:
            out += tags
            done = True
        out += data[head:tag_end]
    return pm.with_length(bytes(out)) if done else data


def edit_text_field(data, char, width=None, align=None, colour=None):
    """The movie with an edit text (DefineEditText) changed: its bounds `width` wide about their
    middle, its lines' alignment (0 left, 1 right, 2 centre) in its layout and in its first
    text, its colour (r, g, b). Unchanged when the field has no layout to change."""
    start = pm.movie_start(data)
    out, changed = bytearray(data[:start]), False
    for code, head, body, tag_end in pm.tags(data, start, len(data)):
        if code == 37 and struct.unpack_from('<H', data, body)[0] == char:
            r = _BitReader(data, body + 2)
            n = r.u(5)
            x0, x1, y0, y1 = (r.s(n) for _ in range(4))
            p = r.end()
            f1, f2 = data[p], data[p + 1]
            q = p + 2
            if f1 & 1:
                q += 2
            if f2 & 0x80:
                q = data.index(b'\0', q) + 1
            if f1 & 1:
                q += 2
            at_colour = q if f1 & 4 else None
            q += 4 if f1 & 4 else 0
            q += 2 if f1 & 2 else 0
            if not f2 & 0x20:
                break
            at_layout = q
            if width is not None:
                middle = (x0 + x1) // 2
                x0, x1 = middle - int(round(width * 10)), middle + int(round(width * 10))
            w = _BitWriter()
            n = _nbits(x0, x1, y0, y1)
            w.u(n, 5)
            for v in (x0, x1, y0, y1):
                w.s(v, n)
            tail = bytearray(data[p:tag_end])
            if colour is not None and at_colour is not None:
                tail[at_colour - p:at_colour - p + 3] = bytes(colour)
            if align is not None:
                tail[at_layout - p] = align
            tail = bytes(tail)
            if align is not None:
                word = {0: b'left', 1: b'right', 2: b'center'}[align]
                for other in (b'left', b'right', b'center'):
                    tail = tail.replace(b'align="' + other + b'"', b'align="' + word + b'"')
            out += pm.tag(37, data[body:body + 2] + w.bytes() + tail)
            changed = True
            continue
        out += data[head:tag_end]
    return pm.with_length(bytes(out)) if changed else data


def text_field(data, char):
    """(x0, x1, y0, y1 in the HUD's units, alignment) of an edit text, or None."""
    for code, _, body, tag_end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 37 and struct.unpack_from('<H', data, body)[0] == char:
            r = _BitReader(data, body + 2)
            n = r.u(5)
            bounds = tuple(r.s(n) / 20 for _ in range(4))
            p = r.end()
            f1, f2 = data[p], data[p + 1]
            q = p + 2 + (2 if f1 & 1 else 0)
            if f2 & 0x80:
                q = data.index(b'\0', q) + 1
            q += (2 if f1 & 1 else 0) + (4 if f1 & 4 else 0) + (2 if f1 & 2 else 0)
            return bounds + (data[q] if f2 & 0x20 else None,)
    return None


def patch_popup(data):
    """protohud.gfx with the objective's popup as the 2008 build's (see POPUP_BOX): the game's
    scan lines and red flash not shown, a dark box between two brackets in their place (it comes
    and goes with the popup's own title and text), the title and the text centred in it, in
    white. The bracket is the picture of the piece by the game's health bar (redrawn: _bracket),
    which is shown nowhere else. Unchanged when the popup is not laid out as the game's."""
    import proto_alpha
    popup = _sprite_placing(data, b'popupHUD')
    picture = image_ids(data).get(POPUP_PICTURE)
    if popup is None or picture is None:
        return data
    pieces = _shapes_with(data, picture)
    places = _places(data, popup)
    texts = {f.get('name'): f['char'] for f in places if f.get('name') in (b'mcTitle', b'mcMessage') and 'char' in f}
    art = sorted({f['depth'] for f in places if 'name' not in f and 'char' in f and not f['move']})
    count, labels = _sprite_frames(data, popup)
    if len(pieces) != 1 or len(texts) != 2 or not art or 'OUTRO' not in labels or count < labels['OUTRO'] + 2 * POPUP_FADE:
        return data
    fields = {}
    for name, sprite in texts.items():
        inner = [f for f in _places(data, sprite) or [] if 'char' in f and not f['move'] and text_field(data, f['char'])]
        if len(inner) != 1:
            return data
        fields[name] = (sprite, inner[0])
    free = [d for d in range(min(art) + 1, min(f['depth'] for f in places if f.get('name') in texts)) if d not in
            {f['depth'] for f in places}]
    if len(free) < 3:
        return data
    bracket = pieces[0]
    # The bracket's piece is shown by the game at its health bars: not there any more.
    for sprite in set(_char_ids(data)):
        if any(f.get('char') == bracket for f in _places(data, sprite) or []):
            def gone(f):
                if f.get('char') != bracket:
                    return False
                f['cx'] = ((256, 256, 256, 0), None)
                return True
            data = edit_places(data, sprite, gone)
    # The game's scan lines and flash: there, moved and faded by the timeline as before, never seen.
    def unseen(f):
        if f['depth'] not in art or 'name' in f:
            return False
        f['cx'] = ((256, 256, 256, 0), None)
        return True
    data = edit_places(data, popup, unseen)
    # The title and the text: centred fields as wide as the box takes, in white, about the box's middle.
    for name, (sprite, field) in fields.items():
        data = edit_text_field(data, field['char'], width=POPUP_TEXT, align=2, colour=(255, 255, 255))
        x0, x1, _, _, _ = text_field(data, field['char'])

        def centred(f, char=field['char'], middle=(x0 + x1) / 2, rise=POPUP_RISE.get(name, 0.0)):
            if f.get('char') != char or 'matrix' not in f:
                return False
            sx, sy, r0, r1, tx, ty = f['matrix']
            f['matrix'] = (sx, sy, r0, r1, int(round((POPUP_AT[0] - middle) * 20)), ty - int(round(rise * 20)))
            return True
        data = edit_places(data, sprite, centred)
    # The box and its brackets, under the texts.
    box = max(_char_ids(data)) + 1
    w, h = POPUP_BOX
    corners = [(-w / 2 * 20, -h / 2 * 20), (w / 2 * 20, -h / 2 * 20), (w / 2 * 20, h / 2 * 20), (-w / 2 * 20, h / 2 * 20)]
    data = _define_at(data, popup, pm.tag(2, proto_alpha.polygon_shape(box, corners)))
    if box not in _char_ids(data):
        return data
    bounds = proto_alpha.shape_bounds(data, bracket)
    if not bounds or bounds[1] <= bounds[0] or bounds[3] <= bounds[2]:
        return data
    bx, by = POPUP_BRACKET / (bounds[1] - bounds[0]), h / (bounds[3] - bounds[2])
    ax, ay = POPUP_AT
    left = (int(round(bx * 65536)), int(round(by * 65536)), 0, 0,
            int(round((ax - w / 2 - bounds[0] * bx) * 20)), int(round((ay - h / 2 - bounds[2] * by) * 20)))
    right = (-left[0], left[1], 0, 0, int(round((ax + w / 2 + bounds[0] * bx) * 20)), left[5])
    depths = free[:3]

    def shown(part):     # part: 0..1 of the box's own look
        return [{'move': 1, 'depth': depths[0], 'cx': ((0, 0, 0, int(round(POPUP_DARK * part))), None)},
                {'move': 1, 'depth': depths[1], 'cx': ((256, 256, 256, int(round(256 * part))), None)},
                {'move': 1, 'depth': depths[2], 'cx': ((256, 256, 256, int(round(256 * part))), None)}]
    frames = {0: [{'move': 0, 'depth': depths[0], 'char': box, 'matrix': (65536, 65536, 0, 0, int(round(ax * 20)), int(round(ay * 20))),
                   'cx': ((0, 0, 0, 0), None)},
                  {'move': 0, 'depth': depths[1], 'char': bracket, 'matrix': left, 'cx': ((256, 256, 256, 0), None)},
                  {'move': 0, 'depth': depths[2], 'char': bracket, 'matrix': right, 'cx': ((256, 256, 256, 0), None)}]}
    first = labels.get('INTRO', 1)
    frames[first] = shown(0)                    # (a popup shown again starts from nothing)
    for i in range(1, POPUP_FADE + 1):
        frames[first + i] = shown(i / POPUP_FADE)
        frames[labels['OUTRO'] + POPUP_FADE + i] = shown(1 - i / POPUP_FADE)
    return add_frames(data, popup, frames)


def has_popup(data):
    """Whether a HUD movie has the 2008 popup's box (patch_popup)."""
    popup = _sprite_placing(data, b'popupHUD')
    picture = image_ids(data).get(POPUP_PICTURE)
    if popup is None or picture is None:
        return False
    pieces = set(_shapes_with(data, picture))
    return sum(1 for f in _places(data, popup) or [] if f.get('char') in pieces and not f['move']) == 2


def _bracket(size, box):
    """The popup's bracket (the picture of the piece by the game's health bar, drawn over the
    whole picture: patch_popup sets it POPUP_BRACKET wide and as tall as the box): a heavy white
    [ as the 2008 build's, its paint a little worn: chipped at its edges, a few scratches. Drawn
    as it is seen and then fitted to the picture, so the wear is not stretched with it."""
    import math
    import random
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    k = 8                                                # pixels to one of the HUD's units, as drawn
    W, H = int(POPUP_BRACKET * k), int(POPUP_BOX[1] * k)
    stroke = 9.0 * k                                     # the bracket's line
    m = Image.new('L', (W, H), 0)
    d = ImageDraw.Draw(m)
    d.rectangle((0, 0, stroke, H), fill=255)
    d.rectangle((0, 0, W, stroke), fill=255)
    d.rectangle((0, H - stroke, W, H), fill=255)
    worn = _ink(m, 2.2, 1.5, 2008)                       # the paint's edge, bitten into
    chips = _noise((W, H), 424, 3.0).point(lambda v: 0 if v < 46 else 255).filter(ImageFilter.GaussianBlur(0.8))
    scratches = Image.new('L', (W, H), 255)
    ds = ImageDraw.Draw(scratches)
    rnd = random.Random(2008)
    for _ in range(7):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H)
        a = rnd.uniform(-0.5, 0.5) + (0 if rnd.random() < 0.5 else 1.57)
        n = rnd.uniform(14, 46)
        ds.line((x, y, x + n * math.cos(a), y + n * math.sin(a)), fill=0, width=2)
    paint = ImageChops.multiply(ImageChops.multiply(worn, chips), scratches.filter(ImageFilter.GaussianBlur(0.6)))
    tone = _noise((W, H), 77, 9).point(lambda v: 236 + (v - 128) // 10)
    out = Image.merge('RGB', (tone, tone, tone.point(lambda v: v - 6))).convert('RGBA')
    out.putalpha(paint)
    return out.resize(size, Image.LANCZOS)


NORTH_ORIGIN = (0, 16)     # the N's shape in its sprite: its corner ...
NORTH_HALF = 16            # ... and half its side


MINIMAP_MAP_ALPHA = 236    # the map under the ring (the game's is 192 of 256)


# ---- the 2008 HUD's pictures (p1/art/hud/fe_ingame.p3d.rz)
#
# The HUD's pictures are textures the movie fills its shapes with: each one here is drawn again in
# the 2008 build's style (from the April 2008 demo's frames), the size of the game's own, and
# written over it. Names are the HUD movie's (protohud__I<n>.dds).

HUD_PACKAGE = 'fe_ingame.p3d.rz'


def _ring(size, box):
    """The minimap's ring as the April 2008 frames show it: a thin light ring (about a tenth of
    its radius) with a fine dark line inside and out and a little wear; the black thorns sit by
    the N and turn with it (_north). Its colour is the alert's, set by the movie: grey, yellow,
    red."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    k = 3
    W, H = size[0] * k, size[1] * k
    cx, cy = (box[0] + box[2]) / 2 * k, (box[1] + box[3]) / 2 * k
    outer = (box[2] - box[0]) / 2 * k
    inner = outer * RING_INNER
    def disc(r):
        m = Image.new('L', (W, H), 0)
        ImageDraw.Draw(m).ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
        return m
    band = ImageChops.subtract(disc(outer), disc(inner))
    line = max(2.0, outer * 0.022)
    light = ImageChops.subtract(disc(outer - line), disc(inner + line))
    wear = _noise((W, H), 2008, outer * 0.02).point(lambda v: 232 - (v - 128) // 6)
    im = Image.new('RGBA', (W, H), (24, 24, 24, 0))
    im.paste(Image.merge('RGB', (wear, wear, wear)), (0, 0), light)
    im.putalpha(band)
    return im.resize(size, Image.LANCZOS)


RING_INNER = 0.865    # the ring's inner radius (0.80 in b21-b59: twice as thick as the 2008 one)


def _clear(size, box):
    from PIL import Image
    return Image.new('RGBA', size, (0, 0, 0, 0))


def _north(size, box):
    """The ring's N as in 2008: a white letter on a blot of black thorns that lies along the
    ring and turns with it."""
    from PIL import Image, ImageDraw, ImageFont
    import math
    import random
    k = 6
    w, h = size
    W, H = w * k, h * k
    x0, y0, x1, y1 = (v * k for v in box)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    side = min(W, H) * 0.92          # the whole picture, not only the game's letter's box
    cx, cy = W / 2, (y0 + y1) / 2
    blot = Image.new('L', (W, H), 0)
    db = ImageDraw.Draw(blot)
    rnd = random.Random(1908)
    db.ellipse((cx - side * 0.16, cy - side * 0.14, cx + side * 0.16, cy + side * 0.14), fill=255)
    for i in range(14):      # thorns: strokes out of the blot, longer along the ring (sideways)
        a = rnd.uniform(0, 2 * math.pi)
        reach = side * (0.16 + 0.16 * abs(math.cos(a)) ** 2 * rnd.uniform(0.6, 1.0))
        bend = rnd.uniform(-0.5, 0.5)
        pts = [(cx + math.cos(a + bend * t / 12) * reach * t / 12, cy + math.sin(a + bend * t / 12) * reach * 0.8 * t / 12)
               for t in range(13)]
        thick = side * rnd.uniform(0.05, 0.09)
        _stroke(db, pts, lambda t, thick=thick: thick * (1.0 - 0.75 * t))
    # Threads: long, thin black strands off both sides of the blot along the ring (it curves
    # away below the picture's sides), crossing and forking, as round the 2008 one's N.
    bow = side * 0.10
    for i in range(NORTH_THREADS):
        way = 1 if i % 2 else -1
        length = side * rnd.uniform(0.30, 0.52)
        lift = rnd.uniform(-0.16, 0.10) * side
        wob = rnd.uniform(1.5, 3.5)
        ph = rnd.uniform(0, 6)
        amp = side * rnd.uniform(0.02, 0.07)
        n = 40
        pts = []
        for t in range(n + 1):
            u = t / n
            x = cx + way * (side * 0.08 + length * u)
            y = cy + lift * u + bow * u * u * 2.2 + amp * math.sin(wob * u * math.pi + ph) * u
            pts.append((x, y))
        thick = side * rnd.uniform(0.022, 0.040)
        _stroke(db, pts, lambda t, thick=thick: thick * (1.0 - 0.6 * t))
        if rnd.random() < 0.7:                 # a short fork off it
            j = rnd.randrange(12, 30)
            fx, fy = pts[j]
            turn = rnd.uniform(0.5, 1.3) * rnd.choice((-1, 1))
            fork = [(fx + way * side * 0.10 * t / 8 * math.cos(turn), fy + side * 0.10 * t / 8 * math.sin(turn)) for t in range(9)]
            _stroke(db, fork, lambda t, thick=thick: thick * (0.9 - 0.6 * t))
    blot = _ink(blot, 1.8, 1.2, 31)
    im = Image.new('RGBA', (W, H), (10, 8, 8, 0))
    im.putalpha(blot)
    dr = ImageDraw.Draw(im)
    size_px = int(side * 0.44 / NORTH_SCALE)
    try:
        import proto_prompts
        font = ImageFont.truetype(str(proto_prompts.find_font()), size_px)
    except (OSError, ImportError, TypeError):
        font = ImageFont.load_default()
    dr.text((cx, cy), 'N', font=font, fill=(255, 255, 255, 255), anchor='mm', stroke_width=max(1, size_px // 16),
            stroke_fill=(255, 255, 255, 255))
    return im.resize(size, Image.LANCZOS)


def _north_threads(size):
    """The black threads that run off the 2008 minimap's N along its ring, further than the N's
    own picture reaches: an L mask over NORTH_ARC (the ring's middle at the picture's middle
    below it), strands along the ring that part from it and taper, forks and short barbs
    across them, thicker by the N."""
    from PIL import Image, ImageDraw
    import math
    import random
    half, y_top, tall = NORTH_ARC
    q = 12                                   # drawn at this many px a unit
    mask = Image.new('L', (2 * half * q, tall * q), 0)
    dr = ImageDraw.Draw(mask)
    rnd = random.Random(1962)

    def at(angle, r):
        a = math.radians(angle)
        return (half + r * math.sin(a)) * q, (-r * math.cos(a) - y_top) * q

    def stroke(points, widths):
        _stroke(dr, [at(a, r) for a, r in points], lambda t: widths(t) * q)
    for side, reach, strands in NORTH_SIDES:
        for i in range(strands):
            a0 = rnd.uniform(4.5, 9.0)
            a1 = reach * (1.0 if i == 0 else rnd.uniform(0.35, 0.95))
            off0, off1 = rnd.uniform(-4.0, 4.0), rnd.uniform(-6.0, 7.0)
            wob, freq, ph = rnd.uniform(0.5, 1.5), rnd.uniform(2.0, 5.0), rnd.uniform(0, 6)
            n = 60
            pts = [(side * (a0 + (a1 - a0) * t / n),
                    NORTH_RADIUS + off0 + (off1 - off0) * t / n + wob * math.sin(freq * math.pi * t / n + ph) * t / n)
                   for t in range(n + 1)]
            thick = rnd.uniform(1.0, 1.9)
            stroke(pts, lambda t, thick=thick: max(0.5, thick * (1.0 - 0.75 * t)))
            for _ in range(rnd.choice((1, 2, 2, 3))):          # forks off it
                j = rnd.randrange(10, 50)
                fa, fr = pts[j]
                length, turn = rnd.uniform(3.0, 7.0), rnd.uniform(0.4, 1.2) * rnd.choice((-1, 1))
                fork = [(fa + side * math.degrees(length * math.cos(turn) / fr) * t / 10, fr + length * math.sin(turn) * t / 10)
                        for t in range(11)]
                w0 = thick * (1.0 - 0.8 * j / n) * 0.9
                stroke(fork, lambda t, w0=w0: max(0.45, w0 * (1.0 - 0.6 * t)))
        for _ in range(strands + 3):                             # barbs across the ring
            a = side * (6.0 + (reach * 0.8 - 6.0) * rnd.random() ** 1.7)
            r = NORTH_RADIUS + rnd.uniform(-5.5, 6.0)
            length, turn = rnd.uniform(3.0, 6.5), rnd.uniform(0, math.pi)
            barb = [(a + math.degrees(length * math.cos(turn) / r) * (t / 10 - 0.5), r + length * math.sin(turn) * (t / 10 - 0.5))
                    for t in range(11)]
            w0 = rnd.uniform(0.6, 1.1)
            stroke(barb, lambda t, w0=w0: w0 * (0.5 + 0.7 * math.sin(math.pi * t)))
    mask = _ink(mask, 1.6, 1.2, 33)
    # (clear at its ends and rows' ends: the picture repeats in its shape)
    edge = Image.new('L', mask.size, 0)
    ImageDraw.Draw(edge).rectangle((q // 2, q // 2, mask.width - q // 2, mask.height - q // 2), fill=255)
    from PIL import ImageChops
    return ImageChops.multiply(mask, edge).resize(size, Image.LANCZOS)


NORTH_SCALE = 1.7      # the N's picture this much bigger on the ring (patch_minimap), for its threads
NORTH_RADIUS = 72.3    # the ring's middle from its centre, in the HUD's units (the N's own middle: 71.6)
NORTH_ARC = (60, -86, 44)   # the threads' picture on the ring: half its width, its top, its height
NORTH_SIDES = ((1, 48, 8), (-1, 40, 7))    # (to the right or left, how far round in degrees, strands)
NORTH_LAYER = 2        # their depth in the N's sprite (over the letter's picture, clear of the letter)
NORTH_THREADS = 12     # the black threads off the N along the ring (none of their own in b61)


def _alert(size, box):
    """The alert's icon beside the map: a red disc with a dark hooded head, as in 2008."""
    from PIL import Image, ImageDraw
    im = Image.new('RGBA', size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    x0, y0, x1, y1 = box
    dr.ellipse((x0, y0, x1, y1), fill=(205, 20, 24, 255), outline=(120, 0, 4, 255), width=2)
    w, h = x1 - x0, y1 - y0
    cx = (x0 + x1) / 2
    # A hood and shoulders.
    dr.ellipse((cx - w * 0.17, y0 + h * 0.2, cx + w * 0.17, y0 + h * 0.58), fill=(70, 0, 4, 255))
    dr.pieslice((cx - w * 0.32, y0 + h * 0.52, cx + w * 0.32, y0 + h * 1.08), 180, 360, fill=(70, 0, 4, 255))
    return im


def _noise(size, seed, radius):
    """Blobby noise (L, about 128): random pixels blurred, stretched to the whole range."""
    from PIL import Image, ImageFilter, ImageOps
    import random
    raw = Image.frombytes('L', size, random.Random(seed).randbytes(size[0] * size[1]))
    return ImageOps.autocontrast(raw.filter(ImageFilter.GaussianBlur(radius)))


def _ink(mask, radius, amount, seed):
    """A drawn mask (L) with the rough edge of ink on paper: blurred, pushed about by noise and
    cut again."""
    from PIL import ImageChops, ImageFilter
    noise = _noise(mask.size, seed, radius * 1.4).point(lambda v: max(0, min(255, int(128 + (v - 128) * amount))))
    pushed = ImageChops.add(mask.filter(ImageFilter.GaussianBlur(radius)), noise, 1, -128)
    return pushed.point(lambda v: 255 if v > 127 else 0).filter(ImageFilter.GaussianBlur(0.7))


def _stroke(draw, points, widths):
    """A brush stroke: discs along a path, their radius from widths(t), t 0..1."""
    n = len(points)
    for i, (x, y) in enumerate(points):
        r = widths(i / max(1, n - 1)) / 2
        draw.ellipse((x - r, y - r, x + r, y + r), fill=255)


def _bullseye(size, box):
    """The health bar's emblem as the April 2008 frames show it once sixty of them are laid over
    each other (the HUD stays, the city behind it blurs away): a heavy black ring drawn in ink
    with small ticks, a see-through light band in it scored with three fine white circles, and a
    black middle. Over the whole picture (the game's own emblem leaves a margin), so the bar
    starts at its edge."""
    from PIL import Image, ImageChops, ImageDraw
    import math
    k = 6
    w, h = size
    W = w * k
    cx = cy = W / 2
    R = W * 0.445

    def disc(r):
        m = Image.new('L', (W, W), 0)
        ImageDraw.Draw(m).ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
        return m
    black = ImageChops.subtract(disc(R), disc(R * 0.83))
    dr = ImageDraw.Draw(black)
    for a, reach in ((3, 1.0), (52, 0.55), (133, 0.9), (196, 0.75), (247, 0.6), (302, 0.85)):
        # the thorns: thin and pointed, unevenly round it (a single frame shows them sharp)
        t = math.radians(a - 90)
        tip = R * 0.97 + (W * 0.497 - R * 0.97) * reach
        half = math.radians(3.6)
        dr.polygon([(cx + R * 0.95 * math.cos(t - half), cy + R * 0.95 * math.sin(t - half)),
                    (cx + tip * math.cos(t), cy + tip * math.sin(t)),
                    (cx + R * 0.95 * math.cos(t + half), cy + R * 0.95 * math.sin(t + half))], fill=255)
    black = _ink(black, W * 0.006, 1.2, 11)
    middle = _ink(disc(R * 0.50), W * 0.012, 0.9, 12)
    band = ImageChops.subtract(disc(R * 0.84), disc(R * 0.47))
    lines = Image.new('L', (W, W), 0)
    dl = ImageDraw.Draw(lines)
    for rr in (0.775, 0.675, 0.575):
        r = R * rr
        dl.ellipse((cx - r, cy - r, cx + r, cy + r), outline=255, width=max(2, int(R * 0.024)))
    im = Image.new('RGBA', (W, W), (232, 232, 228, 0))
    im.putalpha(ImageChops.lighter(band.point(lambda v: v * EMBLEM_BAND // 255), lines.point(lambda v: v * 200 // 255)))
    ink = ImageChops.lighter(black, middle)
    im.paste((10, 8, 8, 255), (0, 0), ink)
    return im.resize(size, Image.LANCZOS)


EMBLEM_BAND = 95      # the see-through band's alpha (b21-b61: a solid white ring)


# The health bar's pictures share one big picture (the scan lines behind the map, 512 x 256,
# gone in the 2008 HUD): two bands along it, each repeated along the bar (see patch_health),
# and two smaller pieces in the rows they leave.
ATLAS = 'protohud__I1C3.dds'
ATLAS_FILL = (8, 64)     # the fill: its first row and height
ATLAS_WIRE = (96, 96)    # the wire over the empty bar (taller than the bar: the barbs stick out)
ATLAS_UNITS = 208        # the picture's width along the bar, in the HUD's units
ATLAS_SHADE = (76, 16, 64)   # the dark at the bar's start: its first row, rows and columns
ATLAS_THREADS = (198, 56)    # the threads beside the minimap's N (_north_threads)
FILL_KNOTS = 4               # knots of wire along the fill's picture
WIRE_SEED = 15               # the dice of the knots over the empty bar


def _health_atlas(size, box):
    """The 2008 health bar, drawn as ink: the fill, a glossy red bar bound with black wire that
    is knotted round it and sticks out past it; and the empty bar, see-through grey blocks with
    knots of barbed wire. Both repeat along the bar without a seam. In the picture's spare rows:
    the dark the fill comes out of the emblem with (ATLAS_SHADE) and the threads beside the
    minimap's N (ATLAS_THREADS), each with a shape of its own (patch_health, patch_minimap)."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    import math
    import random
    w, h = size
    k = 2
    W, H = w * k, h * k
    rnd = random.Random(2008)
    out = Image.new('RGBA', (W, H), (0, 0, 0, 0))

    def wave(parts):
        """A wave that closes over the picture's width: (cycles, amplitude, phase) summed."""
        return lambda x: sum(a * math.sin(2 * math.pi * n * x / W + ph) for n, a, ph in parts)

    # ---- the fill, from two hundred of the April 2008 frames laid over each other: a glossy,
    # pure red bar bound in black wire: wire along both its edges, knots unevenly apart where
    # it is wound round the bar, barbs past its edges, a loop hanging under it. (b26-b59:
    # paler and orange with a thin wire; b61: red beads in a black web, which it is not.)
    y0, bh = ATLAS_FILL[0] * k, ATLAS_FILL[1] * k
    yc = y0 + bh / 2
    top, bottom = y0 + bh * 0.17, y0 + bh * 0.83
    edge_t = wave([(5, bh * 0.012, 0.3), (11, bh * 0.010, 1.9)])
    edge_b = wave([(4, bh * 0.012, 2.2), (9, bh * 0.010, 0.7)])
    body = Image.new('L', (W, H), 0)
    ImageDraw.Draw(body).polygon([(x, top + edge_t(x)) for x in range(0, W + 1, 4)] +
                                 [(x, bottom + edge_b(x)) for x in range(W, -1, -4)], fill=255)
    shade = Image.new('RGB', (W, H), (0, 0, 0))
    ds = ImageDraw.Draw(shade)
    for y in range(int(y0), int(y0 + bh)):
        t = (y - top) / (bottom - top)
        gloss = max(0.0, 1 - abs(t - 0.34) * 3.6)
        dark = max(0.0, (t - 0.62) * 1.9)
        ds.line((0, y, W, y), fill=(int(226 + 29 * gloss - 70 * dark), int(6 + 34 * gloss), int(18 + 26 * gloss - 8 * dark)))
    mottle = _noise((W, H), 22, 14).point(lambda v: 205 + v * 50 // 255).convert('RGB')
    out.paste(ImageChops.multiply(shade, mottle), (0, 0), body)
    rim = body.filter(ImageFilter.MaxFilter(2 * k + 1))
    out.paste((40, 2, 6, 255), (0, 0), ImageChops.subtract(rim, body))        # a thin dark edge
    wire = Image.new('L', (W, H), 0)
    dw = ImageDraw.Draw(wire)
    body_h = bottom - top
    # Wire along both edges, heavier here, hair thin there.
    for edge, f, seed in ((top, edge_t, 0.4), (bottom, edge_b, 3.1)):
        pulse = wave([(3, 0.55, seed), (7, 0.30, seed * 2.3), (16, 0.15, seed * 0.7)])
        for x in range(0, W + 1, 2):
            r = max(0.0, bh * 0.024 * (0.8 + pulse(x))) + bh * 0.007
            y = edge + f(x)
            dw.ellipse((x - r, y - r, x + r, y + r), fill=255)
    # Knots where the wire is wound round the bar: a heavy turn across it, a lighter one the
    # other way, barbs sticking out past its edges. Unevenly apart, as in 2008.
    at = [W * (i + rnd.uniform(0.18, 0.82)) / FILL_KNOTS for i in range(FILL_KNOTS)]
    for i, x in enumerate(at):
        way = rnd.choice((-1, 1))
        lean = way * rnd.uniform(0.35, 0.70) * body_h
        n = 28
        out_t, out_b = bh * rnd.uniform(0.04, 0.12), bh * rnd.uniform(0.04, 0.13)
        pts = [(x - lean / 2 + lean * t / n + body_h * 0.10 * math.sin(2 * math.pi * t / n),
                top - out_t + (body_h + out_t + out_b) * t / n) for t in range(n + 1)]
        thick = bh * rnd.uniform(0.085, 0.125)
        _stroke(dw, pts, lambda t, thick=thick: thick * (0.55 + 0.6 * math.sin(math.pi * t)))
        lean2 = -way * rnd.uniform(0.5, 1.1) * body_h
        ox = rnd.uniform(-0.25, 0.25) * body_h
        pts = [(x + ox - lean2 / 2 + lean2 * t / n, top - bh * 0.03 + (body_h + bh * 0.06) * t / n) for t in range(n + 1)]
        thick = bh * rnd.uniform(0.045, 0.07)
        _stroke(dw, pts, lambda t, thick=thick: thick * (0.6 + 0.5 * math.sin(math.pi * t)))
        for j in range(rnd.choice((2, 3))):       # a scribble of loose turns about the knot
            sx, sy = x + rnd.uniform(-0.45, 0.45) * body_h, yc + rnd.uniform(-0.45, 0.45) * body_h
            ex, ey = x + rnd.uniform(-0.55, 0.55) * body_h, yc + rnd.uniform(-0.55, 0.55) * body_h
            bow = rnd.uniform(-0.25, 0.25) * body_h
            pts = [(sx + (ex - sx) * t / 14 + bow * math.sin(math.pi * t / 14), sy + (ey - sy) * t / 14) for t in range(15)]
            _stroke(dw, pts, lambda t: bh * 0.036)
        for j in range(rnd.choice((1, 2, 2))):    # barbs
            up = rnd.choice((-1, 1))
            bx = x + rnd.uniform(-0.35, 0.35) * body_h
            by = top if up < 0 else bottom
            tip = bh * rnd.uniform(0.09, 0.15)
            slant = rnd.uniform(-0.12, 0.12) * bh
            pts = [(bx + slant * t / 10, by - up * bh * 0.04 + up * (tip + bh * 0.04) * t / 10) for t in range(11)]
            _stroke(dw, pts, lambda t: bh * 0.06 * (1.0 - 0.8 * t))
    # Between some knots a thin strand slants across the bar; under one gap a loop hangs free.
    for i in range(FILL_KNOTS):
        x0, x1 = at[i], at[(i + 1) % FILL_KNOTS] + (W if i == FILL_KNOTS - 1 else 0)
        if i % 2 == 0:
            n = 40
            up = rnd.choice((-1, 1))
            pts = [(x0 + (x1 - x0) * t / n, yc + up * body_h * 0.5 * math.cos(math.pi * t / n)
                    + body_h * 0.06 * math.sin(3 * math.pi * t / n)) for t in range(n + 1)]
            for shift in (0, -W):               # (the last gap runs over the picture's end)
                _stroke(dw, [(x + shift, y) for x, y in pts], lambda t: bh * 0.034)
        if i == 1:
            n = 30
            xa, xb = x0 + (x1 - x0) * 0.22, x0 + (x1 - x0) * 0.70
            pts = [(xa + (xb - xa) * t / n, bottom - bh * 0.02 + bh * 0.16 * math.sin(math.pi * t / n) ** 0.8)
                   for t in range(n + 1)]
            _stroke(dw, pts, lambda t: bh * 0.040)
    band = Image.new('L', (W, H), 0)
    ImageDraw.Draw(band).rectangle((0, y0 - 2 * k, W, y0 + bh + 2 * k), fill=255)
    wire = ImageChops.multiply(_ink(wire, 2.0, 1.4, 23), band)
    out.paste((10, 4, 5, 255), (0, 0), wire)

    # ---- the wire over the empty bar (its own dice: the fill's drawing does not move its knots)
    rnd = random.Random(WIRE_SEED)
    y0, bh = ATLAS_WIRE[0] * k, ATLAS_WIRE[1] * k
    yc = y0 + bh / 2
    bar = ATLAS_FILL[1] * k   # the bar's own height in this band, about its middle
    blocks = Image.new('L', (W, H), 0)
    db = ImageDraw.Draw(blocks)
    x = 0
    edges = []
    while x < W:
        width = rnd.uniform(0.16, 0.30) * W
        x1 = min(W, x + width)
        if W - x1 < 0.12 * W:
            x1 = W
        db.rectangle((x + 5 * k, yc - bar * 0.36, x1 - 5 * k, yc + bar * 0.36), fill=255)
        edges.append(x1)
        x = x1
    blocks = blocks.filter(ImageFilter.GaussianBlur(1.2))
    out.paste((206, 206, 200, 62), (0, 0), blocks.point(lambda v: v))
    knots = Image.new('L', (W, H), 0)
    dk = ImageDraw.Draw(knots)
    hair = wave([(4, bh * 0.05, 1.0), (9, bh * 0.03, 2.5)])
    _stroke(dk, [(x, yc + bh * 0.06 + hair(x)) for x in range(0, W + 1, 2)], lambda t: 3.2 * k * 0.5 + 1.0)
    for i in range(3):       # (five in b26-b59: the 2008 bar's knots stand further apart)
        cx = W * (i + rnd.uniform(0.25, 0.75)) / 3
        for j in range(rnd.choice((2, 3, 3, 4))):
            lean = rnd.uniform(0.18, 0.5) * rnd.choice((-1, 1)) * bh
            up, down = bh * rnd.uniform(0.18, 0.46), bh * rnd.uniform(0.12, 0.36)
            ox = rnd.uniform(-0.12, 0.12) * bh
            n = 24
            curl = rnd.uniform(-0.10, 0.10) * bh
            pts = [(cx + ox - lean / 2 + lean * t / n + curl * math.sin(math.pi * t / n), yc - up + (up + down) * t / n)
                   for t in range(n + 1)]
            thick = bh * rnd.uniform(0.055, 0.10)
            _stroke(dk, pts, lambda t, thick=thick: thick * (0.35 + 1.0 * math.sin(math.pi * t) ** 0.7))
        # a hook off the knot
        hx = cx + rnd.choice((-1, 1)) * bh * rnd.uniform(0.25, 0.4)
        pts = [(cx + (hx - cx) * t / 16, yc + bh * 0.05 - bh * 0.16 * math.sin(math.pi * t / 16)) for t in range(17)]
        _stroke(dk, pts, lambda t: bh * 0.05 * (1.1 - 0.6 * t))
    band = Image.new('L', (W, H), 0)
    ImageDraw.Draw(band).rectangle((0, y0, W, y0 + bh), fill=255)
    knots = ImageChops.multiply(_ink(knots, 1.8, 1.5, 24), band)
    out.paste((10, 6, 6, 255), (0, 0), knots)

    # ---- the dark the 2008 bar comes out of its emblem with: black, clearing along its columns
    row, rows, cols = ATLAS_SHADE
    dark = Image.new('L', (W, H), 0)
    dd = ImageDraw.Draw(dark)
    for x in range(cols * k):
        u = x / (cols * k - 4 * k)
        dd.line((x, row * k, x, (row + rows) * k - 1), fill=int(240 * max(0.0, 1 - u) ** 1.4))
    out.paste((8, 2, 3, 255), (0, 0), dark)

    # ---- the threads beside the minimap's N
    row, rows = ATLAS_THREADS
    threads = _north_threads((W, rows * k))
    out.paste((10, 8, 8, 255), (0, row * k), threads)
    return out.resize(size, Image.LANCZOS)


def _eye(size, box, iris=(170, 170, 166)):
    """The awareness lens in the 2008 style: an eye in an ink disc (grey: nobody is looking)."""
    from PIL import Image, ImageDraw
    import math
    k = 8
    w, h = size
    W = w * k
    cx = cy = W / 2
    disc = Image.new('L', (W, W), 0)
    r = W * 0.40
    ImageDraw.Draw(disc).ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
    disc = _ink(disc, W * 0.012, 1.5, 31)
    im = Image.new('RGBA', (W, W), (10, 8, 8, 0))
    im.putalpha(disc)
    # the eye: two arcs meeting at its corners
    white = Image.new('L', (W, W), 0)
    dw = ImageDraw.Draw(white)
    half, lift = W * 0.30, W * 0.19
    pts = [(cx - half + 2 * half * t / 40, cy - lift * math.sin(math.pi * t / 40)) for t in range(41)]
    pts += [(cx + half - 2 * half * t / 40, cy + lift * 0.85 * math.sin(math.pi * t / 40)) for t in range(41)]
    dw.polygon(pts, fill=255)
    white = _ink(white, W * 0.008, 1.2, 32)
    im.paste((236, 236, 232, 255), (0, 0), white)
    d = ImageDraw.Draw(im)
    for rr, c in ((0.135, iris + (255,)), (0.060, (10, 8, 8, 255))):
        d.ellipse((cx - W * rr, cy - W * rr, cx + W * rr, cy + W * rr), fill=c)
    return im.resize(size, Image.LANCZOS)


def _iris(colour):
    """The lens's flare: the eye's iris in a colour (somebody is looking: amber; alert: red)."""
    def draw(size, box):
        from PIL import Image, ImageDraw
        k = 8
        W = size[0] * k
        cx = cy = W / 2
        im = Image.new('RGBA', (W, W), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for rr, c in ((0.150, colour + (255,)), (0.060, (10, 8, 8, 255))):
            d.ellipse((cx - W * rr, cy - W * rr, cx + W * rr, cy + W * rr), fill=c)
        d.ellipse((cx - W * 0.10, cy - W * 0.11, cx - W * 0.05, cy - W * 0.06), fill=(255, 255, 255, 200))
        return im.resize(size, Image.LANCZOS)
    return draw


MAP_STREET = (190, 190, 186)     # the 2008 map's streets: flat light grey, no outline
MAP_BLOCK = (34, 33, 33)         # its blocks: dark charcoal ...
MAP_BLOCK_ALPHA = 205            # ... a little see-through: the ground shows in the minimap


def _grey_map(original, street_colour=None, block_colour=None, block_alpha=None):
    """The city map (the minimap's and the pause map's picture) as in 2008: flat light grey
    streets (as wide as the game's with their outlines) with a rough, inked edge on dark charcoal blocks that let the ground through a little;
    the game's has narrower mid grey streets with light outlines on black. (Other colours: the
    alpha mod's map, scripts/proto_alpha.py.)"""
    street_colour, block_colour = street_colour or MAP_STREET, block_colour or MAP_BLOCK
    block_alpha = MAP_BLOCK_ALPHA if block_alpha is None else block_alpha

    def f(image):
        from PIL import Image, ImageChops, ImageFilter
        w, h = original.size
        alpha = original.getchannel('A')
        land = alpha.point(lambda a: 255 if a >= 192 else 0)
        light = original.convert('RGB').convert('L')
        street = ImageChops.multiply(light.point(lambda v: 255 if v >= 100 else 0), land)
        street = ImageChops.multiply(_ink(street, 0.9, 0.7, 2008), land)   # (with its outline: wider)
        park = ImageChops.multiply(light.point(lambda v: min(255, v * 4)), land)   # dark paths stay faint
        grain = _noise((w, h), 2010, 0.8).point(lambda v: 128 + (v - 128) // 12)
        block = Image.merge('RGB', [ImageChops.add(Image.new('L', (w, h), c), park.point(lambda v: v // 10), 1, 0)
                                    for c in block_colour])
        road = Image.merge('RGB', [ImageChops.add(Image.new('L', (w, h), c), grain, 1, -128) for c in street_colour])
        rgb = Image.composite(road, block, street)
        a = Image.composite(alpha, Image.composite(Image.new('L', (w, h), block_alpha), alpha, land), street)
        out = Image.composite(rgb, original.convert('RGB'), land)
        out.putalpha(a)
        return out
    return f


def _red_icon(original):
    """A disguise's icon (soldier, Alex, tank, helicopter) in the 2008 style: the black figure turns
    a light red, its pale outline a dark red, for the red disc behind it (_disguise_disc)."""
    def f(image):
        px = image.load()
        w, h = image.size
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                if not a:
                    continue
                light = (r + g + b) / (3 * 255)  # 0: the figure, 1: its outline
                px[x, y] = (int(250 - 150 * light), int(150 - 150 * light), int(150 - 150 * light), a)
        return image
    return f


def _disguise_disc(size, box):
    """The disguise's disc (the ring behind the icons by the minimap): a red disc with a rough dark
    rim, as the 2008 one."""
    from PIL import Image, ImageDraw, ImageFilter
    import math
    import random
    w, h = size
    k = 2
    im = Image.new('RGBA', (w * k, h * k), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    cx, cy = (box[0] + box[2]) / 2 * k, (box[1] + box[3]) / 2 * k
    outer = (box[2] - box[0]) / 2 * k * 0.97
    dr.ellipse((cx - outer, cy - outer, cx + outer, cy + outer), fill=(120, 6, 8, 255))
    inner = outer * 0.86
    dr.ellipse((cx - inner, cy - inner, cx + inner, cy + inner), fill=(205, 28, 30, 255))
    rnd = random.Random(2008)
    for _ in range(46):  # scratches along the rim
        a = rnd.uniform(0, 2 * math.pi)
        r0 = rnd.uniform(inner * 0.92, outer)
        length = rnd.uniform(0.06, 0.18) * outer
        turn = a + math.pi / 2 + rnd.uniform(-0.6, 0.6)
        x0, y0 = cx + r0 * math.cos(a), cy + r0 * math.sin(a)
        dr.line((x0, y0, x0 + length * math.cos(turn), y0 + length * math.sin(turn)),
                fill=(70, 0, 2, 255), width=max(1, int(outer * rnd.uniform(0.02, 0.04))))
    mask = Image.new('L', im.size, 0)
    ImageDraw.Draw(mask).ellipse((cx - outer, cy - outer, cx + outer, cy + outer), fill=255)
    im.putalpha(Image.composite(im.getchannel('A'), Image.new('L', im.size, 0), mask))
    return im.filter(ImageFilter.SMOOTH).resize(size, Image.LANCZOS)


def _gold_icon(original):
    """A power's icon on the power wheel in the 2008 style: the black figure gold, its pale outline
    a faint dark brown."""
    def f(image):
        px = image.load()
        w, h = image.size
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                if not a:
                    continue
                light = (r + g + b) / (3 * 255)
                if light < 0.5:
                    t = light * 2
                    px[x, y] = (int(232 - 60 * t), int(172 - 50 * t), int(48 - 20 * t), a)
                else:
                    px[x, y] = (70, 40, 6, int(a * 0.55))
        return image
    return f


def _orange_icon(original):
    """The chosen power's icon (an outline, animated in): orange, as in the 2008 wheel."""
    def f(image):
        px = image.load()
        w, h = image.size
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                if a:
                    light = (r + g + b) / (3 * 255)
                    px[x, y] = (255, int(90 + 80 * light), int(20 + 40 * light), a)
        return image
    return f


def _smoke(size, box, ring=None, seed=2008):
    """A soft cloud of smoke (white, its colour set by the movie), or a ring of it (ring: the
    ring's radius and width as parts of the half size)."""
    from PIL import Image, ImageDraw, ImageFilter
    import math
    import random
    w, h = size
    rnd = random.Random(seed)
    im = Image.new('L', size, 0)
    dr = ImageDraw.Draw(im)
    cx, cy = w / 2, h / 2
    half = min(w, h) / 2
    for _ in range(140 if ring else 40):
        if ring:
            a = rnd.uniform(0, 2 * math.pi)
            r = half * (ring[0] + rnd.uniform(-ring[1], ring[1]) * 0.6)
            x, y = cx + r * math.cos(a), cy + r * math.sin(a)
            rr = half * ring[1] * rnd.uniform(0.4, 0.9)
        else:
            a = rnd.uniform(0, 2 * math.pi)
            r = half * rnd.uniform(0, 0.35)
            x, y = cx + r * math.cos(a), cy + r * math.sin(a)
            rr = half * rnd.uniform(0.2, 0.45)
        dr.ellipse((x - rr, y - rr, x + rr, y + rr), fill=rnd.randint(40, 90))
    im = im.filter(ImageFilter.GaussianBlur(half * 0.08))
    # keep it inside the picture
    mask = Image.new('L', size, 0)
    ImageDraw.Draw(mask).ellipse((2, 2, w - 3, h - 3), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(half * 0.06))
    from PIL import ImageChops
    alpha = ImageChops.multiply(im.point(lambda v: min(255, int(v * (3.2 if ring else 2)))), mask)
    out = Image.new('RGBA', size, (255, 255, 255, 0))
    out.putalpha(alpha)
    return out


def _smoke_blob(size, box):
    return _smoke(size, box)


def _smoke_ring(size, box):
    """The power wheel's ring of dark smoke (black, through the nodes), see patch_powers."""
    im = _smoke(size, box, ring=(0.78, 0.2), seed=7)
    from PIL import Image
    black = Image.new('RGBA', size, (14, 12, 12, 0))
    black.putalpha(im.getchannel('A'))
    return black


# name: (how it is drawn, from the size and the original's picture box), or a filter of the original
BETA_PICTURES = {
    'protohud__I1D0.dds': _ring,       # the minimap's ring
    ATLAS: _health_atlas,              # the scan lines behind the map (gone): the health bar
    'protohud__I1D3.dds': _north,      # the N
    'protohud__I1D7.dds': _clear,      # the awareness meter's arc (none in 2008)
    'protohud__I1DC.dds': _clear,
    'protohud__I1E3.dds': _clear,
    'protohud__I1E6.dds': _eye,        # the awareness lens: an ink eye
    'protohud__I1ED.dds': _iris((250, 196, 20)),   # ... looked at: its iris amber
    'protohud__I1EF.dds': _iris((226, 22, 22)),    # ... alert: red
    'protohud__I1F3.dds': _clear,      # the lens's grille
    'protohud__I1F6.dds': _clear,      # the shutter's blades
    'protohud__I10F.dds': _clear,      # the critical mass strip by the bar
    'protohud__IF0.dds': _bullseye,    # the health bar's emblem
}
BETA_FILTERS = {'protohud__I1C7.dds': _grey_map,
                # the disguises' icons by the minimap (I208, shared with other pictures, stays)
                'protohud__I204.dds': _red_icon, 'protohud__I206.dds': _red_icon,
                'protohud__I20A.dds': _red_icon, 'protohud__I20C.dds': _red_icon}
BETA_PICTURES['protohud__I200.dds'] = _disguise_disc
# The power wheel (see patch_powers)
for _n in ('I9', 'IB', 'ID', 'IF', 'I11', 'I13', 'I15', 'I17', 'I19', 'I21'):
    BETA_FILTERS['protohud__%s.dds' % _n] = _gold_icon
for _n in ('I34', 'I36', 'I38', 'I3A', 'I3C', 'I3E', 'I40', 'I42', 'I44', 'I46', 'I48', 'I4A'):
    BETA_FILTERS['protohud__%s.dds' % _n] = _orange_icon
BETA_PICTURES['protohud__I31.dds'] = _smoke_blob   # the chosen power's wedge: red smoke
BETA_PICTURES['protohud__I50.dds'] = _smoke_blob   # under the chosen power: red smoke
BETA_PICTURES['protohud__I54.dds'] = _smoke_ring   # the chosen power's ring: the wheel's smoke
BETA_PICTURES['protohud__I59.dds'] = _clear        # the wheel's side arcs (none in 2008)
# The quick select (keys 1-4: the powers' slots over the wheel's place): the slot's flash, a red
# wedge, is red smoke as under the wheel's chosen power; its cream outline goes (patch_quick_select)
BETA_PICTURES['protohud__I25.dds'] = _smoke_blob
BETA_PICTURES['protohud__I27.dds'] = _clear


BETA_PICTURES[POPUP_PICTURE] = _bracket               # the piece by the health bar: the popup's bracket (patch_popup)


def _menu_bar(size, box):
    """The pause menu's selection (see patch_pause): the health bar's fill, flesh bound in barbed
    wire, in the picture's top quarter, the rest clear. Its red is drawn as magenta, the colour
    the menus' film pass (post_process.frag) turns back to red while all else goes grey."""
    from PIL import Image
    w, h = size
    row, rows = ATLAS_FILL
    band = _health_atlas((512, 256), None).crop((0, row, 512, row + rows)).resize((w, h // 4), Image.LANCZOS)
    r, g, b, a = band.split()
    band = Image.merge('RGBA', (r, g.point(lambda v: v // 3), r, a))  # red -> magenta, black stays
    out = Image.new('RGBA', size, (0, 0, 0, 0))
    out.paste(band, (0, 0))
    return out


# The pause menu's own pictures (fe_pause): its list's backing gradient, hidden by patch_pause,
# carries the selection's bar.
PAUSE = 'protoingamepause.gfx'
PAUSE_BAR = 'protoingamepause__I41.dds'
PAUSE_PICTURES = {PAUSE_BAR: _menu_bar}
PAUSE_PLATE = 'protoingamepause__I44.dds'   # over the pause list: the GENTEK plate
PAUSE_TICKS = 'protoingamepause__I5D.dds'   # the marks down the screen's sides
PAUSE_ROW = 'protosave__I1.dds'             # the glow under a chosen row or tab (shared by the pause screens)
PAUSE_BACKS = ('protoingamepause__I47.dds', 'protoingamepause__I4A.dds')   # the boxes behind the list's buttons
PAUSE_TEXT = {'unhighlight': 0xD2D2D2, 'disabled': 0x767676}   # the list's other buttons: readable, in white
TITLE_WIDTH = 152    # the title over the pause list, in the picture's pixels (the list is as wide)

# The front end's pictures (fe_frontend): the columns of terminal art beside the menus (a kinked
# line, numbers, blocks) become a strand of barbed wire (_wire_strand).
FRONT_PACKAGE = 'fe_frontend.p3d.rz'
FRONT_LOGO = 'protomainmenu__I22.dds'       # the game's own [PROTOTYPE]
WIRE_INK = (200, 200, 194)


def package_picture(data, name):
    """A package's picture (upright, with its alpha), or None."""
    import launcher_art
    import proto_prompts
    found = []

    def walk(start, end, current):
        for cid, pos, header, total in proto_prompts.chunks(data, start, end):
            if cid == 0x19000:
                current = proto_prompts.pstring(data, pos + 12)[0]
            if cid == 0x19002 and current == name:
                found.append(data[pos + 16:pos + total])
            elif header < total and cid in (0x19000, 0x19001):
                walk(pos + header, pos + total, current)
    walk(12, len(data), None)
    try:
        return launcher_art.decode(found[0], alpha=True) if found and found[0][:4] == b'GNF ' else None
    except (ValueError, IndexError, struct.error):
        return None


def _title(logo):
    """The pause list's head: the player's own [PROTOTYPE] (the main menu's picture), in white,
    where the GENTEK plate was."""
    def draw(size, box):
        from PIL import Image
        out = Image.new('RGBA', size, (0, 0, 0, 0))
        art = _white_logo(logo, min(TITLE_WIDTH, size[0] - 8), size[1] - 4)
        out.paste(art, ((box[0] + box[2] - art.width) // 2, (box[1] + box[3] - art.height) // 2))
        return out
    return draw


def _white_logo(logo, width, height=None):
    """The game's logo cut to its ink, in white, `width` across (less when it would be taller
    than `height`)."""
    from PIL import Image, ImageOps
    art = logo.crop(logo.getchannel('A').point(lambda a: 255 if a > 40 else 0).getbbox() or (0, 0) + logo.size)
    w, h = width, max(1, round(art.height * width / art.width))
    if height is not None and h > height:
        w, h = max(1, round(art.width * height / art.height)), height
    art = art.resize((w, h), Image.LANCZOS)
    grey = ImageOps.grayscale(art.convert('RGB')).point(lambda v: min(255, int(v * 1.15)))
    return Image.merge('RGBA', (grey, grey, grey, art.getchannel('A')))


def _row_bar(size, box):
    """The glow under a chosen row or tab of the pause screens as the bar bound in barbed wire
    (the pause list's, _menu_bar): over the glow's own reach (`box`), its ends fading out."""
    from PIL import Image, ImageChops, ImageDraw
    left, top, right, bottom = box
    w, h = max(8, right - left), max(8, bottom - top)
    row, rows = ATLAS_FILL
    band = _health_atlas((512, 256), None).crop((0, row, min(512, round(w * rows / h)), row + rows))
    band = band.resize((w, h), Image.LANCZOS)
    r, g, b, a = band.split()
    fade = Image.new('L', (w, h), 255)
    draw = ImageDraw.Draw(fade)
    for x in range(min(10, w // 4)):
        shade = 255 * (x + 1) // (min(10, w // 4) + 1)
        draw.line([(x, 0), (x, h)], fill=shade)
        draw.line([(w - 1 - x, 0), (w - 1 - x, h)], fill=shade)
    band = Image.merge('RGBA', (r, g.point(lambda v: v // 3), r, ImageChops.multiply(a, fade)))
    out = Image.new('RGBA', size, (0, 0, 0, 0))
    out.paste(band, (left, top))
    return out


def _emblem_mark(size, box):
    """The mark behind the pause screens (GENTEK's hexagons): the 2008 health bar's emblem as
    one ink, its white ring left clear, so it reads as a target whatever tint a screen gives it."""
    from PIL import Image
    emblem = _bullseye(size, (0, 0) + tuple(size))
    dark = emblem.convert('RGB').convert('L').point(lambda v: 255 if v < 110 else 0)
    alpha = Image.composite(emblem.getchannel('A'), Image.new('L', emblem.size, 0), dark)
    out = Image.new('RGBA', size, (0, 0, 0, 0))
    out.putalpha(alpha)
    return out


PERMANENT_PACKAGE = 'fe_permanent.p3d.rz'
PERMANENT_PICTURES = {'protoblackfade__I9.dds': _emblem_mark}   # (and the minimap's areas: below)


def _red_corner(original):
    """A preview's corner bracket (a thin dark line down two sides of a 16 x 16 picture) heavier
    and in the mark's colour: the red corners about a picture."""
    def draw(image):
        from PIL import Image, ImageFilter
        ink = original.getchannel('A').point(lambda a: 255 if a > 40 else 0).filter(ImageFilter.MaxFilter(3))
        out = Image.new('RGBA', image.size, (MARK >> 16, (MARK >> 8) & 255, MARK & 255, 0))
        out.putalpha(ink)
        return out
    return draw


class _Glyph:
    """A badge's white sign drawn in unit coordinates (-1..1 across the badge, y down) on a big
    mask; `cut` draws holes back into it (the eyes of a skull, the gaps of a sign)."""

    def __init__(self, size):
        from PIL import Image, ImageDraw
        self.n = size
        self.white = Image.new('L', (size, size), 0)
        self.cuts = Image.new('L', (size, size), 0)
        self._w, self._c = ImageDraw.Draw(self.white), ImageDraw.Draw(self.cuts)

    def p(self, x, y):
        return ((x + 1) / 2 * self.n, (y + 1) / 2 * self.n)

    def d(self, cut):
        return self._c if cut else self._w

    def poly(self, points, cut=False):
        self.d(cut).polygon([self.p(x, y) for x, y in points], fill=255)

    def circle(self, x, y, r, cut=False):
        (a, b), k = self.p(x, y), r * self.n / 2
        self.d(cut).ellipse((a - k, b - k, a + k, b + k), fill=255)

    def line(self, points, width, cut=False):
        pts = [self.p(x, y) for x, y in points]
        w = max(1, round(width * self.n / 2))
        self.d(cut).line(pts, fill=255, width=w, joint='curve')
        for x, y in pts[:1] + pts[-1:]:
            self.d(cut).ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=255)

    def mask(self):
        from PIL import ImageChops
        return ImageChops.subtract(self.white, self.cuts)


def _star_points(cx, cy, r_out, r_in, n=5, turn=-90):
    import math
    out = []
    for i in range(n * 2):
        r = r_out if i % 2 == 0 else r_in
        a = math.radians(turn + i * 180 / n)
        out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return out


def _g_arrow(g):        # go to: a heavy arrow down
    g.poly([(-0.17, -0.55), (0.17, -0.55), (0.17, 0.0), (0.42, 0.0), (0.0, 0.5), (-0.42, 0.0), (-0.17, 0.0)])


def _g_star(g):         # a mission
    g.poly(_star_points(0, 0.03, 0.58, 0.24))


def _g_head(g):         # the Web of Intrigue: a head from the side, its brain marked, as the game's
    import math             # (b22-b74: a hooded figure, its face in shadow)
    g.circle(-0.1, -0.16, 0.48)
    g.poly([(0.2, -0.5), (0.38, -0.28), (0.4, -0.06), (0.58, 0.12), (0.4, 0.16), (0.42, 0.28), (0.34, 0.46),
            (0.06, 0.48), (0.08, 0.66), (-0.36, 0.66), (-0.34, 0.2), (-0.5, -0.1)])
    for r, a0, a1 in ((0.3, 150, 400), (0.14, -30, 220)):       # the brain: two folds cut into the crown
        g.line([(-0.12 + r * math.cos(math.radians(a)), -0.2 + r * 0.85 * math.sin(math.radians(a)))
                for a in range(a0, a1, 12)], 0.07, cut=True)


def _g_radio(g):        # a radio alert: a mast and its waves
    g.circle(-0.05, 0.1, 0.12)
    g.line([(-0.05, 0.1), (-0.05, 0.55)], 0.12)
    for r in (0.3, 0.5):
        import math
        for side in (-1, 1):
            pts = [(-0.05 + side * r * math.cos(math.radians(a)), 0.1 - r * math.sin(math.radians(a)))
                   for a in range(-35, 40, 8)]
            g.line(pts, 0.09)


def _g_foot(g):         # running: a bare footprint
    g.poly([(-0.16, -0.16), (0.2, -0.2), (0.28, 0.04), (0.2, 0.3), (0.08, 0.56), (-0.14, 0.56), (-0.1, 0.3), (-0.24, 0.06)])
    for x, y, r in ((-0.17, -0.42, 0.12), (0.03, -0.48, 0.1), (0.18, -0.45, 0.085), (0.3, -0.36, 0.07), (0.38, -0.24, 0.06)):
        g.circle(x, y, r)


def _g_wing(g):         # gliding: a spread wing, its feathers' points along its trailing edge
    g.poly([(-0.58, 0.12), (-0.44, -0.16), (-0.2, -0.38), (0.12, -0.5), (0.58, -0.5),
            (0.36, -0.3), (0.5, -0.24), (0.24, -0.08), (0.36, 0.02), (0.06, 0.12),
            (0.14, 0.26), (-0.14, 0.24), (-0.12, 0.42), (-0.36, 0.3)])
    for a, b in (((0.3, -0.36), (-0.1, -0.2)), ((0.18, -0.16), (-0.2, -0.02)), ((0.0, 0.06), (-0.3, 0.14))):
        g.line([a, b], 0.04, cut=True)


def _g_blast(g):        # a war: a jagged burst
    import random
    rnd = random.Random(31)
    pts = []
    for i in range(14):
        import math
        a = math.radians(-90 + i * 360 / 14)
        r = (0.6 if i % 2 == 0 else 0.26) * rnd.uniform(0.85, 1.1)
        pts.append((r * math.cos(a), 0.03 + r * math.sin(a)))
    g.poly(pts)
    g.circle(0, 0.03, 0.12, cut=True)


def _g_skull(g, bones=False):   # a kill: a skull (with crossed bones: a target to destroy)
    """A mean skull: a broad crown, slanted sockets, a narrow jaw (b22-b74: a round head with
    round eyes, which read as a toy's)."""
    if bones:
        for a, b in (((-0.62, -0.5), (0.62, 0.6)), ((0.62, -0.5), (-0.62, 0.6))):
            g.line([a, b], 0.13)
            for x, y in (a, b):     # a bone's two knobs
                g.circle(x - 0.05 * (1 if x > 0 else -1), y, 0.09)
                g.circle(x, y - 0.05 * (1 if y > 0 else -1), 0.09)
    k = 0.8 if bones else 1.0

    def scaled(points):
        return [(x * k, y * k) for x, y in points]
    g.poly(scaled([(-0.5, -0.2), (-0.44, -0.44), (-0.26, -0.6), (0.0, -0.66), (0.26, -0.6), (0.44, -0.44), (0.5, -0.2),
                   (0.46, 0.06), (0.3, 0.2), (0.26, 0.56), (-0.26, 0.56), (-0.3, 0.2), (-0.46, 0.06)]))
    for side in (-1, 1):
        g.poly(scaled([(side * 0.38, -0.22), (side * 0.1, -0.1), (side * 0.1, 0.08), (side * 0.3, 0.1),
                       (side * 0.4, -0.02)]), cut=True)
    g.poly(scaled([(0.0, 0.1), (-0.08, 0.28), (0.08, 0.28)]), cut=True)
    for x in (-0.13, 0.0, 0.13):
        g.line(scaled([(x, 0.4), (x, 0.6)]), 0.05 * k, cut=True)


def _g_helmet(g):       # the military: a soldier's helmet
    g.poly([(-0.55, 0.22), (-0.5, -0.05), (-0.36, -0.3), (-0.14, -0.44), (0.14, -0.44), (0.36, -0.3), (0.5, -0.05), (0.55, 0.22)])
    g.poly([(-0.62, 0.22), (0.62, 0.22), (0.58, 0.36), (-0.58, 0.36)])
    g.line([(-0.36, 0.04), (0.36, 0.04)], 0.06, cut=True)


def _g_biohazard(g):    # the infected: three crescents about a ring
    import math
    for k in range(3):
        a = math.radians(-90 + 120 * k)
        c, sn = math.cos(a), math.sin(a)
        g.circle(0.26 * c, 0.04 + 0.26 * sn, 0.29)
        g.circle(0.38 * c, 0.04 + 0.38 * sn, 0.2, cut=True)
        g.line([(0.04 * c, 0.04 + 0.04 * sn), (0.2 * c, 0.04 + 0.2 * sn)], 0.06, cut=True)
    g.circle(0, 0.04, 0.1, cut=True)


def _hexagon(cx, cy, r, turn=0):
    import math
    return [(cx + r * math.cos(math.radians(turn + 60 * i)), cy + r * math.sin(math.radians(turn + 60 * i)))
            for i in range(6)]


def _g_hive(g):         # a hive: its cells
    import math
    cells = [(0, 0)] + [(0.36 * math.cos(math.radians(30 + 60 * i)), 0.36 * math.sin(math.radians(30 + 60 * i)))
                        for i in range(6)]
    for x, y in cells:
        g.poly(_hexagon(x, y + 0.02, 0.18))


def _g_base(g):         # a military base: a star over two chevrons
    g.poly(_star_points(0, -0.28, 0.3, 0.13))
    for y in (0.08, 0.3):
        g.poly([(-0.48, y), (0, y + 0.2), (0.48, y), (0.48, y + 0.13), (0, y + 0.33), (-0.48, y + 0.13)])


def _g_protect(g):      # protect: a shield with a cross
    g.poly([(-0.46, -0.48), (0.46, -0.48), (0.42, 0.08), (0.24, 0.36), (0, 0.55), (-0.24, 0.36), (-0.42, 0.08)])
    g.line([(0, -0.34), (0, 0.32)], 0.14, cut=True)
    g.line([(-0.28, -0.08), (0.28, -0.08)], 0.14, cut=True)


def _g_dna(g):          # the Web of Intrigue: a twisted strand
    import math
    for phase in (0, math.pi):
        g.line([(0.3 * math.sin(t * 2.4 * math.pi + phase), -0.55 + t * 1.1) for t in [k / 24 for k in range(25)]], 0.1)
    for k in range(1, 9):
        t = k / 9
        x = 0.3 * math.sin(t * 2.4 * math.pi)
        g.line([(-x, -0.55 + t * 1.1), (x, -0.55 + t * 1.1)], 0.05)


# (sign, an objective's) of each pause map icon. The game's own tell an objective by its plate (a
# hexagon; I4C is a red skull with none): here by its colour, as on the minimap (below).
MAP_ICONS = {
    'I10': (_g_arrow, True), 'I13': (_g_star, True), 'I16': (_g_head, False),
    'I24': (_g_radio, False), 'I27': (_g_foot, False), 'I2B': (_g_wing, False),
    'I2F': (_g_blast, False), 'I33': (_g_skull, False), 'I37': (_g_helmet, False),
    'I3B': (_g_biohazard, False), 'I41': (_g_arrow, False), 'I45': (_g_hive, False),
    'I48': (_g_base, False), 'I4C': (lambda g: _g_skull(g, bones=True), True),
    'IA': (_g_protect, True), 'ID': (_g_dna, True),
}


def _centred(mask, span):
    """A sign's mask moved to the middle of the picture and scaled so its longer side is `span`
    of the picture's width: the drawings are made by hand and are not all centred or alike."""
    from PIL import Image
    box = mask.getbbox()
    if box is None:
        return mask
    art = mask.crop(box)
    k = span * mask.width / max(art.width, art.height)
    art = art.resize((max(1, round(art.width * k)), max(1, round(art.height * k))), Image.LANCZOS)
    out = Image.new('L', mask.size, 0)
    out.paste(art, ((mask.width - art.width) // 2, (mask.height - art.height) // 2))
    return out


# The minimap's icons (fe_permanent, 32 x 32): the game's set as the April 2008 build would have
# drawn it. That build's marks are flat red signs with no plate about them (the marker over a
# target in its video: red chevrons and an arrow, nothing behind them), and its HUD is ink:
# so each icon is its sign alone, cut by hand, in the HUD's red with a line of black ink about
# it; the mission's objectives are white, to stand out among the events. The signs are the
# game's own subjects (the strand, the wing, the footprint, the burst, the skull, ...), the
# same as on the pause map's tags.
#   b40-b71: the pause map's tags at 32 pixels, a black plate with a small red sign ("somehow
#   strange": black blobs on the ring, the sign too small). b72: flat red discs ("not in the
#   style at all"). b73: the game's icons with red for their white ("edit them to what they
#   would be in the beta"). The plateless signs were shown beside the others and liked.
# The pause map's icons (fe_pause, 128 x 128) are the same marks (b76: "the same look as on the
# minimap"; b22-b75 they were tags, a black plate with a light edge and a red sign). Their red
# is the mark's magenta, which the menus' film shows as the mod's red.
# Red and black, or white and black: two colours to an icon, which is what a block of the
# compressed picture holds. The bases, the hives, the enemies' dots and the strike team's
# sight stay the game's.
MINIMAP_RED = 0xC41618
MINIMAP_WHITE = (236, 232, 224)
MINIMAP_INK = (16, 14, 14)
MINIMAP_SIGN = 0.76         # a sign's longer side, of the icon's width
MINIMAP_LINE = 0.047        # the ink about it, of the icon's width (a pixel and a half of 32)


def _g_triangle(g):     # a target to kill: the game's own mark for it, a point down
    g.poly([(-0.6, -0.45), (0.6, -0.45), (0.0, 0.55)])


MINIMAP_ICONS = {
    'event_consume': _g_dna, 'event_glide': _g_wing, 'event_goto': _g_arrow, 'event_infected': _g_biohazard,
    'event_kill': _g_skull, 'event_locomotion': _g_foot, 'event_military': _g_helmet, 'event_war': _g_blast,
    'event_woi': _g_head,
    'objective_consume': _g_dna, 'objective_goto': _g_arrow, 'objective_kill': _g_triangle,
    'objective_kill_large': lambda g: _g_skull(g, bones=True), 'objective_mission': _g_star,
    'objective_protect': _g_protect,
}


def _by_hand(mask, seed, wander):
    """A mask's outline as cut by hand: pushed in and out a little by a coarse noise (the same
    for the same seed)."""
    import random
    from PIL import Image, ImageChops, ImageFilter
    rnd = random.Random(seed)
    n = mask.width
    coarse = Image.frombytes('L', (n // 8, n // 8), bytes(rnd.randrange(64, 192) for _ in range((n // 8) ** 2)))
    soft = mask.filter(ImageFilter.GaussianBlur(wander))
    cut = ImageChops.add(soft, coarse.resize((n, n), Image.BICUBIC), 1, -128)
    return cut.point(lambda v: 255 if v > 127 else 0).filter(ImageFilter.GaussianBlur(1.2))


def _ink_mark(sign, seed, colour=None):
    """A minimap or pause map icon (above): the sign in `colour` (the mark's by default: red after
    the menus' film), a line of ink about it, nothing behind."""
    def draw(size, box):
        from PIL import Image, ImageFilter
        fill = (MARK >> 16, (MARK >> 8) & 255, MARK & 255) if colour is None else colour
        n = 512
        glyph = _Glyph(n)
        sign(glyph)
        mark = _by_hand(_centred(glyph.mask(), MINIMAP_SIGN), seed, 4)
        # the sign grown by the line's width: blurred and cut low (a blur of s grows a straight
        # edge by 1.42 s at a cut of 20 in 255; a rank filter this wide takes a second an icon)
        grown = mark.filter(ImageFilter.GaussianBlur(MINIMAP_LINE * n / 1.42)).point(lambda v: 255 if v > 20 else 0)
        ink = _by_hand(grown, seed + 1, 6)
        picture = Image.new('RGB', (n, n), MINIMAP_INK)
        picture.paste(fill, (0, 0), mark)
        side = min(size)
        out = Image.new('RGB', size, MINIMAP_INK)       # ink under the clear too: no pale fringe
        out.paste(picture.resize((side, side), Image.LANCZOS), (0, 0))
        alpha = Image.new('L', size, 0)
        alpha.paste(ink.resize((side, side), Image.LANCZOS), (0, 0))
        out.putalpha(alpha)
        return out
    return draw


MINIMAP_PICTURES = {f'hud_minimap_{name}_diffuse.dds':
                    _ink_mark(sign, 400 + i, MINIMAP_WHITE if name.startswith('objective')
                                  else (MINIMAP_RED >> 16, (MINIMAP_RED >> 8) & 255, MINIMAP_RED & 255))
                    for i, (name, sign) in enumerate(MINIMAP_ICONS.items())}
# The areas the minimap lays over its map (the zones' colour over whole districts, the events' discs
# and rings): the 2008 minimap is its grey streets alone. The pause map keeps its own.
MINIMAP_AREAS = ('areacircle', 'arearectangle', 'arearing')
MINIMAP_PICTURES.update({f'hud_minimap_{name}_diffuse.dds': _clear for name in MINIMAP_AREAS})
PERMANENT_PICTURES.update(MINIMAP_PICTURES)


PAUSE_FILTERS = {'protopausevideo__I29.dds': _red_corner}
MAP_PICTURES = {f'protomap__{name}.dds':
                _ink_mark(sign, 300 + i, MINIMAP_WHITE if objective else None)
                for i, (name, (sign, objective)) in enumerate(MAP_ICONS.items())}
FRONT_CORNERS = {'protovideooption__ID.dds': _red_corner}


def pause_pictures(front=None):
    """The pause package's pictures: the bar (the list's and the rows'), no marks down the sides
    and, with the front end's package (`front`, its bytes), the title."""
    pictures = dict(PAUSE_PICTURES)
    pictures[PAUSE_TICKS] = _clear
    pictures[PAUSE_ROW] = _row_bar
    pictures.update(MAP_PICTURES)
    logo = package_picture(front, FRONT_LOGO) if front else None
    if logo is not None:
        pictures[PAUSE_PLATE] = _title(logo)
    return pictures


def _wire_strand(thick, length, seed=2008):
    """A strand of barbed wire down a `thick` x `length` mask (white where the wire is): two
    thin wires twisted about each other and, every so often, a barb: a knot of turns with four
    sharp points. Drawn four times the size and scaled down, so its lines stay fine."""
    import math
    import random
    from PIL import Image, ImageDraw
    k = 4
    unit = k * thick / 28.0          # the drawing's measures are for a strand 28 across
    big = Image.new('L', (thick * k, length * k), 0)
    draw = ImageDraw.Draw(big)
    cx = thick * k / 2.0
    for side in (1, -1):
        points = [(cx + side * 1.9 * unit * math.sin(2 * math.pi * y / (17 * unit)), y)
                  for y in range(0, length * k + 1, 2)]
        draw.line(points, fill=255, width=max(2, round(1.25 * unit)))
    rng = random.Random(seed)
    y = 14 * unit
    while y < length * k - 8 * unit:
        for i in range(3):           # the knot: turns of wire across the strand
            at = y + (i - 1) * 3.2 * unit
            draw.line([(cx - 4.2 * unit, at + 1.4 * unit), (cx + 4.2 * unit, at - 1.4 * unit)],
                      fill=255, width=max(2, round(1.6 * unit)))
        lean = rng.uniform(-1.5, 1.5) * unit
        for dx, dy in ((-1, -1), (1, 1), (-1, 1), (1, -1)):   # the points, each tapering out
            tip = (cx + dx * rng.uniform(10.5, 13) * unit, y + dy * rng.uniform(5, 8) * unit + lean)
            root = (cx + dx * 2.0 * unit, y + dy * 1.0 * unit)
            across = 1.3 * unit
            draw.polygon([(root[0], root[1] - across), (root[0], root[1] + across), tip], fill=255)
        y += rng.uniform(38, 50) * unit
    return big.resize((thick, length), Image.LANCZOS)


def _wire_column(original, logo=None):
    """A front-end column of terminal art as a strand of barbed wire beside its line (the
    leftmost column inked for a quarter of the picture's height), the rest clear; with the game's
    `logo`, that in white at the top, right of the wire: over the screen's title, which starts
    where the line ran."""
    def draw(image):
        from PIL import Image
        w, h = image.size
        alpha = original.getchannel('A').point(lambda a: 255 if a > 60 else 0)
        ink = [sum(1 for y in range(0, h, 2) if alpha.getpixel((x, y))) for x in range(w)]
        lines = [x for x in range(w) if ink[x] * 8 >= h] or [max(range(w), key=ink.__getitem__)]
        thick = max(16, w // 9)     # the barbs' reach across the strand
        line = lines[0] - thick // 2 - 2    # left of the line's leftmost run: clear of the menu's text
        strand = _wire_strand(thick, h)
        wire = Image.new('RGBA', (thick, h), WIRE_INK + (255,))
        wire.putalpha(strand)
        out = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        at = min(max(line - thick // 2, 0), w - thick)
        out.paste(wire, (at, 0))
        if logo is not None and w - (at + thick + 6) - 6 >= 96:
            title = _white_logo(logo, min(LOGO_WIDTH * w // 256, w - (at + thick + 6) - 6))
            out.paste(title, (at + thick + 6, h * 3 // 100))
        return out
    return draw


def _wire_run(size, box):
    """The main menu's barbed wire (MAIN_WIRE): a strand down the picture, its barbs as far apart
    as they will be once the picture is laid across the screen, MAIN_WIRE_THICK px thick."""
    from PIL import Image
    w, h = size
    x0, y0, x1, y1 = MAIN_WIRE
    import math
    along = math.hypot(x1 - x0, y1 - y0)
    thick = 96
    strand = _wire_strand(thick, int(round(thick * along / MAIN_WIRE_THICK)))
    wire = Image.new('RGBA', strand.size, WIRE_INK + (255,))
    wire.putalpha(strand)
    return wire.resize((w, h), Image.LANCZOS)


# (the main menu's second, stretched copy of the column: its I28 is the menu's wire now)
def _dark_box(size, box):
    """The soft dark box behind the main menu's list (MAIN_PANEL): black, most where the list
    is, fading out at every edge, slower to the left (toward the film)."""
    from PIL import Image
    w, h = size
    alpha = Image.new('L', size, 0)
    px = alpha.load()
    for y in range(h):
        v = y / (h - 1)
        fy = min(1.0, v / 0.22, (1 - v) / 0.22)
        for x in range(w):
            u = x / (w - 1)
            fx = min(1.0, u / 0.20, (1 - u) / 0.04)
            f = max(0.0, fx) * max(0.0, fy)
            px[x, y] = int(DARK_BOX * f * f * (3 - 2 * f))
    im = Image.new('RGBA', size, (6, 6, 6, 0))
    im.putalpha(alpha)
    return im


DARK_BOX = 176     # its alpha at its middle


# (the main menu's second, stretched copy of the column: its I28 is the menu's wire now, its
# I2B the dark box behind the list)
FRONT_PICTURES = {'protomainmenu__I28.dds': _wire_run, 'protomainmenu__I2B.dds': _dark_box}
FRONT_COLUMNS = ('protoselectdifficulty__IF.dds', 'protocontrolleroptiongamepad__I7.dds')
def _logo_shadow(original):
    """The main menu's [PROTOTYPE] with a soft black shadow round its letters: it stands over a
    film now, which is white as often as dark."""
    def draw(image):
        from PIL import Image, ImageFilter
        logo = image.convert('RGBA')
        spread = logo.getchannel('A').filter(ImageFilter.GaussianBlur(max(2, logo.height // 22)))
        out = Image.new('RGBA', logo.size, (0, 0, 0, 0))
        out.putalpha(spread.point(lambda v: min(LOGO_SHADOW, v * 3)))
        out.alpha_composite(logo)
        return out
    return draw


LOGO_SHADOW = 190     # the shadow's alpha at the letters
FRONT_FILTERS = {**{name: _wire_column for name in FRONT_COLUMNS}, **FRONT_CORNERS, FRONT_LOGO: _logo_shadow}
LOGO_WIDTH = 176     # the logo over a front-end screen's title, in a 256-wide column's pixels


def front_filters(front):
    """The front end's filters with its own logo (`front`: the package's bytes) on the columns."""
    logo = package_picture(front, FRONT_LOGO)
    if logo is None:
        return FRONT_FILTERS
    return {**{name: (lambda original, logo=logo: _wire_column(original, logo)) for name in FRONT_COLUMNS},
            **FRONT_CORNERS, FRONT_LOGO: _logo_shadow}


def _decode_stored(gnf):
    """A BC3 picture of any size, upright with its alpha: launcher_art.decode for whole tiles,
    and for one narrower or shorter than a tile the corner of the tile it is stored in."""
    import io
    import launcher_art
    import proto_prompts
    from PIL import Image
    fmt, width, height, tiling, header = proto_prompts.gnf_info(gnf)
    if not (width % 32 or height % 32):
        return launcher_art.decode(gnf, alpha=True)
    wide, tall = (width + 31) // 32 * 32, (height + 31) // 32 * 32
    bw, bh = wide // 4, tall // 4
    tiled = gnf[header:header + bw * bh * 16]
    linear = bytearray(len(tiled))
    for ty in range(bh // 8):
        for tx in range(bw // 8):
            base = (ty * (bw // 8) + tx) * 64
            for i in range(64):
                x = (i & 1) | ((i >> 2) & 1) << 1 | ((i >> 4) & 1) << 2
                y = ((i >> 1) & 1) | ((i >> 3) & 1) << 1 | ((i >> 5) & 1) << 2
                at = ((ty * 8 + y) * bw + tx * 8 + x) * 16
                linear[at:at + 16] = tiled[(base + i) * 16:(base + i + 1) * 16]
    dds = struct.pack('<4sIIIIIII44xIII20xI16x', b'DDS ', 124, 0x1007, tall, wide, 0, 0, 1, 32, 4,
                      struct.unpack('<I', b'DXT5')[0], 0x1000) + bytes(linear)
    with Image.open(io.BytesIO(dds)) as image:
        return image.convert('RGBA').crop((0, 0, width, height)).transpose(Image.FLIP_TOP_BOTTOM)


def _colour_block(block, opaque=False):
    """The eight colour bytes of a BC1/BC3 block of sixteen RGBA pixels: its two colours the two
    of its visible pixels furthest apart, as 5:6:5, every pixel the nearest of the four the block
    then holds. `opaque` is for BC1, where the first colour has to be the greater of the two for
    the block to hold four colours and no clear pixel."""
    def packed(c):
        return ((c[0] * 31 + 127) // 255) << 11 | ((c[1] * 63 + 127) // 255) << 5 | (c[2] * 31 + 127) // 255

    def spread(v):
        r, g, b = v >> 11, (v >> 5) & 63, v & 31
        return (r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2)
    seen = sorted({p[:3] for p in block if p[3] > 8} or {p[:3] for p in block})
    first, second = (seen[0], seen[0]) if len(seen) == 1 else max(
        ((a, b) for i, a in enumerate(seen) for b in seen[i + 1:]),
        key=lambda ab: sum((u - v) ** 2 for u, v in zip(*ab)))
    c0, c1 = packed(first), packed(second)
    if opaque and c0 < c1:
        c0, c1 = c1, c0
    bits = 0
    if c0 != c1:
        e0, e1 = spread(c0), spread(c1)
        four = [e0, e1, tuple((2 * u + v) // 3 for u, v in zip(e0, e1)), tuple((u + 2 * v) // 3 for u, v in zip(e0, e1))]
        nearest = {c: min(range(4), key=lambda k: sum((u - v) ** 2 for u, v in zip(four[k], c)))
                   for c in {p[:3] for p in block}}
        for i, p in enumerate(block):
            bits |= nearest[p[:3]] << (2 * i)
    return c0.to_bytes(2, 'little') + c1.to_bytes(2, 'little') + bits.to_bytes(4, 'little')


def _bc1_small(image):
    """BC1 blocks (linear) of a picture without alpha, its colours chosen as _bc3_small's. The
    game keeps the smears behind its popups this way (GNF format 35), eight bytes a block."""
    px = image.convert('RGBA').load()
    out = bytearray()
    for by in range(0, image.height, 4):
        for bx in range(0, image.width, 4):
            out += _colour_block([px[bx + i % 4, by + i // 4][:3] + (255,) for i in range(16)], opaque=True)
    return bytes(out)


def _bc3_small(image):
    """BC3 blocks (linear, as proto_prompts.encode_bc3's) of an RGBA picture, each block's two
    colours chosen as the two of its visible pixels furthest apart and every pixel given the
    nearest of the four the block then holds. Pillow's writer takes a block's colours from its
    corners' range: a 32 x 32 icon of two colours came out with its black a dark red and stray
    squares about it (b73's first try, on a sheet), and the alpha minimap's skin, 512 across,
    with a hundred pink and yellow pixels along its edge (found in b88 on the picture read back
    out of the package: a pixel 221 off its colour, 37 with this). Every picture goes through
    this one since b88 (until then those above 128 x 128 went through Pillow's): on each of the
    two mods' pictures its colours and its alpha are as near the drawn picture or nearer."""
    px = image.convert('RGBA').load()
    out = bytearray()

    for by in range(0, image.height, 4):
        for bx in range(0, image.width, 4):
            block = [px[bx + i % 4, by + i // 4] for i in range(16)]
            # alpha: the block's highest and lowest, and six steps between them
            high, low = max(p[3] for p in block), min(p[3] for p in block)
            bits = 0
            if high != low:
                steps = [high, low] + [((7 - k) * high + k * low) // 7 for k in range(1, 7)]
                nearest = {a: min(range(8), key=lambda k: abs(steps[k] - a)) for a in {p[3] for p in block}}
                for i, p in enumerate(block):
                    bits |= nearest[p[3]] << (3 * i)
            out += bytes((high, low)) + bits.to_bytes(6, 'little')
            out += _colour_block(block)
    return bytes(out)


def patch_pictures(data, pictures=None, filters=None):
    """fe_ingame (bytes) with the 2008 HUD's pictures, or another package with `pictures` (name:
    how it is drawn) and `filters` (name: how it is made from the game's); returns (data,
    replaced)."""
    import launcher_art
    import proto_prompts
    from PIL import Image
    if pictures is None and filters is None:
        pictures, filters = BETA_PICTURES, BETA_FILTERS
    pictures, filters = pictures or {}, filters or {}
    wanted = set(pictures) | set(filters)
    found = []

    def walk(start, end, name):
        for cid, pos, header, total in proto_prompts.chunks(data, start, end):
            if cid == 0x19000:
                name = proto_prompts.pstring(data, pos + 12)[0]
            if cid == 0x19002 and name in wanted:
                found.append((name, pos, total))
            elif header < total and cid in (0x19000, 0x19001):
                walk(pos + header, pos + total, name)

    walk(12, len(data), None)
    out = bytearray(data)
    replaced = 0
    for name, pos, total in found:
        gnf = data[pos + 16:pos + total]
        if gnf[:4] != b'GNF ':
            continue
        fmt, width, height, tiling, gheader = proto_prompts.gnf_info(gnf)
        if fmt not in (35, 37) or tiling != 13 or width % 4 or height % 4:
            continue
        if fmt == 35 and (width % 32 or height % 32 or name not in filters):
            continue  # BC1, without alpha: only whole tiles, and only made from the game's own
        # A picture is stored in whole 32 x 32 tiles: one narrower or shorter is drawn into the
        # first columns and rows of the stored (upside down) picture, the rest left clear.
        wide, padded = (width + 31) // 32 * 32, (height + 31) // 32 * 32
        if name in filters:
            original = _decode_stored(gnf)  # upright
            image = filters[name](original)(original.copy())
        else:
            box = (0, 0, width, height)
            if height == padded and width == wide:
                original = launcher_art.decode(gnf, alpha=True)
                box = original.getchannel('A').point(lambda a: 255 if a > 40 else 0).getbbox() or box
            image = pictures[name]((width, height), box)
        stored = Image.new('RGBA', (wide, padded), (0, 0, 0, 0))
        stored.paste(image.transpose(Image.FLIP_TOP_BOTTOM), (0, 0))
        if fmt == 35:
            blocks = proto_prompts.tile_bc(_bc1_small(stored), wide // 4, padded // 4, 8)
        else:
            blocks = proto_prompts.tile_bc(_bc3_small(stored), wide // 4, padded // 4, 16)
        at = pos + 16 + gheader
        if at + len(blocks) > pos + total:
            continue
        out[at:at + len(blocks)] = blocks
        replaced += 1
    return bytes(out), replaced


# ---- the 2008 health bar: a red bar wound with black barbed wire
#
# In protohud.gfx the health bar (sprite normHealth) is flat colours: the fill and its backing
# are a white picture tinted by their colour transforms. Here the bar is drawn: the strip under
# the bar (shape 266) becomes the wire over the empty bar, and a copy of it, in the fill's own
# sprite, the fill; both repeat a band of one picture (_health_atlas). The flat fill, the backing,
# the bracket, the critical mass strip and the red lines behind the bar are hidden, and the bar is
# 2.6 times as thick. Found by picture and placement, not by number where that can be helped.


class _BitWriter:
    def __init__(self):
        self.bits = []

    def u(self, value, n):
        self.bits += [(value >> (n - 1 - i)) & 1 for i in range(n)]

    def s(self, value, n):
        self.u(value & ((1 << n) - 1), n)

    def bytes(self):
        bits = self.bits + [0] * (-len(self.bits) % 8)
        return bytes(int(''.join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8))


def _nbits(*values):
    if not values:
        return 0
    return max(max((abs(v) if v >= 0 else abs(v + 1)).bit_length() + 1 for v in values), 1)


def _matrix(sx, sy, tx, ty):
    """A SWF MATRIX: scale (16.16) and translate (twips), no rotation."""
    w = _BitWriter()
    fx, fy = int(round(sx * 65536)), int(round(sy * 65536))
    w.u(1, 1)
    n = _nbits(fx, fy)
    w.u(n, 5)
    w.s(fx, n)
    w.s(fy, n)
    w.u(0, 1)
    n = _nbits(tx, ty)
    w.u(n, 5)
    w.s(tx, n)
    w.s(ty, n)
    return w.bytes()


def _skip_matrix(d, p):
    bits = p * 8

    def u(n):
        nonlocal bits
        v = 0
        for _ in range(n):
            v = (v << 1) | ((d[bits >> 3] >> (7 - (bits & 7))) & 1)
            bits += 1
        return v
    if u(1):
        n = u(5)
        u(2 * n)
    if u(1):
        n = u(5)
        u(2 * n)
    n = u(5)
    u(2 * n)
    return (bits + 7) // 8


def _rect_end(d, p):
    n = d[p] >> 3
    return p + (5 + 4 * n + 7) // 8


def image_ids(data):
    """{picture name: the movie's image id} of the GFx external images (tag 1001)."""
    out = {}
    for code, _, body, _ in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 1001:
            length = data[body + 9]
            out[data[body + 10:body + 10 + length].decode('latin-1')] = struct.unpack_from('<H', data, body)[0]
    return out


def _refill_tag(data, code, body, end, old_bitmap, new_bitmap, kind=None, matrix=None):
    """A shape tag's new body with its fills of `old_bitmap` filled with `new_bitmap` (and, given,
    the fill kind 0x40..0x43 and a new matrix), or None if it has none."""
    p = _rect_end(data, body + 2)
    if code == 83:
        p = _rect_end(data, p) + 1
    count = data[p]
    q = p + 1
    if count == 0xff:
        count = struct.unpack_from('<H', data, q)[0]
        q += 2
    fills = bytearray(data[p:q])
    hit = False
    for _ in range(count):
        kind_at = q
        t = data[q]
        q += 1
        if t == 0:
            n = 4 if code in (32, 83) else 3
            fills += data[kind_at:q + n]
            q += n
        elif t in (0x40, 0x41, 0x42, 0x43):
            bid = struct.unpack_from('<H', data, q)[0]
            m_end = _skip_matrix(data, q + 2)
            if bid == old_bitmap:
                fills += bytes([kind if kind is not None else t]) + struct.pack('<H', new_bitmap)
                fills += matrix if matrix is not None else data[q + 2:m_end]
                hit = True
            else:
                fills += data[kind_at:m_end]
            q = m_end
        else:
            return None  # a gradient: this shape stays
    return bytes(data[body:p] + bytes(fills) + data[q:end]) if hit else None


def refill(data, old_bitmap, new_bitmap, kind=None, matrix=None, shape_filter=None):
    """The movie with the top-level shapes filled with bitmap `old_bitmap` filled with
    `new_bitmap` instead (and, given, the fill kind 0x40..0x43 and a new matrix)."""
    start = pm.movie_start(data)
    out = bytearray(data[:start])
    changed = 0
    for code, head, body, end in pm.tags(data, start, len(data)):
        if code in (2, 22, 32, 83) and (shape_filter is None or shape_filter(data, body)):
            new_body = _refill_tag(data, code, body, end, old_bitmap, new_bitmap, kind, matrix)
            if new_body is not None:
                out += pm.tag(code, new_body)
                changed += 1
                continue
        out += data[head:end]
    return pm.with_length(bytes(out)), changed


def add_shape_copy(data, shape_id, new_id, before_id, old_bitmap, new_bitmap, kind, matrix):
    """The movie with a copy of shape `shape_id` as `new_id`, filled with `new_bitmap` instead of
    `old_bitmap`, defined just before the character `before_id`."""
    start = pm.movie_start(data)
    tags = list(pm.tags(data, start, len(data)))
    copy = None
    for code, head, body, end in tags:
        if code in (2, 22, 32, 83) and struct.unpack_from('<H', data, body)[0] == shape_id:
            new_body = _refill_tag(data, code, body, end, old_bitmap, new_bitmap, kind, matrix)
            if new_body is None:
                return data
            copy = pm.tag(code, struct.pack('<H', new_id) + new_body[2:])
    if copy is None:
        return data
    out = bytearray(data[:start])
    placed = False
    for code, head, body, end in tags:
        if not placed and code in (2, 22, 32, 83, 39) and struct.unpack_from('<H', data, body)[0] == before_id:
            out += copy
            placed = True
        out += data[head:end]
    return pm.with_length(bytes(out)) if placed else data


def _matrix_turned(along, across, tx, ty):
    """A bitmap fill's MATRIX turned a quarter: the picture's x across the shape's height
    (`across` twips a pixel), its y along the shape's width (`along` twips a pixel)."""
    w = _BitWriter()
    w.u(1, 1)  # scale 0 (absent it would be 1)
    w.u(1, 5)
    w.s(0, 1)
    w.s(0, 1)
    w.u(1, 1)  # rotate/skew
    r0, r1 = int(round(across * 65536)), int(round(along * 65536))
    n = _nbits(r0, r1)
    w.u(n, 5)
    w.s(r0, n)
    w.s(r1, n)
    n = _nbits(tx, ty) if (tx, ty) != (0, 0) else 0
    w.u(n, 5)
    if n:
        w.s(tx, n)
        w.s(ty, n)
    return w.bytes()


def edit_places(data, sprite_id, edit, removes=None):
    """The movie with the PlaceObject2/3 tags of one sprite changed: edit(fields) changes a dict
    from _parse_place in place, or returns False to keep the tag as it is; `removes` moves the
    RemoveObject2 tags of a depth to another ({old: new})."""

    def walk(pos, end):
        out, changed = bytearray(), False
        for code, head, body, tag_end in pm.tags(data, pos, end):
            if code == 39:
                sid = struct.unpack_from('<H', data, body)[0]
                inner, inner_changed = walk(body + 4, tag_end)
                if sid == sprite_id:
                    inner, here = bytearray(), False
                    for c2, h2, b2, e2 in pm.tags(data, body + 4, tag_end):
                        if c2 in (26, 70):
                            fields = _parse_place(data, b2, c2, e2)
                            if edit(fields) is not False:
                                inner += pm.tag(c2, _build_place(fields))
                                here = True
                                continue
                        elif c2 == 28 and removes and struct.unpack_from('<H', data, b2)[0] in removes:
                            inner += pm.tag(28, struct.pack('<H', removes[struct.unpack_from('<H', data, b2)[0]]))
                            here = True
                            continue
                        inner += data[h2:e2]
                    inner, inner_changed = bytes(inner), here
                if inner_changed:
                    out += pm.tag(39, data[body:body + 4] + inner)
                    changed = True
                    continue
            out += data[head:tag_end]
        return bytes(out), changed

    start = pm.movie_start(data)
    rest, changed = walk(start, len(data))
    return pm.with_length(data[:start] + rest) if changed else data


class _BitReader:
    def __init__(self, d, p):
        self.d, self.p = d, p * 8

    def u(self, n):
        v = 0
        for _ in range(n):
            v = (v << 1) | ((self.d[self.p >> 3] >> (7 - (self.p & 7))) & 1)
            self.p += 1
        return v

    def s(self, n):
        v = self.u(n)
        return v - (1 << n) if n and v >> (n - 1) else v

    def end(self):
        return (self.p + 7) // 8


def _parse_place(d, p, code=26, end=None):
    """A PlaceObject2 or 3's fields: depth, move, char, matrix (sx, sy, r0, r1, tx, ty in 16.16 and
    twips), cx ((mul), (add)), ratio, name (bytes), clip; a PlaceObject3's second flags, class
    name and what follows the clip depth (filters, blend, caching) are kept as they are."""
    flags = d[p]
    f = {'move': flags & 1}
    if code == 70:
        f['flags3'] = d[p + 1]
        p += 1
        if end is None:
            raise ValueError('PlaceObject3 needs its end')
    f['depth'] = struct.unpack_from('<H', d, p + 1)[0]
    p += 3
    if code == 70 and f['flags3'] & 8:
        e = d.index(b'\0', p)
        f['class'] = bytes(d[p:e + 1])
        p = e + 1
    if flags & 2:
        f['char'] = struct.unpack_from('<H', d, p)[0]
        p += 2
    if flags & 4:
        r = _BitReader(d, p)
        sx = sy = 65536
        r0 = r1 = 0
        if r.u(1):
            n = r.u(5)
            sx, sy = r.s(n), r.s(n)
        if r.u(1):
            n = r.u(5)
            r0, r1 = r.s(n), r.s(n)
        n = r.u(5)
        f['matrix'] = (sx, sy, r0, r1, r.s(n), r.s(n))
        p = r.end()
    if flags & 8:
        r = _BitReader(d, p)
        has_add, has_mul, n = r.u(1), r.u(1), r.u(4)
        mul = tuple(r.s(n) for _ in range(4)) if has_mul else None
        add = tuple(r.s(n) for _ in range(4)) if has_add else None
        f['cx'] = (mul, add)
        p = r.end()
    if flags & 0x10:
        f['ratio'] = struct.unpack_from('<H', d, p)[0]
        p += 2
    if flags & 0x20:
        e = d.index(b'\0', p)
        f['name'] = bytes(d[p:e])
        p = e + 1
    if flags & 0x40:
        f['clip'] = struct.unpack_from('<H', d, p)[0]
        p += 2
    if code == 70:
        f['rest'] = bytes(d[p:end])  # filters, blend, caching, clip actions
        f['actions'] = flags & 0x80
    elif flags & 0x80:
        raise ValueError('clip actions')
    return f


def _build_place(f):
    flags = (f['move'] and 1) | ('char' in f and 2) | ('matrix' in f and 4) | ('cx' in f and 8) \
        | ('ratio' in f and 0x10) | ('name' in f and 0x20) | ('clip' in f and 0x40)
    out = bytearray([flags | f.get('actions', 0)])
    if 'flags3' in f:
        out.append(f['flags3'])
    out += struct.pack('<H', f['depth'])
    out += f.get('class', b'')
    if 'char' in f:
        out += struct.pack('<H', f['char'])
    if 'matrix' in f:
        sx, sy, r0, r1, tx, ty = f['matrix']
        w = _BitWriter()
        if (sx, sy) != (65536, 65536):
            w.u(1, 1)
            n = _nbits(sx, sy)
            w.u(n, 5)
            w.s(sx, n)
            w.s(sy, n)
        else:
            w.u(0, 1)
        if (r0, r1) != (0, 0):
            w.u(1, 1)
            n = _nbits(r0, r1)
            w.u(n, 5)
            w.s(r0, n)
            w.s(r1, n)
        else:
            w.u(0, 1)
        n = _nbits(tx, ty) if (tx, ty) != (0, 0) else 0
        w.u(n, 5)
        if n:
            w.s(tx, n)
            w.s(ty, n)
        out += w.bytes()
    if 'cx' in f:
        mul, add = f['cx']
        w = _BitWriter()
        w.u(add is not None, 1)
        w.u(mul is not None, 1)
        n = _nbits(*((mul or ()) + (add or ())))
        w.u(n, 4)
        for v in (mul or ()) + (add or ()):
            w.s(v, n)
        out += w.bytes()
    if 'ratio' in f:
        out += struct.pack('<H', f['ratio'])
    if 'name' in f:
        out += f['name'] + b'\0'
    if 'clip' in f:
        out += struct.pack('<H', f['clip'])
    out += f.get('rest', b'')
    return bytes(out)


WIRE_DEPTH = 5     # in the fill's sprite, over its two layers
BAR_SCALE = 2.35   # the bar's height: 10 units; the 2008 bar with its wire is 0.285 of its
                   # emblem's width, measured on the frames (2.6 in b26-b61: a third)
NORM_Y = 34        # normHealth's place in healthHUD (its y)
BAR_Y = 33 + 5 * BAR_SCALE   # ... now: the bar's middle (-5) at the emblem's (33)
BAR_SHIFT = -12    # ... and its x: the bar comes out from under the emblem's ring (no gap, as in 2008)
SHADE_UNITS = 44   # the dark at the fill's start: its length ...
SHADE_BODY = 0.72  # ... and its height of the fill's band (the drawn body and its edges' wire)
WIRE_TALL = 1.5    # the wire over the empty bar: this much of the bar's height
FLAT_LAYERS = (22, 28, 30, 46)   # normHealth's depths of the flat colour layers over the bar
BODY = 0.70        # the drawn fill's body: this much of the band's height


def patch_health(data):
    """protohud.gfx with the 2008 health bar (see above); unchanged if its parts are not there."""
    ids = image_ids(data)
    strip_picture, atlas, blank = (ids.get('protohud__I109.dds'), ids.get(ATLAS), ids.get('protohud__I1DC.dds'))
    if None in (strip_picture, atlas, blank):
        return data
    sprite = _sprite_placing(data, b'normHealth')
    if sprite is None:
        return data
    places = _places(data, sprite)
    strip = {f['char'] for f in places if f['depth'] == 8 and 'char' in f}
    if len(strip) != 1:
        return data
    shape = strip.pop()
    brackets = {f['char'] for f in places if f['depth'] == 12 and 'char' in f
                and f.get('cx') == ((256, 256, 256, 230), None)}
    bracket = brackets.pop() if len(brackets) == 1 else None
    # The fill: the sprite under the normal health's mask (normHPMask), cut to the health.
    masks = [f for f in places if f.get('name') == b'normHPMask' and 'clip' in f]
    fills = {f['char'] for f in places if masks and masks[0]['depth'] < f['depth'] <= masks[0]['clip']
             and 'char' in f and not f['move'] and f.get('cx') == ((256, 256, 256, 230), None)}
    if len(fills) != 1:
        return data
    fill = fills.pop()
    lines = _sprite_placing(data, b'mcScanlines')
    # The atlas's own shapes (the scan lines behind the map) take a cleared picture.
    # (A shape can bring more fill styles later in its records, which refill does not reach: the
    # scan lines did, and showed the bar's picture over the map in b26. So they are hidden too.)
    for old in _shapes_with(data, atlas):
        data, _ = refill(data, atlas, blank, shape_filter=lambda d, body, old=old: struct.unpack_from('<H', d, body)[0] == old)
        data = _define_before(data, blank, old)
        data = hide_char(data, old)
    # The strip's shape (600 x 8 units at y 7..15) is the wire over the empty bar: the atlas's
    # wire band, its height on the shape's 8 units (160 twips), its width ATLAS_UNITS.
    along = ATLAS_UNITS * 20 / 512
    row, rows = ATLAS_WIRE
    data, n = refill(data, strip_picture, atlas, kind=0x40,
                     matrix=_matrix(along, 160 / rows, 0, int(round(140 - 160 / rows * row))),
                     shape_filter=lambda d, body: struct.unpack_from('<H', d, body)[0] == shape)
    if n != 1:
        return data
    data = _define_before(data, atlas, shape)
    # The fill: a copy of that shape with the atlas's fill band.
    braid = max(_char_ids(data)) + 1
    row, rows = ATLAS_FILL
    data = add_shape_copy(data, shape, braid, fill, atlas, atlas, 0x40,
                          _matrix(along, 160 / rows, 0, int(round(140 - 160 / rows * row))))
    data = _define_before(data, atlas, braid)
    # The dark at its start: one more copy, the atlas's shade (its middle four rows down the
    # shape's height, its columns along the shape's whole length).
    shade = braid + 1
    row, rows, cols = ATLAS_SHADE
    data = add_shape_copy(data, shape, shade, fill, atlas, atlas, 0x40,
                          _matrix(600 * 20 / cols, 160 / 4, 0, int(round(140 - 40 * (row + rows // 2 - 2)))))
    data = _define_before(data, atlas, shade)

    def edit(f):
        if f.get('char') == shape and f['depth'] == 8 and not f['move']:
            # Behind the fill, in the bar's own mask (BGMask), which cuts it to the health the
            # player can have: about the bar's middle (the bar is y -10..0), taller than it.
            sx, _, r0, r1, tx, _ = f['matrix']
            tall = 10 * WIRE_TALL
            f['matrix'] = (sx, int(round(tall / 8 * 65536)), r0, r1, tx, int(round((-5 - tall / 2 - 7 * tall / 8) * 20)))
            f['cx'] = ((256, 256, 256, 256), None)
            return True
        if (f['depth'] == 12 and f.get('char') == bracket) or f.get('name') == b'critMassIndicator':
            f['cx'] = ((256, 256, 256, 0), None)  # the bracket and the critical mass strip: hidden
            return True
        if f['depth'] in FLAT_LAYERS and 'matrix' in f:
            # The flat layers over the bar (damage, critical mass, its flash, the gain) keep to
            # the drawn fill's body, not the whole band (they showed as cream lines along it).
            sx, sy, r0, r1, tx, ty = f['matrix']
            if abs(sy - 65536) < 16:
                middle = ty / 20 + (0 if f['depth'] == 46 else 5)
                f['matrix'] = (sx, int(round(BODY * 65536)), r0, r1, tx,
                               int(round((middle - (0 if f['depth'] == 46 else 5 * BODY)) * 20)))
                return True
            return False
        if f['depth'] == 6 and f.get('cx') and f['cx'][1] and f['cx'][1][:3] == (255, 234, 207):
            f['cx'] = ((0, 0, 0, 0), f['cx'][1])  # the empty bar's cream: gone (the wire band has its grey)
            return True
        return False
    data = edit_places(data, sprite, edit)
    # The bar thicker, as in the 2008 one: normHealth stretched about the bar's middle (y -5) to
    # the emblem's middle, and up to the emblem's edge.
    hud = _sprite_placing(data, b'healthHUD')
    if hud is not None:
        def thicker(f):
            if f.get('name') == b'normHealth' and 'matrix' in f and not f['move']:
                sx, sy, r0, r1, tx, ty = f['matrix']
                if (sy, ty) != (65536, NORM_Y * 20):
                    return False
                f['matrix'] = (sx, int(round(BAR_SCALE * 65536)), r0, r1, tx + BAR_SHIFT * 20, int(round(BAR_Y * 20)))
                return True
            return False
        data = edit_places(data, hud, thicker)
    # The fill's own flat layers go; the band is placed in its sprite (at 305, -10 in normHealth),
    # so the fill's mask cuts it with the fill: the shape's y 7..15 on the bar's 0..10.

    def hide(f):
        if f['move'] or 'char' not in f:
            return False
        mul, add = f.get('cx') or ((256, 256, 256, 256), None)
        f['cx'] = ((mul[0], mul[1], mul[2], 0), add)
        return True
    data = edit_places(data, fill, hide)
    data = add_place(data, fill, {'move': 0, 'depth': WIRE_DEPTH, 'char': braid,
                                  'matrix': (65536, 81920, 0, 0, 0, -175)})
    # The shade over the fill's start (in the fill's sprite: cut with the health as the fill is),
    # over the drawn bar's body (the band's 0..10 less its margins).
    top, bottom = 5 - 5 * SHADE_BODY, 5 + 5 * SHADE_BODY
    tall = (bottom - top) / 8
    data = add_place(data, fill, {'move': 0, 'depth': WIRE_DEPTH + 1, 'char': shade,
                                  'matrix': (int(round(SHADE_UNITS / 600 * 65536)), int(round(tall * 65536)), 0, 0,
                                             0, int(round((top - 7 * tall) * 20)))})
    # The thin red lines behind the bar's left end (mcScanlines) are not in the 2008 bar.
    if lines is not None:
        data = edit_places(data, lines, hide)
    return data


def exports(data):
    """{name: character id} of the movie's exported characters (ExportAssets)."""
    out = {}
    for code, _, body, _ in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 56:
            p = body + 2
            for _ in range(struct.unpack_from('<H', data, body)[0]):
                end = data.index(b'\0', p + 2)
                out[data[p + 2:end].decode('latin-1')] = struct.unpack_from('<H', data, p)[0]
                p = end + 1
    return out


# The 2008 mod's main menu (b63: straight; b50-b62 ran it along a slanting wire): a column on the
# right of a strand of barbed wire that stands down the screen. The game's [PROTOTYPE] at its
# top with the profile under it, New Game and Continue big, the rest small under them, a soft
# dark box behind the list (the menu's background is a film: the game's ambient one, or with
# the mod's films the Web of Intrigue's). The column of wire and logo the other front-end
# screens keep is not shown. Every place keeps its intro: its keyframes move with its resting
# place.
MAIN_LEFT = 800                     # the list's left edge, px
MAIN_WIRE = (770, -40, 770, 760)    # the wire: from, to
MAIN_WIRE_THICK = 24
MAIN_BIG, MAIN_SMALL = 1.7, 1.0     # the buttons' scales
MAIN_OVER = (('mcBtnNew', 250), ('mcBtnContinue', 306))         # their tops
MAIN_UNDER = (('mcBtnOptions', 400), ('mcBtnExtra', 436), ('mcBtnQuit', 472),
              ('mcBtnSwitchProfile', 472), ('mcBtnDev', 508))
MAIN_LOGO = (940, 120, 0.56)        # the logo's middle and scale (under the screen's frame)
MAIN_PROFILE = (802, 204)           # the profile's name
MAIN_PANEL = (700, 196, 1340, 590)  # the dark box behind the list (its picture fades at its edges)
MAIN_TEXT = (-152.85, -23.25)       # a protoButton's text box from its place, at scale 1
MAIN_LOGO_DEPTH, MAIN_GLOW_DEPTH, MAIN_WIRE_DEPTH, MAIN_COLUMN_DEPTH, MAIN_PROFILE_DEPTH = 17, 19, 21, 23, 35
MAIN_PANEL_DEPTH = 25               # the column's second copy (cleared in b50-b62): under the buttons


def _turned(scale, turn, at):
    """An affine map (a, b, c, d, tx, ty) in px, x' = a x + c y + tx, y' = b x + d y + ty:
    scaled, turned `turn` degrees (clockwise on the screen), moved to `at`."""
    import math
    t = math.radians(turn)
    co, si = math.cos(t), math.sin(t)
    return (scale * co, scale * si, -scale * si, scale * co, at[0], at[1])


def _compose(A, B):
    return (A[0] * B[0] + A[2] * B[1], A[1] * B[0] + A[3] * B[1],
            A[0] * B[2] + A[2] * B[3], A[1] * B[2] + A[3] * B[3],
            A[0] * B[4] + A[2] * B[5] + A[4], A[1] * B[4] + A[3] * B[5] + A[5])


def _inverse(A):
    det = A[0] * A[3] - A[1] * A[2]
    a, b, c, d = A[3] / det, -A[1] / det, -A[2] / det, A[0] / det
    return (a, b, c, d, -(a * A[4] + c * A[5]), -(b * A[4] + d * A[5]))


def _from_swf(m):
    sx, sy, r0, r1, tx, ty = m
    return (sx / 65536, r0 / 65536, r1 / 65536, sy / 65536, tx / 20, ty / 20)


def _to_swf(A):
    return (int(round(A[0] * 65536)), int(round(A[3] * 65536)), int(round(A[1] * 65536)),
            int(round(A[2] * 65536)), int(round(A[4] * 20)), int(round(A[5] * 20)))


def _text_at(left, top, scale, turn):
    """A protoButton's place with its text box's top left at (left, top) px."""
    A = _turned(scale, turn, (0, 0))
    dx, dy = MAIN_TEXT
    return _turned(scale, turn, (left - (A[0] * dx + A[2] * dy), top - (A[1] * dx + A[3] * dy)))


def _laid_across(x0, y0, x1, y1, thick, size=(128, 512)):
    """A picture standing `size` (its middle at its place) laid from (x0, y0) to (x1, y1),
    `thick` px across."""
    import math
    length = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / length, (y1 - y0) / length
    a, s = thick / size[0], length / size[1]
    return (-uy * a, ux * a, ux * s, uy * s, (x0 + x1) / 2, (y0 + y1) / 2)


def relayout_root(data, targets, opaque_last=(), clear=()):
    """The movie with its main timeline's places moved: targets {depth or instance name: affine
    map of the resting (last) place}; each keyframe keeps its offset from the rest. opaque_last:
    depths whose last colour keyframe becomes opaque (an intro that ended clear); clear: depths
    clear throughout."""
    start = pm.movie_start(data)
    rest, names, last_cx = {}, {}, {}
    count = 0
    for code, _, body, end in pm.tags(data, start, len(data)):
        if code in (26, 70):
            f = _parse_place(data, body, code, end)
            if 'name' in f:
                names[f['name'].decode('latin-1')] = f['depth']
            if 'matrix' in f:
                rest[f['depth']] = _from_swf(f['matrix'])
            if 'cx' in f:
                last_cx[f['depth']] = count
            count += 1
    moves = {}
    for key, target in targets.items():
        depth = key if isinstance(key, int) else names.get(key)
        if depth is not None and depth in rest:
            moves[depth] = _compose(target, _inverse(rest[depth]))
    seen = [0]

    def edit(f):
        i = seen[0]
        seen[0] += 1
        d = f['depth']
        changed = False
        if d in moves and 'matrix' in f:
            f['matrix'] = _to_swf(_compose(moves[d], _from_swf(f['matrix'])))
            changed = True
        if d in opaque_last and last_cx.get(d) == i:
            f['cx'] = ((256, 256, 256, 256), None)
            changed = True
        if d in clear:
            f['cx'] = ((256, 256, 256, 0), None)
            changed = True
        return None if changed else False
    return edit_root_places(data, edit)


def patch_main_menu(data):
    """protomainmenu.gfx in the 2008 mod's layout (MAIN_*)."""
    targets = {}
    for name, top in MAIN_OVER:
        targets[name] = _text_at(MAIN_LEFT, top, MAIN_BIG, 0)
    for name, top in MAIN_UNDER:
        targets[name] = _text_at(MAIN_LEFT, top, MAIN_SMALL, 0)
    rest = {}
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code in (26, 70):
            f = _parse_place(data, body, code, end)
            if 'matrix' in f:
                rest[f['depth']] = _from_swf(f['matrix'])
    if MAIN_LOGO_DEPTH not in rest:
        raise ValueError('no logo in the main menu')
    logo = _turned(MAIN_LOGO[2], 0, MAIN_LOGO[:2])
    targets[MAIN_LOGO_DEPTH] = logo
    if MAIN_GLOW_DEPTH in rest:   # the logo's glow follows it
        targets[MAIN_GLOW_DEPTH] = _compose(_compose(logo, _inverse(rest[MAIN_LOGO_DEPTH])), rest[MAIN_GLOW_DEPTH])
    targets[MAIN_WIRE_DEPTH] = _laid_across(*MAIN_WIRE, MAIN_WIRE_THICK)
    targets[MAIN_PROFILE_DEPTH] = _turned(1, 0, MAIN_PROFILE)
    opaque = [MAIN_LOGO_DEPTH, MAIN_WIRE_DEPTH]
    if MAIN_PANEL_DEPTH in rest:
        # The dark box: its picture (128 x 256 about its place) over MAIN_PANEL.
        x0, y0, x1, y1 = MAIN_PANEL
        targets[MAIN_PANEL_DEPTH] = ((x1 - x0) / 128, 0, 0, (y1 - y0) / 256, (x0 + x1) / 2, (y0 + y1) / 2)
        opaque.append(MAIN_PANEL_DEPTH)
    return relayout_root(data, targets, opaque_last=tuple(opaque), clear=(MAIN_COLUMN_DEPTH,))


def patch_pause(data, heavy_font=False):
    """protoingamepause.gfx with the 2008 pause list (_pause_bar) and, once the bar is in, the
    list around it (_pause_list). With the 2008 font (`heavy_font`: scripts/proto_font.py) the
    list's texts are set to fit their column again (_pause_fit)."""
    barred = _pause_bar(data)
    if barred == data:
        return data
    listed = _pause_list(barred)
    return _pause_fit(listed) if heavy_font else listed


# The pause list with the 2008 font. Its buttons' texts are fields 153 units wide, 150 from the
# screen behind the list (the map's frame, a section's panel), set for the game's narrow letters.
# In the heavy font "ЦЕПЬ СОБЫТИЙ" came to 155 (measured on a frame of the game: the font is 14.5
# to its em there, 2.2 between letters) and lost its last letter; the map screen's hints (171 for
# "ВЫБЕРИТЕ МЕНЮ" in the 126 they have) ran on over the map's frame. So, with that font only:
PAUSE_LABEL_SIZE = 18          # the buttons' texts, of the game's 20 ...
PAUSE_LABEL_SPACING = 1.0      # ... with this between their letters, of the game's 2: 130 for the longest
PAUSE_HINTS = 0.80             # the hints, sign and text, this much smaller about their left ends


def edit_text_format(data, char, size=None, spacing=None):
    """The movie with an edit text's letters `size` high (in the HUD's units: the field's own
    height and its first text's) and `spacing` between them (its first text's, which the texts
    set later keep). Unchanged when the field is not there."""
    start = pm.movie_start(data)
    out, changed = bytearray(data[:start]), False
    for code, head, body, tag_end in pm.tags(data, start, len(data)):
        if code == 37 and struct.unpack_from('<H', data, body)[0] == char:
            r = _BitReader(data, body + 2)
            n = r.u(5)
            r.u(4 * n)
            p = r.end()
            f1, f2 = data[p], data[p + 1]
            tag = bytearray(data[body:tag_end])
            if size is not None and f1 & 1:
                q = p + 2 + 2
                if f2 & 0x80:
                    q = data.index(b'\0', p + 4) + 1
                struct.pack_into('<H', tag, q - body, int(round(size * 20)))
            tag = bytes(tag)
            if size is not None:
                tag = re.sub(rb'size="\d+"', b'size="%d"' % int(round(size)), tag)
            if spacing is not None:
                tag = re.sub(rb'letterSpacing="[-\d.]+"', b'letterSpacing="%f"' % spacing, tag)
            out += pm.tag(37, tag)
            changed = True
            continue
        out += data[head:tag_end]
    return pm.with_length(bytes(out)) if changed else data


def text_format(data, char):
    """(the letters' height in the HUD's units, the first text's letter spacing or None) of an
    edit text, or None."""
    for code, _, body, tag_end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 37 and struct.unpack_from('<H', data, body)[0] == char:
            r = _BitReader(data, body + 2)
            n = r.u(5)
            r.u(4 * n)
            p = r.end()
            height = struct.unpack_from('<H', data, p + 4)[0] / 20 if data[p] & 1 and not data[p + 1] & 0x80 else None
            found = re.search(rb'letterSpacing="([-\d.]+)"', data[body:tag_end])
            return height, float(found.group(1)) if found else None
    return None


def _pause_fit(data):
    """The pause list's texts fitted to their column for the 2008 font (see PAUSE_LABEL_SIZE)."""
    named = exports(data)
    button, overlay = named.get('PauseButton'), named.get('PauseOverlay')
    if button is None or overlay is None:
        return data
    labels = set()
    for f in _places(data, button) or []:
        if 'char' not in f:
            continue
        if f.get('name') == b'txtLabel' and text_field(data, f['char']):
            labels.add(f['char'])
        for g in _places(data, f['char']) or []:        # (its blurred copy's)
            if g.get('name') == b'txtLabel' and 'char' in g and text_field(data, g['char']):
                labels.add(g['char'])
    for char in sorted(labels):
        now = text_format(data, char)[1]     # (a text set closer already stays so)
        data = edit_text_format(data, char, size=PAUSE_LABEL_SIZE,
                                spacing=PAUSE_LABEL_SPACING if now is None else min(now, PAUSE_LABEL_SPACING))

    def smaller(f):
        if f['move'] or not f.get('name', b'').startswith(b'mcHint') or 'matrix' not in f:
            return False
        sx, sy, r0, r1, tx, ty = f['matrix']
        f['matrix'] = (int(round(sx * PAUSE_HINTS)), int(round(sy * PAUSE_HINTS)), r0, r1, tx, ty)
        return True
    return edit_places(data, overlay, smaller)


def _owners(data, char):
    """The sprites that place a character."""
    out = []
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 39:
            for c2, _, b2, e2 in pm.tags(data, body + 4, end):
                if c2 in (26, 70) and _parse_place(data, b2, c2, e2).get('char') == char:
                    out.append(struct.unpack_from('<H', data, body)[0])
                    break
    return out


def _pause_list(data):
    """The pause list as bare text: the boxes behind its buttons are hidden, as is the faint copy
    of the bar under the buttons that are not chosen, and their text is white (dim when the list
    is not in use) instead of dark gold and black."""
    ids = image_ids(data)
    for name in PAUSE_BACKS:
        for shape in (_shapes_with(data, ids[name]) if name in ids else ()):
            data = hide_char(data, shape)
    bar = ids.get(PAUSE_BAR)
    pulse = _sprite_placing(data, WIRE_BAR)
    for shape in (_shapes_with(data, bar) if bar is not None else ()):
        for holder in _owners(data, shape):          # the sprite that is the bar's picture
            for owner in _owners(data, holder):
                if owner == pulse:
                    continue

                def faint(f, holder=holder):         # a flat, faint copy of it
                    if f.get('char') != holder or f.get('cx', (None, None))[1] is None:
                        return False
                    mul, add = f['cx']
                    f['cx'] = ((mul[0], mul[1], mul[2], 0) if mul else (0, 0, 0, 0), add)
                    return True
                data = edit_places(data, owner, faint)
    button = exports(data).get('PauseButton')
    colours = {}
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 39 and struct.unpack_from('<H', data, body)[0] == button:
            state = None
            for c2, _, b2, e2 in pm.tags(data, body + 4, end):
                if c2 == 43:
                    state = data[b2:data.index(b'\0', b2)].decode('latin-1').lower()
                elif c2 in (26, 70) and state in PAUSE_TEXT:
                    f = _parse_place(data, b2, c2, e2)
                    if f.get('name') == b'txtLabel' and 'char' in f:
                        colours[f['char']] = PAUSE_TEXT[state]
    if not colours:
        return data
    start = pm.movie_start(data)
    out = bytearray(data[:start])
    for code, head, body, end in pm.tags(data, start, len(data)):
        char = struct.unpack_from('<H', data, body)[0] if code == 37 else None
        new = _edit_colour(data, body, end, colours[char]) if char in colours else None
        out += pm.tag(37, new) if new is not None else data[head:end]
    return pm.with_length(bytes(out))


def _pause_bar(data):
    """protoingamepause.gfx with the 2008 pause list: the chosen button lies on a red bar bound
    in barbed wire (the button's glow, a soft blob that faded to a quarter, takes the bar's picture
    and stays whole); the gradient behind the list is hidden (its picture is the bar's now) and
    the black column behind it is see-through, so the game shows, grey, behind the list."""
    ids = image_ids(data)
    glow, bar = ids.get('protoingamepause__I3A.dds'), ids.get(PAUSE_BAR)
    named = exports(data)
    overlay = named.get('PauseOverlay')
    glows = _shapes_with(data, glow) if glow is not None else []
    panels = _shapes_with(data, bar) if bar is not None else []
    pulse = _sprite_placing(data, b'mcButtonGlow')
    if overlay is None or pulse is None or len(glows) != 1 or len(panels) != 1:
        return data
    data = hide_char(data, panels[0])
    # The glow's shape (64 x 32 units about its middle) shows the picture's top quarter (256 x 64).
    data, n = refill(data, glow, bar, kind=0x41, matrix=_matrix(5.0, 10.0, -640, -320),
                     shape_filter=lambda d, body: struct.unpack_from('<H', d, body)[0] == glows[0])
    if n != 1:
        return data
    data = _define_before(data, bar, glows[0])

    def whole(f):  # the chosen button's glow: in at once, then whole (it faded to a quarter)
        if not f['move'] or 'cx' not in f:
            return False
        f['cx'] = ((256, 256, 256, 256), None)
        return True
    data = edit_places(data, pulse, whole)

    def column(f):  # the black column behind the list
        if f['depth'] == 1 and not f['move'] and 'cx' not in f and 'char' in f:
            f['cx'] = ((256, 256, 256, 150), None)
            return True
        return False
    return edit_places(data, overlay, column)


MARK = 0xFF00FF    # magenta: the menus' film pass (post_process.frag) shows it as the mod's red


def patch_highlight(data):
    """A menu movie with the standard control's chosen button in the mod's red. The control
    (the stdcontrol class, compiled into every movie that uses it) shows the chosen button's text
    with a glow of its text colour, set by SetHighlightColour only once a colour was set; here
    the glow is always the mark's colour (red after the film pass). Unchanged without the class."""
    start = pm.movie_start(data)
    out = bytearray(data[:start])
    changed = False
    for code, head, body, end in pm.tags(data, start, len(data)):
        if code == 59 and b'SetHighlightColour' in data[body:end]:
            base = body + 2
            chunk = bytearray(data[base:end])
            acts = pm.actions(data, base, end, [])
            glow = None
            for i, (pos, op, at, length, value) in enumerate(acts):
                if op != 0x96 or not isinstance(value, list):
                    continue
                if value == [1, 'mTextColourSet', False] and data[at + length - 2] == 5:
                    chunk[at + length - 1 - base] = 1     # a colour counts as set from the start
                    changed = True
                elif value == ['shadowColor', 1, 'mTextColour'] and i + 1 < len(acts) and acts[i + 1][1] == 0x4e:
                    glow = (pos, acts[i + 1][0] + 1, at, length)
            if glow is not None:
                pos, stop, at, length = glow
                raw = data[at:at + length]
                first = raw[:3] if raw[0] == 9 else raw[:2]   # 'shadowColor' in the constant pool
                if raw[0] in (8, 9):
                    payload = first + b'\x07' + struct.pack('<I', MARK)
                    rel = [(p - base, op, b - base, n, v) for p, op, b, n, v in acts]
                    chunk = bytearray(pm.splice(bytes(chunk), rel, pos - base, stop - base,
                                                b'\x96' + struct.pack('<H', len(payload)) + payload))
                    changed = True
            out += pm.tag(59, data[body:base] + bytes(chunk))
            continue
        out += data[head:end]
    return pm.with_length(bytes(out)) if changed else data


CHOSEN_LABELS = ('highlight', 'highlighted', 'onselect', 'selected')   # a control's chosen states


def _is_red(r, g, b):
    return r >= 100 and g == 0 and b == 0


def _mark_filters(rest):
    """A PlaceObject3's filters with the red glows and shadows in the mark's colour, or None."""
    if not rest:
        return None
    out, p, changed = bytearray(rest), 1, False
    sizes = {0: 23, 1: 9, 2: 15, 3: 27, 6: 80}
    for _ in range(rest[0]):
        if p >= len(rest) or rest[p] not in sizes:
            break
        kind = rest[p]
        if kind in (0, 2) and _is_red(*rest[p + 1:p + 4]):
            out[p + 3] = out[p + 1]
            changed = True
        p += 1 + sizes[kind]
    return bytes(out) if changed else None


def _colour_at(d, body):
    """Where a DefineEditText's colour is, or None when it has none."""
    p = _rect_end(d, body + 2)
    flags, flags2 = d[p], d[p + 1]
    p += 2
    if flags & 0x01:
        p += 2
    if flags2 & 0x80:
        p = d.index(b'\0', p) + 1
    if flags & 0x01:
        p += 2
    return p if flags & 0x04 else None


def _edit_colour(d, body, end, rgb):
    """A DefineEditText's body with its text in one colour (the field's and its first text's)."""
    p = _colour_at(d, body)
    if p is None:
        return None
    out = bytearray(d[body:end])
    out[p - body:p - body + 3] = rgb.to_bytes(3, 'big')
    at = out.find(b'color="#', p - body)
    if at >= 0:
        out[at + 8:at + 14] = b'%06x' % rgb
    return bytes(out)


WIRE_BAR = b'mcButtonGlow'   # the pause list's chosen button lies on the wire bar: its text stays white
WIRE_ROW = {'highlight', 'onselect', 'unhighlight', 'empty'}   # ... as a pause screen's row or tab (PAUSE_ROW)


def _mark_text_colour(d, body, end):
    """A DoAction's body with every `textColor = <number>` in the mark's colour, or None."""
    out, changed = bytearray(d[body:end]), False
    for pos, op, at, length, value in pm.actions(d, body, end, []):
        if op == 0x96 and isinstance(value, list) and len(value) >= 2 and value[-2] == 'textColor' \
                and type(value[-1]) is int and d[at + length - 5] == 7:
            out[at + length - 4 - body:at + length - body] = struct.pack('<I', MARK)
            changed = True
    return bytes(out) if changed else None


def patch_selection(data, keep=()):
    """A menu movie with what shows a control as chosen in the mark's colour (MARK: the mod's
    red once the menus' film pass has run; everything else there is black and white).

    A control is a sprite whose frames carry labels, one of them a chosen state (CHOSEN_LABELS:
    Highlight beside UnHighlight, ...). The chosen control's text is red, as the main menu's
    chosen button: the texts only a chosen state shows take the mark, as do the colours its
    frames give a text (`textColor = ...`), the tints on a text's blurred copy and the red glows
    and shadows. The bar or haze under a chosen row keeps its colour (grey under the film); a
    red haze drawn over the text goes under it. A control without any text, on its own or in
    the sprite that shows it (a node's ring), takes the mark on its flat red or white tint.
    What lies on the wire bar keeps its white text: the pause list's buttons (WIRE_BAR), the
    pause screens' rows and tabs (WIRE_ROW), and the sprites in `keep`. Unchanged when the movie
    has no such control."""
    start = pm.movie_start(data)
    kinds, sprites, edits, placed, wired = {}, {}, {}, {}, {}
    for code, head, body, end in pm.tags(data, start, len(data)):
        if code in (26, 70):
            f = _parse_place(data, body, code, end)
            if 'char' in f:
                placed.setdefault(f['char'], []).append((0, False))
        elif code == 37:
            cid = struct.unpack_from('<H', data, body)[0]
            kinds[cid], edits[cid] = 'edit', (head, body, end)
        elif code == 39:
            sid = struct.unpack_from('<H', data, body)[0]
            kinds[sid] = 'sprite'
            inner = pm.tags(data, body + 4, end)
            labels, frame = {}, 0
            for c2, h2, b2, e2 in inner:
                if c2 == 43:
                    labels[frame] = data[b2:data.index(b'\0', b2)].decode('latin-1').lower()
                elif c2 == 1:
                    frame += 1
            control = len(labels) > 1 and any(l in CHOSEN_LABELS for l in labels.values())
            rows, frame, state = [], 0, False
            for c2, h2, b2, e2 in inner:
                if frame in labels:
                    state = control and labels[frame] in CHOSEN_LABELS
                if c2 == 1:
                    frame += 1
                elif c2 in (26, 70):
                    f = _parse_place(data, b2, c2, e2)
                    rows.append((state, c2, h2, e2, f))
                    if 'char' in f:
                        placed.setdefault(f['char'], []).append((sid, state))
                elif c2 == 28:
                    rows.append((state, c2, h2, e2, {'depth': struct.unpack_from('<H', data, b2)[0]}))
                elif c2 == 12:
                    rows.append((state, c2, h2, e2, {'depth': None, 'body': b2}))
            sprites[sid] = (head, body, end, control, rows)
            wired[sid] = WIRE_ROW <= set(labels.values())
    if not any(s[3] for s in sprites.values()):
        return data

    only = set()        # the characters only a chosen state shows
    while True:
        more = {c for c, where in placed.items() if c not in only
                and all(chosen or parent in only for parent, chosen in where)}
        if not more:
            break
        only |= more

    def places(char):
        return [f for _, c, _, _, f in sprites[char][4] if c in (26, 70) and 'char' in f]

    def text_only(char, seen=()):
        if kinds.get(char) == 'edit':
            return True
        if kinds.get(char) != 'sprite' or char in seen:
            return False
        chars = [f['char'] for f in places(char)]
        return bool(chars) and all(text_only(c, seen + (char,)) for c in chars)

    def texts(char, seen=()):
        if kinds.get(char) == 'edit':
            return {char}
        out = set()
        if kinds.get(char) == 'sprite' and char not in seen:
            for f in places(char):
                out |= texts(f['char'], seen + (char,))
        return out

    new_tags = {}       # a tag's start: its new bytes
    marked, groups = set(), []
    for sid, (head, body, end, control, rows) in sprites.items():
        whole = sid in only
        if not control and not whole:
            continue
        kept = sid in keep or wired.get(sid) or any(f.get('name') == WIRE_BAR for f in places(sid))
        # ... with a text of its own, or part of a control that has one (a row's bar, its arrows)
        worded = any(texts(f['char']) for f in places(sid)) or any(
            parent and any(texts(f['char']) for f in places(parent)) for parent, _ in placed.get(sid, ()))
        at, text_depths, mine = {}, set(), set()
        over = {}       # a red haze's depth: its character (None: more than one there)
        for state, code, h, e, f in rows:
            if code == 28:
                continue
            if code == 12:
                if state and not kept:
                    new = _mark_text_colour(data, f['body'], e)
                    if new is not None:
                        new_tags[h] = pm.tag(12, new)
                continue
            depth = f['depth']
            if 'char' in f:
                at[depth] = f['char']
            char = at.get(depth)
            if not (state or whole):
                continue
            is_text = text_only(char) if char is not None else False
            changed = False
            if state and 'char' in f and is_text:
                text_depths.add(depth)
                mine |= texts(char)
            mul, add = f.get('cx', (None, None))
            flat = mul is None or tuple(mul[:3]) in ((0, 0, 0), (256, 256, 256))
            if add is not None and state and not kept:
                if is_text and add[0] > 0:
                    # a text's blurred copy, tinted: the mark's colour through the same tint
                    f['cx'] = (mul, (add[0], 0, add[0], add[3]))
                    changed = True
                elif not is_text and not worded and flat \
                        and (_is_red(*add[:3]) or tuple(add[:3]) == (255, 255, 255)):
                    f['cx'] = ((0, 0, 0, mul[3]) if mul is not None else None, (add[0], 0, add[0], add[3]))
                    changed = True
                elif not is_text and _is_red(*add[:3]) and 'char' in f:
                    over[depth] = char if over.get(depth, char) == char else None
            if code == 70 and f.get('flags3', 0) & 1:
                rest = _mark_filters(f['rest'])
                if rest is not None:
                    f['rest'], changed = rest, True
            if changed:
                new_tags[h] = pm.tag(code, _build_place(f))
        if control and not kept:
            marked |= mine
            groups.append(mine)
            # A red haze over the text: under it (one free depth below the lowest text).
            used = {f['depth'] for _, _, _, _, f in rows}
            for depth, char in over.items():
                if char is None or not text_depths or depth < min(text_depths):
                    continue
                target = min(text_depths) - 1
                if target < 1 or target in used:
                    continue
                if any(c in (26, 70) and f['depth'] == depth and f.get('char', char) != char
                       for _, c, _, _, f in rows):
                    continue
                used.add(target)
                for state, code, h, e, f in rows:
                    if f['depth'] != depth:
                        continue
                    if code == 28:
                        new_tags[h] = pm.tag(28, struct.pack('<H', target))
                    else:
                        f['depth'] = target
                        new_tags[h] = pm.tag(code, _build_place(f))
    marked &= only

    def black(char):
        p = _colour_at(data, edits[char][1])
        return p is not None and data[p:p + 3] == b'\0\0\0'
    for group in groups:    # a black copy under a coloured text is its shadow: it stays black
        mine = group & marked
        if any(black(c) for c in mine) and not all(black(c) for c in mine):
            marked -= {c for c in mine if black(c)}
    for char in sorted(marked):
        head, body, end = edits[char]
        new = _edit_colour(data, body, end, MARK)
        if new is not None:
            new_tags[head] = pm.tag(37, new)
    if not new_tags:
        return data

    out = bytearray(data[:start])
    for code, head, body, end in pm.tags(data, start, len(data)):
        if code == 39:
            inner = bytearray()
            for c2, h2, b2, e2 in pm.tags(data, body + 4, end):
                inner += new_tags.get(h2, data[h2:e2])
            out += pm.tag(39, data[body:body + 4] + bytes(inner))
        else:
            out += new_tags.get(head, data[head:end])
    return pm.with_length(bytes(out))


# ---- Alex's jacket, as in the 2008 build: a wide, faded print across the shoulders
#
# The game's jacket (alex_body_dm in art/alex/alex.p3d, BC1 with its mip levels) has a small
# bright red tribal emblem in the middle of the back's yoke. The 2008 build (1:20 of its video,
# Alex's back filling the screen) shows the same curling motif, a little bigger, in thin dull salmon
# strokes; its
# sleeves' stripes are nearly white and the jeans a light grey. Only the blocks over those parts
# are written again, at every mip level.

ALEX_PACKAGE = 'art/alex/alex.p3d.rz'
JACKET = 'alex_body_dm.dds'
YOKE = (18, 262, 258, 363)      # the back's yoke on the jacket's picture (between its two seams)
STRIPES = (835, 0, 935, 300)    # the sleeves' two stripes
JEANS = (744, 264, 1024, 808)   # the jeans
PRINT_SCALE = 1.1               # the 2008 print: the game's emblem a little bigger, thinner ...
PRINT_FILL, PRINT_EDGE = (178, 108, 110), (204, 146, 144)   # ... in a dull salmon, lighter at its edges


def _jacket(original):
    """The jacket's picture as in 2008: the emblem thinner and dull salmon; the stripes and jeans
    lighter."""
    from PIL import Image, ImageChops, ImageFilter
    img = original.convert('RGB')
    x0, y0, x1, y1 = YOKE
    area = img.crop((x0, y0, x1, y1))
    w, h = area.size
    # the emblem: its red, a little wider; filled from the leather about it
    r, g, b = area.split()
    red = ImageChops.subtract(r, ImageChops.lighter(g, b)).point(lambda v: 255 if v > 10 else 0)
    hole = red.filter(ImageFilter.MaxFilter(7))
    keep = ImageChops.invert(hole)
    fill = area.copy()
    for radius in (2, 4, 8, 16):    # normalised blur of what is kept, out into the hole
        num = Image.composite(area, Image.new('RGB', area.size), keep).filter(ImageFilter.GaussianBlur(radius))
        den = keep.filter(ImageFilter.GaussianBlur(radius))
        est = Image.merge('RGB', [Image.eval(ImageChops.multiply(c, Image.new('L', c.size, 255)), lambda v: v) for c in num.split()])
        px, dp, ep = fill.load(), den.load(), est.load()
        hp = hole.load()
        for yy in range(h):
            for xx in range(w):
                if hp[xx, yy] and dp[xx, yy] > 8:
                    k = 255.0 / dp[xx, yy]
                    px[xx, yy] = tuple(min(255, int(v * k)) for v in ep[xx, yy])
        hole = Image.composite(Image.new('L', area.size, 0), hole, den.point(lambda v: 255 if v > 8 else 0))
    grain = _noise(area.size, 77, 0.6).point(lambda v: 128 + (v - 128) // 6)
    fill = Image.merge('RGB', [ImageChops.add(c, grain, 1, -128) for c in fill.split()])
    area = Image.composite(fill, area, red.filter(ImageFilter.MaxFilter(7)))
    # the print: the game's own emblem, bigger, pink with pale edges (as at 1:20 in the 2008
    # video, where Alex's back fills the screen as he consumes)
    k = 4
    strength = ImageChops.subtract(r, ImageChops.lighter(g, b)).point(lambda v: min(255, v * 3))
    emblem = strength.resize((w * k, h * k), Image.BICUBIC).filter(ImageFilter.GaussianBlur(k * 0.9))
    emblem = emblem.point(lambda v: 255 if v > 90 else 0)
    box = emblem.getbbox()
    if box is not None:
        art = emblem.crop(box)
        scale = min(PRINT_SCALE, (w * k - 8 * k) / art.width, (h * k - 4 * k) / art.height)
        art = art.resize((max(1, round(art.width * scale)), max(1, round(art.height * scale))), Image.LANCZOS)
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        shape = Image.new('L', (w * k, h * k), 0)
        shape.paste(art, (round(cx - art.width / 2), round(cy - art.height / 2)))
        shape = shape.point(lambda v: 255 if v > 127 else 0).filter(ImageFilter.MinFilter(5))   # thinner strokes
        edge = shape.filter(ImageFilter.GaussianBlur(k * 0.8)).point(lambda v: 255 if v > 40 else 0)
        wear = _noise((w * k, h * k), 2009, 3).point(lambda v: 0 if v > 205 else 255)
        rim = ImageChops.multiply(edge, wear).filter(ImageFilter.GaussianBlur(1.2)).resize((w, h), Image.LANCZOS)
        body = ImageChops.multiply(shape, wear).filter(ImageFilter.GaussianBlur(1.2)).resize((w, h), Image.LANCZOS)
        area = Image.composite(Image.new('RGB', (w, h), PRINT_EDGE), area, rim)
        area = Image.composite(Image.new('RGB', (w, h), PRINT_FILL), area, body)
    out = img.copy()
    out.paste(area, (x0, y0))
    # the sleeves' stripes nearly white, the jeans a light grey (2008: 1:20, 1:29)
    sx0, sy0, sx1, sy1 = STRIPES
    sleeve = out.crop(STRIPES)
    grey = sleeve.convert('L')
    stripe = Image.eval(grey, lambda v: 255 if 95 <= v <= 200 else 0)
    chroma = ImageChops.subtract(sleeve.convert('RGB').getchannel('R'), sleeve.getchannel('B')).point(lambda v: 255 if v < 25 else 0)
    stripe = ImageChops.multiply(stripe, chroma).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))
    lifted = Image.merge('RGB', [grey.point(lambda v: min(255, int(v * 1.45 + 32)))] * 3)
    out.paste(Image.composite(lifted, sleeve, stripe), (sx0, sy0))
    jeans = out.crop(JEANS)
    jg = jeans.convert('L')
    light = Image.merge('RGB', [jg.point(lambda v, c=c: min(255, int(v * 1.3 + c))) for c in (40, 40, 36)])
    out.paste(Image.blend(jeans, light, 0.8), JEANS[:2])
    return out


def _bc_blocks(image, fmt):
    """Linear BC1 (fmt 35) or BC3 (37) blocks of an RGB(A) picture whose sides are whole blocks."""
    import io
    buffer = io.BytesIO()
    image.convert('RGBA').save(buffer, format='DDS', pixel_format='DXT1' if fmt == 35 else 'DXT5')
    raw = buffer.getvalue()
    expected = (image.width // 4) * (image.height // 4) * (8 if fmt == 35 else 16)
    return raw[len(raw) - expected:]


def _untile(raw, bw, bh, size):
    """The PS4's 1D thin tiling (8 x 8 blocks a tile, Morton order) back to linear blocks."""
    linear = bytearray(bw * bh * size)
    for ty in range(bh // 8):
        for tx in range(bw // 8):
            base = (ty * (bw // 8) + tx) * 64
            for i in range(64):
                x = (i & 1) | ((i >> 2) & 1) << 1 | ((i >> 4) & 1) << 2
                y = ((i >> 1) & 1) | ((i >> 3) & 1) << 1 | ((i >> 5) & 1) << 2
                at = ((ty * 8 + y) * bw + tx * 8 + x) * size
                linear[at:at + size] = raw[(base + i) * size:(base + i + 1) * size]
    return bytes(linear)


def _mip_payload(image, fmt, levels_of, original=None, box=None):
    """A GNF texture's whole payload (every mip level, each tiled and stored in whole 32 x 32
    tiles, upside down) from its top level, `levels_of` its mip count. With the `original`
    payload and a `box` (upright pixels), only the blocks over the box (at each level's scale)
    are written new: the rest keeps the game's own blocks, untouched by encoding them again."""
    import proto_prompts
    from PIL import Image
    size = 8 if fmt == 35 else 16
    out = bytearray()
    w, h = image.size
    level = image
    at = 0
    for i in range(levels_of):
        if i:
            w, h = max(1, w // 2), max(1, h // 2)
            level = image.resize((w, h), Image.LANCZOS)
        W, H = (w + 31) // 32 * 32, (h + 31) // 32 * 32
        bw, bh = W // 4, H // 4
        stored = Image.new(image.mode, (W, H))
        stored.paste(level.transpose(Image.FLIP_TOP_BOTTOM), (0, 0))
        blocks = _bc_blocks(stored, fmt)
        n = bw * bh * size
        if original is not None and box is not None:
            old = bytearray(_untile(original[at:at + n], bw, bh, size))
            k = 2 ** i
            for b in (box if isinstance(box[0], tuple) else (box,)):
                x0, x1 = b[0] // k // 4, min(bw, (b[2] + k - 1) // k // 4 + 1)
                # the box upright, rows counted from the stored (upside down) picture's top
                y0, y1 = (h - (b[3] + k - 1) // k) // 4, min(bh, (h - b[1] // k) // 4 + 1)
                for by in range(max(0, y0), y1):
                    row = (by * bw + x0) * size
                    old[row:row + (x1 - x0) * size] = blocks[row:row + (x1 - x0) * size]
            blocks = bytes(old)
        out += proto_prompts.tile_bc(blocks, bw, bh, size)
        at += n
    return bytes(out)


def _mip_count(gnf, fmt, width, height, header):
    """How many mip levels the GNF payload holds (tiled, in whole 32 x 32 tiles)."""
    size = 8 if fmt == 35 else 16
    have, total, count, w, h = len(gnf) - header, 0, 0, width, height
    while total < have:
        total += ((w + 31) // 32) * ((h + 31) // 32) * 64 * size
        count += 1
        if w == 1 and h == 1:
            break
        w, h = max(1, w // 2), max(1, h // 2)
    return count if total == have else None


def patch_alex(data):
    """art/alex/alex.p3d (bytes, unpacked) with the 2008 jacket; returns (data, changed)."""
    import proto_prompts
    found = []

    def walk(start, end, current):
        for cid, pos, header, total in proto_prompts.chunks(data, start, end):
            if cid == 0x19000:
                current = proto_prompts.pstring(data, pos + 12)[0]
            if cid == 0x19002 and current == JACKET:
                found.append((pos, total))
            elif header < total and cid in (0x19000, 0x19001):
                walk(pos + header, pos + total, current)
    walk(12, len(data), None)
    if len(found) != 1:
        return data, False
    pos, total = found[0]
    gnf = data[pos + 16:pos + total]
    if gnf[:4] != b'GNF ':
        return data, False
    fmt, width, height, tiling, header = proto_prompts.gnf_info(gnf)
    count = _mip_count(gnf, fmt, width, height, header)
    if fmt not in (35, 37) or tiling != 13 or (width, height) != (1024, 1024) or not count:
        return data, False
    original = _decode_level(gnf[header:], width, height, fmt)
    payload = _mip_payload(_jacket(original), fmt, count, gnf[header:], (YOKE, STRIPES, JEANS))
    if len(payload) != len(gnf) - header:
        return data, False
    out = bytearray(data)
    out[pos + 16 + header:pos + total] = payload
    return bytes(out), True


def _decode_level(raw, width, height, fmt):
    """A GNF picture's top level (BC1 or BC3, tiled, upside down) upright, as RGBA."""
    import io
    from PIL import Image
    size = 8 if fmt == 35 else 16
    W, H = (width + 31) // 32 * 32, (height + 31) // 32 * 32
    linear = _untile(raw, W // 4, H // 4, size)
    four = b'DXT1' if fmt == 35 else b'DXT5'
    dds = struct.pack('<4sIIIIIII44xIII20xI16x', b'DDS ', 124, 0x1007, H, W, 0, 0, 1, 32, 4,
                      struct.unpack('<I', four)[0], 0x1000) + bytes(linear)
    with Image.open(io.BytesIO(dds)) as image:
        return image.convert('RGBA').crop((0, 0, width, height)).transpose(Image.FLIP_TOP_BOTTOM)


WHEEL_RING_DEPTH = 2   # in powerring, under its wedges and nodes (1 is the counter ring)


def patch_powers(data):
    """protohud.gfx with the 2008 power wheel: a ring of dark smoke through the powers, the
    chosen one on red smoke, its name over Alex's head (the pictures: see BETA_PICTURES). The
    chosen power's ring picture (protohud__I54) becomes the smoke ring, on a copy of its shape
    placed in the wheel; its own shape takes a cleared picture."""
    ids = image_ids(data)
    ring_picture, blank = ids.get('protohud__I54.dds'), ids.get('protohud__I1E3.dds')
    wheel = _sprite_placing(data, b'powerring')
    if wheel is None:
        return data

    def edit(f):
        name = f.get('name') or b''
        if name.startswith(b'selectWedge') and f.get('cx') and f['cx'][1]:
            mul, add = f['cx']
            f['cx'] = ((mul[0], mul[1], mul[2], 235), (175, 14, 10, add[3]))  # red smoke
            return True
        if name == b'PowerNameText' and 'matrix' in f and not f['move']:
            sx, sy, r0, r1, tx, _ = f['matrix']
            f['matrix'] = (sx, sy, r0, r1, tx, -95 * 20)  # over Alex's head
            return True
        return False
    data = edit_places(data, wheel, edit)
    if ring_picture is None or blank is None:
        return data
    shapes = _shapes_with(data, ring_picture)
    if len(shapes) != 1:
        return data
    ring = max(_char_ids(data)) + 1
    data = add_shape_copy(data, shapes[0], ring, wheel, ring_picture, ring_picture, None, None)
    data, _ = refill(data, ring_picture, blank,
                     shape_filter=lambda d, body: struct.unpack_from('<H', d, body)[0] == shapes[0])
    data = _define_before(data, blank, shapes[0])
    data = _define_before(data, ring_picture, ring)
    # The ring through the nodes (197 units out): the picture's ring is at 0.78 of its half size,
    # 64 units.
    scale = int(round(197 / (0.78 * 64) * 65536))
    return add_place(data, wheel, {'move': 0, 'depth': WHEEL_RING_DEPTH, 'char': ring,
                                   'matrix': (scale, scale, 0, 0, 0, 0),
                                   'cx': ((256, 256, 256, 200), None)})


def add_place(data, sprite_id, fields):
    """The movie with a PlaceObject2 (fields as _parse_place gives) added to the first frame of
    one sprite."""

    def walk(pos, end):
        out, changed = bytearray(), False
        for code, head, body, tag_end in pm.tags(data, pos, end):
            if code == 39 and not changed:
                sid = struct.unpack_from('<H', data, body)[0]
                if sid == sprite_id:
                    inner = bytearray()
                    added = False
                    for c2, h2, b2, e2 in pm.tags(data, body + 4, tag_end):
                        if c2 == 1 and not added:
                            inner += pm.tag(26, _build_place(fields))
                            added = True
                        inner += data[h2:e2]
                    if added:
                        out += pm.tag(39, data[body:body + 4] + bytes(inner))
                        changed = True
                        continue
                else:
                    inner, inner_changed = walk(body + 4, tag_end)
                    if inner_changed:
                        out += pm.tag(39, data[body:body + 4] + inner)
                        changed = True
                        continue
            out += data[head:tag_end]
        return bytes(out), changed

    start = pm.movie_start(data)
    rest, changed = walk(start, len(data))
    return pm.with_length(data[:start] + rest) if changed else data


def _define_before(data, image_id, shape_id):
    """The movie with the external image `image_id` (tag 1001) defined before shape `shape_id`,
    which now fills with it (a character is defined before it is used)."""
    start = pm.movie_start(data)
    tags = list(pm.tags(data, start, len(data)))
    ids = [struct.unpack_from('<H', data, body)[0] if code in (1001, 2, 22, 32, 83) else None
           for code, _, body, _ in tags]
    at_image = next(i for i, (t, c) in enumerate(zip(tags, ids)) if t[0] == 1001 and c == image_id)
    at_shape = next(i for i, (t, c) in enumerate(zip(tags, ids)) if t[0] != 1001 and c == shape_id)
    if at_image < at_shape:
        return data
    order = list(range(len(tags)))
    order.remove(at_image)
    order.insert(at_shape, at_image)
    out = bytearray(data[:start])
    for i in order:
        out += data[tags[i][1]:tags[i][3]]
    return pm.with_length(bytes(out))


def _shapes_with(data, bitmap):
    """The ids of the top-level shapes filled with picture `bitmap`."""
    return [struct.unpack_from('<H', data, body)[0] for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data))
            if code in (2, 22, 32, 83) and _refill_tag(data, code, body, end, bitmap, bitmap) is not None]


def _char_ids(data):
    """The ids of the movie's characters (all the tags that define one)."""
    out = []

    def walk(pos, end):
        for code, _, body, tag_end in pm.tags(data, pos, end):
            if code in (2, 22, 32, 83, 39, 1001, 37, 11, 33, 10, 48, 75, 46, 84, 34, 7, 6, 21, 35, 36, 20):
                out.append(struct.unpack_from('<H', data, body)[0])
            if code == 39:
                walk(body + 4, tag_end)
    walk(pm.movie_start(data), len(data))
    return out


def hide_char(data, char):
    """The movie with every placement of a character in a sprite made clear (alpha 0)."""
    owners = []

    def walk(pos, end, owner):
        for code, _, body, tag_end in pm.tags(data, pos, end):
            if code == 39:
                walk(body + 4, tag_end, struct.unpack_from('<H', data, body)[0])
            elif code in (26, 70) and owner is not None and data[body] & 2:
                if _parse_place(data, body, code, tag_end).get('char') == char and owner not in owners:
                    owners.append(owner)
    walk(pm.movie_start(data), len(data), None)

    def hide(f):
        if f.get('char') != char:
            return False
        mul, add = f.get('cx') or ((256, 256, 256, 256), None)
        f['cx'] = ((mul[0], mul[1], mul[2], 0), add)
        return True
    for owner in owners:
        data = edit_places(data, owner, hide)
    return data


def _places(data, sprite_id):
    """The fields of the PlaceObject2/3 tags of one sprite (see _parse_place)."""
    out = []

    def walk(pos, end):
        for code, _, body, tag_end in pm.tags(data, pos, end):
            if code == 39:
                if struct.unpack_from('<H', data, body)[0] == sprite_id:
                    for c2, _, b2, e2 in pm.tags(data, body + 4, tag_end):
                        if c2 in (26, 70):
                            out.append(_parse_place(data, b2, c2, e2))
                else:
                    walk(body + 4, tag_end)
    walk(pm.movie_start(data), len(data))
    return out


def _sprite_placing(data, name):
    """The id of the sprite placed under `name` (the first such placement)."""
    found = []

    def walk(pos, end):
        for code, _, body, tag_end in pm.tags(data, pos, end):
            if found:
                return
            if code == 39:
                walk(body + 4, tag_end)
            elif code in (26, 70) and data[body] & 0x22 == 0x22:
                f = _parse_place(data, body, code, tag_end)
                if f.get('name') == name:
                    found.append(f['char'])
    walk(pm.movie_start(data), len(data))
    return found[0] if found else None
