# PROTOTYPE's Pure3D files

PROTOTYPE (PS4, CUSA06545) keeps its world, characters, effects and interface in Pure3D files
(`p1/art/**/*.p3d.rz`). This is what has been worked out by reading them; `tools/formats/pure3d.py`
implements it. Everything is little-endian.

## Containers

- **`.rz`**: `"RZ"`, 6 zero bytes, the unpacked size (u64), then one zlib stream.
- **`.p3d`**: a tree of chunks. Each chunk is:
  - id (u32);
  - data size (u32, including this 12-byte header);
  - total size (u32, including the chunk's children);
  - its data;
  - its children.

  The file is chunk `0xff443350` (`"P3D\xff"`) with only a header.
- **Strings**: one length byte, then that many bytes, zero-padded.

## The city

`art/locations/manhattan/` holds the city:

| File | Contents |
|---|---|
| `manhattan_Cell_<n>.p3d.rz` | The detailed city, streamed in by cell. Many are empty (33 bytes). |
| `manhattan_Cell_<n>_ft.p3d.rz` | Each cell's game objects. |
| `midgeo.p3d.rz` | The whole city, low detail: one mesh per cell, plus the distant surroundings (about 100,000 triangles). |
| `textures.p3d.rz` | Textures shared by the cells. |
| `props.p3d.rz`, `heightMapExterior.p3d.rz` | Props and the height map. |

Positions are in metres, world space, y up. The island is about 2 x 3.7 km.

## Chunks

| Id | Name | Data |
|---|---|---|
| `00010000` | Mesh | name, ...; children MeshStats, PrimGroup x n, BoundingBox, BoundingSphere, RenderStatus, MeshLod |
| `00010020` | PrimGroup | u32 version, shader name, u32 primitive type (0: triangle list), u32 vertex flags, u32 vertex count, u32 index count; children VertexFormat, VertexBuffer, IndexBuffer, BoundingBox, BoundingSphere |
| `00010014` | VertexFormat | u16 1, u16 2, u32 2, u32 buffer size, u32 element bytes (17 per element). Then per element: u32 name hash, u32 packed format (7: 4 x u8, else 0), u32 offset, u16 stride, u16 components, u8 kind. |
| `00010012` | VertexBuffer | u16 1, u16 2, u32 2, u32 size, the vertices |
| `00010013` | IndexBuffer | u16 1, u16 2, u32 0, u32 size, the indices (u16) |
| `00010003` / `00010004` | BoundingBox / BoundingSphere | 2 x float3 / float3 + radius |
| `00011015` | Shader | name (the hash the PrimGroups use), u16 0, u16 1, effect name (e.g. `zCBV2_ao_building_noglass`), u32 parameter count; children ShaderTexture `00011016` (parameter, texture name), ShaderFloat `00011017`, ShaderVector `00011019`, ShaderColour `0001101a`, ShaderInt `00011021`, ShaderTextureSet `00011020`, ShaderStates `0001101c` |
| `00019000` | Texture | name, ...; child Image `00019001`, then ImageData `00019002` and ImageSource `00019003` (the artist's path) |
| `00019002` | ImageData | u32 size, then a **GNF**: `"GNF "`, u32 header size (0xf8), u8 version 2, u8 count 1, ..., then the GPU texture descriptor (T#, 8 words) and, after the header, the texels in the GPU's tiled layout |
| `00023000` | Skeleton | name, joints `00023001` |
| `00123000` | CompositeDrawable | props made of parts, with their placement |
| `00124000` / `00010029` | Locator / MeshTransform | positions and matrices |
| `07020000` | PhysicsObject | ravenphysics shapes and materials (`07016xxx`, `07021xxx`) |
| `07f00000` | GameObject | `name(1):instance`, attributes `07f00001` (`META`, then named values: `VectorAttribute`...) |
| `00017005`..`0001700e` | Flares | light flares (FlareGroup `00017006`) |

### Placed objects (`*_ft` files)

The cells' `_ft` files place the city's objects as GameObjects (`07f00000`). Each chunk holds
the full name (`proto::CloudSpawner(1):Cell_100airconditionerOS001_1`), the short name and the
type. Its GameObjectAttributes child (`07f00001`) holds:

- u32 size;
- `"META"`;
- a position (3 floats, world space);
- a rotation quaternion (4 floats, x y z w);
- what the type keeps.

Cell 100 has these types:

| Type | Count | What it is |
|---|---|---|
| `proto::CloudSpawner` | 1087 | Props. The data names the prop (`airconditionerOS001`, `Collectible004`), then a scale. |
| `proto::ParkedCarSpawner` | 73 | Parked cars. |
| `proto::LightDecalInfo` | 68 | Light decals (a layout of their own). |
| `proto::WebNodeLocator` | 4 | |
| `proto::AmbientExclusionVolume` | 2 | |

A prop is in `props.p3d.rz` under its name, in three chunks:

- a CompositeDrawable (`00123000`);
- a Skeleton (`00023000`), whose joints place the parts;
- meshes `<name>InitialShape` and `<name>DamagedShape`.

`pure3d.py objects <cell>_ft.p3d.rz` lists the placed objects.

### Vertex elements

Names are hashes; consecutive values are consecutive sets.

| Hash | Element | Data |
|---|---|---|
| `2c929929` | position | float4 (xyz, plus a per-vertex value in w) |
| `00364509` / `0a` / `0b` | uv0 / uv1 / uv2 | float2 |
| `c206bce7` | normal | float3 |
| `a4176245` | tangent | float4 |
| `3898fc04` / `05` | colour0 / colour1 | 4 x u8 (packed format 7) |

### Textures (GNF)

Read from the T#:

| Field | Location |
|---|---|
| Data format | word 1, bits 20-25 |
| Width - 1 | word 2, bits 0-13 |
| Height - 1 | word 2, bits 14-27 |
| Tile mode | word 3, bits 20-24 |
| Pitch - 1 | word 4, bits 13-26 |

The city's textures seen so far are all:

- **Format:** BC1 (35) or BC3 (37).
- **Tile mode:** 13 (Thin1DThin). Each 8 x 8 block tile holds its blocks in the order x0 y0 x1 y1 x2 y2, and the tiles go in rows across the pitch.

Other tile modes (2D macro tiling) are still to do.

## The light rig (`manhattan_tod.p3d.rz`)

The time-of-day file is game objects (0x07f00000) like the cells' `_ft` files, but the plain
`GameObject(1):name` ones have named attributes after `META`: a u32 count, then for each a
u32-length name, a u32-length type and the value.

- `transform` (`MatrixAttribute`): u16 1, the position (3 floats) and rotation (quaternion
  x y z w).
- Lights (`engine::LightBehaviour`): 16 bytes after the behaviour's name, the colour (3 floats)
  and the intensity (1.1 for the sun, 0 for the others). The light shines along its local +z.
  - `directional_sun`: towards (0.58, 0.82, -0.03), colour (0.92, 0.91, 0.77) × 1.1.
  - `ambientLight1` (0.29, 0.39, 0.55); `fillLight1`, `fillLight2` from above, blue-grey;
    `shadowLight`, almost straight down.
- Districts (`proto::DistrictBehaviour`, with an `engine::trigger::OBBVolume`): their centre is
  the transform's position; their name and the vehicles they spawn follow.
- `proto::TimeOfDayVarGroup` objects (`default[0]`, `Times Square`, `Infected`...) hold each
  light's keyframes over the day; not read yet.

## Skeletons and composite drawables (vehicles)

- **Skeleton (0x23000):** name, u32, u32 joint count; children SkeletonJoint (0x23001): name,
  u32 parent index, then a 4 × 4 matrix relative to the parent (row vectors: the translation is
  the last row). The first joint is the root.
- **CompositeDrawable (0x123000):** u32 0, name, the skeleton's name, u32 count; children
  (0x123001): two u32 0, the mesh's name, u32 (translucent), u32 joint index.
- A vehicle file has the whole vehicle (named after it), `_crushed`, `_med_lod` and `_low_lod`
  forms, each with its own skeleton.
- `<name>_tod.p3d.rz` is big-endian ("ATEM"): `proto::ShaderPalette` lists the paint colours
  (`color_variation`: r g b and a fourth value).

## Skins and animations (characters)

- **Skin (0x10001):** name, u32, the skeleton's name; PrimGroups whose vertices come in two
  streams (two VertexFormat / VertexBuffer pairs: position, normal, tangent, weights
  `49570cfb` (3 floats), joints `73d5cba7` (4 bytes); then colour and uv) and a matrix palette
  (0x1000d: u32 count, joint indices). Some parts use the older lists instead: PositionList
  0x10005, NormalList 0x10006, UVList 0x10007, ColourList 0x10008, IndexList 0x1000a,
  MatrixList 0x1000b, WeightList 0x1000c, TangentList 0x10028.
- **Animation (0x121000):** u32 0, name, "PTRN", f32 frames, f32 frames per second, u32. Its
  0x121002 child has one 0x121001 per joint (u32 0, the joint's name, u32 index, u32), each with
  channels:
  - header: u32, a four-letter kind ("ROT", "TRAN", "SCL"...), then the keys: u32 count,
    u16 frame times, values;
  - 0x121112: rotations, x y z as s16 / 32767 (w = the positive rest of the unit length);
  - 0x121114: the same in s8 / 127;
  - 0x121119: vectors as three half floats; 0x121104: three floats;
  - 0x121102, 0x121103, 0x121118: one axis (u16) and a base vector before the count; keys
    give one float, two floats or two halves for the other axes.
  - Most animations keep their keys in one zlib block (0x2f00000: u32 0, "ZLIB", u32 size, u32
    packed size, the data); a channel's 0x121120 child then gives its count and offset there,
    with the frame times and the values each padded to 4 bytes.
- Quaternions become row-vector matrices as
  `[1-2(y²+z²), 2(xy+zw), 2(xz-yw); 2(xy-zw), 1-2(x²+z²), 2(yz+xw); 2(xz+yw), 2(yz-xw), 1-2(x²+y²)]`,
  replacing the joint's rest rotation; translations replace its rest position.
- 0x121401 children are foot and hand plant ranges (leg_left, leg_right, arm_left, arm_right).

## The PC game's packages against the PS4's (`scripts/proto_models.py`)

Model mods for PROTOTYPE are made for its PC version. Its packages are the PS4's, chunk for
chunk: meshes, skeletons, materials and animations are the same formats, and where neither side
changed anything the same bytes (four of the six ground spike meshes in a PC mod's `alex.p3d`
are the PS4 file's own). What differs:

- **Textures.** A texture (0x19000: name, u32 14000, width, height, 8, alpha depth, 1, then 1 on
  the PS4 and 0 on the PC, 0, 0) holds one image chunk: 0x19001 on the PS4 (name, u32 1, width,
  height, 8, alpha depth 1 for BC1 else 8, mip levels, 0x1e), 0x19006 on the PC (the same with
  a FourCC last). Either holds 0x19002 (u32 length, then the file: a GNF, or a DDS of DXT1,
  DXT3 or DXT5) and 0x19003 (the source's path). The blocks are the same blocks: a GNF's level
  is the DDS level's rows in the same order (both are stored bottom row first), in whole 32 x 32
  tiles (a smaller level in the corner of one, the rest zero), every level down to 1 x 1.
  BC2 (36) is a GNF format too (one texture of the city has it). A GNF's header after its T#
  differs between mipmapped textures (word 3 `96d.0fac`, the level count - 1 in bits 16-19) and
  single ones (`94d00fac`); its last 200 bytes are whatever the tool left there. The game's 25
  mipmapped textures of Alex and his powers, taken to linear blocks and written again by the
  module, come out as the game's own chunks, byte for byte (`tools/check_models.py`).
- **Skinned vertices as a mod's exporter writes them.** The PS4 game's skins are 56 bytes a
  vertex (position, normal, tangent as four floats, three weights, four joint bytes), and one
  mesh, drawn by `char_spike`, is 40 without the tangent. A layout element is hash, u32 data
  type (0 floats, 7 bytes), u32 offset, u16 stride, u16 count, u8 flag; the game's have every
  field set. The mods' meshes are the 40-byte vertex with the counts and flags zero and the
  joints' type 0. The module writes them as the game's 56: the tangent is the direction of u
  across the vertex's triangles, made square to the normal; its fourth float is -1 where the
  bitangent (the direction of v) lies on the side of normal x tangent and +1 where it does
  not, and -1 where no triangle gives a direction. The game's own meshes, their tangents
  taken out and put back this way, are the game's bytes but for the tangents, which have the
  game's sign for all but the vertices on a seam of mirrored halves and its direction within
  26 degrees for most.
- **Numbers' last steps.** The same animation differs between the platforms by one step in a
  few per cent of its 16-bit keys, and here and there by a channel stored as another kind; the
  same mesh by the low byte of a few floats. So "the mod changed it" is told by a texture's
  picture (small copies compared), a mesh's bytes and an animation's length, never by an
  animation's bytes.
- **Other content.** `startup_effects.p3d` is not the same package on the two: the PS4's has
  more, its particles' sheet is laid out differently and its decals are redrawn.

A mod's package is therefore never used whole: the game's own stays the base and takes the
mod's repainted textures, its materials, its changed meshes and an animation of another length
(which, when the mod only put another animation under its name, is the game's own copy of that
one, renamed).

## Tools

```
python tools/check_models.py <game dir> [<mods dir> ...]             # proto_models against the game's own data
python tools/formats/pure3d.py tree manhattan_Cell_100.p3d.rz        # the chunk tree
python tools/formats/pure3d.py meshes manhattan_Cell_100.p3d.rz      # meshes and vertex layouts
python tools/formats/render_preview.py city.png midgeo.p3d.rz        # quick shaded picture
python tools/formats/render_textured.py cell.png manhattan_Cell_100.p3d.rz textures.p3d.rz
python tools/formats/export_obj.py out manhattan_Cell_100.p3d.rz textures.p3d.rz  # OBJ + PNG for Blender
```

What these make comes from your own copy of the game. Keep it to yourself: none of it belongs in
the repository or a release.

