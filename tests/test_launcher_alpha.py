# SPDX-License-Identifier: GPL-2.0-or-later
"""The launcher's alpha mod (Extras > Mods): what each switch asks of the game's start."""
import sys
import unittest

from paths import ROOT
sys.path.insert(0, str(ROOT / 'launcher'))
import prototype_launcher as L  # noqa: E402

KEYS = ('THEORDER_ALPHA_MODELS', 'THEORDER_ALPHA_SWEATER', 'THEORDER_ALPHA_HUD', 'THEORDER_BETA', 'THEORDER_LOOK')


def asked(**values):
    env = L.game_environment({**L.DEFAULTS, 'per_game': {k: dict(v) for k, v in L.GAME_DEFAULTS.items()}, **values})
    return tuple(env.get(key) for key in KEYS)


class AlphaTests(unittest.TestCase):
    def test_all_of_it_is_off_at_first(self):
        self.assertEqual(asked(), ('0', 'unzipped', '0', '', None))
        for key in ('alpha_models', 'alpha_zipped', 'alpha_picture', 'alpha_interface', 'alpha_camera'):
            self.assertIs(L.DEFAULTS[key], False)

    def test_each_switch_asks_for_its_own_part(self):
        self.assertEqual(asked(alpha_models=True), ('1', 'unzipped', '0', '', None))
        self.assertEqual(asked(alpha_models=True, alpha_zipped=True), ('1', 'zipped', '0', '', None))
        self.assertEqual(asked(alpha_picture=True), ('0', 'unzipped', '0', L.ALPHA_CLOCK, 'alpha'))             # the game's clock runs
        self.assertEqual(asked(alpha_picture=True, alpha_daynight=False), ('0', 'unzipped', '0', L.ALPHA_EVENING, 'alpha'))  # ... or the hour is kept
        self.assertEqual(asked(alpha_daynight=True)[3], '')                 # (the switch alone asks for nothing)
        self.assertIs(L.DEFAULTS['alpha_daynight'], True)
        self.assertEqual(asked(alpha_interface=True), ('0', 'unzipped', '1', '', None))    # (no health to the screen's edges since b93)
        # the hunters come with the models unless switched off (their mod may not be there: then the game's)
        env = lambda **values: L.game_environment({**L.DEFAULTS, 'per_game': {k: dict(v) for k, v in L.GAME_DEFAULTS.items()}, **values})  # noqa: E731
        self.assertEqual(env(alpha_models=True)['THEORDER_ALPHA_HUNTERS'], 'alpha')
        self.assertEqual(env(alpha_models=True, alpha_hunters=False)['THEORDER_ALPHA_HUNTERS'], 'game')
        self.assertIs(L.DEFAULTS['alpha_hunters'], True)
        # the cut spines: a letter of their own for the game's script, off at first
        self.assertIs(L.DEFAULTS['cut_spines'], False)
        self.assertEqual(asked(cut_spines=True)[3], 's')
        self.assertEqual(asked(alpha_picture=True, alpha_camera=True, cut_spines=True)[3], 'a' + L.ALPHA_CLOCK + 's')
        self.assertEqual(asked(alpha_models=True, alpha_picture=True, alpha_interface=True, beta_camera=True),
                         ('1', 'unzipped', '1', 'c' + L.ALPHA_CLOCK, 'alpha'))

    def test_the_alphas_camera_is_a_flag_of_its_own(self):
        self.assertEqual(asked(alpha_camera=True)[3], 'a')
        self.assertEqual(asked(alpha_camera=True, beta_camera=True, alpha_interface=True)[3], 'ac')
        self.assertEqual((L.ALPHA_EVENING, L.ALPHA_CLOCK), ('e160', 't'))

    def test_the_remaster_picture_comes_before_the_alphas(self):
        self.assertEqual(asked(alpha_picture=True, remaster_look=True, beta_light=True), ('0', 'unzipped', '0', '', 'remaster'))
        self.assertEqual(asked(alpha_picture=True, beta_look=True, beta_light=True)[3:], (L.ALPHA_CLOCK, 'alpha'))

    def test_the_alphas_font_goes_with_its_hud(self):
        font = lambda **values: L.game_environment({**L.DEFAULTS, 'per_game': {k: dict(v) for k, v in L.GAME_DEFAULTS.items()},
                                                    **values}).get('THEORDER_ALPHA_FONT')
        self.assertIs(L.DEFAULTS['alpha_font'], True)
        self.assertEqual(font(), '0')
        self.assertEqual(font(alpha_interface=True), '1')
        self.assertEqual(font(alpha_interface=True, alpha_font=False), '0')
        self.assertEqual(font(alpha_font=True, beta_hud=True), '0')

    def test_what_b81_left_switched_on_does_not_come_on_by_itself(self):
        self.assertEqual(asked(alpha_look=True, alpha_hud=True), ('0', 'unzipped', '0', '', None))


if __name__ == '__main__':
    unittest.main()
