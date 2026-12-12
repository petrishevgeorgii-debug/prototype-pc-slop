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


def trainer_raw(name):
    """A Lua chunk of game/p1/trainer.cpp kept as a raw string."""
    source = (ROOT / 'game' / 'p1' / 'trainer.cpp').read_text(encoding='utf-8')
    return re.search(r'const char ' + name + r'\[\] = R"LUA\((.*?)\)LUA";', source, re.S).group(1)


def run_lua(script):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'script.lua'
        path.write_text(script, encoding='utf-8')
        done = subprocess.run([LUA, str(path)], capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise AssertionError(done.stderr or done.stdout)
    return dict(line.split(' ', 1) for line in done.stdout.splitlines() if ' ' in line)


# The game's side for the sandbox: Alex at 100, 5, 200 with the camera 6 metres behind him to the
# south (so ahead is +z), packages that are ready or come after a few asks, ai_Spawn that makes
# only what its package is ready for, the walkers' map everywhere but where `off` says.
SANDBOX_GAME = r"""
PLAYER_1 = 'alex'
function Vector(x, y, z) return { x = x, y = y, z = z } end
function go_GetPosition(who) return { x = 100, y = 5, z = 200 } end
function cm_GetCurrentInGameCameraPosition() return { x = 100, y = 8, z = 194 } end
local ready, coming, loads, made, gone, dead, have, hints = {}, {}, {}, {}, {}, {}, {}, {}
function fe_ShowHint(flag, text) hints[#hints + 1] = tostring(flag) .. ' ' .. text end
local blocks, blocked = {}, {}
function fre_SetAutoUnloadBlockState(name, on)
  blocks[#blocks + 1] = name .. ' ' .. tostring(on)
  blocked[name] = (blocked[name] or 0) + (on and 1 or -1)
end
-- The events' slots: `free` of them; a reservation per event, a claim raises the package's count,
-- clearing an event's reservations lowers the counts of what they claimed.
local free, reserved = 2, {}
function CreateUID(name) return 'uid:' .. name end
function fre_ReservePackageSlots(event, n)
  local have = 0
  for _, r in ipairs(reserved) do if r.event == event then have = have + 1 end end
  if free - #reserved < n then blocks[#blocks + 1] = 'reserve ' .. n .. ' refused' return false end
  for _ = have + 1, n do reserved[#reserved + 1] = { event = event } end
  blocks[#blocks + 1] = 'reserve ' .. event .. ' ' .. n
  return true
end
function fre_ClaimReservedPackageSlot(event, package)
  for _, r in ipairs(reserved) do
    if r.event == event and not r.package then
      r.package = package
      local name = string.gsub(package, '^uid:', '')
      blocked[name] = (blocked[name] or 0) + 1
      blocks[#blocks + 1] = 'claim ' .. name
      return
    end
  end
end
function fre_ClearReservedPackageSlots(event, all)
  local kept = {}
  for _, r in ipairs(reserved) do
    if r.event == event then
      if r.package then local name = string.gsub(r.package, '^uid:', '') blocked[name] = blocked[name] - 1 end
    else
      kept[#kept + 1] = r
    end
  end
  reserved = kept
  blocks[#blocks + 1] = 'clear ' .. event .. ' ' .. tostring(all)
end
local off = function(v) return false end
function stream_PackageReady(name)
  if coming[name] and (blocked[name] or 0) > 0 then
    coming[name] = coming[name] - 1
    if coming[name] <= 0 then coming[name] = nil; ready[name] = true end
  end
  return ready[name] == true
end
function stream_PackageLoad(name, flag) loads[#loads + 1] = name .. ' ' .. tostring(flag) end
function ai_CheckNavmeshArea(v) return not off(v) end
function ai_Spawn(name, template, at, face)
  if not ready[template] and not have[template] then return 'none' end
  local h = { name = name, template = template, at = at, face = face }
  made[#made + 1] = h
  return h
end
function go_IsValid(h) return h == 'alex' or (type(h) == 'table' and not gone[h]) end
function go_IsDead(h) return dead[h] == true end
function go_DeleteObject(h) gone[h] = true return true end
local function ticks(n) local out = {} for i = 1, n do out[#out + 1] = string.format('%d', __port_sb.tick()) end return table.concat(out, ',') end
"""


@unittest.skipUnless(LUA, 'no Lua on this machine')
class TrainerSandboxTests(unittest.TestCase):
    def run_sandbox(self, script):
        return run_lua(trainer_raw('kSandbox') + SANDBOX_GAME + script)

    def test_three_hunters_come_ahead_of_alex_as_the_camera_looks(self):
        out = self.run_sandbox("""
ready['Brawler'] = true
print('asked ' .. __port_sb.ask(1, 3))
print('ticks ' .. ticks(4))
print('made ' .. #made .. ' ' .. made[1].name .. ' ' .. made[2].name .. ' ' .. made[3].template)
for i = 1, 3 do
  local v = made[i].at
  local dx, dz = v.x - 100, v.z - 200
  print('at' .. i .. ' ' .. string.format('%.1f %.1f %.1f %.0f', math.sqrt(dx * dx + dz * dz), v.y, dz, math.deg(math.atan(dx / dz))))
end
print('face ' .. string.format('%.2f %.2f', made[3].face.x, made[3].face.z))
print('loads ' .. #loads)
""")
        self.assertEqual(out['asked'], '3')
        self.assertEqual(out['ticks'], '17,17,17,0')                         # one a tick (16 * made + the hunter), then nothing
        self.assertEqual(out['made'], '3 port_spawn_0 port_spawn_1 Brawler')
        self.assertEqual(out['at1'].split()[:2], ['14.0', '5.0'])            # 14 metres from Alex, at his height
        self.assertEqual([out[f'at{i}'].split()[3] for i in (1, 2, 3)], ['32', '16', '0'])  # a few degrees apart
        self.assertTrue(all(float(out[f'at{i}'].split()[2]) > 11 for i in (1, 2, 3)))        # ahead: away from the camera
        self.assertEqual(out['face'], '-0.00 -1.00')                         # facing back at Alex
        self.assertEqual(out['loads'], '0')                                  # its package was ready: none asked for

    def test_a_package_is_asked_for_once_and_waited_on(self):
        out = self.run_sandbox("""
coming['tank_ram_marine'] = 4
__port_sb.ask(7, 2)
print('ticks ' .. ticks(7))
print('loads ' .. table.concat(loads, ';'))
print('made ' .. #made .. ' ' .. made[1].template)
local v = made[1].at
print('at ' .. string.format('%.1f', math.sqrt((v.x - 100) ^ 2 + (v.z - 200) ^ 2)))
""")
        # asked for (2), waited on (3) until the game says it is ready, then both made, then nothing
        self.assertEqual(out['ticks'], '39,55,55,55,23,23,0')
        self.assertEqual(out['loads'], 'tank_ram_marine true')
        self.assertEqual(out['made'], '2 tank_ram_marine')
        self.assertEqual(out['at'], '24.0')                                  # a vehicle: farther off

    def test_a_package_that_never_comes_takes_its_kind_and_no_other(self):
        out = self.run_sandbox("""
ready['Soldier'] = true
__port_sb.ask(3, 3)
__port_sb.ask(6, 1)
local seen, last = {}, nil
for i = 1, 250 do
  local v = __port_sb.tick()
  if v ~= last then seen[#seen + 1] = string.format('%d', v); last = v end
end
print('seen ' .. table.concat(seen, ','))
print('made ' .. #made .. ' ' .. made[1].template .. ' ' .. #loads)
""")
        self.assertEqual(out['seen'], '35,51,-19,22,0')                      # asked, waited 240 ticks, given up; the marine made
        self.assertEqual(out['made'], '1 Soldier 1')

    def test_twelve_at_most_and_the_dead_are_counted_out(self):
        out = self.run_sandbox("""
ready['Brawler'] = true
__port_sb.ask(1, 5); __port_sb.ask(1, 5); __port_sb.ask(1, 5)
print('ticks ' .. ticks(14))
print('made ' .. #made)
dead[made[1]] = true; gone[made[2]] = true
__port_sb.ask(1, 3)
print('more ' .. ticks(4))
print('now ' .. #made)
""")
        self.assertEqual(out['ticks'], ','.join(['17'] * 12 + ['-65', '0']))  # the thirteenth: twelve about already, the rest dropped
        self.assertEqual(out['made'], '12')
        self.assertEqual(out['more'], '17,17,-65,0')                         # two left the count: two more
        self.assertEqual(out['now'], '14')

    def test_the_ones_in_the_air_come_high_and_far_and_the_walkers_map_is_asked(self):
        out = self.run_sandbox("""
ready['heli_bh_marine'] = true; ready['Soldier'] = true
local asked = 0
off = function(v) asked = asked + 1 return asked <= 2 end                   -- the first two places are off the walkers' map
__port_sb.ask(9, 1); __port_sb.ask(6, 1)
ticks(3)
local h, m = made[1].at, made[2].at
print('heli ' .. string.format('%.1f %.1f', math.sqrt((h.x - 100) ^ 2 + (h.z - 200) ^ 2), h.y))
print('asked ' .. asked)
print('marine ' .. string.format('%.1f', math.sqrt((m.x - 100) ^ 2 + (m.z - 200) ^ 2)))
off = function(v) return true end                                           -- on a roof: no place at all, made ahead all the same
__port_sb.ask(6, 1); ticks(2)
print('roof ' .. #made .. ' ' .. string.format('%.1f', math.sqrt((made[3].at.x - 100) ^ 2 + (made[3].at.z - 200) ^ 2)))
""")
        self.assertEqual(out['heli'], '45.0 35.0')                           # 45 metres ahead, 30 up
        self.assertEqual(out['asked'], '3')                                  # (not for the helicopter)
        self.assertEqual(out['marine'], '20.0')                              # the third place tried: 14 + 6
        self.assertEqual(out['roof'], '3 14.0')

    def test_what_the_game_has_in_memory_is_made_at_once_and_the_screen_is_told(self):
        out = self.run_sandbox("""
have['Brawler'] = true                                                       -- loaded by the game; "ready" says no
__port_sb.ask(1, 2)
print('ticks ' .. ticks(3))
print('loads ' .. #loads .. ' ' .. #made)
print('hints ' .. table.concat(hints, ';'))
hints = {}
coming['tank_ram_marine'] = 3
__port_sb.ask(7, 1); ticks(5)
print('tank ' .. table.concat(hints, ';'))
hints = {}
__port_sb.ask(3, 1)
for i = 1, 60 do __port_sb.tick() end
have['Hydra'] = true                                                         -- there, though never said ready
local seen = {}
for i = 1, 8 do seen[#seen + 1] = string.format('%d', __port_sb.tick()) end
print('late ' .. table.concat(seen, ','))
hints = {}
__port_sb.ask(2, 1)
for i = 1, 245 do __port_sb.tick() end
print('never ' .. table.concat(hints, ';'))
""")
        self.assertEqual(out['ticks'], '17,17,0')                            # no waiting
        self.assertEqual(out['loads'], '0 2')                                # and no package asked for
        self.assertEqual(out['hints'], 'false TRAINER: HUNTER SPAWNED')      # said once, after the last of them
        self.assertEqual(out['tank'], 'false TRAINER: LOADING TANK, IT COMES IN A MOMENT;false TRAINER: TANK SPAWNED')
        self.assertEqual(out['late'], '51,51,51,19,0,0,0,0')                 # a try every two seconds from ten seconds on
        self.assertEqual(out['never'], 'false TRAINER: LOADING LEADER HUNTER, IT COMES IN A MOMENT;'
                                       'false TRAINER: LEADER HUNTER COULD NOT BE SPAWNED HERE')

    def test_a_loaded_package_is_held_as_the_games_events_hold_theirs(self):
        out = self.run_sandbox("""
coming['Hydra'] = 3
__port_sb.ask(3, 1)
print('ticks ' .. ticks(5))
print('held ' .. table.concat(blocks, ';') .. ' / ' .. table.concat(loads, ';'))
ticks(100)
print('alive ' .. #blocks .. ' ' .. blocked['Hydra'])                        -- alive: still held
dead[made[1]] = true
ticks(80); print('dying ' .. #blocks)
ticks(3); print('after ' .. blocks[#blocks] .. ' ' .. blocked['Hydra'] .. ' ' .. #reserved)
ready['Brawler'] = true                                                      -- in memory already: never held
__port_sb.ask(1, 1); ticks(2)
print('hunter ' .. #blocks)
blocks = {}
coming['SuperSoldier'] = 2; coming['LeaderHunter'] = 2; coming['infected_fat'] = 2
__port_sb.ask(4, 1); __port_sb.ask(2, 1); __port_sb.ask(5, 1); ticks(14)
print('three ' .. table.concat(blocks, ';'))
print('made ' .. #made)
blocks = {}
print('cleared ' .. __port_sb.clear())
table.sort(blocks)
print('gave ' .. table.concat(blocks, ';'))
print('counts ' .. blocked['SuperSoldier'] .. blocked['LeaderHunter'] .. blocked['infected_fat'] .. ' ' .. #reserved)
""")
        self.assertEqual(out['ticks'], '35,51,51,19,0')
        # a slot reserved and claimed for it (the count raised), then asked for
        self.assertEqual(out['held'], 'reserve uid:port_sandbox_Hydra 1;claim Hydra / Hydra true')
        self.assertEqual(out['alive'], '2 1')
        self.assertEqual(out['dying'], '2')                                  # 80 ticks after the last of them
        self.assertEqual(out['after'], 'clear uid:port_sandbox_Hydra true 0 0')    # given back once
        self.assertEqual(out['hunter'], '3')
        # two slots free: the third package has none to reserve and is held by its count alone
        self.assertEqual(out['three'], 'reserve uid:port_sandbox_SuperSoldier 1;claim SuperSoldier;reserve uid:port_sandbox_LeaderHunter 1;'
                                       'claim LeaderHunter;reserve 1 refused;infected_fat true')
        self.assertEqual(out['made'], '5')
        self.assertEqual(out['cleared'], '4')                                # (the hunter too) Remove gives all back at once
        self.assertEqual(out['gave'], 'clear uid:port_sandbox_LeaderHunter true;clear uid:port_sandbox_SuperSoldier true;infected_fat false')
        self.assertEqual(out['counts'], '000 0')   # Remove gives all back at once

    def test_clear_takes_them_away_and_the_waiting_too(self):
        out = self.run_sandbox("""
ready['Brawler'] = true
__port_sb.ask(1, 3); ticks(2)
gone[made[1]] = true
print('cleared ' .. __port_sb.clear())
print('after ' .. ticks(1) .. ' ' .. tostring(gone[made[2]]))
print('unknown ' .. __port_sb.ask(99, 2))
""")
        self.assertEqual(out['cleared'], '1')                                # one was gone already
        self.assertEqual(out['after'], '0 true')                             # the third, not made yet, is not made
        self.assertEqual(out['unknown'], '0')

    def test_the_army_is_made_alexs_ally_as_the_games_missions_do(self):
        on, off = trainer_lua('kArmyOn'), trainer_lua('kArmyOff')
        out = run_lua('local ON, OFF = [==[' + on + ']==], [==[' + off + ']==]\n' + """
PLAYER_1 = 'alex'
local calls, ally, deaf = {}, false, false
function go_IsValid(h) return h ~= nil end
function ai_IsAllyOfMilitary(p) return ally end
function ai_SetAllyWithMilitary(p, on) calls[#calls + 1] = 'ally ' .. tostring(on); if not deaf then ally = on end end
function ai_SetDisableFriendlyFire(p, on) calls[#calls + 1] = 'fire ' .. tostring(on) end
function go_OverrideAutoTargetPriorityList(p, list) calls[#calls + 1] = 'list ' .. tostring(list) end
local run = function(code) return (loadstring or load)(code)() end
print('first ' .. run(ON) .. ' ' .. table.concat(calls, ';'))
for i = 1, 30 do run(ON) end
print('again ' .. #calls)
PLAYER_1 = 'alex after a load'; ally = false
print('other ' .. run(ON) .. ' ' .. #calls)
run(OFF)
print('off ' .. table.concat(calls, ';', 7) .. ' ' .. tostring(__port_ally))
deaf = true; calls = {}                                                     -- a game that never says he is an ally
local said = run(ON)
for i = 1, 23 do run(ON) end
print('deaf ' .. said .. ' ' .. #calls)
PLAYER_1 = nil
print('none ' .. run(ON))
""")
        self.assertEqual(out['first'], '1 fire true;ally true;list MilitaryAllyAutoTargetPriorityList')
        self.assertEqual(out['again'], '3')                                  # not said again while it stands
        self.assertEqual(out['other'], '1 6')                                # another player object: said again
        self.assertEqual(out['off'], 'ally false;fire false;list nil nil')   # the game's state given back
        self.assertEqual(out['deaf'], '0 9')                                 # asked again every twelfth time only
        self.assertEqual(out['none'], '-1')

if __name__ == '__main__':
    unittest.main()
