# Karaoke PC shelf: hex-pattern holder for the WOWOE/"Wo-we" P7 mini PC (128 x 128 x 43 mm), screwed to the wall
# right under the mic bracket. A hidden cord channel runs up the back (between the shelf and the wall) so the PC's
# cords go back through a window, up the channel and out the top to the mic receiver, then across.
#
#   x = left/right, y = out from the wall (0 = wall), z = up.  Prints in this same orientation, base on the bed,
#   no supports (every hex in a vertical wall is point-up, so it bridges itself).
#
#   karaoke-pc-shelf.stl   print 1   (PLA or PETG, 0.20 mm, 4 walls, 20% infill)
#   Screws: 4 x #8 x 1-1/2" wood screws (or pan heads into anchors).
import manifold3d as m, numpy as np, trimesh, math, sys

C, Cy = m.Manifold.cube, m.Manifold.cylinder
def box(x0, y0, z0, x1, y1, z1): return C([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])

PC_W, PC_D, PC_H = 128.0, 128.0, 43.0
GAP = 1.5                       # clearance per side
T = 3.0                         # side / front wall thickness
BASE = 4.0                      # floor thickness
CH = 16.0                       # cord channel depth (wall to back plate)
BP = 4.0                        # back plate thickness
HB = float(sys.argv[1]) if len(sys.argv) > 1 else 140.0   # back plate height (floor bottom to top of channel)
WING = 18.0                     # screw wings each side
SIDE_H, FRONT_H = 24.0, 10.0    # wall heights above the floor
CHW = 56.0                      # channel inside width
RIB = 4.0
HEX_R, HEX_WEB = 6.5, 2.6       # hex hole circumradius, web between holes

IN_W = PC_W + 2 * GAP
SW = IN_W + 2 * T               # shelf outer width
W = SW + 2 * WING               # back plate width
X0 = WING                       # shelf left edge
Y_BP = CH                       # back plate front... back face of plate
Y_IN = CH + BP                  # inside back of the PC pocket
Y_FR = Y_IN + PC_D + 2 * GAP    # inside front
D = Y_FR + T
MID = W / 2

def hex_prism(h, r=HEX_R):      # along z, vertex on +x
    return Cy(h, r, r, 6).translate([0, 0, -h / 2])

def hex_grid(u0, u1, v0, v1, r=HEX_R, web=HEX_WEB, pointy_v=True):
    """Centers of a honeycomb that fits fully inside [u0,u1]x[v0,v1]. pointy_v: point-up along v."""
    pts = []
    if pointy_v:                 # rows along u, hex width across flats = r*sqrt3
        du = r * math.sqrt(3) + web; dv = 1.5 * r + web * math.sqrt(3) / 2
        ru, rv = r * math.sqrt(3) / 2, r
    else:
        dv = r * math.sqrt(3) + web; du = 1.5 * r + web * math.sqrt(3) / 2
        ru, rv = r, r * math.sqrt(3) / 2
    j = 0; v = v0 + rv
    while v <= v1 - rv + 1e-6:
        off = (du / 2 if (j % 2) else 0) if pointy_v else 0
        u = u0 + ru + off
        while u <= u1 - ru + 1e-6:
            pts.append((u, v)); u += du
        v += dv; j += 1
    if not pointy_v:             # column offset version
        pts = []; i = 0; u = u0 + ru
        while u <= u1 - ru + 1e-6:
            v = v0 + rv + (dv / 2 if i % 2 else 0)
            while v <= v1 - rv + 1e-6:
                pts.append((u, v)); v += dv
            u += du; i += 1
    # center the pattern
    if pts:
        a = np.array(pts); cu = (u0 + u1) / 2 - (a[:, 0].min() + a[:, 0].max()) / 2
        cv = (v0 + v1) / 2 - (a[:, 1].min() + a[:, 1].max()) / 2
        pts = [(p[0] + cu, p[1] + cv) for p in pts]
    return pts

parts = []
# floor
parts.append(box(X0, Y_IN - 0.01, 0, X0 + SW, D, BASE))
# side walls and front lip
parts.append(box(X0, Y_IN, 0, X0 + T, D, BASE + SIDE_H))
parts.append(box(X0 + SW - T, Y_IN, 0, X0 + SW, D, BASE + SIDE_H))
parts.append(box(X0, Y_FR, 0, X0 + SW, D, BASE + FRONT_H))
# back plate
parts.append(box(0, Y_BP, 0, W, Y_IN, HB))
# channel ribs (wall side of the back plate), plus edge ribs on the wings
for x in (MID - CHW / 2 - RIB, MID + CHW / 2, 0, W - RIB):
    parts.append(box(x, 0, 0, x + RIB, Y_BP + 0.01, HB))
