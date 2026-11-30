# SPDX-License-Identifier: GPL-2.0-or-later
"""The mods' Lua (game/p1/console.cpp, __port_beta), run in a Lua of this machine with the game's
calls stood in for: the cameras. Skipped where there is no Lua."""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from paths import ROOT

LUA = next((found for found in map(shutil.which, ('lua5.1', 'lua', 'luajit', 'lua5.3', 'lua5.4', 'texlua')) if found), None)

# The game's side: a chase camera of distance 4, set 0.2 to a side and 0.1 up, 80 degrees across,
# Alex walking. What the script says each frame is kept (`said`), its camera values apart (`cams`).
GAME = r'''
local cam = { dist = 4.0, offset = { x = 0.2, y = 0.1, z = 0 }, low = 3.4, fov = 80, fovs = 0 }
function Vector(x, y, z) return { x = x, y = y, z = z } end
PLAYER_1 = 1
function cm_GetCameraBaseDist(i) return cam.dist end
function cm_SetCameraBaseDist(i, d) cam.dist = d end
function cm_GetCameraAvatarOffset(i) return cam.offset end
function cm_SetCameraAvatarOffset(i, v) cam.offset = { x = v.x, y = v.y, z = v.z } end
function cm_SetCameraMinHeight(h) cam.low = h end
function cm_GetCameraMinHeight() return cam.low end
function cm_GetChaseCamFOV() return cam.fov end
function cm_SetChaseCamFOV(f, seconds) cam.fov = f; cam.fovs = cam.fovs + 1; cam.seconds = seconds end
local clock, alex = 0, 0
function time_GetElapsedRealTime() return clock end
function go_GetPosition(who) return { x = alex, y = 2, z = 0 } end
local said, cams = {}, {}
local function frames(flags, n, speed)
  for i = 1, n do
    clock = clock + 1 / 60
    alex = alex + (speed or 0) / 60
    local out = __port_beta(flags)
    cams[#cams + 1] = out and string.match(out, '^cam ([%d%.]+ [%-%d%.]+)') or 'none'
    if out then
      out = string.gsub(out, '^cam [%d%.]+ [%-%d%.]+ ?', '')
      if string.sub(out, 1, 1) == '|' then out = string.sub(out, 2) end
      if out ~= '' then said[#said + 1] = out end
    end
  end
end
local function show(name)
  print(string.format('%s %.3f %.3f %.3f %.3f %.2f %.1f %d %s', name, cam.dist, cam.offset.x, cam.offset.y, cam.offset.z, cam.low,
    cam.fov, cam.fovs, cams[#cams]))
end
'''


