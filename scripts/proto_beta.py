#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""PROTOTYPE, the 2008 beta mod: what the April 2008 build shown on GameSpot's "On the Spot"
did differently, rebuilt from the player's own game files (nothing of the game ships).

The HUD (protohud.gfx, through scripts/proto_menu.py's pipeline, so loose files and archive
dumps alike):

  * the minimap's ring takes the alert's colour, as in 2008: grey while nobody watches, yellow
    when Alex is being watched, red when his cover is blown. The game tells its awareness meter
    the state (SetAwarenessWatched: 0 IDLE, 1 WATCHED, 2 BLOWN); the patched function also
    tints the minimap's overlay (_level0.mcAnchor.minimapHUD.minimapOverlay).

The camera, the cinematic camera on consumes and the picture are the port's own (game/p1/beta.cpp,
the post-process shader); the launcher's Extras > Mods switches each part.
"""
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
    """Code that tints the minimap's overlay for the alert state in register `state` (0..2)."""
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
    asm.push('_level0')
    asm.op('GetVariable')
    for member in ('mcAnchor', 'minimapHUD', 'minimapOverlay'):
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
    return edit_deep(data, locate, 'SetAwarenessWatched')
