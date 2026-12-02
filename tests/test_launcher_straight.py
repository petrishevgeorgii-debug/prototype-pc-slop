# SPDX-License-Identifier: GPL-2.0-or-later
"""Prototype.exe straight into the game, its main menu the launcher (b117): the launcher's window
only when the game cannot start; the game's restart through the launcher; the game's Mods screen
(its choices taken in by the launcher, the port's side, the main menu's button)."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from paths import ROOT
sys.path.insert(0, str(ROOT / 'launcher'))
import prototype_launcher as L  # noqa: E402
import proto_menu as pm  # noqa: E402


class Folder(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.config = self.dir / 'config'
        for name, value in (('CONFIG_DIR', self.config), ('CONFIG_FILE', self.config / 'launcher.json'),
                            ('GAME_MODS_FILE', self.config / 'game_mods.json'), ('PORT_DIR', self.dir / 'port'),
                            ('LOG_FILE', self.dir / 'port' / 'last_run.log')):
            patcher = mock.patch.object(L, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        (self.dir / 'port' / 'out').mkdir(parents=True)


class StraightTests(Folder):
    def ready(self, ok=True):
        return mock.patch.object(L, 'ready_to_play', return_value=ok)

    def test_ready_needs_a_whole_game_and_its_first_start_made(self):
        with mock.patch.object(L, 'check_game', return_value=([('Game', 'ok', '')], {})):
            self.assertFalse(L.ready_to_play(dict(L.DEFAULTS)))        # not made yet: the window shows it
            (self.dir / 'port' / 'out' / 'eboot.elf').write_bytes(b'')
            self.assertTrue(L.ready_to_play(dict(L.DEFAULTS)))
        with mock.patch.object(L, 'check_game', return_value=([('Game folder', 'bad', 'not selected')], {})):
            self.assertFalse(L.ready_to_play(dict(L.DEFAULTS)))

    def run_game(self, code, seconds=30, forced=False, values=None):
        """play_straight with the game standing in: it ends with `code` after `seconds`."""
        L.save_settings({**L.DEFAULTS, **(values or {})})
        process = mock.Mock()
        process.wait.return_value = code
        clock = iter([1000.0, 1000.0 + seconds] + [1000.0 + seconds] * 10)
        with self.ready(), mock.patch.object(L.subprocess, 'Popen', return_value=process) as popen, \
                mock.patch.object(L.time, 'time', side_effect=lambda: next(clock)), \
                mock.patch.object(L, 'write_ini'):
            result = L.play_straight('1234' if forced else None, forced)
        return result, popen

    def test_the_game_at_once_and_its_time_counted(self):
        result, popen = self.run_game(0, 30)
        self.assertTrue(result)
        command, env = popen.call_args.args[0], popen.call_args.kwargs['env']
        self.assertEqual(command, L.run_command())
        self.assertEqual(json.loads(env['THEORDER_LAUNCHER_COMMAND']), L.launcher_command())
        saved = json.loads(L.CONFIG_FILE.read_text())
        self.assertEqual(saved['play_time']['p1'], 30)
        self.assertEqual(saved['play_stats']['p1']['launches'], 1)

    def test_a_game_that_stops_at_its_start_opens_the_window(self):
        self.assertFalse(self.run_game(1, 5)[0])
        self.assertTrue(self.run_game(1, 120)[0])      # (a crash later: back to the desktop)

    def test_the_restart_waits_for_the_old_game(self):
        result, popen = self.run_game(0, 30, forced=True)
        self.assertEqual(popen.call_args.args[0], L.run_command() + ['--after', '1234'])

    def test_the_setting_off_keeps_the_window_but_not_for_a_restart(self):
        L.save_settings({**L.DEFAULTS, 'straight_to_game': False})
        with self.ready():
            self.assertFalse(L.play_straight())
        self.assertTrue(self.run_game(0, 30, forced=True, values={'straight_to_game': False})[0])

    def test_not_ready_is_the_window(self):
        L.save_settings(dict(L.DEFAULTS))
        with self.ready(False), mock.patch.object(L.subprocess, 'Popen') as popen:
            self.assertFalse(L.play_straight())
        popen.assert_not_called()

    def test_the_window_when_asked(self):
        with mock.patch.object(sys, 'argv', ['Prototype.exe', '--window']):
            self.assertTrue(L.window_asked())
        with mock.patch.object(sys, 'argv', ['Prototype.exe']), mock.patch.dict(os.environ, {'THEORDER_LAUNCHER': 'window'}):
            self.assertTrue(L.window_asked())
        with mock.patch.object(sys, 'argv', ['Prototype.exe']), mock.patch.dict(os.environ, {'THEORDER_LAUNCHER': ''}), \
                mock.patch.object(L, 'WINDOWS', False):
            self.assertFalse(L.window_asked())

    def test_main_goes_straight_and_only_then_opens_a_window(self):
        native = mock.Mock()
        with mock.patch.object(sys, 'argv', ['Prototype.exe']), mock.patch.object(L, 'window_asked', return_value=False), \
                mock.patch.object(L, 'play_straight', return_value=True) as straight, \
                mock.patch.dict(sys.modules, {'prototype_native': native}):
            L.main()
        straight.assert_called_once_with(None, False)
        native.run.assert_not_called()
        with mock.patch.object(sys, 'argv', ['Prototype.exe', '--play', '--after', '77']), \
                mock.patch.object(L, 'play_straight', return_value=True) as straight:
            L.main()
        straight.assert_called_once_with('77', True)


class GameModsTests(Folder):
    def test_the_game_is_told_the_mods_and_where_to_put_its_choices(self):
        env = L.game_environment({**L.DEFAULTS, 'per_game': {k: dict(v) for k, v in L.GAME_DEFAULTS.items()},
                                  'alpha_picture': True, 'beta_hud': True})
        given = dict(item.split('=') for item in env['THEORDER_MENU_MODS'].split(';'))
        self.assertEqual(set(given), set(L.MOD_KEYS))
        self.assertEqual((given['alpha_picture'], given['beta_hud'], given['alpha_models'], given['alpha_hunters']), ('1', '1', '0', '1'))
        self.assertEqual(env['THEORDER_MENU_MODS_FILE'], str(L.GAME_MODS_FILE))
        self.assertTrue(set(L.MOD_KEYS) <= set(L.DEFAULTS))

    def test_the_games_choices_are_taken_in_once(self):
        L.save_settings({**L.DEFAULTS, 'beta_hud': True})
        L.GAME_MODS_FILE.write_text(json.dumps({'beta_hud': False, 'alpha_interface': True, 'game_dir': 'x'}))
        values = L.load_settings()
        self.assertEqual((values['beta_hud'], values['alpha_interface'], values['game_dir']), (False, True, ''))
        self.assertFalse(L.GAME_MODS_FILE.exists())
        self.assertTrue(json.loads(L.CONFIG_FILE.read_text())['alpha_interface'])
        self.assertTrue(L.load_settings()['alpha_interface'])


class RestartTests(unittest.TestCase):
    def test_run_py_restarts_through_the_launcher(self):
        source = (ROOT / 'run.py').read_text(encoding='utf-8')
        self.assertIn("launcher = json.loads(env.get('THEORDER_LAUNCHER_COMMAND') or 'null')", source)
        self.assertIn("restart = [*launcher, '--play', *after]", source)

    def test_the_window_goes_once_the_game_is_up(self):
        web = (ROOT / 'launcher' / 'prototype_web.py').read_text(encoding='utf-8')
        self.assertIn("'closeWindow': close", web)
        main = (ROOT / 'launcher' / 'native' / 'main.cpp').read_text(encoding='utf-8')
        self.assertIn('if (g_close_now) running = false;', main)


def main_menu_code():
    """A main menu's frame code as the game's (the parts main_mods reads): the developers' button
    only in development builds, the labels, the two functions."""
    a = pm.Asm()

    def build_check(button):
        a.push(1, 'BUILD'); a.op('GetMember'); a.push(1, 'RAD_FINAL'); a.op('GetMember'); a.op('Less2'); a.op('Not')
        a.branch('If', 'hide' + button)
        a.push(button); a.op('GetVariable'); a.op('Pop')
        a.label('hide' + button)
    build_check('mcBtnDev')
    a.push('GotoDevMenu'); a.op('GetVariable'); a.push('mcBtnDev'); a.op('GetVariable'); a.op('Pop'); a.op('Pop')
    build_check('GotoDevMenu')
    a.push('$QUIT_GAME', 1, 'mcBtnQuit'); a.op('GetVariable'); a.op('Pop'); a.op('Pop')
    a.push('DEV MENU', 1, 'mcBtnDev'); a.op('GetVariable'); a.op('Pop'); a.op('Pop')
    for name, body in (('GotoQuit', ('fe_ExitGame',)), ('GotoDevMenu', ('PROTO_DEVMENU',))):
        inner = pm.Asm()
        inner.push(*body); inner.op('Pop')
        code = inner.bytes()
        head = name.encode() + b'\0' + bytes([0, 0, 2, 0, 0]) + len(code).to_bytes(2, 'little')
        a.parts.append(bytes([0x8E]) + len(head).to_bytes(2, 'little') + head + code)
    return a.bytes() + b'\0'


def movie(code):
    head = b'FWS\x08' + b'\0\0\0\0' + b'\x00' + (30 << 8).to_bytes(2, 'little') + (1).to_bytes(2, 'little')
    return pm.with_length(head + pm.tag(12, code) + pm.tag(1, b'') + pm.tag(0, b''))


class MainMenuModsTests(unittest.TestCase):
    def setUp(self):
        self.made = pm.main_mods(movie(main_menu_code()), 'МОДЫ')
        start = pm.movie_start(self.made)
        code, _, body, end = next(t for t in pm.tags(self.made, start, len(self.made)) if t[0] == 12)
        self.acts = pm.actions(self.made, body, end, [])
        self.pushed = [v for a in self.acts if a[1] == 0x96 and a[4] for v in a[4]]

    def functions(self):
        out = {}
        for a in self.acts:
            if a[1] == 0x8E:
                name = self.made[a[2]:self.made.index(b'\0', a[2])].decode()
                size = int.from_bytes(self.made[a[2] + a[3] - 2:a[2] + a[3]], 'little')
                start = a[2] + a[3]
                out[name] = [v for b in self.acts if start <= b[0] < start + size and b[1] == 0x96 and b[4] for v in b[4]]
        return out

    def test_the_developers_button_is_in_every_build(self):
        nots = [i for i, a in enumerate(self.acts) if a[1] == 0x48]
        for i in nots:
            self.assertEqual(self.acts[i + 1][1], 0x17)          # Less2, then Pop and false
            self.assertEqual(list(self.acts[i + 2][4]), [False])

    def test_mods_takes_the_quit_buttons_place_and_quit_goes_last(self):
        self.assertIn('МОДЫ', self.pushed)
        self.assertNotIn('DEV MENU', self.pushed)
        i = self.pushed.index('МОДЫ')
        self.assertEqual(self.pushed[i:i + 3], ['МОДЫ', 1, 'mcBtnQuit'])
        j = self.pushed.index('$QUIT_GAME')
        self.assertEqual(self.pushed[j:j + 3], ['$QUIT_GAME', 1, 'mcBtnDev'])

    def test_the_functions_swap_and_mods_asks_the_port_first(self):
        functions = self.functions()
        self.assertEqual(set(functions), {'GotoQuit', 'GotoDevMenu'})
        self.assertEqual(functions['GotoQuit'][0], 'port_OpenMods')     # (Quit's place: the Mods)
        self.assertIn('PROTO_DEVMENU', functions['GotoQuit'])
        self.assertEqual(functions['GotoDevMenu'], ['fe_ExitGame'])

    def test_another_build_gets_no_mods(self):
        with self.assertRaises(ValueError):
            pm.main_mods(movie(b'\x96\x05\x00\x00abc\x00\x17\x00'), 'MODS')


class PortModsTests(unittest.TestCase):
    """gpu/shim/port_mods.cpp built on its own (the port's settings and restart stood in for)."""

    def test_the_screen(self):
        compiler = shutil.which('clang++') or shutil.which('g++')
        if not compiler:
            self.skipTest('no C++ compiler')
        work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, work, True)
        (work / 'port_settings.h').write_text('#pragma once\nnamespace PortSettings { void Save(); }\n')
        (work / 'main.cpp').write_text(r'''
#include <cstdio>
#include <cstdlib>
#include "port_mods.h"
namespace PortSettings { void Save() { std::puts("saved"); } }
extern "C" void runtime_restart(void) { std::puts("restart"); std::exit(0); }
int main(int argc, char** argv) {
    std::printf("rows %d\n", PortMods::Count());
    for (int i = 1; i + 1 < argc; i += 2) PortMods::Set(std::atoi(argv[i]), std::atoi(argv[i + 1]));
    for (int r = 0; r < PortMods::Count(); ++r) std::printf("%s=%s\n", PortMods::Label(r), PortMods::Choice(r, PortMods::Get(r)));
}
''')
        exe = work / 'mods'
        subprocess.run([compiler, '-std=c++20', '-Wall', '-Wextra', '-Werror', f'-I{work}', f'-I{ROOT / "gpu" / "shim"}',
                        str(work / 'main.cpp'), str(ROOT / 'gpu' / 'shim' / 'port_mods.cpp'), '-o', str(exe)], check=True)
        out_file = work / 'chosen.json'
        env = {**os.environ, 'THEORDER_LANGUAGE': '8', 'THEORDER_MENU_MODS_FILE': str(out_file),
               'THEORDER_MENU_MODS': 'alpha_picture=1;alpha_interface=1;alpha_hunters=0;nonsense=1'}

        def run(*args, **extra):
            return subprocess.run([str(exe), *map(str, args)], env={**env, **extra}, stdout=subprocess.PIPE, text=True, check=True).stdout

        shown = run()
        self.assertIn('rows 12', shown)
        self.assertIn('КАРТИНКА=АЛЬФА', shown)
        self.assertIn('ИНТЕРФЕЙС=АЛЬФА', shown)
        self.assertIn('ОХОТНИКИ=ИЗ ИГРЫ', shown)
        self.assertIn('ШРИФТ МОДА=ВКЛ', shown)
        self.assertIn('ПРИМЕНИТЬ=ПРИ ЗАПУСКЕ', shown)
        self.assertFalse(out_file.exists())                    # nothing chosen, nothing written
        shown = run(0, 1, 1, 0, 7, 0)                          # the 2008 picture, the game's HUD, no mod font
        chosen = json.loads(out_file.read_text())
        self.assertEqual((chosen['beta_look'], chosen['alpha_picture'], chosen['remaster_look']), (True, False, False))
        self.assertEqual((chosen['alpha_interface'], chosen['beta_hud']), (False, False))
        self.assertEqual((chosen['beta_font'], chosen['alpha_font'], chosen['alpha_hunters']), (False, False, False))
        self.assertEqual(set(chosen), set(L.MOD_KEYS))         # the launcher's own names, all of them
        self.assertNotIn('restart', shown)
        self.assertIn('restart', run(11, 1))                   # Apply > Restart now
        self.assertIn('saved', run(11, 1))
        self.assertIn('rows 0', run(THEORDER_MENU_MODS_FILE=''))  # without the launcher: nowhere to keep them


if __name__ == '__main__':
    unittest.main()