def run(script):
    source = (ROOT / 'game' / 'p1' / 'console.cpp').read_text(encoding='utf-8')
    beta = re.search(r'const char kBeta\[\] = R"LUA\((.*?)\)LUA";', source, re.S).group(1)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'beta.lua'
        path.write_text(beta + GAME + script, encoding='utf-8')
        done = subprocess.run([LUA, str(path)], capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise AssertionError(done.stderr or done.stdout)
    return dict(line.split(' ', 1) for line in done.stdout.splitlines() if ' ' in line)


@unittest.skipUnless(LUA, 'no Lua on this machine')
class CameraTests(unittest.TestCase):
    def shown(self, text):
        parts = text.split()
        return [float(v) for v in parts[:7]], parts[7:]

    def test_the_alphas_camera_is_far_wide_from_higher_and_straight_behind(self):
        out = run('''
frames('a', 600)
show('alpha')
for i, line in ipairs(said) do print('said ' .. line) end
frames('', 2)
show('off')
''')
        (dist, x, y, z, low, fov, fovs), cam = self.shown(out['alpha'])
        self.assertEqual(cam, ['1.2100', '5.00'])                 # for the port's code: 1.21 times as far, 5 degrees more
        self.assertEqual(dist, 4.0)                               # (the camera's own distance is not set from here any more)
        self.assertEqual((x, y, z), (0.0, 0.1, 0.0))              # in the middle; the height the game's
        self.assertEqual(low, 3.4)                                # the game's own
        self.assertEqual((fov, fovs), (90.0, 1.0))                # wider, asked for once
        # ... what the game's camera reads, once in the log
        self.assertIn("the game's distance 4.00", out['said'])
        self.assertIn('its offset 0.20 0.10 0.00', out['said'])
        self.assertIn('lowest 3.40', out['said'])
        self.assertIn("FOV 80.00 (the mod's 90)", out['said'])
        # switched off: the game's camera again, and nothing more for the port's code
        (dist, x, y, z, low, fov, fovs), cam = self.shown(out['off'])
        self.assertEqual((dist, x, y, z, low, fov), (4.0, 0.2, 0.1, 0.0, 3.4, 80.0))
        self.assertEqual(cam, ['none'])

    def test_the_alphas_camera_eases_in_and_is_as_far_at_speed(self):
        out = run('''
frames('a', 1)
show('first')
frames('a', 600, 40)
show('running')
''')
        self.assertLess(float(self.shown(out['first'])[1][0]), 1.02)
        self.assertEqual(self.shown(out['running'])[1], ['1.2100', '5.00'])

    def test_a_field_of_view_the_game_sets_is_left_alone(self):
        out = run('''
frames('a', 60)
cm_SetChaseCamFOV(60, 0)        -- a script of the game's
frames('a', 60)
show('scripted')
cm_SetChaseCamFOV(80, 0)        -- ... puts the game's back
frames('a', 60)
show('after')
''')
        self.assertEqual(self.shown(out['scripted'])[0][5], 60.0)
        self.assertEqual(self.shown(out['after'])[0][5], 90.0)

    def test_the_2008_camera_is_as_it_was(self):
        out = run('''
frames('c', 600)
show('still')
frames('c', 600, 40)
show('running')
''')
        (dist, x, y, z, low, fov, fovs), cam = self.shown(out['still'])
        self.assertEqual(cam, ['1.1800', '0.00'])
        self.assertAlmostEqual(x, 0.85, places=3)
        self.assertAlmostEqual(y, 0.55, places=3)
        self.assertEqual(low, 4.3)
        self.assertEqual((fov, fovs), (80.0, 0.0))                # its field of view is the game's
        far, pitch = self.shown(out['running'])[1]
        self.assertAlmostEqual(float(far), 1.40, places=1)
        self.assertEqual(pitch, '0.00')
        self.assertNotIn('said', out)

    def test_the_alphas_camera_comes_before_the_2008_one(self):
        out = run('''
frames('ca', 600)
show('both')
''')
        values, cam = self.shown(out['both'])
        self.assertEqual(cam, ['1.2100', '5.00'])
        self.assertEqual(values[1], 0.0)

    def test_the_camera_values_come_before_the_hour(self):
        out = run('''
local hour = 12.5
function tod_GetTimeOfDay() return hour end
print('line ' .. tostring(__port_beta('at')))
''')
        self.assertTrue(out['line'].startswith('cam 1.0105 5.00 tod 12.50|'))

    def test_the_alphas_hour_is_set_and_told(self):
        out = run('''
local hour = 12.5
function tod_GetTimeOfDay() return hour end
function tod_SetTimeOfDay(h) hour = h end
function go_GetHealth() return 10 end
function go_GetMaxHealth() return 100 end
frames('he160', 3)
print('hour ' .. hour)
for i, line in ipairs(said) do print('said' .. i .. ' ' .. line) end
''')
        self.assertEqual(float(out['hour']), 16.0)
        self.assertTrue(out['said1'].startswith('tod 16.00|'))               # the hour first, then what was done, once
        self.assertIn('it was 12.5, is 16.0', out['said1'])
        self.assertEqual(out['said2'], 'tod 16.00')
        self.assertNotIn('hp', ' '.join(out.values()))                       # (no health for the screen's edges since b93)

    def test_the_clocks_own_run_is_put_back_every_frame(self):
        # The game's clock runs (an hour in two minutes here): until b93 the hour crept to a
        # twelfth of an hour off and jumped back, and the shadows with it.
        out = run('''
local hour, speed, worst, sets = 12.5, 1, 0, 0
function tod_GetTimeOfDay() return hour end
function tod_SetTimeOfDay(h) hour = h; sets = sets + 1 end
function tod_GetSpeed() return speed end
for i = 1, 1200 do
  hour = hour + speed / 7200
  frames('e160', 1)
  if i > 1 then worst = math.max(worst, math.abs(hour - 16)) end
end
print('worst ' .. worst)
print('sets ' .. sets)
print('lines ' .. #said)
for i, line in ipairs(said) do if string.find(line, 'moves its clock', 1, true) then print('fight yes') end end
-- a script of the game's runs the clock fast: left to it, then set back when it is far off
speed, sets = 40, 0
for i = 1, 10 do hour = hour + speed / 7200; frames('e160', 1) end
print('fast ' .. sets .. ' ' .. hour)
''')
        self.assertLess(float(out['worst']), 0.0002)                         # the shadows stand still
        self.assertGreater(int(out['sets']), 1000)
        self.assertNotIn('fight', out)                                       # (not taken for the game moving its clock)
        fast, hour = out['fast'].split()
        self.assertEqual(int(fast), 0)                                       # another speed: not put back frame by frame
        self.assertGreater(float(hour), 16.04)

    def test_over_the_games_running_clock_the_hour_is_only_read(self):
        out = run('''
local hour, sets = 12.5, 0
function tod_GetTimeOfDay() return hour end
function tod_SetTimeOfDay(h) hour = h; sets = sets + 1 end
function tod_GetSpeed() return 1 end
function tod_GetDayLength() return 1200 end
for i = 1, 600 do
  hour = hour + 0.01
  frames('t', 1)
end
print('sets ' .. sets)
print('first ' .. said[1])
print('last ' .. said[#said])
print('lines ' .. #said)
''')
        self.assertEqual(int(out['sets']), 0)                                # the clock is the game's
        self.assertTrue(out['first'].startswith('tod 12.51|'))
        self.assertIn("the game's own clock runs: the hour is 12.5, its speed 1.0, the day's length 1200.0", out['first'])
        self.assertEqual(out['last'], 'tod 18.50')                           # the hour for the grade, every frame
        self.assertEqual(int(out['lines']), 600)



# The game's side for the spines: Alex's transformation, which go_SetDesiredTransformation changes
# when the game takes the one asked for (`take`), and what was asked.
SPINES = r"""
local alexWears, take, asked = 'Alex', false, {}
function go_MatchTransformationDescriptionName(who, name, flag) return who == PLAYER_1 and flag == true and name == alexWears end
function go_SetDesiredTransformation(who, slot, name, now)
  asked[#asked + 1] = slot .. ' ' .. name .. ' ' .. tostring(now)
  if take then alexWears = name end
end
local function tell(name)
  print(name .. ' ' .. alexWears .. ' ' .. #asked .. ' ' .. (asked[#asked] or 'none'))
  for i, line in ipairs(said) do print(name .. '-said-' .. i .. ' ' .. line) end
  said = {}
end
"""


@unittest.skipUnless(LUA, 'no Lua on this machine')
class SpinesTests(unittest.TestCase):
    def test_the_armour_chosen_alex_is_asked_to_wear_the_spines(self):
        out = run(SPINES + """
frames('s', 30)
tell('alex')
alexWears = 'AlexArmour'; take = true
frames('s', 30)
tell('taken')
alexWears = 'AlexShield'
frames('s', 30)
tell('shield')
alexWears = 'AlexArmour'
frames('s', 30)
tell('again')
""")
        self.assertEqual(out['alex'], 'Alex 0 none')                         # nothing asked while he is not in the armour
        self.assertEqual(out['alex-said-1'], "Spines: on, in the armour's place")
        self.assertEqual(out['taken'], 'AlexSpines 1 Defense AlexSpines true')   # the defense's slot, at once, as the game's missions do
        self.assertTrue(out['taken-said-1'].startswith('Spines: the armour was chosen: Alex is asked to wear the spines (1)'))
        self.assertTrue(out['taken-said-2'].startswith('Spines: Alex wears the spines'))
        self.assertEqual(out['shield'], 'AlexShield 1 Defense AlexSpines true')  # the shield is left alone
        self.assertEqual(out['shield-said-1'], 'Spines: Alex is out of the spines')
        self.assertEqual(out['again'], 'AlexSpines 2 Defense AlexSpines true')   # the armour again: the spines again

    def test_not_taken_three_times_the_armour_stays(self):
        out = run(SPINES + """
alexWears = 'AlexArmour'
frames('s', 60 * 15)
tell('refused')
frames('s', 60 * 15)
tell('later')
""")
        self.assertEqual(out['refused'], 'AlexArmour 3 Defense AlexSpines true')     # asked three times, three seconds apart
        self.assertEqual(out['refused-said-5'], 'Spines: the game did not take them three times: the armour stays')
        self.assertEqual(out['later'], 'AlexArmour 3 Defense AlexSpines true')       # and not again

    def test_without_the_switch_or_the_games_calls_nothing_is_asked(self):
        out = run(SPINES + """
alexWears = 'AlexArmour'; take = true
frames('a', 60)
tell('off')
go_SetDesiredTransformation = nil
frames('s', 60)
tell('nocall')
""")
        self.assertTrue(out['off'].startswith('AlexArmour 0 none'))
        self.assertTrue(out['nocall'].startswith('AlexArmour 0 none'))
        self.assertNotIn('Spines', ' '.join(v for k, v in out.items() if k.startswith('nocall-said')))


if __name__ == '__main__':
    unittest.main()
