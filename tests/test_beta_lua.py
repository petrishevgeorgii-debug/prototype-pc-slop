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


    def test_while_the_trainer_keeps_an_hour_the_alphas_evening_only_reads_it(self):
        out = run("""
local hour, sets = 22.0, 0
function tod_GetTimeOfDay() return hour end
function tod_SetTimeOfDay(h) hour = h; sets = sets + 1 end
function tod_GetSpeed() return 0 end
__port_tod_hold = 22.0
frames('e160', 120)
print('sets ' .. sets)
print('last ' .. said[#said])
__port_tod_hold = nil
frames('e160', 120)
print('after ' .. string.format('%.1f', hour))
""")
        self.assertEqual(out['sets'], '0')                                  # the trainer's hour stands
        self.assertTrue(out['last'].startswith('tod 22.00'))                 # and goes to the picture's grade
        self.assertEqual(out['after'], '16.0')                               # let go: the mod's evening again


def trainer_lua(name):
    """A Lua chunk of game/p1/trainer.cpp (its C string, the pieces joined)."""
    source = (ROOT / 'game' / 'p1' / 'trainer.cpp').read_text(encoding='utf-8')
    body = re.search(r'const char ' + name + r'\[\] = (.*?);\n', source, re.S).group(1)
    return ''.join(re.findall(r'"((?:[^"\\]|\\.)*)"', body)).replace('\\"', '"')


