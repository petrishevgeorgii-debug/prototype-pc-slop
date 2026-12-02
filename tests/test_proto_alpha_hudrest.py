#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The rest of the alpha mod's HUD in its hand (scripts/proto_alpha.py, b120): the scan bands
behind the meters, the callouts and the messages as the objective popup's plate (plated_rest),
the texts' red glows dark (_dark_glows), the vehicle's health as Alex's (patch_vehicle). The
movies here are made up: the parts as the game's."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_alpha as pa  # noqa: E402
import proto_beta as pb  # noqa: E402
import proto_menu as pm  # noqa: E402
from test_proto_alpha import placed, sized_shape  # noqa: E402
from test_proto_beta_health import END, SHOW, image  # noqa: E402

S = 65536
SCAN_PIC, SCAN, BAND, OWNER, TEXT_SHAPE = 1, 2, 3, 4, 5
GREY = ((0, 0, 0, 102), (110, 107, 98, 0))


def head():
    return b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)


def glow(colour, alpha=255):
    """A PlaceObject3's filters: one glow of that colour."""
    return bytes([1, 2]) + bytes(colour) + bytes([alpha]) + bytes(11)


def band_movie():
    """A callout as the game's: a band of two scan lines (one picture, stretched), placed faint and
    tinted (under the alpha's colours a grey), fading in; a text with a red glow."""
    body = image(SCAN_PIC, 'protohud__IFA.dds') + sized_shape(SCAN, SCAN_PIC, (0, 375, 0, 32)) + sized_shape(TEXT_SHAPE, None, (0, 50, 0, 20))
    body += pm.tag(39, struct.pack('<HH', BAND, 1) + placed(5, SCAN, (S, S, 0, 0, -1600, -760))
                   + placed(7, SCAN, (S, -S, 0, 0, -1600, 620)) + SHOW + END)
    text = {'move': 0, 'flags3': 1, 'depth': 4, 'char': TEXT_SHAPE, 'matrix': (S, S, 0, 0, 0, 0), 'rest': glow((204, 0, 0))}
    body += pm.tag(39, struct.pack('<HH', OWNER, 2) + placed(2, BAND, (S, S, 0, 0, 0, 0), cx=GREY)
                   + pm.tag(70, pb._build_place(text)) + SHOW
                   + placed(2, None, None, cx=((0, 0, 0, 51), (110, 107, 98, 0)), move=1) + SHOW + END)
    body += placed(10, OWNER, (S, S, 0, 0, 12800, 6000), name=b'missionCalloutHUD')
    return pm.with_length(head() + body + SHOW + END)


class BandTests(unittest.TestCase):
    def setUp(self):
        self.game = band_movie()
        self.made = pa.plated_rest(self.game, {OWNER, BAND})

    def test_the_band_is_found_with_its_box(self):
        self.assertEqual(pa._bands(self.game), {BAND: (-80.0, -38.0, 295.0, 31.0)})

    def test_it_is_the_popups_plate_and_keeps_its_fades(self):
        self.assertTrue(pa.has_rest_plates(self.made))
        self.assertFalse(pa.has_rest_plates(self.game))
        places = [f for f in pb._places(self.made, OWNER) if f['depth'] == 2]
        plate = places[0]['char']
        self.assertEqual(pa.shape_bounds(self.made, plate), (-80.0, 295.0, -38.0, 31.0))
        self.assertEqual(places[0]['cx'], ((256, 256, 256, 255), None))     # (the band's faint: the plate's full)
        self.assertEqual(places[1]['cx'], ((256, 256, 256, 128), None))     # a fade, its tint gone

    def test_the_red_glow_is_dark(self):
        text = next(f for f in pb._places(self.made, OWNER) if f['depth'] == 4)
        self.assertEqual(tuple(text['rest'][2:5]), pa.REST_GLOW)
        self.assertEqual(text['rest'][5], 255)

    def test_what_the_mod_keeps_stays(self):
        kept = pa.plated_rest(self.game, set())
        self.assertEqual(pb._places(kept, OWNER)[0]['char'], BAND)


