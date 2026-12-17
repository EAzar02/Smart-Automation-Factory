import bpy
import bmesh
import math
from mathutils import Vector

# ---------------- Parameters (meters) ----------------
LENGTH = 10.0        # overall belt length, end to end
WIDTH = 0.6          # belt width
ROLLER_R = 0.15      # end roller radius
BELT_T = 0.01        # belt thickness
TOP_HEIGHT = 0.9     # height of the belt's top surface above the floor
RAIL_OFFSET = 0.03   # gap between belt edge and side rail
LEG_SPACING = 2.5
SEGMENTS = 32        # segments per half circle at the ends

# ---------------- Clean up previous run ----------------
for name in ("ConveyorBelt", "Frame", "Roller_L", "Roller_R", "Motor"):
    obj = bpy.data.objects.get(name)
    if obj:
        bpy.data.objects.remove(obj, do_unlink=True)


def make_material(name, color, metallic=0.0, roughness=0.5):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


belt_mat = make_material("BeltRubber", (0.03, 0.03, 0.03, 1), 0.0, 0.8)
steel_mat = make_material("Steel", (0.6, 0.62, 0.65, 1), 0.9, 0.35)

cx = LENGTH / 2 - ROLLER_R       # x position of roller centers (+/-)
cz = TOP_HEIGHT - ROLLER_R       # z position of roller centers

# ---------------- Belt: closed stadium-shaped loop, extruded across the width ----------------
def profile(radius):
    pts = []
    # right half circle, bottom -> top
    for i in range(SEGMENTS + 1):
        a = -math.pi / 2 + math.pi * i / SEGMENTS
        pts.append((cx + radius * math.cos(a), cz + radius * math.sin(a)))
    # left half circle, top -> bottom
    for i in range(SEGMENTS + 1):
        a = math.pi / 2 + math.pi * i / SEGMENTS
        pts.append((-cx + radius * math.cos(a), cz + radius * math.sin(a)))
    return pts


outer = profile(ROLLER_R)
inner = profile(ROLLER_R - BELT_T)
n = len(outer)

bm = bmesh.new()
rings = {}
for key, pts in (("outer", outer), ("inner", inner)):
    for side, y in (("a", -WIDTH / 2), ("b", WIDTH / 2)):
        rings[(key, side)] = [bm.verts.new((x, y, z)) for x, z in pts]

for i in range(n):
    j = (i + 1) % n
    oa, ob = rings[("outer", "a")], rings[("outer", "b")]
    ia, ib = rings[("inner", "a")], rings[("inner", "b")]
    bm.faces.new((oa[i], oa[j], ob[j], ob[i]))   # outer surface
    bm.faces.new((ia[i], ib[i], ib[j], ia[j]))   # inner surface
    bm.faces.new((oa[i], ia[i], ia[j], oa[j]))   # side edge (y-)
    bm.faces.new((ob[i], ob[j], ib[j], ib[i]))   # side edge (y+)

bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

mesh = bpy.data.meshes.new("ConveyorBeltMesh")
bm.to_mesh(mesh)
bm.free()
belt = bpy.data.objects.new("ConveyorBelt", mesh)
bpy.context.collection.objects.link(belt)
belt.data.materials.append(belt_mat)
for p in belt.data.polygons:
    p.use_smooth = True

# ---------------- Rollers ----------------
roller_len = WIDTH + 2 * RAIL_OFFSET + 0.04
for name, x in (("Roller_L", -cx), ("Roller_R", cx)):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=48, radius=ROLLER_R - BELT_T, depth=roller_len,
        location=(x, 0, cz), rotation=(math.pi / 2, 0, 0))
    r = bpy.context.active_object
    r.name = name
    r.data.materials.append(steel_mat)
    bpy.ops.object.shade_smooth()

# ---------------- Frame (side rails + legs) ----------------
frame_parts = []
rail_y = WIDTH / 2 + RAIL_OFFSET + 0.02
rail_h = 0.12
rail_z = cz - 0.02