@unittest.skipUnless(LUA, 'no Lua on this machine')
class TrainerHourTests(unittest.TestCase):
    def test_the_hour_is_kept_and_the_clock_given_back(self):
        hold, free = trainer_lua('kHourHold'), trainer_lua('kHourFree')
        script = ('local HOLD, FREE = [==[' + hold + ']==], [==[' + free + ']==]\n' + """
local hour, speed, sets = 12.5, 1.0, 0
function tod_GetTimeOfDay() return hour end
function tod_SetTimeOfDay(h) hour = h; sets = sets + 1 end
function tod_GetSpeed() return speed end
function tod_SetSpeed(v) speed = v end
local function hold(h) return (loadstring or load)(string.format(HOLD, h))() end
print('first ' .. string.format('%.2f', hold(23.0)) .. ' ' .. speed .. ' ' .. tostring(__port_tod_hold))
hour = 23.4                                   -- a script of the game's moved it
hold(23.0)
print('again ' .. string.format('%.2f', hour) .. ' ' .. sets)
hold(23.0)
print('still ' .. sets)
hold(8.0)
print('other ' .. string.format('%.2f', hour) .. ' ' .. tostring(__port_tod_speed))
;(loadstring or load)(FREE)()
print('free ' .. speed .. ' ' .. tostring(__port_tod_hold) .. ' ' .. tostring(__port_tod_speed))
""")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'hour.lua'
            path.write_text(script, encoding='utf-8')
            done = subprocess.run([LUA, str(path)], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        out = dict(line.split(' ', 1) for line in done.stdout.splitlines())
        self.assertEqual(out['first'], '23.00 0 23.0')                       # the hour set, the clock stopped
        self.assertEqual(out['again'], '23.00 2')                            # set again when moved
        self.assertEqual(out['still'], '2')                                  # not while it stands
        self.assertEqual(out['other'], '8.00 1.0')                           # (the game's speed kept from the first)
        self.assertEqual(out['free'], '1.0 nil nil')                         # the game's clock given back


def photo_lua():
    source = (ROOT / 'game' / 'p1' / 'trainer.cpp').read_text(encoding='utf-8')
    return re.search(r'const char kPhoto\[\] = R"LUA\((.*?)\)LUA";', source, re.S).group(1)


# The game's scripted camera as photo mode uses it: what was set, started and ended.
PHOTO_GAME = r"""
function Vector(x, y, z) return { x = x, y = y, z = z } end
PLAYER_1 = 1
local log = {}
local function note(s) log[#log + 1] = s end
camera = { at = nil, look = nil, up = nil, fov = nil }
function cm_GetFreeScriptedCamera() return 1 end
function cm_GetCurrentRenderCameraPosition() return { x = 0, y = 5, z = -10 } end
function cm_GetChaseCamFOV() return 80 end
function go_GetPosition(who) return { x = 0, y = 0, z = 0 } end
function sc_Clear(c) note('clear ' .. c) end
function sc_SetCameraPosition(c, v) camera.at = v return true end
function sc_SetTargetPosition(c, v) camera.look = v return true end
function sc_SetUpVector(c, v) camera.up = v end
function sc_SetHFOV(c, f) camera.fov = f return true end
function sc_Start(c) note('start ' .. c) return true end
function cm_StartScriptedCamera(c, t) note('scripted ' .. c .. ' ' .. t) return true end
function cm_EndScriptedCamera(t) note('end ' .. t) end
function cm_SetScriptedCameraUseForSpawning(c, on) note('spawning ' .. tostring(on)) end
function go_SlowMotion(v) note('slow ' .. v) return 1 end
function fe_ShowHUD(on) note('hud ' .. tostring(on)) end
local function f(v) return string.format('%.2f', v) end
local function at() return f(camera.at.x) .. ' ' .. f(camera.at.y) .. ' ' .. f(camera.at.z) end
local function dir()
  return f(camera.look.x - camera.at.x) .. ' ' .. f(camera.look.y - camera.at.y) .. ' ' .. f(camera.look.z - camera.at.z)
end
local function frame(...) return __port_photo(...) end
"""


@unittest.skipUnless(LUA, 'no Lua on this machine')
class PhotoTests(unittest.TestCase):
    def run_photo(self, script):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'photo.lua'
            path.write_text(photo_lua() + PHOTO_GAME + script, encoding='utf-8')
            done = subprocess.run([LUA, str(path)], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return dict(line.split(' ', 1) for line in done.stdout.splitlines() if ' ' in line)

    def test_it_begins_where_the_games_camera_was_looking_at_alex_and_ends_as_it_was(self):
        out = self.run_photo("""
print('began ' .. frame(1, 0,0,0, 0,0,0, 0, 1, 0, 0, -1,0,0, 1))
print('at ' .. at())
print('dir ' .. dir())
print('fov ' .. camera.fov)
print('log ' .. table.concat(log, ', '))
log = {}
frame(1, 0,0,0, 0,0,0, 0, 1, 0, 0, 0,0,0, 0)
print('again ' .. table.concat(log, ', '))
print('ended ' .. frame(0))
print('endlog ' .. table.concat(log, ', '))
print('state ' .. tostring(__port_photo_state))
""")
        self.assertEqual(out['began'], '2')                                 # the camera the game gave (1), plus one
        self.assertEqual(out['at'], '0.00 5.00 -10.00')
        x, y, z = map(float, out['dir'].split())
        self.assertAlmostEqual(x, 0.0, places=2)
        self.assertLess(y, 0.0)                                             # down to Alex's chest
        self.assertGreater(z, 0.0)                                          # on to him
        self.assertEqual(out['fov'], '80')                                  # the chase camera's own
        self.assertEqual(out['log'], 'clear 1, start 1, scripted 1 0, spawning true, slow 0.02, hud false')
        self.assertEqual(out['again'], '')                                  # started once, set each frame
        self.assertEqual(out['ended'], '0')
        self.assertEqual(out['endlog'], 'end 0, spawning false, slow 1.0, hud true')
        self.assertEqual(out['state'], 'nil')

    def test_right_is_the_games_view_right_and_the_mouse_turns_that_way(self):
        out = self.run_photo("""
frame(1, 0,0,0, 0,0,0, 0, 1, 0, 0, 1,0,0, 1)       -- the game's right is +x
frame(1, 1,0,0, 0,0,0, 0, 1, 0, 0, 1,0,0, 1)       -- a metre right
print('right ' .. at())
frame(1, 0,0,0, 0.3,0,0, 0, 1, 0, 0, 1,0,0, 1)     -- turned right
print('turned ' .. dir())
frame(0)
frame(1, 0,0,0, 0,0,0, 0, 1, 0, 0, -1,0,0, 1)      -- the game's right is -x
frame(1, 1,0,0, 0,0,0, 0, 1, 0, 0, -1,0,0, 1)
print('other ' .. at())
""")
        self.assertEqual(out['right'], '1.00 5.00 -10.00')
        self.assertGreater(float(out['turned'].split()[0]), 0.0)          # the look goes right as the camera does
        self.assertEqual(out['other'], '-1.00 5.00 -10.00')

    def test_it_flies_forward_up_zooms_rolls_and_stays_near(self):
        out = self.run_photo("""
frame(1, 0,0,0, 0,0,0, 0, 1, 0, 0, 1,0,0, 1)
frame(1, 0,0,0, 0,math.atan(3.6/10),0, 0, 1, 0, 0, 1,0,0, 1)    -- level
frame(1, 0,2,4, 0,0,0, -30, 1, 0, 0, 1,0,0, 1)
print('moved ' .. at())
print('fov ' .. camera.fov)
frame(1, 0,0,0, 0,0,0.5, -100, 1, 0, 0, 1,0,0, 1)
print('roll ' .. f(camera.up.x) .. ' ' .. f(camera.up.y))
print('least ' .. camera.fov)
frame(1, 0,0,1000, 0,0,0, 0, 1, 0, 0, 1,0,0, 1)
local d = math.sqrt(camera.at.x ^ 2 + camera.at.y ^ 2 + camera.at.z ^ 2)
print('far ' .. f(d))
log = {}
frame(1, 0,0,0, 0,0,0, 0, 0, 1, 1, 1,0,0, 1)
print('home ' .. at() .. ' ' .. camera.fov .. ' ' .. f(camera.up.x))
print('switches ' .. table.concat(log, ', '))
""")
        self.assertEqual(out['moved'], '0.00 7.00 -6.00')                    # 2 up, 4 on
        self.assertEqual(out['fov'], '50')
        x, y = map(float, out['roll'].split())
        self.assertGreater(x, 0.0)                                          # rolled: the top to the right
        self.assertAlmostEqual(y, 0.88, delta=0.01)
        self.assertEqual(out['least'], '10')
        self.assertEqual(out['far'], '150.00')                              # never past 150 metres of Alex
        self.assertEqual(out['home'], '0.00 5.00 -10.00 80 0.00')           # back where it began
        self.assertEqual(out['switches'], 'slow 1.0, hud true')             # unfrozen, the HUD back

if __name__ == '__main__':
    unittest.main()
