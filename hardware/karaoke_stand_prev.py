# Karaoke stand, ONE piece: hex-pattern cubby for the P7 mini PC (128 x 128 x 43) on the bottom, mic shelf on top
# for the wireless receiver + 2 mics, and a hidden cord channel up the back (between the stand and the wall) with a
# window into each level. Screws to the wall with 4 x #8 x 1-1/2".
#
#   x = left/right, y = out from the wall (0 = wall), z = up (installed).
#   PRINT IT LYING ON ITS BACK (wall side down on the bed): every hex in a vertical-in-print wall points "up" in the
#   print so it bridges itself; no supports. Footprint W x H must fit the K1C bed (220 x 220).
#
#   karaoke-stand.stl   PLA/PETG, 0.20 mm, 4 walls, 20% infill, no supports
import manifold3d as m, numpy as np, trimesh, math, sys

C, Cy = m.Manifold.cube, m.Manifold.cylinder
def box(x0, y0, z0, x1, y1, z1): return C([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])

W = 214.0                       # overall width (bed is 220)
T = 4.0                         # side walls
CH, BP = 0.0, 5.0               # back plate sits flat on the wall
Y_IN = CH + BP                  # inside face of the back plate
PLUG = 32.0                     # plug/cord room behind the PC (under the chute)
DEPTH_IN = 162.0                # inside depth of both levels (same as the approved mic shelf)
Y_FR = Y_IN + DEPTH_IN
FL = 4.0                        # floor / shelf thickness
PC_W, PC_D, PC_H = 128.0, 128.0, 43.0
SHELF_Z = FL + PC_H + 22.0      # underside of the mic shelf (22 mm air + cord room over the PC)
TOP = SHELF_Z + FL + 46.0       # top of the back plate (backsplash behind the receiver)
LIP_PC, LIP_MIC = 8.0, 6.0      # front lips
CHW, RIB = 56.0, 4.0
SLOT_W, SLOT_D = 60.0, 26.0       # cord slot in the mic shelf
MID = W / 2
HEX_R, HEX_WEB = 6.5, 2.6

def hex_grid(u0, u1, v0, v1, pointy_v=True, r=HEX_R, web=HEX_WEB):
    """Centers of a honeycomb fully inside [u0,u1]x[v0,v1]; points of the hexes along v (or u)."""
    s3 = math.sqrt(3)
    if pointy_v:  # rows along u
        du, dv, ru, rv = r * s3 + web, 1.5 * r + web * s3 / 2, r * s3 / 2, r
        pts = []; j = 0; v = v0 + rv
        while v <= v1 - rv + 1e-6:
            u = u0 + ru + (du / 2 if j % 2 else 0)
            while u <= u1 - ru + 1e-6: pts.append((u, v)); u += du
            v += dv; j += 1
    else:         # columns along v
        dv, du, rv, ru = r * s3 + web, 1.5 * r + web * s3 / 2, r * s3 / 2, r
        pts = []; i = 0; u = u0 + ru
        while u <= u1 - ru + 1e-6:
            v = v0 + rv + (dv / 2 if i % 2 else 0)
            while v <= v1 - rv + 1e-6: pts.append((u, v)); v += dv
            u += du; i += 1
    if pts:
        a = np.array(pts)
        cu = (u0 + u1) / 2 - (a[:, 0].min() + a[:, 0].max()) / 2
        cv = (v0 + v1) / 2 - (a[:, 1].min() + a[:, 1].max()) / 2
        pts = [(p[0] + cu, p[1] + cv) for p in pts]
    return pts

def hexz(h, r=HEX_R): return Cy(h, r, r, 6).translate([0, 0, -h / 2])        # axis z, vertex on +x

add = []
BXW = PC_W + 3.0 + 2 * T                                                          # PC cubby outer width
BX0, BX1 = MID - BXW / 2, MID + BXW / 2
add.append(box(BX0, Y_IN - 0.01, 0, BX1, Y_FR, FL))                               # PC floor
add.append(box(0, Y_IN - 0.01, SHELF_Z, W, Y_FR, SHELF_Z + FL))                   # mic shelf
for x in (BX0, BX1 - T): add.append(box(x, 0, 0, x + T, Y_FR + T, SHELF_Z + FL))  # cubby walls, sized to the PC
for x in (0, W - T):                                                              # gussets under the shelf wings
    g = m.Manifold.extrude(m.CrossSection([[(0, 0), (40, 0), (0, -40)]]), T).rotate([90, 0, 90]).translate([x, Y_IN, SHELF_Z])
    add.append(g)
add.append(box(BX0, CH, 0, BX1, Y_IN, SHELF_Z + 1))                               # back plate behind the PC cubby only
add.append(box(0, CH, SHELF_Z - 40, W, Y_IN, TOP))                                # full-width back from the brace line up, 2 screws
add.append(box(BX0, Y_FR, 0, BX1, Y_FR + T, FL + LIP_PC))                         # PC front lip
add.append(box(0, Y_FR, SHELF_Z, W, Y_FR + T, SHELF_Z + FL + LIP_MIC))            # mic front lip
PCX0 = MID - PC_W / 2 - 1.5
for x in (BX0 + T, BX1 - T - 12):                                                  # back stops: keep plug room behind the PC
    add.append(box(x, Y_IN, FL - 0.01, x + 12, Y_IN + PLUG, FL + 8))