# screw pads on the wings
SCREWS = [(WING / 2, 16.0), (W - WING / 2, 16.0), (WING / 2, HB - 16.0), (W - WING / 2, HB - 16.0)]
for (sx, sz) in SCREWS:
    parts.append(box(sx - 9, 0, sz - 10, sx + 9, Y_BP + 0.01, sz + 10))
# rounded top on the side walls where they meet the back (small gusset so the shelf can't sag)
for x in (X0, X0 + SW - T):
    g = m.Manifold.extrude(m.CrossSection([[(0, 0), (30, 0), (0, 30)]]), T)   # in (y,z) then rotate
    g = g.rotate([90, 0, 90]).translate([x, Y_IN, BASE + SIDE_H])
    parts.append(g)
body = m.Manifold.batch_boolean(parts, m.OpType.Add)

cuts = []
# hexes in the floor (axis z)
for (u, v) in hex_grid(X0 + T + 6, X0 + SW - T - 6, Y_IN + 6, Y_FR - 6, pointy_v=False):
    cuts.append(hex_prism(BASE * 3).translate([u, v, BASE / 2]))
# hexes in the side walls (axis x, point up)
for xw in (X0 + T / 2, X0 + SW - T / 2):
    for (u, v) in hex_grid(Y_IN + 8, Y_FR - 6, BASE + 4, BASE + SIDE_H - 4):
        cuts.append(hex_prism(T * 3).rotate([0, 90, 0]).translate([xw, u, v]))
# hexes in the back plate (axis y, point up), skipping ribs, screw pads and the cord window
win = (MID - CHW / 2 + 3, MID + CHW / 2 - 3, BASE + 3, BASE + 34)
def clear(u, v):
    r = HEX_R + 2.5
    if MID - CHW / 2 - RIB - r < u < MID + CHW / 2 + RIB + r: return False   # keep the channel solid: cords stay hidden
    if u < RIB + r or u > W - RIB - r: return False
    for (sx, sz) in SCREWS:
        if abs(u - sx) < 9 + r and abs(v - sz) < 10 + r: return False
    if win[0] - r < u < win[1] + r and v < win[3] + r: return False
    if X0 - r < u < X0 + SW + r and v < BASE + SIDE_H + 30 + r: return False   # behind the side walls/gussets
    return True
for (u, v) in hex_grid(RIB, W - RIB, 4, HB - 4):
    if clear(u, v):
        cuts.append(hex_prism(BP * 3).rotate([0, 0, 30]).rotate([90, 0, 0]).translate([u, Y_BP + BP / 2, v]))
# cord window from the PC pocket into the channel (flat bridge top, 50 mm, fine on a K1C)
cuts.append(box(win[0], Y_BP - 1, win[2], win[1], Y_IN + 1, win[3]))
# screw holes (#8: 4.6 mm) with a 9 mm counterbore 3 mm deep from the front
for (sx, sz) in SCREWS:
    cuts.append(Cy(Y_IN + 2, 2.3, 2.3, 32).rotate([-90, 0, 0]).translate([sx, -1, sz]))
    cuts.append(Cy(3.01, 4.6, 4.6, 32).rotate([-90, 0, 0]).translate([sx, Y_IN - 3, sz]))
# finger notch in the front lip to slide the PC out
cuts.append(Cy(T * 3, 14, 14, 48).rotate([-90, 0, 0]).translate([MID, Y_FR - 1, BASE + FRONT_H + 6]))

shelf = body - m.Manifold.batch_boolean(cuts, m.OpType.Add)
mesh = shelf.to_mesh()
tm = trimesh.Trimesh(vertices=mesh.vert_properties[:, :3], faces=mesh.tri_verts)
tm.export("karaoke-pc-shelf.stl")
print(f"karaoke-pc-shelf.stl  {W:.0f} wide x {D:.0f} deep x {HB:.0f} tall mm, watertight={tm.is_watertight}, "
      f"volume={tm.volume/1000:.0f} cm3 (~{tm.volume/1000*1.24*0.45:.0f} g PLA at 20% infill-ish)")
