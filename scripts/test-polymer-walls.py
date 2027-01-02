#!/usr/bin/env python3
"""Check vertical wall junctions in the production renderer without a map or GPU."""
from pathlib import Path
import subprocess
import tempfile

from qa_build import build_probe, replace_once


CHECK = r"""
int checkWallJunctions()
{
    extern void initWallTestTables();
    initdivtables();
    initWallTestTables();
#ifndef DEBUG_MAIN_ARRAYS
    static sectortype sectors[MAXSECTORS];
    static walltype walls[MAXWALLS];
    sector = sectors;
    wall = walls;
#endif
    // Four triangular sectors around (0,0). Each radial edge has a peer.
    constexpr vec2_t spokes[] = {{64,0}, {0,64}, {-64,0}, {0,-64}};
    numsectors = 4;
    numwalls = 12;
    for (int i = 0; i < 4; ++i)
    {
        int const start = 3*i, next = (i+1)%4;
        sector[i].wallptr = start;
        sector[i].wallnum = 3;
        sector[i].ceilingz = 2048;
        sector[i].floorz = 23552;
        for (int j = 0; j < 3; ++j)
        {
            int const k = start+j;
            wallsect[k] = i;
            wall[k].point2 = start+(j+1)%3;
            wall[k].nextwall = wall[k].nextsector = -1;
            if (j)
            {
                wall[k].x = spokes[j == 1 ? i : next].x;
                wall[k].y = spokes[j == 1 ? i : next].y;
            }
        }
    }
    for (int i = 0; i < 4; ++i)
    {
        int const a = i*3+2, b = (a+1)%12;
        wall[a].nextwall = b;
        wall[b].nextwall = a;
        wall[a].nextsector = wallsect[b];
        wall[b].nextsector = wallsect[a];
    }

    // The All-Seeing Eye, issue #42. Only the left edge has an interior cut.
    sector[0].ceilingz = -12800;
    sector[1].ceilingz = -5120;
    _prvert quad[4] = {};
    quad[1].z = quad[2].z = -64;
    for (int j = 0; j < 4; ++j)
    {
        quad[j].y = j < 2 ? -128 : 800;
        quad[j].u = -quad[j].z / 64;
        quad[j].v = -quad[j].y / 8;
    }
    std::vector<_prvert> mesh;
    polymer_splitwall(0, quad, mesh);
    if (mesh.size() != 9 || mesh[5].y != 320 || mesh[6].y != 320 ||
        mesh[5].v != -40 || mesh[6].u != 0 || mesh[8].y != 800)
        return 10;

    // A one-way mask can extend beyond its own sector. Every participant
    // must use exactly the same heights, in the direction of the edge.
    sector[0].ceilingz = -10240;
    sector[3].ceilingz = -5120;
    std::vector<float> cuts;
    for (int i = 0; i < 4; ++i)
    {
        polymer_wallcuts(i*3, 800, -128, cuts);
        if (cuts != std::vector<float>{640,320})
            return 11;
    }
    mesh.clear();
    polymer_splitwall(0, quad, mesh);
    if (mesh.size() != 18)
        return 12;
    float area2 = 0;
    for (size_t i = 0; i < mesh.size(); i += 3)
    {
        auto const &a = mesh[i], &b = mesh[i+1], &c = mesh[i+2];
        float const twice = (a.z-b.z)*(c.y-a.y) - (a.z-c.z)*(b.y-a.y);
        if (twice <= 0)
            return 13;
        area2 += twice;
    }
    if (area2 != 2 * 64 * 928)
        return 14;
    for (auto const &v : mesh)
        if (v.u != -v.z / 64 || v.v != -v.y / 8)
            return 15;

    // At the other end of the wall, the same sloped ceiling lies 256
    // Build z units below its height at the common corner.
    sector[0].ceilingz = -12800;
    sector[3].ceilingstat = 2;
    sector[3].ceilingheinum = 1024;
    polymer_wallcuts(1, -128, 800, cuts);
    if (cuts != std::vector<float>{304})
        return 19;
    sector[3].ceilingstat = 0;

    // Open the ring. The reverse walk still reaches sector 1. Disconnect it
    // completely and its matching coordinates must no longer contribute.
    sector[3].ceilingz = 2048;
    wall[0].nextwall = wall[11].nextwall = -1;
    wall[0].nextsector = wall[11].nextsector = -1;
    polymer_wallcuts(0, -128, 800, cuts);
    if (cuts != std::vector<float>{320})
        return 16;
    wall[2].nextwall = wall[3].nextwall = -1;
    wall[2].nextsector = wall[3].nextsector = -1;
    mesh.clear();
    polymer_splitwall(0, quad, mesh);
    if (!mesh.empty())
        return 17;
    polymer_wallcuts(0, 0, 0, cuts);
    return cuts.empty() ? 0 : 18;
}
"""


def instrument(name, text, sw):
    if name == "engine":
        return text + "\nvoid initWallTestTables() { initksqrt(); }\n"
    if name == "polymer":
        return text + CHECK
    anchor = "    engineSetupLogging(argc, argv);"
    return replace_once(text, anchor, anchor + "\n    extern int checkWallJunctions();\n    return checkWallJunctions();")


def main():
    with tempfile.TemporaryDirectory(prefix="polymer-walls-") as tmp:
        sources = {n: Path("source/build/src") / (n + ".cpp") for n in ("sdlayer", "engine", "polymer")}
        probe = build_probe(Path(tmp) / "duke", False, sources, instrument, qa=False)
        subprocess.run([probe], cwd=tmp, check=True, timeout=15)
        print("PASS Polymer wall junctions, UVs, winding, slopes, moving heights and disconnected sectors")


if __name__ == "__main__":
    main()
