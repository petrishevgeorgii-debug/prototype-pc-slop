# Changelog

All releases of the PROTOTYPE native PC port. Each version's full notes are in
[docs/releases](docs/releases) and on the [Releases page](https://github.com/petrishevgeorgii-debug/prototype-pc-slop/releases).

## 1.2.0 — November 28, 2026 ([notes](docs/releases/v1.2.0.md))

The test builds b1-b80 that led to it, newest first:

### Added (b80)
- **The Alpha mod: the game as its earliest footage shows it** (asked for: "the picture and the HUD as in the alpha video"; the launcher's Extras, Mods, Alpha, two switches, off at first). The footage is filmed off a screen, a year and more before the game; its frames were set straight and measured.
  - **Alpha picture** (`THEORDER_LOOK=alpha`, `alpha` in `post_process.frag`): golden-orange throughout, brighter, the blacks lifted, the sky and the lights a pale yellow, a heavy glow. Fitted, not judged by eye: the brightness of 37 daytime frames of the footage against four of the game's, tenth by tenth, and the colour by brightness. The footage's cast is 1.45, 0.92, 0.48 on red, green and blue up to its lights, where the reds reach white first: the same cast and a soft-topped lift (0.05 + 1.215 (1 - (1 - l)^1.26)) give its brightness within 0.03 and its colour within 0.06 at every level. A look of its own, as the remaster's (which comes before it); in play only.
  - **Alpha HUD** (`scripts/proto_alpha.py`, `THEORDER_ALPHA_HUD`): the footage has one thing on the screen, a small map in the bottom left corner: white streets on a dark plate with six sides, in a thin pale frame of four points. The minimap is moved there and made smaller, its overlay's picture is the plate's rim and the frame (drawn 1.3 times larger for the frame's points), the N and the lines behind the map are clear, the map has white streets on near black blocks. The health bar and the disguise's and awareness's discs are off the screen; the frame takes the alert's colour, as the 2008 mod's ring does. It takes the HUD from the 2008 mod's when both are on; the menus stay whose they are.
  - **Health as red screen edges**: that build has no health bar and reddens the screen's sides. The mod's Lua sends Alex's health each frame (`go_GetHealth` over `go_GetMaxHealth` of `PLAYER_1`, `THEORDER_BETA` with `h`), the game layer hands it to the presenter (`game_value` of the game menu's table, new), and the picture's sides go red below seven tenths of his health, fully at an eighth (`edge`). The log says `Alpha: Alex's health goes to the screen's edges` once it has a value. If that line is missing the health is not known and nothing shows it: the game's calls were run against made-up functions only.
- `tools/check_archives.py` checks the alpha HUD too, on both kinds of dump (181 files read the same, 13 changed).
- Seen on pictures made here (the fitted picture on the game's frames, the HUD drawn by the layout renderer); not yet in the game.

### Added (b79)
- **The Web of Intrigue's films behind the main menu for a game kept in archives** (asked for; b78 left them out). There the ambient film is a member of an archive, so nothing can be listed for the runtime to open instead. At each start three of the memories' films are taken at random from their archives, joined into one Bink film without sound tracks (each memory starts on a key frame, so the frames' tables join into a film), and the ambient film's entry is pointed at it by a patch of its archive in the port's own folder (`out/films`); the archives are only read. Joined from two of the game's films here, the result decodes to exactly their frames one after the other (ffmpeg). The films are found by their names, or, where the archives' names cannot be worked out, by what they are (the ambient film's size; Bink films of the memories' height with two sound tracks).
- **One way to the game's files for both kinds of dump** (`scripts/proto_files.py`; asked for: "proper support for the archives, not a report each time"). `Game` reads a file by its path under `p1/` from a loose dump or from the archives, as the game will see it under the other overrides; `Overrides` writes a changed file as an override file or as a member in the archive's patch, each patch including the next root's. The archives' directories hold a hash of each member's name: the game's own function was read out of the executable (a leading backslash skipped, 0x20 added to every byte below `a`, `hash * 31 + byte`), and how the path is spelled is found on the player's dump by trying known files, so a wrong guess shows in the log (`Archives: the members are named as ...`) and not as a broken mod.
- **`tools/check_archives.py`**: packs a loose game's files into archives as the package's, runs every mod part on both games and compares what the game would read. With the keyboard prompts, the 2008 HUD, the films and the font: 180 files read the same from both, 40 of them changed by the mods. To be run for every change to a mod part.
- The log says at each start how the dump keeps the game (`Game files: loose under p1/`, or `in 8 archives` with how their members are named).
- Not seen in a game kept in archives: there is none here, and the archives of the check are made from a loose dump.

### Fixed (b78)
- **The 2008 mod in a game kept in archives (seen in another player's game: the 2008 layout over the game's own pictures: a flat orange health bar, the game's hooded emblem, a plain minimap ring, the game's icons)**: the mod's pictures, its font and the jacket's print were made for loose game files only (`p1/art/hud/...`); with the game in `p1/*.rcf` only the movies were patched, so the HUD moved and kept every picture of the game's. The packages are members of the archives as the movies are, and are now patched there:
  - the HUD's, the pause menu's, the front end's and the permanent package (the minimap's and the map's icons, the emblem) and Alex's model are found among an archive's unnamed members by a picture each holds (`archive_packages`), drawn into as for loose files, and added to the archive's patch;
  - a member another override already replaced (the HUD package with the keyboard prompts' button pictures) is read from that override's patch (`archive_view`), so both changes are in it, and that override's copy is left out of the new patch;
  - the pause menu's list is told by its contents (it had no mark, so in an archive it kept the game's layout), and every other menu movie is tried for the mod's red choice, as for loose files;
  - the 2008 font: the font movies are found in the archives by the fonts they hold, and the font's patch includes the menus' (the runtime reads one patch an archive, the first override's).
  Checked on an archive made here of the game's own HUD files, with the keyboard prompts: all 38 changed members come out byte for byte as the loose files' pipeline makes them. Not seen in a game kept in archives.
- **Not in archives yet**: the Web of Intrigue's films behind the main menu need loose `p1/movies/woi` films; a game in archives keeps the game's own film there.

### Added (b77)
- **The Remaster mod, its first part: the picture** (the launcher's Extras, Mods, Remaster, "Remaster picture"; off at first). The port's second mod is the game as a remaster of it might look, to be built part by part; the picture was approved on a concept made over a frame of the game. The game's own light and colours stay, and the post process pass adds: more contrast about the middle with the blacks a little deeper (`curve` 0.38), cooler shadows and warmer lights (`split`), a vibrance of 1.3, the glow at 0.32, the fine detail raised against its four neighbours (`sharp` 0.5), the corners down by an eighth (`vignette` 0.44). In play only. It is a look of its own (`THEORDER_LOOK=remaster`): with it on, the 2008 mod's picture, light and glow are not used. The shader's result was checked against the approved concept on the same frame (a mean difference of 0.009); not yet seen in the game.

### Changed (b76)
- **The pause map's icons have the minimap's look** (seen in the game: the map still showed b22's tags, a black disc with a light edge and a red sign, beside the minimap's plateless marks; asked for: the same look). Each is its sign alone with a line of ink about it and nothing behind, red for the events, the bases and the hives, white for the mission's objectives (the game's own with a hexagon plate: go to, the mission's star, protect, consume; and the large target's skull on crossed bones). The tags' plates and their shapes are gone from the code.
- **The careful compression covers pictures up to 128 x 128** (the map's icons), and is quicker: a block of one colour is not searched. The ink line is grown by a blur and a cut in place of a wide rank filter, which took a second an icon (17 s for the pause package on a first start).
- Pasted over the screenshot of the map through the same compression and the menus' film; not yet seen in the game.

### Changed (b75)
- **The skull is drawn again** (asked for): a mean skull with a broad crown, slanted sockets, a nose and a narrow jaw with teeth, in place of the round head with round eyes; with crossed bones for a large target, each bone with its two knobs.
- **The Web of Intrigue's sign is a head from the side with its brain marked**, as the game's own icon, in place of the hooded figure (asked for: something else).
- Both on the minimap and on the pause map's tags. Seen on a sheet and pasted over a screenshot of the minimap, not yet in the game.

### Changed (b74)
- **The minimap's icons as the April 2008 build would have drawn the game's set** (b73's game icons with red for their white: "edit them to what they would be in the beta"). That build's marks have no plate: the marker over a target in its video is red chevrons and an arrow with nothing behind them, and its HUD is ink. So each icon is its sign alone, cut by hand, in the HUD's red with a line of black ink about it, filling the icon; the mission's objectives are white. The signs are the game's own subjects, the same as on the pause map's tags: the strand, the wing, the arrow, the three crescents, the skull, the footprint, the helmet, the burst, the hooded head; a point down for a target to kill, as the game's. This is the plateless set shown beside the others and liked, with the game's subjects for its signs. The bases, the hives and the enemies' marks stay the game's.
- Seen pasted over a screenshot of the minimap, through the same compression as in the game; not yet in the game itself.

### Changed (b73)
- **The minimap's icons are the game's own again, changed a little** (b72's flat red discs: "not in the style at all", in the game; asked for: the game's icons, changed a little). The mod no longer draws them. The events' icons, a white outline and sign on black, get the HUD's red for their white (red and black, as the player's arrow and the health bar); the objectives' stay white, so the mission's goals stand out among them; the bases, the hives and the enemies' marks are untouched. With two colours to an icon the compressed picture has nothing to smear, which was half of what looked strange in b40-b71.
- **The pause map's tags have their earlier signs back** (the wing, the footprint, the jagged burst, the strand, the three crescents): b72 had changed them to match its own minimap signs, and they are modelled on the game's drawings, which the minimap now shows.
- **Small pictures are compressed with care** (`_bc3_small`, up to 64 x 64): each 4 x 4 block's two colours are the two of its pixels furthest apart, every pixel given the nearest of the block's four. Pillow's writer, which the larger pictures still go through, turned a red and black icon's black to a dark red and left stray squares about it.
- Seen pasted over a screenshot of the minimap, through the same compression as in the game; not yet in the game itself.

### Changed (b72)
- **The minimap's icons are drawn again ("somehow strange", in the game)**: b40-b71 drew them as the pause map's tags, a black plate with a small red sign. On the minimap's ring they were black blobs, the sign too small to read at 32 pixels, and the compressed picture (two colours to a 4 x 4 block) smeared red squares about each sign. They are now as the 2008 HUD's own badge beside the minimap: a flat red plate with a pale sign that fills it (round for the events, a square for the military's, a hexagon for the infected's), and the mission's objectives the other way round, a pale disc in a red ring with a red sign. The bases and hives keep their light plates. Each style has two colours and no more, and the clear pixels about a plate carry its colour, so the compression has nothing to smear (the worst error after it fell from red squares to nothing to be seen).
- **Signs drawn again for 32 pixels**: gliding is a bird with its wings spread (a feathered wing before), running two chevrons (a footprint), a war a regular burst of eight points, consuming a leaning strand with three rungs, the infected three open rings; the skull has bigger eyes, the helmet no line across it. The pause map's tags show the same signs, so a thing has one sign in both places.
- Seen on a sheet and pasted over a screenshot of the minimap, not yet in the game.

### Fixed (b71)
- **The 2008 light's picture was too bright and too strong (b70, seen in the game: "all too bright, do it exactly as in the video")**: b70's steep tone curve left white at 0.96 and its vibrance of 1.6 gave more colour than the 2008 demo has. The grade is now fitted to the demo instead of judged by eye: the brightness of 82 daytime gameplay frames of the April 2008 video (streets and roofs, the HUD masked) against six frames of the game with their grades undone, compared tenth by tenth. The demo turns out flat: its mid tones are lighter than b70's (a median of 0.36 against 0.27), its bright parts held far down (the sky 0.76 where the game's is 0.92), with only road paint and flashes near white; its colours are about as strong as the game's own and a little warmer in the dark. The grade: exposure 0.775, a tone power of 0.873, the brightest raised again (`peak` 0.12 on the 14th power, white at 0.92), saturation 0.95, a warm tint of 0.02 on the dark and middle tones (`tint`). The fitted picture is within 0.02 of the demo from the 5th to the 98th hundredth of brightness. Worked out on screenshots; not yet seen in the game. The demo's thick grey fog over the distance is the engine's and is not part of this.

### Fixed (b70)
- **The 2008 light left the picture grey (b69, seen in the game: "all quite grey")**: the pale second day profile was taken down with a lower exposure (0.74) and more contrast, which took white itself down to 0.77, so the sky, the road's paint and the HUD had no white left, and the profile's colours are pale to begin with. It is now taken down by a tone curve (a power of 1.5 on the shown picture, `tone` in `post_process.frag`): the mid tones are as dark as before and white stays at 0.96. The colours get a vibrance of 1.6 (the greyer a colour the more it gains, so the HUD's red is not pushed out of range) and a little more warmth. Worked out on three of b68's and b69's frames with the old grade undone (means 0.28 to 0.34, the brightest hundredth 0.85 to 0.94 where it was 0.71 to 0.76, saturation up by a fifth to a third); not yet seen in the game.

### Removed (b70)
- **The detail distance setting (b69)**: it did nothing to be seen in the game with its script having run (`detail 4 times as far, 260 city cells grown by 150 m` in the log), and the grown city cells put a cell's far model over its detailed street (a flat sheet through the pavement, people standing in it). The setting, its launcher row and its part of the mod's script are gone; the game's own distances are as they were.

### Added (b69)
- **Detail distance (the launcher's Graphics page, PROTOTYPE; the game's own at first)**: how far the game keeps its detail.
  - **×2, ×4**: people, cars and objects keep their detailed models twice or four times as far. The engine picks an object's level of detail from its distance times a bias (`rm_SetGeoLODBias`, 1 in the game; the levels' own ranges are 5 to 65 m, 15 to 80 m and 30 to 200 m by the object's class): the bias is set to 0.5 or 0.25 from the mod's Lua (`THEORDER_BETA` with `d1`, `d2`).
  - **×4 + city (a trial)**: the city is 260 cells, each loaded in detail while the player is in its box or a neighbour's and shown as its far model otherwise. The boxes (`stream_GetCellTriggerLow`/`High`, `stream_SetCellTriggerBoundingBox`, `trigger_0`..`trigger_259`) are grown by 150 m each way on the ground, so more cells about the player are in detail (`d3`). The engine is built for its own distance: the loading may stall or the game run out of room. Set again after a loaded save makes the boxes anew.
  - The log says what was set (`Beta 2008: detail 4 times as far, 260 city cells grown by 150 m`). The script's logic was run against made-up game calls; none of it has been seen in the game.

### Fixed (b68)
- **The glow washed the picture and the HUD out (b67, seen in the game: blue and pink blotches over the sky, the health bar pale, its wire nearly gone against the sky)**: the glow was taken from the picture before the look, so with the look or the light darkening the picture it laid the undarkened sky back over everything darker than it, the HUD too. It is now taken from the picture as it is shown (`look()` in `post_process.frag`, used for the pixel and for the glow's samples alike), from what is brighter than 0.70 (was 0.62), at half the strength (0.45).
- **The 2008 light is taken down further** (exposure 0.74, contrast 1.14; 0.80 and 1.08 in b67): b67's frames were still pale beside the 2008 demo's (a mean of 0.36 to 0.44 against 0.32). Worked out on those frames, which still carry b67's glow: without it the picture will be darker than the estimate.

### Fixed (b67)
- **The picture was washed out to white with the 2008 light and the glow on**: a frame from the game (b66) had a mean brightness of 0.56 against 0.27 without them, with a ninth of it pure white.
  - **The light**: the game's second day profile turned out pale, foggy and about twice as bright as its day. With Свет 2008 on, the picture is now taken down for it (exposure 0.80, contrast 1.08) and the 2008 picture adds no brightness or haze of its own on top. Worked out on that frame outside the game (its mean comes to about 0.37, a flat grey day); what was already white before the port's pass stays without detail.
  - **The glow** lights only what is darker than it: a bright part spills on to its darker surroundings and a bright surface is no longer made brighter by itself (it was laid over everything as a screen). On a frame of the game's ordinary day the old glow raised the mean by 6% and doubled the white; the new one by 1.5% with no more white.
- (b66's films: the frame was taken in play, so the game did get through the main menu.)

### Fixed (b66)
- **The game crashed on entering the main menu with the films on (b64, b65)**: the log shows the first film opened (`fe_ambientMovie_1.bik is /p1/movies/woi/woi_node_072.bik this time`) and, on its first frame, the game's render thread reading through a null pointer in its movie player's loop over the film's sound tracks. b63 had given the tracks numbers nobody asks for, to keep the film silent: the player has nothing to play a track with in the menu and walked them all the same.
  - Now the game is shown the film with no sound tracks at all, as its own ambient film has none (`silent_film` in `src/runtime_file.c`): the header with the count at zero and without the tracks' 12 bytes each, a new table of the frames' places, and each frame's picture from where it lies in the film, past its sound packets. Nothing is written; the film is only read.
  - A listed file that is not such a film (not Bink 1, or its table does not add up) is not shown: the game's own film is opened instead, and the list moves on.
  - Checked on two of the game's films outside the game: the view reads as a film with one stream, the picture, and its decoded frames are bit for bit the film's own (ffmpeg's MD5 of the video of each); reads of uneven sizes and positioned reads agree. Whether the game's player takes it is not known until it is run.

### Added (b65)
- **The 2008 font (Extras › Mods › Beta 2008 › Шрифт 2008; on with Интерфейс 2008 unless switched off)**: all the game's texts (menus, objectives, hints, subtitles) in a wide, heavy grotesque, as the April 2008 build's objective texts were. The font is Montserrat ExtraBold (SIL Open Font License), chosen from six drawn on the main menu.
  - How: the game's three text fonts (`PrototypeTitlePS4`, `PrototypeSubtitle`, `PrototypeBodyPS4`, Flash fonts in `fonts_latin.gfx` and `gfxfontlib.gfx`) keep their names, line heights and every symbol the game draws as a button; their letters, digits and punctuation (Latin, accented Latin, Cyrillic) take new outlines (`scripts/proto_font.py`, into an overrides folder of its own; the prompts' copy of a font movie, with the Xbox or keyboard buttons, is the one changed). The kerning of the old letters goes.
  - The size: Montserrat is 6% to 43% wider than the game's narrow fonts at the same capitals' height, so each font is set a little smaller (0.89 to 0.98 of its capitals) and narrower (0.89 to 0.98), and its texts come out 2% to 8% longer than they were, measured on the game's own font movies.
  - The outlines (`data/fonts/montserrat-extrabold.json.gz`, 399 letters) are traced from the font drawn large (`tools/make_font_outlines.py`): the weight-800 cut of the variable font keeps the overlapping parts of its letters, which a Flash glyph would show as holes.
  - Checked by drawing texts from the changed font movies beside the game's. Not seen in the game yet: a text that just fitted its place may now be cut or wrap.

### Changed (b64)
- **The films in the main menu come with the 2008 HUD**: b63 added them as a part of the mod that was off until switched on, and the first run of b63 showed the game's own film behind the new menu (the log had no line about the films: the switch was off). They are on whenever Интерфейс 2008 is, unless Фильмы в главном меню is switched off (a new setting, `beta_menu_films`, on at first; b63's `beta_films` is not read any more). The main menu's layout itself was seen in the game and is as drawn.

### Added (b63)
- **Films in the main menu (Extras › Mods › Beta 2008 › Фильмы в главном меню, off at first)**: the Web of Intrigue's films from the player's game folder play behind the main menu, another each time, without sound.
  - How: the main menu plays the game's ambient film (`movies/fe_ambientMovie_1.bik`, started by the menu's own `fe_PlayAmbientMovie` and opened again each time it ends). `scripts/proto_films.py` writes a list of the game's own `movies/woi/woi_node_*.bik` (their paths only) into an overrides folder of its own; the runtime (`src/runtime_file.c`, `THEORDER_FILE_LISTS`) opens another film of the list each time the game opens its ambient one: the same film from an open to its close, never the same twice running, a line whose film is missing passed over. No film is copied or changed.
  - The sound: a Bink 1 film's sound tracks (music and a voice) get numbers no player asks for in the header as the game reads it (`mute_film`), so the film is silent under the menu's music.
  - The log says which film each time (`Runtime: /app0/p1/movies/fe_ambientMovie_1.bik is /p1/movies/woi/woi_node_101.bik this time ..., its sound off`).
  - Not seen in the game yet. The films are 1280x576 against the ambient film's 1280x720 (the game may stretch them), and they are the story's own footage: spoilers.
- **The 2008 glow (Свечение 2008, off at first)**: what is bright (the sky, windows, fire) spreads a soft light round itself, in play only, with or without the 2008 picture. One pass in `post_process.frag` (`glow()`: 24 samples on a spiral of 4% of the picture's height, turned by another angle at each pixel, laid over as a screen; `THEORDER_BLOOM=1`). Tried on the demo's frames outside the game.
- **The 2008 light, a trial (Свет 2008, off at first)**: the city's light switched to the game's own second day profile (`tod_BlendTo("default[0]", "day[1]", ...)` from the mod's Lua, `THEORDER_BETA` flag `l`, asked for again every ten seconds; the log says `the light is the game's second day profile`). The game's scripts play in `day[0]`; how `day[1]` looks is not known yet. In the game's Lua console (the key under Esc) `tod_SetTimeOfDay(hours)` and `tod_BlendTo("default[0]", "day[0]", 1)` try other light at once.

### Changed (b63)
- **The main menu is straight (Интерфейс 2008)**: a column on the right of a strand of barbed wire that stands down the screen, the game's [PROTOTYPE] at its top with the profile under it, New Game and Continue big, the rest small under them. A soft dark box lies behind the list and the logo has a soft shadow, for the film behind them. b50-b62 ran the list along a slanting wire.
- **No slant in any list**: Options' tabs, the difficulties, Extras, saves and the pause list are straight again (b51's turn of every button is gone).
- **The menus' film** has darkened corners and, now and then, a scratch down the picture for a few frames.

### Fixed (b63)
- `tests/test_file_mods.c` did not link (it lacked `runtime_memory_cpu_write`).

### Changed (b62)
- **The health bar drawn again, and more threads by the minimap's N (Интерфейс 2008)**. b61's bar was wrong (red beads in a black web). Two hundred of the demo's frames laid over each other blur the city away and leave the HUD sharp; the bar is drawn from that and from single frames:
  - **The emblem**: a black ink ring with thin, pointed thorns unevenly round it, a see-through light band in it (white over the sky, grey over a dark street) scored with three fine circles, and a black middle. b21-b61 had a solid white band and four blunt ticks.
  - **The fill**: a glossy, pure red bar bound in black wire: wire along both its edges, four knots unevenly apart where it is wound round the bar with loose turns about them, barbs past its edges, a thin strand slanting between some knots and a loop hanging under it. The pause list's and the pause screens' chosen row are the same bar.
  - **The bar comes out of the emblem dark**: black at the emblem's ring, clearing to red over 44 units (a shape of its own in the fill's sprite, so the health cuts it as it cuts the fill). The bar starts under the ring (`BAR_SHIFT` -12, was -3 in b61) and is a little thinner (`BAR_SCALE` 2.35, was 2.6): with its wire 0.285 of the emblem's width, as measured on the frames.
  - **The knots over the empty bar** have their own dice (`WIRE_SEED`), so drawing the fill anew does not move them: three crossed tangles a tile.
  - **The threads by the N**: black strands run off both sides of the N along the ring, about 48 degrees to the right and 40 to the left, parting from it, forking, crossed by short barbs, thicker by the letter; they turn round the ring with the N. The N's own picture is 1.7 times bigger with its letter the same size (its blot of thorns and a dozen threads); the long ones are a layer of their own in the N's sprite.
  - How: the health bar's shared picture (`protohud__I1C3.dds`, 512x256) keeps the fill and the wire in its two bands and takes the dark start and the threads in the rows they left (`ATLAS_SHADE`, `ATLAS_THREADS`); the bar's strip shape is copied once more for each (`add_shape_copy`), as it already is for the fill.
  Checked by drawing the bar to the movie's own measures and the minimap from the generated movie and pictures, beside the demo's frames (`tests/test_proto_beta_health.py`: a made-up HUD movie through `patch_health` and `patch_minimap`). Not yet seen in the game.

### Changed (b61)
- **The health bar and the minimap redrawn against the April 2008 frames at eight times their size (Интерфейс 2008)**:
  - **The health bar's fill** is pure, bright red cells in two rough rows in a web of black, heavy along the bar's edges with barbs past them, as the frames show; b26-b59 drew a paler, orange-red flat bar with a thin wire looped over it. The knots over the empty bar stand further apart (three a tile, not five).
  - **The minimap's ring** is thin (its inner radius 0.865 of the outer, not 0.80) and plain light grey with a fine dark line inside and out; the black thorns are the N's, which is a white letter on a blot of black thorns that turns round the ring with it (drawn over the whole of its picture), not scattered all round the ring.
  - **The map under the ring** is denser (236 of 256, the game's is 192), and **the player's mark is red**.
  - **No areas over the map**: the zones' colour over whole districts (the blue or pink cast of the minimap), the events' discs and rings (`hud_minimap_areacircle`, `arearectangle`, `arearing`) are cleared; the 2008 minimap is its grey streets alone. The pause map keeps its own.
  Checked by drawing the minimap from the movie and the new pictures beside the demo's frames (`_health_atlas`, `_ring`, `_north`, `patch_minimap`, `MINIMAP_AREAS`).

### Changed (b60)
- **The 2008 picture fitted to the April 2008 demo (Картинка 2008)**: measured on its frames against the game's (brightness, contrast, colour balance, saturation, away from the HUD), the demo's day is brighter, a touch more contrasted and warmer under a white overcast sky, not the flat, cool, greyed city b18-b59 made. The grade now turns what is bright and leans blue (the sky, its clouds, the glass that shows it) a pale grey-white (`sky`), brightens the picture (`exposure` 1.08), adds a little contrast (1.08), a mid-tone lift (0.06), a haze on the highlights toward a pale grey-white (`haze` 0.35) and a little warmth (0.04), at full saturation (post_process.frag; vk_presenter.cpp). Checked on screenshots of the game against the demo's frames before building.

### Removed (b59)
- **Cinematic consumes, for good**: none of b53-b58's shots worked in play (the framer and scripted cameras showed nothing, the dramatic camera's canned moves looked off at the buildings, the pointed chase camera stayed looking down). The shot, its Lua, the THEORDER_BETA flag `k` and the launcher's switch are gone; the 2008 camera (`c`) stays as it was.

### Fixed (b58)
- **The camera stayed looking down from above after a consume (b57)**: the chase camera holds the way it was last pointed, and the end of the shot only turned it behind Alex (`cm_ResetChaseCamBehind`), which keeps that tilt. The shot now remembers how the player's camera looked when it began (from its place to Alex's chest, `cm_GetCurrentInGameCameraPosition`; else level behind him, a little down) and gives it back that way (`cm_ResetChaseCamFacing3D`, 0.4 s). The log says so (`ended (the camera looks as before ...)`).

### Changed (b57)
- **The consume shot made with the chase camera itself**: b56's dramatic camera did take over, but its canned moves (made for the grapple beatdown) looked off at the buildings, tilted. The shot is now the game's own chase camera, pointed for three cuts (`cm_ResetChaseCamFacing3D` every frame, so the stick and the mouse do not take it), brought in or out (`cm_SetCameraBaseDist`) and let down low (`cm_SetCameraMinHeight`): close and low at Alex's right as he takes hold, drifting round toward the front (1.3 s); from above and behind, down on the victim in front of him, sinking (1.6 s); low on the ground in front, looking up at him, pushing in (2.2 s); then behind him again with the game's settings (or the 2008 camera's) back. The chase camera always frames Alex, so the shot follows the consume's animation. Laid out from Alex's facing (`go_GetOrientation`). The signatures come from the game's script bindings. The dramatic camera's patch is gone again.

### Changed (b56)
- **The consume shot on the game's dramatic camera again**: b55's log showed the scripted camera taking every call and showing nothing during a consume, as the framer camera did in b53-b54; of the game's cameras only the dramatic camera has shown during a consume (b26-b27). It now plays the grapple beatdown's camera animations (`alex_grap_beatdown_cam1`, `cam2`: made for Alex holding someone in front of him), not the stealth consumes' that went up and away with the claws in b26; the patch "Beta 2008 - Dramatic Camera Length" is back (run.py turns it on with THEORDER_BETA `k`), without which the script function gives each camera no length. Ended after the consume (4.5 s at most). The log says `started (n of 2 cameras added)`, then whether the dramatic camera is on a second in, or why it did not start.

### Changed (b55)
- **The consume shot on the game's scripted camera**: b54's log showed the framer camera taking the shot (`started`) and showing nothing during a consume. The three cuts are now the game's scripted camera, set up as its cutscene scripts set their spline cameras (`sc_Clear`, `sc_StartSpline`, `sc_SetSplineCV`, `sc_SetCameraPositionSpline`, `sc_SetTargetPosition`, `sc_Start`, `cm_StartScriptedCamera`; `sc_Done` and `cm_EndScriptedCamera` at the end): each cut a short move between two points with a point to look at, laid out from Alex's feet along the player's view (the camera's place to Alex), cut to without a blend, and the chase camera back after the last. The log says `started (the scripted camera is on)` or which call failed.

### Fixed (b54)
- **The consume shot did not show (b53)**: it now also starts from the frame's own script when the game's timer has not run it within 0.3 s (as b23's single framer shot did), and it is held back only by a framer shot the game runs itself (no longer by its scripted or dramatic cameras, which an ordinary consume may use). The log says what the mod does: `Beta 2008: flags ...` once, then `consume shot: consume seen`, `started`, or why not (no framer camera, the game's own shot, a devastator, the camera's refusal with its error).

### Added (b53)
- **Cinematic consumes again, as at 1:17-1:23 of the April 2008 demo (Бета 2008 › Кинокамера при поглощении)**: consuming anyone plays three cuts of the game's framer camera, set up as the game's own scripts set theirs (one view; a locator, an offset and a time per shot; focus objects with a mask of the shots that look at them): close and low at Alex's side as he takes hold (1.3 s), straight down over the victim as the tendrils take it (1.6 s), low on the ground in front as Alex stands over what is left (2.3 s), then back to the chase camera. The victim is the game's grabbed object (`go_GetGrabbedObject`). The shot starts and ends from timers of the game's script manager (`sm_StartTimer`, as b27 found safe), and never over a camera the game runs itself (a special target's consume, a cutscene; `cm_IsFramerCamActive`, `cm_IsScriptedCameraActive`, `cm_IsDramaticCameraActive`) or in a devastator. THEORDER_BETA flag `k`; the launcher's switch is back.

### Fixed (b52)
- **Military bases (and hives) black on the minimap (Интерфейс 2008)**: the game also draws their icons large over the ground they hold, and b40's black tag blacked the map out there. Their minimap icons are light now, with the sign in black, as the game's are (`proto_beta.MINIMAP_LIGHT`); the other minimap icons stay black tags with a red sign.

### Changed (b51)
- **The front end's lists in the main menu's slant (Интерфейс 2008)**: Options' tabs (Graphics, Sound, Controls, Display) on every options screen, the difficulties, Extras, the save and load lists and the credits' buttons are turned to the wire's slant about the start of their text, through their intros (`proto_beta.tilt_buttons`: every protoButton but the main menu's own).
- **The main menu's logo under the screen's frame**: b50's [PROTOTYPE] was cut by the frame's top band; it sits lower, and the profile's name under the screen's name.

### Changed (b50)
- **The main menu rebuilt (Интерфейс 2008)**: a strand of barbed wire runs up across the whole screen at a slant; over it New Game and Continue in big letters, under it and along it Options, Extras and Quit in small ones, every button turned to the wire's slant. The game's [PROTOTYPE] sits at the top left with the profile under it; the column of wire and logo is gone from this screen (the other front-end screens keep it). The intro plays as before, each piece flickering or sliding in at its new place (`proto_beta.patch_main_menu`, `MAIN_*`; the wire is the menu's own `protomainmenu__I28`, `_wire_run`).
- **The pause list's buttons as tags (Интерфейс 2008)**: each button of the list down the left of every pause screen is turned to the main menu's slant about the start of its text (`proto_beta._pause_tilt`).

### Removed (b49)
- **Blood on the screen after a consume**: b47's splash is gone entirely: the pass's `blood` and `blood_seed`, gpu/shim/port_beta.cpp, the menu bridge's `beta_blood`, the Lua flag `b` and the launcher's flag. The picture and the game side are as in b46.

### Changed (b48)
- **Alex's print without the dagger**: b47's grey dagger down the middle of the print is gone; the rest of b47's print stays.

### Added (b47)
- **Blood on the screen after a consume (Интерфейс 2008)**: as at 1:19 of the April 2008 video, when Alex starts to consume someone blood splashes the screen: big blots toward the edges and corners with drops about them, held a moment, then running down as they fade (about three seconds). The game's Lua tells it (`go_IsPlayerConsuming`, THEORDER_BETA flag `b`, on with the interface), the game side signals the picture (`theordergpu_beta_blood`, gpu/shim/port_beta.cpp) and the last pass draws it (post_process.frag, `blood`, `blood_seed`; another splash each time).

### Changed (b47)
- **Alex's print, closer to 1:19-1:24 of the video**: b46's was too big and too light. Now it is the game's emblem only a tenth bigger, in thinner strokes of a dull salmon with a lighter edge, with the pale grey dagger the video shows down its middle.

### Changed (b46)
- **Alex as in the 2008 video, closer (Интерфейс 2008)**: at 1:20 of the video Alex's back fills the screen, and the print there is the game's own curling emblem, bigger and pink with pale edges, not b42's thorns: `proto_beta._jacket` now scales the emblem itself up by half (`PRINT_SCALE`) in pink (`PRINT_FILL`, `PRINT_EDGE`). The sleeves' two stripes are nearly white and the jeans a light grey, as the video shows them. Only the blocks over the yoke, the stripes and the jeans are written new, at every mip level.

### Fixed (b45)
- **The quick select (keys 1-4) in the power wheel's style (Интерфейс 2008)**: its slots flashed the release's red wedge with a cream outline and washed the power's icon white. Now the flash is the wheel's red smoke (`protohud__I25`, red throughout, no white), the outline is gone (`I27`) and the icon keeps the wheel's gold as it fades (`proto_beta.patch_quick_select`).

### Changed (b44)
- **The city map drawn as in 2008 (Интерфейс 2008)**: the picture the minimap and the pause map share (`protohud__I1C7`) has flat light grey streets with a rough inked edge, no outlines, on dark charcoal blocks a little see-through, as the April 2008 minimap shows; b22's filter only lifted the black blocks to grey (`proto_beta._grey_map`).

### Added (b43)
- **The minimap laid out as in 2008 (Интерфейс 2008)**: measured on the April 2008 frames, the minimap is a quarter bigger and further left (ring at 139, 591 of the HUD's 1280 x 720, 166 across), the current disguise's disc sits beside its ring on the right at its middle height and a little bigger, the second (faded) disc is hidden, and so is the awareness eye under the minimap: the 2008 HUD has neither (`proto_beta.patch_minimap`).

### Added (b42)
- **Alex's jacket with the 2008 print (Интерфейс 2008)**: in the April 2008 build the back of Alex's jacket carries a wide, faded red print from shoulder to shoulder, not the small bright emblem of the release. `proto_beta.patch_alex` paints the emblem out of the jacket's picture (`alex_body_dm` in art/alex/alex.p3d, BC1) and draws a thorny print across the back's yoke in one faded red (its shades on the line from the leather's black, so BC1 holds it cleanly); only the blocks over the yoke are written new, at every mip level, the rest keeps the game's own blocks. Written with the menus' files (`p1/art/alex/alex.p3d.rz`); another override's copy of the model (a mod's) is the source when there is one.

### Added (b41)
- **The minimap's icons drawn new (Интерфейс 2008)**: the events, objectives, bases and hives on the minimap (`hud_minimap_*` in fe_permanent, `proto_beta.MINIMAP_ICONS`) are the pause map's black tags with their signs, in plain red (no film in play) and without the light edge: at 32 pixels a compressed 4 x 4 block cannot hold white, black and red at once. The enemies' dots, the areas and the strike team's sight stay the game's.

### Changed (b40)
- **The pause map's icons as black warning tags (Интерфейс 2008)**: b39's ink plates were rough and the signs sat off centre. Now each is a crisp black plate with a thin light edge and its sign in the mark's colour (red after the film); every sign is moved to the plate's middle and scaled to fit its shape (`proto_beta._centred`, `SIGN_SPAN`). The plates' shapes and signs are b39's.

### Changed (b39)
- **The pause map's icons drawn new (Интерфейс 2008)**: b38 only recoloured them. Each is now drawn in ink (`proto_beta.MAP_ICONS`, `_map_icon`): a plate with a light rim, a rough black ring and a field in the mark's colour (red after the film), a white sign brushed on it. The plate tells the kind (round: an event or a target, square: the military, hexagon: the infected, diamond: missions, protect and the Web of Intrigue), the sign what it is (arrow, star, hooded figure, radio mast, footprint, wing, burst, skull, skull and bones, helmet, biohazard, hive cells, star over chevrons, shield and cross, DNA strand).

### Added (b38)
- **The pause map's icons as red badges (Интерфейс 2008)**: the events, bases, hives and upgrades on the map and in its legend (`protomap__*` in fe_pause, `MAP_BADGES`) keep their white rims and signs, their bodies in the mark's colour, shades stretched so the drawing inside stays (`proto_beta._red_badge`); on the grey map they read as the 2008 HUD's red icons.

### Added (b37)
- **Red corners about the preview pictures (Интерфейс 2008)**: the corner brackets of the Video options' preview (front end and pause) are heavier and in the mark's colour (`proto_beta._red_corner`).
- `patch_pictures` now writes pictures narrower or shorter than a 32 x 32 tile (those brackets are 16 x 16): they sit in a corner of the tile they are stored in (`_decode_stored`).

### Added (b36)
- **[PROTOTYPE] over the front end's screens (Интерфейс 2008)**: the column picture beside the main menu, the options, load, extras and credits carries the game's own logo in white at its top, right of the wire and over the screen's title, as the pause list does (`proto_beta.front_filters`, `_wire_column(original, logo)`).
- The pause list's title is a little narrower (152): its closing bracket sat on the frame's line.

### Added (b35)
- **The pause screens' rows and tabs on the wire bar (Интерфейс 2008)**: the glow under a chosen row or tab (one picture shared by the pause header, objectives, quit and the pause options, `protosave__I1` in fe_pause) is the bar bound in barbed wire, as under the pause list's button (`proto_beta._row_bar`); those rows and tabs keep their white text (`WIRE_ROW` in `patch_selection`).
- **The 2008 emblem behind the pause screens**: GENTEK's hexagons there (`protoblackfade__I9`, fe_permanent, now written as an override too) are the health bar's target emblem in one ink (`_emblem_mark`).

### Fixed (b35)
- **Main menu**: it shows a second, stretched copy of the column picture over the first, so b33 and b34 drew two strands of wire on top of each other; the second picture is cleared.
- The quit screen and the legal screen lost the mod's menu changes: their own patches (quit to the desktop, the bundle menu) were made from the game's movie, not from the one already changed. The quit screen's chosen row was never marked since b30.

### Changed (b34)
- **The front end's barbed wire is drawn for the menus** (Интерфейс 2008): b33 scaled down the health bar's wire, whose barbs are blots of ink at that size (it read as a garland). `proto_beta._wire_strand` draws two thin twisted wires with a knot and four sharp points every so often, in grey.

### Added (b33)
- **The menus' own look, first step (Интерфейс 2008)**: until now only their colours changed.
  - **Pause list**: the GENTEK plate over it is the game's own [PROTOTYPE] in white (the main menu's picture, read from the player's fe_frontend and drawn into fe_pause's plate, `proto_beta.pause_pictures`); the boxes behind the buttons and the faint copy of the bar under them are hidden, the buttons' text is white (grey while the list is not in use) instead of dark gold and black, and the marks down the screen's sides are gone (`_pause_list`).
  - **Front end** (main menu, options, load, difficulty): the column of terminal art beside the menu (a kinked line, numbers, hatching, blocks) is a strand of the health bar's barbed wire, left of the text, and the blocks that flicker beside it are gone (`FRONT_FILTERS`, `FRONT_PICTURES`, written to an fe_frontend override; the prompts' copy of the package is used when there is one, as for the HUD's and now the pause's).

### Changed (b32)
- **The chosen control's text is red in every menu, as the main menu's (Интерфейс 2008)**: b31 turned a chosen row's bar red and left its text white; the rows now read as the main menu's chosen button. `proto_beta.patch_selection` gives the mark colour to the texts only a chosen state shows (also when the state has a bar), to the colours a chosen state's frame gives a text (`textColor = ...`, the options' rows) and to the tint on a text's blurred copy; the bar or haze under the row keeps its colour, grey under the film. Controls without text take the mark on their flat red or white tint (scroll arrows, the Web of Intrigue's chosen node). The pause list's buttons keep their white text on the wire bar.
- The save list (`storage.gfx`) and the loading and start screens are read too: the chosen save's text is red.

### Added (b31)
- **Every menu control's chosen state is red (Интерфейс 2008)**: b30 reached only the standard control; the main menu's buttons (`protoButton`, protocontrols.gfx) and the lists are other sprites, so the chosen item there stayed white. `proto_beta.patch_selection` works on any control, a sprite whose frames are labelled with a chosen state (Highlight beside UnHighlight, onselect, ...): in those frames, and in the characters only they show, the flat red tints (the bars and hazes of a chosen row), the red glows and shadows take the mark colour; a red haze drawn over the text moves under it, so the text stays white on the bar; where the chosen state shows only another text and no picture (the main menu, the standard buttons, the pause tabs), that text takes the mark. Applied to every menu movie of the HUD folder but the HUD itself (no film pass in play).

### Added (b30)
- **The chosen button is red in every menu (Интерфейс 2008)**: the game's standard menu control (the `stdcontrol` class, compiled into each menu movie) shows the chosen button's text with a glow of its text colour, and only once a colour was set. `proto_beta.patch_highlight` makes that glow the mod's mark colour from the start, which the menus' film pass shows as red, in every movie that has the class (main menu, options, save and load, difficulty, quit, extras, credits, the pause screens...). All the HUD folder's menu movies are read for it; those with the class are written to the overrides.

### Added (b29)
- **The game's menus as black and white film (Интерфейс 2008)**: while any of the game's menus is up (main menu, pause and its screens, map, Web of Intrigue, options, loading), the picture's last pass (post_process.frag, `THEORDER_BETA_HUD=1`) makes it black and white with grain and scan lines: the red terminal art and text read white and grey, the game behind the pause grey. What the port draws in magenta comes out red.
- **The pause list's chosen button** lies on a red bar bound in barbed wire, the health bar's (`proto_beta.patch_pause`, protoingamepause.gfx and its picture in fe_pause): the button's glow shows the bar and no longer fades; the gradient behind the list is hidden and the black column behind it is see-through.
- The pause menus' ink filter of b28 (never used by a build) is gone: the film pass does it for every menu.

### Changed (b28)
- **The consume shot is gone** (Бета 2008 › Кинокамера при поглощении): the game's stealth-consume cameras did not fit an ordinary consume (with the claws the camera went up and away), so the option, its script, and the patch of `cm_AddDramaticCamera` are removed. The 2008 chase camera stays.
- **The health bar in critical mass**: the flat colour layers over the bar (damage, critical mass and its flash, the gain) keep to the drawn fill's body; they showed as cream lines along its edges.
- `proto_beta.patch_pictures` takes a rule for another package's pictures, and `menu_rule` turns the pause menus' art (fe_pause) to ink; not used by a build yet (the pause menus' look is being chosen).

### Fixed (b27)
- **The crash on a consume with the consume shot on (b26)**: the dramatic camera was started from the interface's part of the frame, with cameras added by the port's native code, and one of the game's animation jobs then read a broken pointer (`last_run.log`: read fault at 0x263470 in a core::AsyncTask). The shot is now started the way a script of the game would: from a timer of its script manager (`sm_StartTimer`), with the game's own `cm_AddDramaticCamera` and `cm_StartDramaticCamera`, cameras plain (not mirrored) at their own speed, ended after three seconds. One instruction of `cm_AddDramaticCamera` is patched so a camera gets its whole animation instead of an end frame of 0 (patch "Beta 2008 - Dramatic Camera Length", on with the consume shot; without it the chase camera moves in instead). The native camera code is gone.
- **A see-through red band with wire over the disguise icons (b26)**: the scan lines behind the minimap still showed their picture, now the health bar's, through a second set of fill styles in their shape; the scan lines are hidden outright.

### Changed (b26)
- **The health bar drawn as ink, from the April 2008 frames**: the fill is red flesh bound with black barbed wire that crosses itself and sticks out past the bar, the empty bar see-through grey blocks with knots of wire, the emblem a heavy black ring with ticks, a white ring and a black middle, touching the bar's start. Both bands live in one 512 x 256 picture (the scan lines behind the map, gone in this HUD) and repeat along the bar; the game's flat fill and backing, the bracket and the critical mass strip are hidden.
- **The awareness lens is an eye**: an ink disc with an eye, its iris grey, amber when Alex is looked at and red on an alert; the camera shutter and its grille are gone.
- **The consume shot is the game's dramatic camera**: when a consume begins, the port adds up to four of the game's own character cameras (the stealth consumes' and the grapple beatdown's: close, low, moving around Alex; plain or mirrored, in a new order each time) to `engine::camera::DramaticCamera` and starts it on Alex. The cameras are added natively: the script function for it gives each an end frame of 0. If the camera does not start, the chase camera moves in as before. The framer camera of b23 is gone.

### Fixed (b26)
- **The power wheel's smoke ring was missing** (b24): the ring's own new shape was given the cleared picture along with the old one.

### Changed (b25)
- **Infected zones without the game's colour correction (Картинка 2008)**: instead of b24's filter over the picture (which greyed everything, the goo too), the game's own Infected time-of-day layer, the one that tints the sky, the fog and the picture red in infected zones, is not registered (patch "Beta 2008 - No Zone Colour", one byte, on with THEORDER_LOOK=beta2008). The zones keep the city's light; the goo and the hives keep their own red.

### Added (b24)
- **The health bar closer to the April 2008 frames**: thicker (26 units instead of 10, the bar stretched about the emblem's middle; the critical mass marker keeps its shape), the fill red flesh wound tight with dark wire in a rough diamond lattice (a new shape in the fill's sprite, filled with the awareness meter's arc picture redrawn and turned along the bar; the meter stays gone), the empty part a faint light grey with a thin wire and chunky barbs, and the emblem a black disc with a thin light ring, a big black middle and notches on its rim.
- **The 2008 power wheel**: a ring of dark smoke through the powers (the chosen power's ring picture redrawn and placed in the wheel), the powers' icons gold, the chosen one orange on red smoke, no side arcs, and its name over Alex's head.

### Fixed and added (b23)
- **The health bar's wire stays in the bar**: in b22 it ran past the bar's end (it was above the bar's mask, which cuts the bar to the health Alex can have). Now the wire under the fill is in that mask again and a copy of it is in the fill's own sprite, cut with the fill. The thin red lines behind the bar's left end are hidden, as in the 2008 bar.
- **The disguise icons by the minimap** (Alex, soldier, tank, helicopter): a red disc with a rough dark rim and the figure in light red, as in the April 2008 demo.
- **The consume shot uses the game's framer camera**, set up the way the game's own scripts do it (b18's crash came from `viewDefs` keyed by name instead of a list of views, and `ignoreHUDElements` given as a table): beside and in front of Alex at his chest, about 2.4 seconds, then the chase camera again. The chase camera's own move in (b22) stays underneath.

### Added (b22)
- **The 2008 health bar**: red, wound with black barbed wire knotted into rough Xs, the wire running on over the bar's empty part, which is now a faint see-through grey instead of cream; the bracket by the bar is gone. Done in `protohud.gfx` itself (`proto_beta.patch_health`): the strip under the bar repeats the bracket's picture, redrawn as the wire, and is placed over the bar.
- **The consume camera is back (Бета 2008 › Кинокамера при поглощении)**: on a consume the camera swings in close, from the side and lower, for a couple of seconds and eases back, as at 2:01 in the April 2008 demo. It moves only the chase camera's own settings (distance, offset, minimum height); the framer camera that crashed in b18 is no longer called at all.

### Added (b21)
- **The 2008 HUD, closer to the demo**: its pictures drawn again in the 2008 style from the April 2008 frames (`scripts/proto_beta.py`, the player's `fe_ingame.p3d.rz` rewritten at start, the keyboard prompts' copy of it when there is one): the minimap's ring thick, light and thorny (grey, yellow or red with the alert), the N without its badge, no scan lines behind the map and no awareness arc beside it, the map's ground grey under white streets, the alert icon a red disc with a hooded head, and the health bar's emblem a black and white target. The ring's colour now reaches the ring through the HUD's own root as well.
- **2008 camera**: over the right shoulder and from a little higher (the game's `cm_SetCameraAvatarOffset` and `cm_SetCameraMinHeight`), besides farther.

### Fixed (b21)
- **The game crashed when Alex consumed someone with Cinematic consumes on**: the guessed framer camera call is off until its real table is known; the switch does nothing for now.

### Fixed (b20)
- **The 2008 picture leaves the menus alone**: the grade made the game's own menus grey. It now applies in play only (it fades out when a menu or the pause menu opens), and its haze lifts the mid tones while black stays black.

### Fixed (b19)
- **The Beta 2008 switches stay on**: Extras › Mods › Beta 2008 jumped back to Off after a click (the launcher's answer left the four settings out).

### Added (b18)
- **The Beta 2008 mod, first steps** (Extras › Mods › Beta 2008; each part off until switched on, from the April 2008 build GameSpot showed on "On the Spot"):
  - **2008 HUD**: the minimap's ring takes the alert's colour, grey while nobody watches, yellow when Alex is watched, red when his cover is blown (`scripts/proto_beta.py`: the player's `protohud.gfx` rewritten at start, loose or in the archives).
  - **2008 camera**: the camera a little farther from Alex, and farther still at speed (the game's own `cm_SetCameraBaseDist`, from Lua every frame of play: `game/p1/console.cpp`); a vehicle's own distance is left alone.
  - **Cinematic consumes** (experimental): a short framed shot whenever Alex consumes anyone, with the game's framer camera (`cm_CreateFramerCamSequence`), as the final game does only for Web of Intrigue targets. Problems go to the log as `Beta 2008: ...`.
  - **2008 picture**: a flat, grey, slightly cool city with a milky haze (a grade in the final post-process pass, `THEORDER_LOOK=beta2008`).

### Added (b17)
- **The bestiary with pictures**: every enemy has a picture from the game's own tip cards (`p1/art/hud/TUTnnn.p3d.rz`, or the same textures in `p1/*.rcf`; made from the player's files by `scripts/launcher_art.py`), shown as a surveillance still beside its text, and longer notes: where it is found, what it can do, **how to fight it**, and whether it can be consumed, hijacked or sees through a disguise. The bestiary now has the military base and the APC (the scientist and the UAV are gone: neither is an enemy). Pages of the bestiary with their pictures come up among the main menu's tips.
- **A more logical launcher**: the main menu in groups (Play and the game; saves and trophies; the archive, the music and the Laboratory; the profile, the settings and Extras; Quit); Settings go graphics, display, sound, then mouse, keys, gamepad, then the launcher's looks, comfort and behaviour; the menu sounds' volume, quiet hours and the sleep timer moved from Comfort to Sound; Extras start with the game folder; the archive has the bestiary before the abilities; the Laboratory starts with the statistics.

### Fixed (b17)
- **Quieter interface sounds**: the menu sounds play at about half their old level (60 % by default), moving between rows softer still.
- Lists no longer show a row cut in half at their lower edge; the main menu's help text stays readable over the skyline; the profile's lines get a smaller letter instead of an ellipsis; tips skip Web of Intrigue targets without a memory; "Lua scripts" no longer promise 1.2; About the port is first in its section.

### Added (b15)
- **A hundred more in the launcher** (`launcher/native/proto_hundred.inc`; no new mini-games). **Looks**: the Platinum, Toxin, Sepia, Terminal and Custom themes, a custom hue and a saturation, a random theme at each start, how often the logo glitches, a shiver on the pointed main menu item, Manhattan's skyline with its windows behind the main menu, rain, fog, lightning, snow all year, digital rain, a clean right column, no top band, a clock with seconds, 12-hour and with the date, the launcher level by the name. **Sounds**: at start, on quitting, for notices; the sleep timer fades its last minute. **Settings**: Ctrl+Z undoes the last change, R returns a row to its default, changed rows are marked. **Keys**: . the next wallpaper film or picture, U a random unread archive entry, F9 the next theme, F8 a random track. **XP and levels** (from the minutes played, achievements, daily tasks, films, entries and tracks) with a toast for each new level; **three daily tasks** out of ten (read entries, watch a film, play tracks, play 15 minutes, use the palette, pet the biomass, open the Web, write in the journal, star a track, bookmark an entry), 30 XP each. **Statistics**: level and XP, film and music time, the average launcher session, days in a row with the launcher, daily tasks done, the busiest month, the archive's progress by section, the launcher's records (the longest session, the most tracks in a day), the year in review, last week's report on Mondays. **Tools**: a stopwatch with laps (in the top band while it runs), a pomodoro (25 + 5, in the band), reminders in N minutes, the bookmarks to a text file, the whole archive marked read, the starred tracks shuffled, a random unwatched film. **Fun**: Blackwatch's advice of the day, facts about the port, a coin, a die, names for mutants, a party of confetti, feeding the biomass (it sleeps at night, wears a hat in winter and smiles when well fed). **16 more achievements** (levels, daily tasks, the Web, the cinema, the visualiser, themes, secrets, a week of days, an hour of films and of music, feeding, the stopwatch, reminders, the journal) and the list to copy for a friend. **The console**: calc, date, whoami, xp, quests, themes, timer, web, cinema, vis, fortune, coin, dice, rain, matrix and a hidden one.

### Added (b14)
- **The Web** (Archive › Web of Intrigue › The web, W, or Ctrl+K): all the Web of Intrigue's targets as a spider's web around Subject ZEUS, threads with sparks running along them; the read ones redder, the consumed ones (film watched) orange; arrows go to the next target that way, the wheel or +/- zoom, a drag pans, Enter plays the target's film, its card shows its memory (`launcher/native/proto_cool.inc`).
- **The cinema**: every film of the Chronicle and the Web of Intrigue one after another with their subtitles (the first row of both sections, or the Laboratory); the title counts them, Esc leaves.
- **The music visualiser** (Music › Visualiser, V): the playing track's own spectrum (48 bands from its samples), full screen, as mirrored bars, a ring or waves (V / Tab), the logo beating with the bass, N the next track, the arrows seek.
- **A Blackwatch terminal at start**: three seconds of a secure terminal checking the viral signature and loading the player's file before the splash (Settings › Launcher, on by default; any key skips it).

### Added (b13)
- **The launcher, b13: about two hundred ideas** (`launcher/native/proto_more.inc`, `proto_games.inc`; the launcher's own preferences and counters in `more.json` in its preferences folder). A **Laboratory** in the main menu: tools (the command palette Ctrl+K and the search Ctrl+F over the sections, commands, the archive, the tracks, the trophies and the settings; a console on ~ with some twenty commands; system information to read and copy; export of the statistics as JSON and the sessions as CSV, import of a friend's settings; resets), statistics (opens, time in the launcher, every game session recorded: totals, average, shortest and longest, today, this and last week, this and last month, the weekly goal, the day streak and the best one, the favourite day and hour, twelve weeks as a heat map and this week by day, films, tracks, the most played, entries read, bookmarks, pictures, settings changed, days since the game came out and to its anniversary), 37 achievements of the launcher's own (hidden ones too) with progress, dates and titles, an arcade of eight games with records (Tendril, Quarantine, Memory with the mission pictures, Reflexes, Mutation, Gentek Hack, Outbreak, Name That Track), fun (ask Alex, the infected's horoscope, codenames, Blackwatch's report on you with a chaos level, the ability of the day, a challenge for the session, Do Not Press, piano mode, disco), a journal, About with the credits rolling (Space faster, a scene after them). **Settings › Looks**: eight themes (Blacklight red, Blackwatch blue, Gentek green, amber, mutation, ice, monochrome, thermal, or by the time of day) over every colour, brightness, a night mode, the text size 80–150%, titles typed, decoded or at once, the wallpaper (films, pictures or dark; its dimming, how often it changes, parallax), scan lines, film grain, a vignette, a tactical grid, a scanner sweep, spores, tendrils, a cursor trail, click ripples, a heartbeat that quickens on Play, an infection readout, a biomass pet that grows with the hours played (looks at the cursor, has a name, purrs when clicked), random events (a helicopter, a hunter, a Blackwatch scan), holidays (snow, Halloween, the game's birthday on June 9). **Settings › Comfort**: no animations, reduce motion, no flashes, high contrast, ✕ and ○ swapped, the keys pressed shown, the launcher's FPS, the films' subtitles (size, background, colour, position), the menu sounds' volume, quiet when in the background, quiet hours, a sleep timer, a break reminder, a daily limit, a weekly goal. **Launcher**: always on top, opacity, the frame rate (and less in the background), quitting without the question and with a fade, opening where it was closed, the screen saver's delay and style (logo, big clock, a tour of the sections), the time in the launcher in the top band, a streamer mode, Blackwatch intercepts among the tips. Everywhere: 1–9 and first letters on the main menu, Home/End, Page Up/Down, the wheel, the mouse's forward button, R a random section, Ctrl+R a surprise, H hides the interface, a double Esc quits, holding Esc goes to the main menu, breadcrumbs over the panel. The archive: read marks and the count, bookmarks (F) and notes (N), Ctrl+C copies an entry, Bookmarks and Recent sections, watched films marked, films resume where they stopped, F12 during a film. The music: stars (F), play counts, Starred, Most played, History, the track of the week, seeking with [ and ], N next, P pause, the level bars follow the track, shuffle never repeats the last ten. Profile: a title, a side, a birthday (greeted), a file status and a codename. Secrets: words typed on the main menu, ten clicks on the splash's logo, console words. A toast after an update, a backup reminder once a day after a week without one.

### Fixed
- **PROTOTYPE starts without the bundle's game menu** (b16): the PS4 bundle's screen with both games and "press X to continue" no longer comes before PROTOTYPE; the legal screen goes straight on to PROTOTYPE's own start, as choosing it there did (`scripts/proto_menu.py`, made from the player's `protolegalscreen.gfx`; the game files stay untouched). PROTOTYPE 2 starts from the launcher as before.
- **Films and music with archive dumps, for real** (b12): the films found in the archives never reached the window (the lore's answer left them out), so neither the archive nor the wallpaper played them; and a dump with `p1/audio` loose but the music in `audio_play_go.rcf` had no soundtrack: each bank now comes loose or, missing, from the archives.
- **Music and menu sounds with archive dumps** (b11): the sound banks are found in `p1/*.rcf` by their first sound's name and copied into the launcher's cache when a track of theirs is played (`scripts/launcher_audio.py`). A film whose subtitles are not beside it in the archive is matched by its length. `out/launcher/diagnostics.txt` tells what the launcher found in the game folder (the archives' headers and members, the text, the films, the sound banks), to send when something is missing.
- **The launcher with dumps that keep p1 in archives** (b10): the archive's texts, the main menu's tips and the films (the wallpaper's, the Web of Intrigue's and the chapters') were missing with dumps straight from the PS4 package, which keep PROTOTYPE's files in Radical's archives (`p1/*.rcf`: art.rcf, woi_ep12_play_go.rcf, 00woi_ep4_9.rcf ...). The text bible is now found loose, in the front end's (`fe_textbible.p3d.rz`) or in the archives; the subtitle packages by their keys (woiNNN_, woiecN_) and each film beside its package in the archive, played from inside it (`scripts/proto_archive.py`, `launcher/native/video.cpp`); the front end's pictures and the mission pictures come from the archives too. A part that fails no longer empties the whole archive, and an empty archive says why.

### Added
- **File mods for PROTOTYPE** (b8): `scripts/mods.py` lays a mod's `p1` and `p2` folders over the game's files (`mods/<name>/p1/...`), switched in Extras › Mods like the shader mods.
- **The archive in the English launcher**: the game's own texts (subtitles, tips, the archive) come from the player's files; a Russian dump has no English ones (its "english" text slot holds the Russian text), so they stay in the game's language, and the archive says so.
- **The Web of Intrigue's films in the launcher** (b5): Archive › Web of Intrigue plays each target's memory, and Archive › Chronicle each chapter's film, from the game's own files (`p1/movies/woi/*.bik`: Bink 1, which FFmpeg decodes; the story's cutscenes are Bink 2 and stay out), with sound (music and voice) and the subtitles at the times the game shows them (its `engine::FmvSubtitleManager` list, `scripts/launcher_lore.py`). Pause, five seconds back and on, a click on the time line, subtitles on or off (`launcher/native/video.cpp`; built when FFmpeg is there, as for theorder-probe). The launcher opens full screen without a frame by default (Options › Launcher, F11, Alt+Enter). The live wallpaper behind the main menu is these films now (b6), red and soft under scan lines as the game's own menu film, one after another, silent; the pictures where there are no films. The [PROTOTYPE] logo of the splash and the screen saver is alive (b7): its glow breathes, a scan line runs down it and now and then it tears into slices; the red glows fade out to their edges (their rectangles showed) and the screen saver hides the menu entirely.
- **The launcher, b4**: the keyboard's prompts (key caps ENTER, ESC, BACKSPACE, TAB) while the keyboard or the mouse is used, the controller's buttons with a gamepad; the mouse everywhere (a hand over what can be clicked, the right button and the mouse's back button go back, the wheel switches the sections, a click on a bar's cell sets it, a click on the title goes back, on the name opens the profile, on the playing track the music); the top band's clock, a greeting by the time of day (and how long since the last game) and the track playing with its level bars; the main menu's counts (saves, trophies, Web of Intrigue targets, tracks), where you left off, a trophy to aim for today, the game's loading tips and Web of Intrigue memories under the film; the music's playback (one track, repeat, the next of its section, shuffle) and a random track; the profile's rank by hours played (recruit to Zeus), file number, games started, last and longest session; a screen saver after two and a half idle minutes (the logo over the film and the tips); F1 the keys, F12 a picture of the window (Pictures\PROTOTYPE), M mute, - and = the volume, Esc on the main menu to quit; the window comes back where it was; a code from older games.
- **The launcher as PROTOTYPE's own menus** (b3): the native window is laid out as the game's front end at any size, measured on its screens: black with the red film behind it, the frame lines and their orange markers, the left rail with its scale numbers and hatching, the data marks, the title typed out in red with a cursor, the sections in a list ([SELECTED] in orange with its glow), the options panel (orange rows, the selected one on a dark red bar between red arrows, values as text or eleven cells), the load list's rows with grey pictures and scroll marks, the button hints at the bottom (PlayStation or Xbox glyphs, the keys beside them), the «ВНИМАНИЕ» dialog for questions and the [PROTOTYPE] splash with «✕ to continue» (can be turned off). The pictures are the front end's own (the logo, the rail, the glows, the controller: `p1/art/hud/fe_frontend.p3d.rz`, `scripts/launcher_art.py`), the face is Tektur; text is sized to the window, so it is larger. Arrows, Enter, Esc, Q/E/Tab, Backspace, F5 to play, the mouse, and gamepads (while no game runs). `launcher/native/proto.cpp`.
- **The menus' sounds** (launcher): moving plays the game's options tab sound, rows, values, confirming and going back their own (`ui_fe_ht_*`, `ui_fe_main_*` from `p1/audio/boot_strap.p3d`, `scripts/launcher_audio.py`).
- **Music** (launcher, b4: every track plays; b3 missed the ambient ones, whose MP3 header holds one more field): the game's soundtrack from its files (the menus, the pause menu, the Web of Intrigue, the credits, and every mission's ambient, combat, suspense and story music, named after the missions), played in the launcher; any track can be the launcher's music. `theorder-probe --extract-audio` makes WAVs of a bank's tracks when first played (`src/runtime_music.c`); volume and menu sounds under Options › Sound.
- **Profile** (launcher): a name (the game gets it as the user name) and a picture (any PNG, JPEG or BMP, or one of the game's pictures), with the time played and the trophies of both games.
- **Archive: abilities** (launcher): all of Alex's powers, moves, body upgrades, vehicles and weapons from the upgrades menu, with their descriptions and buttons in the player's keys; the Chronicle, the Web of Intrigue and the Bestiary are lists with the selected entry's text below.
- **Trophies, as on the PS4** (both games): the games' own trophy calls are kept now. An unlocked trophy pops up over the game for a few seconds, top left, with its picture, name and grade, the way the console shows it (`gpu/shim/port_overlay.cpp`); unlocking every other trophy brings the platinum. What is unlocked is saved in `user/trophies/<NP comm id>.txt` and handed back to the game at every start, and the game's own trophy list gets the names and pictures (`src/runtime_trophy.c`). The launcher's **Trophies** page (native and web) shows progress, the count of each grade and a card for every trophy, in colour with its date once unlocked. The pictures come from the player's `sce_sys/trophy/trophyNN.trp` (`scripts/trophies.py`, cached in `out/launcher/trophies`). The names, grades and descriptions are encrypted in the game with the console's key, so the port carries them (`data/trophies`, the PS4 lists of PROTOTYPE and PROTOTYPE 2, with Russian translations of its own: the pop-up speaks the game's language); a set the port does not know takes them from shadPS4 (its decrypted copy, or the trophy key in its `config.toml`).
- **Archive** (launcher, PROTOTYPE): a page made from the game's own files. **Chronicle**: the outbreak day by day, a chart of how much of Manhattan is infected, Alex's narration of each chapter (the Web of Intrigue videos' subtitles) and every story mission with its picture, done up to the last save. **Web of Intrigue**: all 132 targets with what their memories show. **Bestiary**: the enemies, with their threat and where they are met (the port's own notes). `scripts/launcher_lore.py`, cached in `out/launcher/lore.json`.
- **A loading screen in the game's style** (launcher): while the game starts, a mission picture drifts under red static behind LOADING and the game's own loading tips, written in the player's keys or buttons; the log sits in a corner.
- **Live wallpaper** (launcher, on by default): the key art gives way to the game's mission pictures now and then, with a glitch, and spores drift up the window.
- **Main menu music** (launcher, on by default): PROTOTYPE's main menu music plays while the launcher is open and fades out when the game starts. It is the game's own track (`p1/audio/front_end_sounds.p3d`: six MP3 channels interleaved in 1 KB blocks), mixed to stereo once by `theorder-probe --menu-music` (`src/runtime_music.c`) into `out/launcher/menu_music.wav`.
- **Gamepad card** (launcher): the connected pad, its name, how it is connected and its battery (`theorder-probe --gamepad` reports power and link now).
- **Wide windows** (launcher): the home page gets a third column (the gamepad, trophies) on wide screens; settings pages keep a readable width.

## 1.1.0 — November 12, 2026 ([notes](docs/releases/v1.1.0.md))

### Added
- **A new launcher** (both games): a Blacklight operations console in a window of its own, drawn natively with SDL3 and Dear ImGui (`launcher/native`, `launcher-ui.exe`; Windows' own Bahnschrift, Segoe UI and Cascadia Mono fonts) and talking to the launcher process over a pipe (`launcher/prototype_native.py`): no browser. Animated: the picture and the colours glide between the games, the name tunes in with a glitch, the cameras drift and cut with static, pages slide in, switches and values move, the start dims the window under its live log. The home page shows the subject's file, the game folder's state, the last save and the launch settings beside a wall of surveillance feeds made of the game's own mission pictures (PROTOTYPE 2: its story pictures). New pages: **Saves** (every slot with its mission picture, number, difficulty and time; backups made and restored in a click), **Mods** (shader mods switched on and off; `THEORDER_SHADER_MODS_DISABLED`), **What's new** (with a check for a newer release on GitHub). Graphics, display, keys and gamepad keep every setting of the old launcher; keys are bound by pressing them. The start shows the live log, the launcher minimises while the game runs and counts the time played. Russian and English. Pictures and names come from the player's game files at runtime (`scripts/launcher_art.py`, cached in `out/launcher`); nothing of the game ships. Without `launcher-ui.exe` (or with `THEORDER_LAUNCHER=web`) the same pages open in a Microsoft Edge app window (`launcher/web`, `launcher/prototype_web.py`); without Edge or Chrome, or with `--classic` / `THEORDER_LAUNCHER=classic`, the old launcher opens.
- **The PC version's save screen** (PROTOTYPE, experimental): saving and loading choose the slot on the game's own save screen, as on PC (`storage.gfx`: the slots with their mission, date and difficulty, and "Create new slot"), instead of the port's list. The PS4 game still has the screen and the code behind it (`engine::StorageManager`'s dialog) but never shows it: `game/p1/save_menu.cpp` fills it with the saves the system dialog was asked to list and puts it up; if it does not come up within a second, the port's list shows as before (`gpu/shim/port_save_menu.cpp`).
- **Xbox button icons** (PROTOTYPE): Button icons on the launcher's CONTROLS page offers Xbox besides keyboard and mouse and PlayStation, and Automatic picks it for a gamepad whose bottom button is A. The game's texts draw the Xbox buttons with the PC version's own button glyphs, still in the PS4 files (`advfont.gfx`), in place of the PS4 ones in its fonts (the A, which the PC font lacks, made from its B); the hints above people and objects show A, B, X, Y in their colours and LB, RB, LT, RT engraved on the game's own pictures; Start shows where the Web of Intrigue's texts mean Options (`scripts/proto_xbox.py`). Made from the player's game files, as the keyboard prompts are.
- **Hide HUD** (PROTOTYPE): **F3** hides the HUD and shows it again: in play the front end (health bar, map, hints) and the 3D HUD (markers) are not drawn; a menu opened over the game shows as always (`game/p1/hud.cpp`). (The game's own Hide HUD switch, which `fe_ToggleHideHUDOption` flips, changes nothing once the HUD is up.)
- **Lua console** (PROTOTYPE): the key under Esc (` on English keyboards, Ё on Russian ones) opens a console over the game. What you type runs in the game's own Lua, the scripting its missions use: an expression shows its value, statements run, `print` writes to the console. `find <text>` lists the game's functions and values whose names hold the text (`find go_Set`, `find weather`); `help`, `clear`; ↑/↓ go through what was typed. Its own texts follow the game's language (Russian too). The game gets no input while it is open (`gpu/shim/port_console.cpp`, `game/p1/console.cpp`).
- **Frame rates above 60** (PROTOTYPE, experimental): Frame rate on the launcher's GAME page and in the game's Display screen offers 90, 120, 144, 165 and 240 FPS besides 30 and 60. The 60 FPS patch flips every vblank, so the vblank and the frame cap follow the chosen rate (`run.py`); while the game's menus are up (the map, the upgrades, the Web of Intrigue, the pause and main menus), whose animation is partly per frame, the rate drops to 60, as the game was made for (VideoOut, `PortPointer::MenusUp`); the HUD's movie is advanced at most 60 times a second (`game/p1/menu_mouse.cpp`). Between 60 and 240 it changes live in the Display screen (`THEORDER_PROTO_LIVE_FPS`: VideoOut's vblank and limit follow the row); 30 still needs a restart. With V-Sync on, at most the screen's refresh rate.

## 1.0.5 — October 27, 2026 ([notes](docs/releases/v1.0.5.md))

### Added
- **The render map** (test builds, `THEORDER_RENDER_MAP=1`): the first step towards a native renderer. Every Pure3D pass marks its part of the game's command buffers, and the log lists a frame's passes in order with their draws, the pixel shaders they use (by the hash shader mods are named after) and which of the game's draw calls made them, with their materials ([docs/RENDERER.md](docs/RENDERER.md)); with `THEORDER_VK_MARKERS=1` they are named scopes in RenderDoc captures.
- **Trainer**, a screen of the game's own pause menu: press **F1** (or hold the DualSense's **touchpad**) in game and the pause menu opens on it; back out of it (or F1 again) and the game goes on.
  - **God mode** (no damage, health kept full), **Infinite critical mass** (health kept at its critical mass top, for devastators), **Evolution points** (+100,000 each time) and **All powers and upgrades** (unlocks every mission's worth of them for the Upgrades screen).
  - The screen is made from the pause Controller screen like the Display screen (`scripts/proto_menu.py`), registered as the developers' pause debug screen (`PROTO_PAUSE_DEBUG`, never opened on the PS4) with the unused promo code screen's file (`protopromocode.gfx`); its rows are the port's page 3 (`gpu/shim/port_game_menu.cpp`, `port_trainer.cpp`); they act as they change, and leaving never asks to save the profile. From the game the port opens the pause menu with the touchpad's right side (Options is the Web of Intrigue). What they do runs as Lua in the game's own scripting (`game/p1/trainer.cpp`: the game's script manager, `loadstring`, the functions its mission scripts use: `go_SetHealth`, `go_SetDamageable`, `db_SetInt`, `UnlockForMission`). The log says what each did (`Trainer:` lines).
- **The mouse in the game's menus, with the PC version's cursor.** In the main menu, the pause menu and every screen under them, the mouse points and clicks: lists, buttons, toggles and sliders react to it as in the PC version, the wheel scrolls, and the right button goes back, as in the PC version (Esc does too, as before). A left click skips the intros and cutscene movies, as on PC. The cursor is the PC version's own red arrow, which the PS4 game still carries; it shows when the mouse moves. In game the mouse looks around as before. **Mouse in menus** on the launcher's CONTROLS page (`menu_mouse` in `theorder.ini`).
  - The PS4 game never gives its Scaleform menus a mouse. `game/p1/menu_mouse.cpp` does, every frame of the menu movie (its `Advance`): a cursor count, the focus, `NotifyMouseState` and wheel events. `scripts/proto_menu.py` turns on the PC cursor in `protomain.gfx`; the port shows and moves it (the movie's `SetVariable`) and reads which screen is on top of the game's screen stack (`GetVariable`): the HUD while playing (the mouse looks around), any other is a menu (it points). (A frame script in protomain asking the port stopped reaching it once the game had been played, so the pause menu and the main menu after quitting had no mouse.) While they are, the window lets go of the mouse (`gpu/shim/port_pointer.cpp`) and maps it onto the game's picture. GFx takes the mouse in the pixels the movie is drawn in (its viewport's rect, the render resolution), not its buffer's (1280x720). The menu buttons' labels (`protocontrols.gfx`) were text boxes two lines tall that covered the next button down, so pointing at one lit up the one above: they now fit their text (AutoSize).
- **The launcher in Russian.** Every page, setting and its explanation, the file checks, the status line and the dialogs (`launcher/prototype_lang.py`). **Launcher language** on the FOLDER page: Automatic (Russian when Windows is in Russian), English or Русский; it switches at once.
- **Discord status:** your Discord profile shows **Playing PROTOTYPE**, whether you are in the menus or playing, the story mission (e.g. *Story: The Wheels of Fate*, in the game's language), the time played and a **Get the PC port** button. Through the Discord app's local connection (no Discord SDK; `src/runtime_discord.c`); without Discord running it waits for it. Mission names come from the game's own text (`scripts/proto_presence.py`), the mission from the game database's `Proto_Save_NextStoryMission` as the pause menu reads it, playing or not from the player's object (`game/p1/options_menu.cpp`). **Discord status** on the launcher's GAME page; `discord`, `discord_app_id` in `theorder.ini`.
- **Quit to the desktop from the game's menus.** The main menu has a **Quit game** button after Extras (it asks first), and the pause menu's **Quit** screen has **Quit to desktop** after Quit to main menu (it warns that unsaved progress is lost). They are the PC version's own, which the PS4 game hides (`_global.PLATFORM == RAD_WIN32`): `scripts/proto_menu.py` shows them (`protomainmenu.gfx`, `protoquit.gfx`, loose files and archives alike), and their `fe_ExitGame` call, which the PS4 game lacks, saves the port's settings and closes the window as its close button does (`game/p1/options_menu.cpp`).
- **DualSense HD haptics** (USB cable): all vibration plays on the controller's haptic motors as waveforms instead of the imitated rumble motors, each with a feel of its own: the whipfist's crack and tug, footfalls while running up a wall, a rough scrape sliding down, landings and ground spikes as a boom that drops in pitch, a wavering swell while consuming or charging a devastator, a crunch on hits, crisp ticks in the menus. The game's own rumble plays on them too.
  - **Sound haptics:** the game's sound is felt as well: its main mix low-passed, keeping only what rises suddenly over the last half second (explosions, impacts, gunfire, tanks), not the music or the city's steady hum. Off, Low, Medium (default) or High.
  - On USB the DualSense is also a 4-channel sound card whose channels 3 and 4 drive the haptic motors (`src/runtime_haptics.c` finds it by name and plays there; the plain rumble is held at 0 meanwhile, since the controller mutes the haptics while it runs). Bluetooth, other controllers, or Windows having the controller's speaker set to stereo (the log says to set it to 4.0 / Quadraphonic): the plain rumble, as before.
  - Settings **HD haptics** and **Sound haptics** in Options > Controller, the launcher's and the port menu's CONTROLLER pages; `haptics`, `haptics_sound` in `theorder.ini`.

### Fixed
- **The shadow maps and the depth pre-pass were drawn twice every frame** (on the PS4 too): the game sends them to the GPU early, mid-frame, and then sent the whole frame again from its start. The frame's last submit now starts where the early one ended: in the open city about 1,870 fewer draws a frame of about 5,100, less work for the GPU thread (`game/p1/frame_submit.cpp`, found with the render map; [docs/RENDERER.md](docs/RENDERER.md)).
- **The mouse could not choose a power on the power wheel** (hold Tab): the wheel selects with the right stick, but the mouse turns PROTOTYPE's camera directly, so it never reached the stick. While the power wheel is held, the mouse now points the right stick (a short move towards a power chooses it, and it stays chosen until you move again or let go).

## 1.0.4 — October 26, 2026 ([notes](docs/releases/v1.0.4.md))

### Added
- **A Display screen in the game's own options**, in the pause menu (a fourth category after Video, Audio and Controller) and in the main menu's Options (a fourth button): **Resolution** (1280×720 to 3840×2160), **Frame rate** (30 or 60 FPS), **Display mode**, **V-Sync**, **Frame counter** and **Apply resolution**.
  - The resolution and the frame rate are patched into the game at start: they apply on the next start, or at once with Apply resolution > **Restart now** (the game starts again; unsaved progress is lost). They are saved in `theorder.ini` (`proto_res`, `proto_fps60`), which `run.py` and the launcher now read: a change in the game shows in the launcher too.
  - **Resolution also sizes the window:** windowed, the window takes the resolution's size (made to fit the screen with its title bar), and exclusive fullscreen switches the display to the closest mode; both follow a change at once. Borderless stays at the desktop's size. (The window was always 1920×1080, so on a 1080p screen windowed looked like borderless and a new resolution showed no difference.)
  - Every change made in the game's Options screens is logged (`Menu: Display > RESOLUTION set to 1600x900`), and the window's mode and size at start (`Window: Windowed, 1600x900`).
  - Display mode and V-Sync moved there from Options > Video, which keeps Brightness, Upscaling, Upscaling quality and Sharpening.
  - The screens are the PC version's Game options screens (`PROTO_PAUSE_GAME`, `PROTO_GAMEOPTION`), which the game still registers but has no movies for: `scripts/proto_menu.py` makes them from the Controller screens' movies, in place of two movies the PS4 game never shows (the developers' `protodebug.gfx` and `protodevmenu.gfx`, which `protomain.gfx` now gives the two screens), and adds the category and the button to the other options screens. Loose files and `p1\*.rcf` archives alike (in archives the movies are found by what they hold).
- DualSense and other gamepads:
  - **Light bar:** the colours the game sets reach a DualSense or DualShock 4, as on the PS4 (`scePadSetLightBar`, `scePadResetLightBar`; they were ignored).
  - **Vibration** runs as long as the game asks, as on the PS4 (it stopped after a second), with a strength setting from off to 200%.
  - **Vibration works with PS4 profiles that have it switched off.** The game's own rumble switch (`Proto_Profile_GamepadRumbleEnabled`, the PS3's Rumble row, hidden on the PS4) can be off in a PS4 profile, and then the game never vibrates. The port keeps it on (`game/p1/rumble.cpp`); the port's Vibration setting decides how strong, off included. The Vibration row of Options > Controller also sets the game's switch, so the profile saves it on.
  - **Action vibration:** the port adds vibration where the game has none (`game/p1/rumble.cpp`, from the start and end of the game's own moves, their `fight::Action` vtables):
    - **Consuming:** a rumble that swells while the tendrils take the victim in and fades when they let go.
    - **Whipfist:** a crack when it lashes out, a tug when it catches, a pull while it drags you, a light snap back.
    - **Wall running:** a thump onto the wall, a step rhythm while you run, a push on wall jumps, a light buzz while sliding down.
    - **Powers and air moves:** devastators build up, ground spikes erupt, air dash, air attacks, the dive's landing, the shield going up and blocking.
    - **Combat:** grabs, throws, hits you land, hits you take, heavy steps; landings from a height, harder the longer the fall (only the player's moves: the action's owner is compared with the player's).
    - **Explosions and impacts:** every camera shake the game asks for (the CameraManager's), as strong as the shake and its distance.
    - Effects run on eight channels that add up (the stronger motor wins), so a wall run's rhythm goes on under a hit. **Action vibration** (Options > Controller, the launcher's and the port menu's CONTROLLER page; `extra_vibration` in `theorder.ini`) turns them off; the game's own vibration stays.
  - **Menu vibration:** a short tap when you press select, back or switch tabs in the game's menus (start screen, main menu, pause menu) and when you scroll the main menu (New game, Continue, Options...), or also when you move between items in every menu. It follows the menus' own sounds (`snd_PlayPatchOverlapped`, through the PlaceLuaCall hand-over). Off, Presses (default) or All.
  - Settings: PROTOTYPE's own **Options > Controller** screen (main menu and pause menu) has **Vibration**, **Light bar**, **Menu vibration** and **Action vibration** after Target toggle, as the game's own rows; also the launcher's new CONTROLLER page and the port menu's new CONTROLLER page (all live); `theorder.ini` keys `vibration`, `light_bar`, `menu_vibration`.
  - `scripts/proto_menu.py` makes the Controller screens too (`protocontrolleroption.gfx`, `protopausecontroller.gfx`). The port's menu rows come in pages (`port_Count(page)`..., game database names `PortSetting<page>_<row>`).

### Fixed
- **Restart now** kept the previous start's resolution: the restarted `run.py` inherited the previous patch list (`THEORDER_PATCHES`), so its old Render Resolution patch stayed (twice in the log), going back to 1920×1080 never worked, and the 60 FPS patch could not be turned off. The resolution and 60 FPS patches now come only from the settings.
- The log no longer says "Frame Rate Patch - 60 FPS is not available" for PROTOTYPE (The Order's engine frame rate setting; PROTOTYPE's 60 FPS patch is its own).

## 1.0.3 — October 26, 2026 ([notes](docs/releases/v1.0.3.md))

### Fixed
- Options > Video showed only Brightness with dumps that keep p1 in archives (`p1\*.rcf`, straight from the PS4 package). `scripts/proto_menu.py` now finds the Video screen's movies in the archives (plain, RZ or zlib-compressed) and writes a patch per archive. An archive the keyboard prompts also patch gets one patch with both, read first.

## 1.0.2 — October 26, 2026 ([notes](docs/releases/v1.0.2.md))

### Added
- The port's settings in PROTOTYPE's own **Options > Video** screen, in the main menu and the pause menu: Upscaling, Upscaling quality, Sharpening, Display mode and V-Sync, as the game's own rows under Brightness (the screen has room for five). They apply at once and are saved to `theorder.ini`.
  - The screen is made from the player's own menu files at start (`scripts/proto_menu.py`) and read in place of the game's: the game folder is not changed. `THEORDER_GAME_MENU=0` keeps the game's own screen.
  - The screen's calls reach the port through the game's own way of calling native code from its menus, `PlaceLuaCall` (`game/p1/options_menu.cpp`, [docs/NATIVE.md](docs/NATIVE.md)).
- File overrides (`THEORDER_FILE_OVERRIDES`) can come from several folders (separated by `;`).

## 1.0.1 — October 25, 2026 ([notes](docs/releases/v1.0.1.md))

### Changed
- The launcher is redesigned from scratch: a Blackwatch terminal look (dossier pages, monospace type, scanlines, warning stripes). Every setting, the controls, the folder check and Prepare / Restore / Clean up are still there.

### Removed
- PROTOTYPE's shadow options: shadow resolution 4096 and shadow distance 2×, 3×, 4× and Whole city (launcher GAME page), and the port menu's Image → SHADOW DISTANCE. They were very experimental and are scrapped.
- Water reflections (screen-space reflections on the river, off by default): the launcher's Graphics switch and the port menu's Image → WATER REFLECTIONS. They looked too poor to offer.
- The launcher's Manhattan Engine button. `manhattan.exe` still starts on its own.

### Added
- The native game layer ([docs/NATIVE.md](docs/NATIVE.md)) replaces parts of the game with C++ written for the port. Each part is installed only where the original code is found unchanged, and `THEORDER_NATIVE=0` turns the layer off.
- The Manhattan Engine ([docs/ENGINE.md](docs/ENGINE.md)) is the start of a PC engine that runs PROTOTYPE from your own copy's data, as the P.T. PC port does. Milestone 0 is the city's data read without the game: `tools/formats` reads PROTOTYPE's Pure3D files and untiles their textures ([docs/formats/pure3d.md](docs/formats/pure3d.md)).
  - The tools can draw the whole of Manhattan and a textured city block, and export cells to OBJ for Blender.
  - Milestone 1: `manhattan.exe` flies through PROTOTYPE's city in its own Vulkan renderer. It shows the low-detail city, with the detailed cells and their textures streamed in around the camera.
  - Milestone 2, the look: the city's own light rig from `manhattan_tod` (the sun, the sky light and two fill lights), the sun's shadows in four cascades, normal maps, the vertex tint the game colours its buildings with, cut-out leaves and fences, blended decals (the hive infection), a sky, haze and tone mapping. Light cones and particles are left out for now. N and B fly to the city's 14 districts; L turns shadows off; [ and ] change the exposure.
  - Parked cars: the cells' parking places (`proto::ParkedCarSpawner`) get the vehicles their district spawns, by the district's weights, from `art/packages/vehicles`. Each car is put together from its skeleton's parts (body, doors, wheels) and painted with a colour from its own palette (`<car>_tod`). Car windows are glass that reflects the sky.
  - Fixed: the low-detail city's traffic strips covered the streets of the detailed cells.
  - On foot (F): walk, sprint at 22 m/s and jump through the city with collision against its buildings, cars and props. Sprinting into a wall runs up it, Alex's way, and over the top. `--walk-test seconds` checks it without a screen.
  - Alex: the game's own model (body, head, hoodie, arms), skeletons and animations, read from `art/alex/alex.p3d.rz` (634 clips). On foot the camera is behind him; he stands, walks, runs, sprints, rises, falls and runs up walls with the game's clips, blended into each other, and vaults cars instead of running up them. V switches to first person; `--anim name` plays one clip.
  - More of Alex's moves, all the game's clips: the jump's take-off, a double jump (Space in the air: a flip), leaning into long jumps, landings by how hard he lands (soft, running on, heavy with a moment's hold, a dive roll when sprinting), stopping from a run or a sprint, and coming over the top of a wall.
  - Charged jump (hold Space on the ground: up to about 20 m), glide (hold Space after the double jump), dash (E, once in the air), and a dive pose when falling fast; the game's clips for each.
- `scripts/game_map.py` writes a map of the game's code to `out/game_map`. The map lists the 11,600 classes with their virtual functions, 73,000 functions with names where possible, and the engine's source files. It also writes a Ghidra symbol list.

## 0.7.0 — October 20, 2026 ([notes](docs/releases/v0.7.0.md))

### Added
- Graphics modding: shader mods and an in-game shader browser. See [docs/SHADER_MODS.md](docs/SHADER_MODS.md).
  - Shader mods are GLSL files in `mods/shaders`, compiled at start, that replace the game's shaders.
  - The browser is the port menu's SHADERS page. It lists the last frame's pixel shaders, with names for the known passes.
  - It can hide a shader to show what it draws, and export it for editing.
  - The release ships glslangValidator and spirv-cross for this.
- PROTOTYPE, **very experimental** (launcher, GAME page, off by default):
  - **Shadow resolution 4096:** the sun's shadow map is 4096 × 4096 instead of 2048 × 2048, for sharper shadows. It uses 64 MB more video memory.
  - **Shadow distance 2×, 3× or 4×:** shadows reach that many times as far, and are softer up close.
  - **Shadow distance Whole city:** near shadows stay as sharp as before. Far ones are meant to reach about 1.5 km (PS4: about 120 m).
- Water reflections on the river: screen-space reflections, experimental and off by default. They are on the launcher's Graphics page and in the port menu.
- Patch files can grow a memory size on top of another patch (`add32` lines) and add to the direct memory pool ("Adds N MB to DMEM").

### Fixed
- PROTOTYPE: black water. The GPU layer dropped the river's reflection cube map, because its image descriptor lacked the array bit the GPU layer expected. The cube map's coordinates were also converted twice.

### Known issues
- The shadow options are very experimental. They have only been tried briefly on one PC. Shadows can break, float or flicker, and Whole city costs frame rate. Set them back to 2048 / PS4 if anything looks wrong.
- Distant buildings may still cast no shadow with Whole city: their far-away models may not be shadow casters.

## 0.6.0 — October 20, 2026 ([notes](docs/releases/v0.6.0.md))

### Added
- PROTOTYPE 2 (experimental): starts from the launcher or the bundle menu (LoadExec) and plays. Fixes needed for it:
  - the PSN toolkit thread's lost start-up signal (black screen);
  - buffers larger than the GPU buffer cache's arenas, now bound up to the arena end (crash after the Activision logo);
  - the GPU layer's draw preparation on worker threads, now off for PROTOTYPE 2, plus stale vertex buffer descriptors read as empty streams (exploding geometry);
  - 101 more system imports (PSN offline, dialogs, RFC 3339 dates and others).
- PROTOTYPE 2 patches in their own file (`patches/Prototype2-Orbis.xml`): render resolution 1280 × 720 to 3840 × 2160 (above 1080p with more video memory) and 60 FPS.
- Launcher redesign:
  - big game tabs across the top, each in its own colours and key art;
  - a GAME page with each game's own resolution, frame rate and fixes;
  - graphics, display and controls shared by both games.
- Mouse look drives PROTOTYPE's on-foot camera directly: no dead zone, curve or turn-speed limit.
- The hang report also runs on its own when a compressed game file stays half-read for a minute.

### Changed
- Semaphores each have their own lock instead of one shared by every thread.

### Known issues
- PROTOTYPE 2:
  - no keyboard and mouse button icons;
  - FSR upscaling does not work;
  - the mouse camera goes through stick emulation;
  - 4K is untested.

## 0.5.3 — October 20, 2026 ([notes](docs/releases/v0.5.3.md))

### Fixed
- Endless loading screens, a black pause menu and soft locks after consuming. The game's "job done" signal lowers a counter and then wakes the waiting thread in a second step. A new job set up in between got the late wake-up, so the file unpacker read an empty result and looped forever. The port now runs each of these signal steps whole (in memory; game files unchanged).

### Added
- The F10 hang report shows the game's call stacks, which thread waits on which semaphore, and the open files with how far each was read.

## 0.5.2 — October 19, 2026 ([notes](docs/releases/v0.5.2.md))

### Fixed
- Picked-up objects (cars, people) were invisible at render resolutions above 1080p instead of half-transparent. The game's video memory pool for its screen images was sized for 1080p, and the blur image for held objects no longer fitted. The 1440p, 1800p and 4K patches now enlarge it: 640, 1000 and 1440 MiB instead of 360 MiB. 1800p and 4K reserve 1 GiB more memory at start.
- Endless loading screens (after cutscenes, loading a save, the pause menu): a fiber could be resumed by another thread before its state was saved.
- File reads into memory the GPU watches could fail or stop short, and the game retried them forever. They now complete through a host buffer.
- Keyboard and mouse button icons now also appear with dumps that keep the game's files in archives (`p1\*.rcf`).
- Reads of the same archive from several threads no longer move each other's file position.

### Added
- The F10 hang report lists the game's fibers and the semaphores threads wait on.
- Frame captures record every draw's render state (developer option).

0.5.1 was prepared but not published; its fixes are in 0.5.2. 0.5.2 was published as a tag only; its notes are part of 0.5.3.

## 0.5.0 — October 19, 2026 ([notes](docs/releases/v0.5.0.md))

### Added
- A PC keyboard and mouse layout made for PROTOTYPE's actions (WASD, mouse camera, Space jump, Shift sprint, mouse buttons attack and special, E grab, Q target, Tab power wheel, F disguise menu, 1–4 powers and disguise, Esc pause, J Web of Intrigue).
- CONTROLS page in the launcher: two keys per action (any key, mouse button or wheel), mouse look, sensitivity, reset.
- Keyboard and mouse button icons in game. The hints and tutorials show your keys instead of the PS4 buttons: Keyboard & mouse, PlayStation, or Automatic (what you played with last).
- F10 writes a hang report to the log.

## 0.4.0 — October 19, 2026 ([notes](docs/releases/v0.4.0.md))

First public release.

- The PS4 game's own code running natively on the PC, with the shadPS4 video core on Vulkan.
- Correct game speed, working saves, consume tendrils, steady frame pacing.
- 60 FPS gameplay (videos and menus keep their speed).
- Render resolution from 720p to 4K (above 1080p experimental).
- FSR 3.1 and FSR 4 anti-aliasing and upscaling, FSR 1, RCAS sharpening, 16× anisotropic filtering.
- An in-game menu (English / Russian) and a launcher with settings, save backups and the log.
