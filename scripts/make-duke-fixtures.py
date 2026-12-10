#!/usr/bin/env python3
"""Generate a checker texture and a tetrahedron for a Duke E1L1 visual test."""
import struct
import sys
import zlib
from pathlib import Path

output = Path(sys.argv[1])
output.mkdir(parents=True, exist_ok=True)

def chunk(tag, payload):
    return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload))

pixels = bytearray()
for y in range(64):
    pixels.append(0)
    for x in range(64):
        pixels.extend((255, 24, 152) if ((x // 8) ^ (y // 8)) & 1 else (20, 255, 130))
png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 64, 64, 8, 2, 0, 0, 0))
       + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))
(output / "beta-checker.png").write_bytes(png)

# MD3 v15, one frame and one untextured surface. The DEF supplies the skin.
def pack(layout, *items):
    return struct.pack("<" + layout, *items)

verts = [(-24, -20, 4), (24, -20, 4), (0, 26, 4), (0, 0, 66)]
faces = [(2, 1, 0), (0, 1, 3), (1, 2, 3), (2, 0, 3)]
st = [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (1.0, 1.0)]
tris = b"".join(pack("3i", *face) for face in faces)
uvs = b"".join(pack("2f", *uv) for uv in st)
vertices = b"".join(pack("3hH", *(axis * 64 for axis in vert), 0) for vert in verts)
frame = pack("10f16s", -24, -20, 4, 24, 26, 66, 0, 0, 0, 66, b"fixture")
triangle_offset = 108
st_offset = triangle_offset + len(tris)
vertex_offset = st_offset + len(uvs)
surface_end = vertex_offset + len(vertices)
mesh = pack("4s64s10i", b"IDP3", b"tetrahedron", 0, 1, 0, len(verts), len(faces),
            triangle_offset, st_offset, st_offset, vertex_offset, surface_end)
surface_offset = 108 + len(frame)
header = pack("4si64s9i", b"IDP3", 15, b"beta-fixture", 0, 1, 0, 1, 0,
              108, surface_offset, surface_offset, surface_offset + surface_end)
(output / "beta-tetrahedron.md3").write_bytes(header + frame + mesh + tris + uvs + vertices)
(output / "beta-fixture.def").write_text(
    'texture 191 { pal 0 { file "beta-checker.png" } }\n'
    'model "beta-tetrahedron.md3" { scale 0.8 skin { pal 0 file "beta-checker.png" } '
    'frame { name "fixture" tile 1051 } }\n')
