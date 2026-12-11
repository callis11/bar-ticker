# Karaoke stand v2: the user's OWN wall shelf (Wall_shelf_6_wide_6.25_deep.stl, untouched) on top, plus a hex PC cubby
# built under it and fused to it as ONE piece. The only change to the top shelf is a cord slot through the slab.
#
#   my frame: x = left/right (shelf width, 152.4), y = out from the wall (0 = wall), z = up (0 = underside of PC cubby)
#   Their file: x = depth, y = up, z = width  ->  mapped to (z, x, y+8) then lifted by SHELF_Z.
#
#   karaoke-stand2.stl        installed orientation (for pictures)
#   karaoke-stand2-PRINT.stl  lying on its back (wall side down), no supports
import manifold3d as m, numpy as np, trimesh, math, sys

SRC = sys.argv[1] if len(sys.argv) > 1 else "/mnt/user-data/uploads/5611fc6c-Wall_shelf_6_wide_6.25_deep.stl"
C, Cy = m.Manifold.cube, m.Manifold.cylinder
def box(x0, y0, z0, x1, y1, z1): return C([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])

PC_W, PC_D, PC_H = 128.0, 128.0, 43.0
T, FL = 4.0, 4.0                 # cubby wall / floor thickness
PLATE = 6.0                      # their back plate thickness
SLAB = 8.0                       # their shelf slab thickness
SHELF_Z = FL + PC_H + 22.0       # underside of their shelf slab: 22 mm of air over the PC for cords
W, D = 152.4, 158.8
MID = W / 2
Y_FR = D - T                     # inside face of the PC cubby front lip
PLUG = 18.0                      # cord room behind the PC (under the chute)
LIP_PC = 8.0
SLOT_W, SLOT_D = 60.0, 26.0
CHUTE_T = 2.5
HEX_R, HEX_WEB = 6.5, 2.6
BXW = PC_W + 3.0 + 2 * T
BX0, BX1 = MID - BXW / 2, MID + BXW / 2

def hex_grid(u0, u1, v0, v1, pointy_v=True, r=HEX_R, web=HEX_WEB):
    s3 = math.sqrt(3)
    if pointy_v:
        du, dv, ru, rv = r * s3 + web, 1.5 * r + web * s3 / 2, r * s3 / 2, r
        pts = []; j = 0; v = v0 + rv
        while v <= v1 - rv + 1e-6:
            u = u0 + ru + (du / 2 if j % 2 else 0)
            while u <= u1 - ru + 1e-6: pts.append((u, v)); u += du
            v += dv; j += 1
    else:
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
def hexz(h, r=HEX_R): return Cy(h, r, r, 6).translate([0, 0, -h / 2])

# ---- their shelf, exactly as they made it
t = trimesh.load(SRC)
v = t.vertices
nv = np.column_stack([v[:, 2], v[:, 0], v[:, 1] + 8.0 + SHELF_Z])          # (x,y,z) -> (width, depth, up)
tf = trimesh.Trimesh(nv, t.faces[:, ::-1] if False else t.faces, process=False)
tf.fix_normals()
top = m.Manifold(m.Mesh(vert_properties=np.array(tf.vertices, dtype=np.float32), tri_verts=np.array(tf.faces, dtype=np.uint32)))
assert abs(top.volume() - abs(t.volume)) < 5, (top.volume(), t.volume)

# ---- the PC cubby (all hex), fused under it
add = []
add.append(box(BX0, PLATE - 0.01, 0, BX1, Y_FR, FL))                                      # floor
for x in (BX0, BX1 - T): add.append(box(x, 0, 0, x + T, D, SHELF_Z + 1))                  # side walls up into the slab
add.append(box(BX0, 0, 0, BX1, PLATE, SHELF_Z + 1))                                       # back plate behind the cubby only
add.append(box(BX0, Y_FR, 0, BX1, D, FL + LIP_PC))                                        # front lip
for x in (BX0 + T, BX1 - T - 12):                                                         # back stops: plug room behind the PC
    add.append(box(x, PLATE, FL - 0.01, x + 12, PLATE + PLUG, FL + 8))
cx0, cx1 = MID - SLOT_W / 2 - CHUTE_T, MID + SLOT_W / 2 + CHUTE_T
cy1 = PLATE + 2 + SLOT_D + CHUTE_T
CHUTE_BOT = FL + PC_H + 3.0
add.append(box(cx0, PLATE - 0.01, CHUTE_BOT, cx1, cy1, SHELF_Z + 1) -
           box(cx0 + CHUTE_T, PLATE - 1, CHUTE_BOT - 1, cx1 - CHUTE_T, cy1 - CHUTE_T, SHELF_Z + 2))   # cord chute
cubby = m.Manifold.batch_boolean(add, m.OpType.Add)

cut = []
for (u, vv) in hex_grid(BX0 + T + 7, BX1 - T - 7, PLATE + 7, Y_FR - 7):                   # floor hexes
    if (u < BX0 + T + 22 or u > BX1 - T - 22) and vv < PLATE + PLUG + 9: continue
    cut.append(hexz(FL * 3).rotate([0, 0, 90]).translate([u, vv, FL / 2]))
for xw in (BX0 + T / 2, BX1 - T / 2):                                                     # side wall hexes
    for (u, vv) in hex_grid(PLATE + 6, Y_FR - 6, FL + 5, SHELF_Z - 5, pointy_v=False):
        cut.append(hexz(T * 3).rotate([0, 0, 90]).rotate([0, 90, 0]).translate([xw, u, vv]))
def ok(u, vv):                                                                            # back plate hexes (not over the chute)
    r = HEX_R + 2.5
    if cx0 - r < u < cx1 + r: return False
    if u < BX0 + T + r or u > BX1 - T - r: return False
    return FL + r < vv < SHELF_Z - r
for (u, vv) in hex_grid(BX0, BX1, 0, SHELF_Z):
    if ok(u, vv): cut.append(hexz(PLATE * 3).rotate([0, 0, 30]).rotate([90, 0, 0]).translate([u, PLATE / 2, vv]))
cut.append(Cy(T * 3, 14, 14, 48).rotate([-90, 0, 0]).translate([MID, Y_FR - 1, FL + LIP_PC + 6]))   # finger notch
cubby = cubby - m.Manifold.batch_boolean(cut, m.OpType.Add)

# ---- the one change to their shelf: a cord slot through the slab, straight above the chute
slot = box(MID - SLOT_W / 2, PLATE + 2, SHELF_Z - 1, MID + SLOT_W / 2, PLATE + 2 + SLOT_D, SHELF_Z + SLAB + 1)
stand = (top - slot) + (cubby - slot)
mesh = stand.to_mesh()
tm = trimesh.Trimesh(vertices=mesh.vert_properties[:, :3], faces=mesh.tri_verts)
tm.export("karaoke-stand2.stl")
pr = tm.copy(); pr.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2, [1, 0, 0]))
pr.apply_translation(-pr.bounds[0]); pr.export("karaoke-stand2-PRINT.stl")
print(f"{tm.extents[0]:.1f} wide x {tm.extents[1]:.1f} deep x {tm.extents[2]:.1f} tall; print footprint {pr.extents[0]:.0f} x {pr.extents[1]:.0f}, "
      f"print height {pr.extents[2]:.0f}; watertight={tm.is_watertight}; bodies={len(tm.split())}; ~{tm.volume/1000*1.24*0.55:.0f} g")