for sy in (-1, 1):
    bpy.ops.mesh.primitive_cube_add(location=(0, sy * rail_y, rail_z))
    rail = bpy.context.active_object
    rail.scale = (LENGTH / 2, 0.02, rail_h / 2)
    frame_parts.append(rail)

leg_top = rail_z - rail_h / 2
num_legs = int(round(LENGTH / LEG_SPACING)) + 1
for k in range(num_legs):
    x = -LENGTH / 2 + 0.3 + k * (LENGTH - 0.6) / (num_legs - 1)
    for sy in (-1, 1):
        bpy.ops.mesh.primitive_cube_add(location=(x, sy * rail_y, leg_top / 2))
        leg = bpy.context.active_object
        leg.scale = (0.03, 0.03, leg_top / 2)
        frame_parts.append(leg)

bpy.ops.object.select_all(action="DESELECT")
for part in frame_parts:
    part.select_set(True)
bpy.context.view_layer.objects.active = frame_parts[0]
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
bpy.ops.object.join()
frame = bpy.context.active_object
frame.name = "Frame"
frame.data.materials.append(steel_mat)

# ---------------- Motor (drive unit on the right roller, +Y side) ----------------
motor_mat = make_material("MotorPaint", (0.05, 0.25, 0.65, 1), 0.3, 0.45)
motor_parts = []
rail_outer_y = rail_y + 0.02          # outer face of the side rail


def add_motor_part(kind, location, size, mat, rotate_y_axis=False):
    """kind: 'cyl' (size = (radius, length)) or 'box' (size = (sx, sy, sz) full dimensions)."""
    if kind == "cyl":
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=48, radius=size[0], depth=size[1], location=location,
            rotation=(math.pi / 2, 0, 0) if rotate_y_axis else (0, 0, 0))
    else:
        bpy.ops.mesh.primitive_cube_add(location=location)
        bpy.context.active_object.scale = (size[0] / 2, size[1] / 2, size[2] / 2)
    part = bpy.context.active_object
    part.data.materials.append(mat)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    motor_parts.append(part)
    return part


# Shaft: runs from the roller through the rail into the gearbox
shaft_start = WIDTH / 2
shaft_end = rail_outer_y + 0.14
add_motor_part("cyl", (cx, (shaft_start + shaft_end) / 2, cz),
               (0.02, shaft_end - shaft_start), steel_mat, rotate_y_axis=True)

# Mounting flange on the rail
add_motor_part("box", (cx, rail_outer_y + 0.01, cz), (0.20, 0.02, 0.20), steel_mat)

# Gearbox
gb_depth = 0.12
gb_center = rail_outer_y + 0.02 + gb_depth / 2
add_motor_part("box", (cx, gb_center, cz), (0.16, gb_depth, 0.16), motor_mat)

# Motor body
m_len = 0.26
m_center = rail_outer_y + 0.02 + gb_depth + m_len / 2
add_motor_part("cyl", (cx, m_center, cz), (0.075, m_len), motor_mat, rotate_y_axis=True)

# Cooling fan cover at the back
fan_len = 0.05
fan_center = rail_outer_y + 0.02 + gb_depth + m_len + fan_len / 2
add_motor_part("cyl", (cx, fan_center, cz), (0.065, fan_len), steel_mat, rotate_y_axis=True)

# Terminal box on top of the motor
add_motor_part("box", (cx, m_center, cz + 0.075 + 0.025), (0.08, 0.08, 0.05), motor_mat)

# Support foot under the motor, down to the floor
foot_top = cz - 0.075
add_motor_part("box", (cx, m_center, foot_top / 2), (0.05, 0.05, foot_top), steel_mat)

bpy.ops.object.select_all(action="DESELECT")
for part in motor_parts:
    part.select_set(True)
bpy.context.view_layer.objects.active = motor_parts[0]
bpy.ops.object.join()
motor = bpy.context.active_object
motor.name = "Motor"
for p in motor.data.polygons:
    p.use_smooth = False

# ---------------- Floor reference (optional) ----------------
bpy.ops.object.select_all(action="DESELECT")
belt.select_set(True)
bpy.context.view_layer.objects.active = belt