SCREWS = [(22.0, TOP - 20.0), (W - 22.0, TOP - 20.0)]   # 2 screws, above the mic shelf
# cord chute: solid sides + front hanging under the cord slot, down to just above the PC, so the cords between the
# PC and the receiver are hidden
CHUTE_T, CHUTE_BOT = 2.5, FL + PC_H + 3.0
cx0, cx1 = MID - SLOT_W / 2 - CHUTE_T, MID + SLOT_W / 2 + CHUTE_T
cy1 = Y_IN + 2 + SLOT_D + CHUTE_T
add.append(box(cx0, Y_IN - 0.01, CHUTE_BOT, cx1, cy1, SHELF_Z + 0.01) - box(cx0 + CHUTE_T, Y_IN - 1, CHUTE_BOT - 1, cx1 - CHUTE_T, cy1 - CHUTE_T, SHELF_Z + 1))
body = m.Manifold.batch_boolean(add, m.OpType.Add)

cut = []
# floor + mic shelf hexes (points along y = up in the print)
for z0 in (0.0, SHELF_Z):
    for (u, v) in (hex_grid(BX0 + T + 7, BX1 - T - 7, Y_IN + 7, Y_FR - 7) if z0 == 0 else hex_grid(T + 7, W - T - 7, Y_IN + 7, Y_FR - 7)):
        if z0 == 0 and (u < BX0 + T + 22 or u > BX1 - T - 22) and v < Y_IN + PLUG + 9:
            continue                                                              # keep the rails solid
        if z0 > 0 and abs(u - MID) < SLOT_W / 2 + 9 and v < Y_IN + SLOT_D + 9:
            continue                                                              # cord slot
        cut.append(hexz(FL * 3).rotate([0, 0, 90]).translate([u, v, z0 + FL / 2]))
# side wall hexes: PC level and mic level (points along y)
for xw in (BX0 + T / 2, BX1 - T / 2):
    for (lo, hi) in ((FL + 5, SHELF_Z - 5),):
        for (u, v) in hex_grid(Y_IN + 6, Y_FR - 6, lo, hi, pointy_v=False):
            cut.append(hexz(T * 3).rotate([0, 0, 90]).rotate([0, 90, 0]).translate([xw, u, v]))
# back plate hexes above the mic shelf and beside the PC, never over the cord channel, ribs or screws
def ok(u, v):
    r = HEX_R + 2.5
    if u < T + r or u > W - T - r: return False
    if v < SHELF_Z and (u < T + 40 + r or u > W - T - 40 - r) and v > SHELF_Z - 40 - r: return False   # gussets
    for x in (BX0, BX1 - T):
        if x - r < u < x + T + r and v < SHELF_Z: return False
    for (sx, sz) in SCREWS:
        if abs(u - sx) < 8 + r and abs(v - sz) < 8 + r: return False
    if cx0 - r < u < cx1 + r and v < SHELF_Z: return False
    if SHELF_Z - r < v < SHELF_Z + FL + r or v < FL + r or v > TOP - r + 1: return False
    return True
for (u, v) in hex_grid(T, W - T, 0, TOP, pointy_v=True):
    if ok(u, v):
        cut.append(hexz(BP * 3).rotate([0, 0, 30]).rotate([90, 0, 0]).translate([u, CH + BP / 2, v]))
# cord slot through the mic shelf, at the back, straight down to the top of the PC
cut.append(box(MID - SLOT_W / 2, Y_IN + 2, SHELF_Z - 1, MID + SLOT_W / 2, Y_IN + 2 + SLOT_D, SHELF_Z + FL + 1))
# screw holes (#8) with counterbore from the front
for (sx, sz) in SCREWS:
    cut.append(Cy(Y_IN + 2, 2.3, 2.3, 32).rotate([-90, 0, 0]).translate([sx, -1, sz]))
    cut.append(Cy(2.51, 4.6, 4.6, 32).rotate([-90, 0, 0]).translate([sx, Y_IN - 2.5, sz]))
# finger notch in the PC lip
cut.append(Cy(T * 3, 14, 14, 48).rotate([-90, 0, 0]).translate([MID, Y_FR - 1, FL + LIP_PC + 6]))

stand = body - m.Manifold.batch_boolean(cut, m.OpType.Add)
mesh = stand.to_mesh()
tm = trimesh.Trimesh(vertices=mesh.vert_properties[:, :3], faces=mesh.tri_verts)
tm.export("karaoke-stand.stl")                                  # installed orientation (for pictures)
pr = tm.copy(); pr.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2, [1, 0, 0]))
pr.apply_translation(-pr.bounds[0]); pr.export("karaoke-stand-PRINT.stl")   # lying on its back, ready to slice
D = Y_FR + T
print(f"{W:.0f} wide x {D:.0f} deep x {TOP:.0f} tall mm; print footprint {pr.extents[0]:.0f} x {pr.extents[1]:.0f}, "
      f"print height {pr.extents[2]:.0f}; watertight={tm.is_watertight}; ~{tm.volume/1000*1.24*0.5:.0f} g")
print(f"PC cubby: {W-2*T:.0f} x {DEPTH_IN:.0f} x {SHELF_Z-FL:.0f} tall inside; mic shelf {W-2*T:.0f} x {DEPTH_IN:.0f}, "
      f"sides {TOP-SHELF_Z-FL:.0f} tall")