class GlowTests(unittest.TestCase):
    def test_red_glows_and_shadows_only(self):
        self.assertEqual(pa._dark_glows(glow((255, 0, 0), 200))[2:6], bytes(pa.REST_GLOW) + bytes([200]))
        self.assertIsNone(pa._dark_glows(glow((0, 0, 0))))
        self.assertIsNone(pa._dark_glows(glow((255, 204, 153))))
        self.assertIsNone(pa._dark_glows(b''))


VEHICLE, BG_PIC, BG, NODES, DAMAGE, MASK_SHAPE, FILL = 20, 21, 22, 23, 24, 25, 26


def vehicle_movie():
    body = sized_shape(BG_PIC, None, (0, 512, 0, 32)) + sized_shape(MASK_SHAPE, None, (0, 300, 0, 16)) + sized_shape(FILL, None, (0, 512, 0, 8))
    body += pm.tag(39, struct.pack('<HH', BG, 1) + placed(1, BG_PIC, (S, S, 0, 0, 0, 0)) + SHOW + END)
    for sprite, tint in ((DAMAGE, (140, 136, 125, 0)), (NODES, pa.REST_GOLD + (0,))):
        body += pm.tag(39, struct.pack('<HH', sprite, 1) + placed(1, MASK_SHAPE, (89566, S, 0, 0, -8200, 200), clip=5)
                       + placed(3, FILL, (S, S, 0, 0, -40, 260), cx=((0, 0, 0, 256), tint)) + SHOW + END)
    body += pm.tag(39, struct.pack('<HH', VEHICLE, 1) + placed(1, BG, (S, S, 0, 0, 4140, 380), name=b'BG', cx=((256, 256, 256, 77), None))
                   + placed(3, DAMAGE, (S, S, 0, 0, 4200, 480), name=b'damage')
                   + placed(9, NODES, (S, S, 0, 0, 4200, 480), name=b'nodes') + SHOW + END)
    body += placed(135, VEHICLE, (S, S, 0, 0, -1238, 826), name=b'vehicleHealthHUD')
    return pm.with_length(head() + body + SHOW + END)


class VehicleTests(unittest.TestCase):
    def test_alexs_bar_for_the_vehicles(self):
        made = pa.patch_vehicle(vehicle_movie())
        places = {f['depth']: f for f in pb._places(made, VEHICLE)}
        self.assertEqual(places[1]['cx'][0][3], 0)                       # the dark band: not shown
        x0, x1, y0, y1 = pa.shape_bounds(made, places[2]['char'])          # the plate: where the fill shows
        self.assertAlmostEqual(x0, -200.0, delta=0.1)
        self.assertAlmostEqual(x1, 210.0, delta=0.2)
        self.assertEqual((y0, y1), (34.0, 50.0))
        fill = next(f for f in pb._places(made, NODES) if f['depth'] == 3)
        self.assertEqual(fill['cx'][1][:3], pa.BAR_FILL)                   # white, not gold
        damage = next(f for f in pb._places(made, DAMAGE) if f['depth'] == 3)
        self.assertEqual(damage['cx'][1][:3], (140, 136, 125))

    def test_another_build_stays(self):
        game = vehicle_movie()[:-4] + SHOW + END
        game = pa.patch_vehicle(game)
        self.assertEqual(pa.patch_vehicle(game), game)                    # (made once: depth 2 taken)


class PictureTests(unittest.TestCase):
    def test_the_brackets_skin_and_the_caps(self):
        self.assertIn('protohud__IAC.dds', pa.ALPHA_FILTERS)
        self.assertIs(pa.ALPHA_PICTURES['protohud__I10B.dds'], pb._clear)
        from PIL import Image
        metal = Image.new('RGBA', (8, 8), (20, 20, 20, 255))
        metal.putpixel((0, 0), (250, 250, 250, 255))
        skin = pa.ALPHA_FILTERS['protohud__IAC.dds'](None)(metal)
        self.assertEqual(skin.getpixel((4, 4)), pa.VEIL[0] + (pa.VEIL[1],))
        self.assertEqual(skin.getpixel((0, 0)), pa.LINE + (255,))


if __name__ == '__main__':
    unittest.main()
