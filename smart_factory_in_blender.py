# =====================================================================
#  Smart factory - Blender scene and live link to the OpenModelica simulation
#  Run inside Blender (Scripting workspace -> Run Script).
# =====================================================================

import bpy
import bmesh
import json
import math
import socket
import time
from mathutils import Quaternion


# ---------------- Parameters (meters) ----------------
LENGTH = 12.0            # overall belt length, end to end
WIDTH = 0.6              # belt width
ROLLER_R = 0.15          # end roller radius
BELT_T = 0.015           # belt thickness
TOP_HEIGHT = 0.9         # height of the belt's top surface above the floor
RAIL_OFFSET = 0.03       # gap between belt edge and side rail
LEG_SPACING = 2.5
SEGMENTS = 32            # segments per half circle at the ends

# Belt surface pattern (transverse cleat lines, scrolls with the belt)
CLEAT_SIZE = 0.25        # distance between two cleats (m)
CLEAT_FILL = 0.35        # fraction of each cell covered by the cleat (0..1)
BELT_DARK = (0.015, 0.015, 0.017, 1)
BELT_LIGHT = (0.30, 0.30, 0.32, 1)

# Frame
RAIL_T = 0.012                       # sheet thickness of the side rails
RAIL_TOP = TOP_HEIGHT + 0.02         # side rail sits slightly above the belt
RAIL_BOT = TOP_HEIGHT - 0.34         # ... and reaches below the return run
RAIL_H = RAIL_TOP - RAIL_BOT
RAIL_CZ = (RAIL_TOP + RAIL_BOT) / 2

# Signal tower (status lamp)
LAMP_POS = (-(LENGTH / 2 - 0.4), -0.7, 1.5)

# Live link to main.py
LINK_HOST = "127.0.0.1"
LINK_PORT = 5005         # must match config.BLENDER_PORT
POLL_INTERVAL = 0.016    # seconds between ticks (~60 Hz): read data + move the scene
BELT_DIRECTION = 1.0     # +1: towards +X, -1: towards -X
STALE_TIMEOUT = 1.0      # s without simulation-time progress -> belt stops
BELT_REPORT_INTERVAL = 0.5   # s between 'products on belt' reports to main.py (besides changes)
SPEED_DEADBAND = 0.005   # |speed| below this counts as standing still (m/s)
PRODUCT_SIZE = (0.3, 0.3, 0.2)
PRODUCT_Z = TOP_HEIGHT + PRODUCT_SIZE[2] / 2
PICKUP_LIFT = 0.05       # lifted higher than this (m) -> no longer 'on the belt'
START_X = -(LENGTH / 2 - 0.8) * BELT_DIRECTION
END_X = (LENGTH / 2 - 0.8) * BELT_DIRECTION
STATUS_COLORS = {        # keys must match Conveyor_Belt.status_code()
    0: (0.0, 0.8, 0.0, 1),   # green
    1: (1.0, 0.6, 0.0, 1),   # orange
    2: (0, 0.0, 1.0, 1),     # blue
}
DEFAULT_LAMP_COLOR = (1.0, 0.0, 0.0, 1) # red -> error
LAMP_GLOW = 3.0          # emission strength of the status lamp


# ---------------- Clean up previous run ----------------
for name in ("ConveyorBelt", "Frame", "Roller_L", "Roller_R", "Motor",
             "StatusLamp", "Floor", "FloorMarks", "SunLight"):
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


steel_mat = make_material("Steel", (0.72, 0.74, 0.77, 1), 1.0, 0.28)
paint_mat = make_material("FramePaint", (0.07, 0.09, 0.13, 1), 0.2, 0.5)
concrete_mat = make_material("Concrete", (0.32, 0.32, 0.33, 1), 0.0, 0.85)
yellow_mat = make_material("SafetyYellow", (0.9, 0.7, 0.0, 1), 0.0, 0.6)

cx = LENGTH / 2 - ROLLER_R       # x position of roller centers (+/-)
cz = TOP_HEIGHT - ROLLER_R       # z position of roller centers

# rail geometry (y direction)
rail_in = WIDTH / 2 + RAIL_OFFSET        # inner face of the rail web
rail_mid = rail_in + RAIL_T / 2          # centre of the rail web
rail_outer_y = rail_in + RAIL_T          # outer face of the rail web


# ---------------- Mesh helpers ----------------
AXIS_ROT = {"X": (0, math.pi / 2, 0), "Y": (math.pi / 2, 0, 0), "Z": (0, 0, 0)}


def add_box(parts, loc, size, mat):
    """Box with the given full dimensions, centred on loc."""
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    o = bpy.context.active_object
    o.scale = size
    o.data.materials.append(mat)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    parts.append(o)
    return o


def add_cyl(parts, loc, radius, length, mat, axis="Z"):
    """Cylinder whose axis runs along X, Y or Z, centred on loc."""
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=48, radius=radius, depth=length, location=loc,
        rotation=AXIS_ROT[axis])
    o = bpy.context.active_object
    o.data.materials.append(mat)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    parts.append(o)
    return o


def join(parts, name):
    bpy.ops.object.select_all(action="DESELECT")
    for part in parts:
        part.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    obj = bpy.context.active_object
    obj.name = name
    return obj


# ---------------- Belt material: cleat lines driven by UVs ----------------
def make_belt_material(cells_around):
    old = bpy.data.materials.get("BeltRubber")
    if old:
        bpy.data.materials.remove(old)
    mat = bpy.data.materials.new("BeltRubber")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    links = nt.links

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.85
    bsdf.inputs["Metallic"].default_value = 0.0
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.name = "BeltMapping"        # Python finds this node by name
    mapping.inputs["Scale"].default_value = (cells_around, 1.0, 1.0)

    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    fract = nt.nodes.new("ShaderNodeMath")          # position inside one cell
    fract.operation = "FRACT"
    cleat = nt.nodes.new("ShaderNodeMath")          # 1 on the cleat line, else 0
    cleat.operation = "GREATER_THAN"
    cleat.inputs[1].default_value = 1.0 - CLEAT_FILL

    mix = nt.nodes.new("ShaderNodeMixRGB")
    mix.inputs["Color1"].default_value = BELT_DARK
    mix.inputs["Color2"].default_value = BELT_LIGHT

    bump = nt.nodes.new("ShaderNodeBump")           # raised cleats
    bump.inputs["Strength"].default_value = 1.0
    bump.inputs["Distance"].default_value = 0.01

    links.new(coord.outputs["UV"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], sep.inputs["Vector"])
    links.new(sep.outputs["X"], fract.inputs[0])
    links.new(fract.outputs["Value"], cleat.inputs[0])
    links.new(cleat.outputs["Value"], mix.inputs["Fac"])
    links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(cleat.outputs["Value"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


# ---------------- Belt geometry ----------------
def profile(radius):
    """Stadium-shaped loop around the two roller centers (x, z pairs)."""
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


def arc_lengths(pts):
    """Cumulative distance along the profile, and total loop length."""
    s = [0.0]
    for k in range(1, len(pts)):
        s.append(s[-1] + math.dist(pts[k - 1], pts[k]))
    total = s[-1] + math.dist(pts[-1], pts[0])     # closing segment
    return s, total


outer = profile(ROLLER_R)
inner = profile(ROLLER_R - BELT_T)
n = len(outer)

arc, BELT_LENGTH = arc_lengths(outer)              # full loop length (m)
BELT_CELLS = int(round(BELT_LENGTH / CLEAT_SIZE))  # whole number -> seamless repeat
belt_mat = make_belt_material(BELT_CELLS)

bm = bmesh.new()
uv_layer = bm.loops.layers.uv.new("UVMap")

rings = {}
for key, pts in (("outer", outer), ("inner", inner)):
    for side, y in (("a", -WIDTH / 2), ("b", WIDTH / 2)):
        rings[(key, side)] = [bm.verts.new((x, y, z)) for x, z in pts]

oa, ob = rings[("outer", "a")], rings[("outer", "b")]
ia, ib = rings[("inner", "a")], rings[("inner", "b")]


def set_uvs(face, uvs):
    for loop, uv in zip(face.loops, uvs):
        loop[uv_layer].uv = uv


for i in range(n):
    j = (i + 1) % n
    u_i = arc[i] / BELT_LENGTH
    u_j = 1.0 if j == 0 else arc[j] / BELT_LENGTH  # close the seam correctly

    f = bm.faces.new((oa[i], oa[j], ob[j], ob[i]))  # outer surface (driving side)
    set_uvs(f, [(u_i, 0), (u_j, 0), (u_j, 1), (u_i, 1)])

    f = bm.faces.new((ia[i], ib[i], ib[j], ia[j]))  # inner surface
    set_uvs(f, [(u_i, 0), (u_i, 1), (u_j, 1), (u_j, 0)])

    f = bm.faces.new((oa[i], ia[i], ia[j], oa[j]))  # side edge (y-)
    set_uvs(f, [(u_i, 0), (u_i, 0), (u_j, 0), (u_j, 0)])

    f = bm.faces.new((ob[i], ob[j], ib[j], ib[i]))  # side edge (y+)
    set_uvs(f, [(u_i, 1), (u_j, 1), (u_j, 1), (u_i, 1)])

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


# ---------------- Rollers (drive roller + tail roller) ----------------
roller_len = 2 * (rail_in + 0.006)       # ends sit inside the rail webs
for name, x in (("Roller_L", -cx), ("Roller_R", cx)):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=48, radius=ROLLER_R - BELT_T, depth=roller_len,
        location=(x, 0, cz), rotation=(math.pi / 2, 0, 0))
    r = bpy.context.active_object
    r.name = name
    r.data.materials.append(steel_mat)
    bpy.ops.object.shade_smooth()


# ---------------- Frame ----------------
# C-channel side rails, slider bed, cross members, return idlers,
# bearing blocks, legs with braces and foot plates, guide rails, signal tower.
frame_parts = []

num_legs = int(round(LENGTH / LEG_SPACING)) + 1
leg_xs = [-LENGTH / 2 + 0.3 + k * (LENGTH - 0.6) / (num_legs - 1)
          for k in range(num_legs)]
leg_y = rail_outer_y + 0.02              # legs sit under the rail's bottom flange
flange_w = RAIL_T + 0.035

for sy in (-1, 1):
    # rail web + top and bottom flange (opening outwards)
    add_box(frame_parts, (0, sy * rail_mid, RAIL_CZ), (LENGTH, RAIL_T, RAIL_H), steel_mat)
    for fz in (RAIL_TOP - RAIL_T / 2, RAIL_BOT + RAIL_T / 2):
        add_box(frame_parts, (0, sy * (rail_in + flange_w / 2), fz),
                (LENGTH, flange_w, RAIL_T), steel_mat)

    # legs, foot plates
    for x in leg_xs:
        add_box(frame_parts, (x, sy * leg_y, RAIL_BOT / 2), (0.05, 0.05, RAIL_BOT), paint_mat)
        add_box(frame_parts, (x, sy * leg_y, 0.006), (0.13, 0.13, 0.012), steel_mat)

    # longitudinal brace between the legs
    add_box(frame_parts, (0, sy * leg_y, 0.30),
            (leg_xs[-1] - leg_xs[0], 0.03, 0.03), paint_mat)

    # guide rail: posts on the rail + a rod along the belt
    guide_z = TOP_HEIGHT + 0.12
    post_h = guide_z - RAIL_TOP
    for x in leg_xs:
        add_cyl(frame_parts, (x, sy * rail_mid, RAIL_TOP + post_h / 2),
                0.012, post_h, steel_mat, "Z")
    add_cyl(frame_parts, (0, sy * rail_mid, guide_z), 0.01,
            leg_xs[-1] - leg_xs[0] + 0.1, steel_mat, "X")

# cross members: below the slider bed (inside the belt loop) and at floor level
bed_z = TOP_HEIGHT - BELT_T - 0.006
for x in leg_xs:
    add_box(frame_parts, (x, 0, bed_z - 0.015), (0.05, 2 * rail_in, 0.02), paint_mat)
    add_box(frame_parts, (x, 0, 0.30), (0.03, 2 * leg_y, 0.03), paint_mat)

# slider bed under the carrying run
add_box(frame_parts, (0, 0, bed_z), (2 * cx, WIDTH + 0.02, 0.01), paint_mat)

# return idlers under the returning belt
idler_xs = [(a + b) / 2 for a, b in zip(leg_xs[:-1], leg_xs[1:])]
for x in idler_xs:
    add_cyl(frame_parts, (x, 0, TOP_HEIGHT - 2 * ROLLER_R - 0.04),
            0.04, 2 * (rail_in + 0.006), steel_mat, "Y")

# axle stubs + bearing blocks on the outside of the rails
# (the +Y side of the right roller is taken by the motor)
for x in (-cx, cx):
    for sy in (-1, 1):
        if x > 0 and sy > 0:
            continue
        y0, y1 = rail_in, rail_outer_y + 0.06
        add_cyl(frame_parts, (x, sy * (y0 + y1) / 2, cz), 0.02, y1 - y0, steel_mat, "Y")
        add_box(frame_parts, (x, sy * (rail_outer_y + 0.03), cz), (0.09, 0.05, 0.09), paint_mat)

# signal tower: foot plate, pole, cap (the lamp itself is created further below)
lamp_x, lamp_y, lamp_z = LAMP_POS
add_box(frame_parts, (lamp_x, lamp_y, 0.006), (0.14, 0.14, 0.012), steel_mat)
add_cyl(frame_parts, (lamp_x, lamp_y, (lamp_z - 0.07) / 2), 0.015, lamp_z - 0.07, paint_mat, "Z")
add_cyl(frame_parts, (lamp_x, lamp_y, lamp_z + 0.08), 0.052, 0.02, paint_mat, "Z")

frame = join(frame_parts, "Frame")


# ---------------- Motor (drive unit on the right roller, +Y side) ----------------
motor_mat = make_material("MotorPaint", (0.05, 0.25, 0.65, 1), 0.3, 0.45)
motor_parts = []

# Shaft: runs from the roller through the rail into the gearbox
shaft_start = WIDTH / 2
shaft_end = rail_outer_y + 0.14
add_cyl(motor_parts, (cx, (shaft_start + shaft_end) / 2, cz),
        0.02, shaft_end - shaft_start, steel_mat, "Y")

# Mounting flange on the rail
add_box(motor_parts, (cx, rail_outer_y + 0.01, cz), (0.20, 0.02, 0.20), steel_mat)

# Gearbox
gb_depth = 0.12
gb_center = rail_outer_y + 0.02 + gb_depth / 2
add_box(motor_parts, (cx, gb_center, cz), (0.16, gb_depth, 0.16), motor_mat)

# Motor body with cooling ribs
m_len = 0.26
m_start = rail_outer_y + 0.02 + gb_depth
m_center = m_start + m_len / 2
add_cyl(motor_parts, (cx, m_center, cz), 0.075, m_len, motor_mat, "Y")
for k in range(7):
    add_cyl(motor_parts, (cx, m_start + (k + 0.5) * m_len / 7, cz),
            0.083, 0.012, motor_mat, "Y")

# Cooling fan cover at the back
fan_len = 0.05
fan_center = m_start + m_len + fan_len / 2
add_cyl(motor_parts, (cx, fan_center, cz), 0.065, fan_len, steel_mat, "Y")

# Terminal box on top of the motor
add_box(motor_parts, (cx, m_center, cz + 0.075 + 0.025), (0.08, 0.08, 0.05), motor_mat)

# Support foot under the motor, down to the floor
foot_top = cz - 0.075
add_box(motor_parts, (cx, m_center, foot_top / 2), (0.05, 0.05, foot_top), steel_mat)
add_box(motor_parts, (cx, m_center, 0.006), (0.14, 0.14, 0.012), steel_mat)

motor = join(motor_parts, "Motor")
for p in motor.data.polygons:
    p.use_smooth = False


# ---------------- Floor, floor markings, light ----------------
bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0, 0, 0))
floor = bpy.context.active_object
floor.name = "Floor"
floor.scale = (24, 14, 1)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
floor.data.materials.append(concrete_mat)

mark_parts = []
for sy in (-1, 1):
    add_box(mark_parts, (0, sy * 1.3, 0.002), (LENGTH + 2, 0.08, 0.004), yellow_mat)
join(mark_parts, "FloorMarks")

sun_data = bpy.data.lights.get("SunLight") or bpy.data.lights.new("SunLight", "SUN")
sun_data.energy = 3.0
sun = bpy.data.objects.new("SunLight", sun_data)
sun.rotation_euler = (math.radians(50), 0, math.radians(35))
bpy.context.collection.objects.link(sun)

world = bpy.context.scene.world or bpy.data.worlds.new("World")
bpy.context.scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
if bg:
    bg.inputs["Color"].default_value = (0.55, 0.58, 0.62, 1)
    bg.inputs["Strength"].default_value = 0.8

# show the materials in the 3D viewport
screen = getattr(bpy.context, "screen", None)
if screen:
    for area in screen.areas:
        if area.type == "VIEW_3D":
            area.spaces.active.shading.type = "MATERIAL"


# =====================================================================
#  Live link: receives simulation data from main.py (TCP, JSON lines)
# =====================================================================

# ---------------- Status lamp (on top of the signal tower) ----------------
lamp_mat = make_material("StatusLampMat", DEFAULT_LAMP_COLOR, 0.0, 0.3)
lamp_parts = []
add_cyl(lamp_parts, LAMP_POS, 0.05, 0.14, lamp_mat, "Z")
lamp = lamp_parts[0]
lamp.name = "StatusLamp"


class FactoryLink:
    def __init__(self):
        # Non-blocking TCP server
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind((LINK_HOST, LINK_PORT))
        self.server.listen(5)
        self.server.setblocking(False)
        self.client = None
        self.buffer = b""

        # Simulation state
        self.sim_time = None
        self.last_tick = None            # wall-clock time of the previous timer tick
        self.last_msg = None             # wall-clock time of the last state message
        self._count_sent = None          # last product count reported to main.py
        self._count_time = 0.0
        self.speed = 0.0
        self.belt_travel = 0.0           # metres the belt surface has moved (signed)
        self.products = []
        self.product_count = 0

        # Rollers: remember the base orientation
        self.rollers = [bpy.data.objects["Roller_L"], bpy.data.objects["Roller_R"]]
        self.roller_base = []
        for r in self.rollers:
            base = r.rotation_euler.to_quaternion()
            r.rotation_mode = 'QUATERNION'
            r.rotation_quaternion = base
            self.roller_base.append(base)

        # Belt surface pattern (driven by the motor speed)
        self.belt_mapping = bpy.data.materials["BeltRubber"].node_tree.nodes["BeltMapping"]

        # Status lamp and product template
        self.lamp = bpy.data.objects["StatusLamp"]
        self.lamp_mat = self.lamp.active_material
        self.product_mesh = self._make_product_mesh()

    # ---------- helpers ----------
    def _make_cardboard_material(self):
        """Brown cardboard with a strip of packing tape around the middle."""
        old = bpy.data.materials.get("Cardboard")
        if old:
            bpy.data.materials.remove(old)
        mat = bpy.data.materials.new("Cardboard")
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        links = nt.links

        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Roughness"].default_value = 0.7
        links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

        coord = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        sub = nt.nodes.new("ShaderNodeMath")
        sub.operation = "SUBTRACT"
        sub.inputs[1].default_value = 0.5
        absval = nt.nodes.new("ShaderNodeMath")
        absval.operation = "ABSOLUTE"
        tape = nt.nodes.new("ShaderNodeMath")
        tape.operation = "LESS_THAN"
        tape.inputs[1].default_value = 0.07
        mix = nt.nodes.new("ShaderNodeMixRGB")
        mix.inputs["Color1"].default_value = (0.60, 0.42, 0.22, 1)   # cardboard
        mix.inputs["Color2"].default_value = (0.76, 0.64, 0.40, 1)   # tape

        links.new(coord.outputs["Generated"], sep.inputs["Vector"])
        links.new(sep.outputs["Y"], sub.inputs[0])
        links.new(sub.outputs["Value"], absval.inputs[0])
        links.new(absval.outputs["Value"], tape.inputs[0])
        links.new(tape.outputs["Value"], mix.inputs["Fac"])
        links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])
        return mat

    def _make_product_mesh(self):
        """Unit cube with slightly rounded edges (scaled per product)."""
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.03, segments=2,
                        affect='EDGES')
        mesh = bpy.data.meshes.new("ProductMesh")
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(self._make_cardboard_material())
        return mesh

    def spawn_product(self):
        self.product_count += 1
        obj = bpy.data.objects.new(f"Product_{self.product_count:03d}", self.product_mesh)
        obj.scale = PRODUCT_SIZE
        obj.location = (START_X, 0.0, PRODUCT_Z)
        bpy.context.scene.collection.objects.link(obj)
        self.products.append(obj)

    def set_lamp(self, status):
        color = STATUS_COLORS.get(status, DEFAULT_LAMP_COLOR)
        bsdf = self.lamp_mat.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = color
        for name in ("Emission Color", "Emission"):   # name differs between Blender versions
            if name in bsdf.inputs:
                bsdf.inputs[name].default_value = color
                break
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = LAMP_GLOW

    def _alive(self, obj):
        """False if the object was deleted in Blender."""
        try:
            return obj.name in bpy.data.objects
        except ReferenceError:
            return False

    def _on_belt(self, obj):
        """A product counts as on the belt while it lies on the belt surface and is
        not held by something else (parent / constraint, e.g. a robot gripper)."""
        if obj.parent is not None or len(obj.constraints) > 0:
            return False
        x, y, z = obj.location
        return (abs(x) <= LENGTH / 2
                and abs(y) <= WIDTH / 2 + 0.05
                and abs(z - PRODUCT_Z) <= PICKUP_LIFT)

    def _prune_products(self):
        """Forget products that were deleted in Blender. Products that are only lifted
        off the belt (robot arm, manual move, ...) stay tracked, so they can come
        back and be weighed again."""
        self.products = [o for o in self.products if self._alive(o)]

    def remove_oldest_product(self):
        """Removes the product that has been on the belt longest (event from main.py)."""
        if self.products:
            obj = self.products.pop(0)
            bpy.data.objects.remove(obj, do_unlink=True)

    def advance(self, dt):
        """Move belt surface, rollers and products by the distance covered in dt."""
        step = self.speed * BELT_DIRECTION * dt       # metres the belt moved
        self.belt_travel += step

        # 1) Belt surface: scroll the cleat pattern along the loop
        shift = (BELT_CELLS * self.belt_travel / BELT_LENGTH) % 1.0
        self.belt_mapping.inputs["Location"].default_value[0] = shift

        # 2) Rollers: same surface speed as the belt (spin about world Y)
        angle = self.belt_travel / ROLLER_R
        spin = Quaternion((0.0, 1.0, 0.0), angle)
        for roller, base in zip(self.rollers, self.roller_base):
            roller.rotation_quaternion = spin @ base

        # 3) Products ride on the belt
        for obj in list(self.products):
            if not self._on_belt(obj):        # lifted off / held by something else
                continue
            obj.location.x += step
            if (obj.location.x - END_X) * BELT_DIRECTION >= 0:    # reached the end
                bpy.data.objects.remove(obj, do_unlink=True)
                self.products.remove(obj)

    # ---------- message handling ----------
    def handle(self, msg):
        if msg.get("type") == "state":
            # Only store the latest values. Movement is integrated on every timer
            # tick in poll() with wall-clock time, so it stays smooth however
            # irregularly the messages arrive.
            t = msg["t"]
            if t != self.sim_time:        # sim time moved (or restarted) -> sim is alive
                self.last_msg = time.perf_counter()
            self.sim_time = t
            self.speed = msg["speed"]
            self.set_lamp(msg["status"])
        elif msg.get("type") == "event" and msg.get("name") == "product_placed":
            self.spawn_product()
        elif msg.get("type") == "event" and msg.get("name") == "product_removed":
            self.remove_oldest_product()

    def _drop_client(self):
        if self.client is not None:
            try:
                self.client.close()
            except OSError:
                pass
            self.client = None
            self.buffer = b""
            self.speed = 0.0              # simulation gone -> belt stops

    def _read(self):
        try:
            data = self.client.recv(65536)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:
            print("Simulation disconnected.")
            self._drop_client()
            return

        self.buffer += data
        while b"\n" in self.buffer:
            line, self.buffer = self.buffer.split(b"\n", 1)
            if line.strip():
                try:
                    self.handle(json.loads(line.decode("utf-8")))
                except (ValueError, KeyError) as exc:
                    print("Bad message from simulation:", exc)

    def _redraw(self):
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                area.tag_redraw()

    def _report_belt(self, now):
        """Tell main.py how many products are on the belt (on change + heartbeat)."""
        if self.client is None:
            return
        on_belt = sum(1 for o in self.products if self._on_belt(o))
        count = (on_belt, len(self.products))      # (on the belt, still existing)
        if count == self._count_sent and now - self._count_time < BELT_REPORT_INTERVAL:
            return
        data = (json.dumps({"type": "belt", "products": count[0], "tracked": count[1]}) + "\n").encode("utf-8")
        try:
            self.client.send(data)
        except BlockingIOError:
            return                        # socket buffer full -> try again next tick
        except OSError:
            self._drop_client()
            return
        self._count_sent = count
        self._count_time = now

    # ---------- timer callback ----------
    def poll(self):
        try:
            conn, _ = self.server.accept()
            self._drop_client()           # a new connection replaces a stale one
            conn.setblocking(False)
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.client = conn
            self.buffer = b""
            self.sim_time = None
            self.last_msg = None
            self._count_sent = None       # report the product count right away
            print("Simulation connected to Blender.")
        except BlockingIOError:
            pass
        if self.client is not None:
            self._read()

        # Forget products that were picked up / deleted / moved off the belt
        self._prune_products()

        # Move belt, rollers and products by speed * elapsed wall-clock time
        now = time.perf_counter()
        fresh = self.last_msg is not None and now - self.last_msg < STALE_TIMEOUT
        if (self.last_tick is not None and fresh
                and abs(self.speed) > SPEED_DEADBAND):
            self.advance(min(now - self.last_tick, 0.25))
        self.last_tick = now
        self._report_belt(now)
        self._redraw()
        return POLL_INTERVAL              # call again after this many seconds

    def shutdown(self):
        if bpy.app.timers.is_registered(self.poll):
            bpy.app.timers.unregister(self.poll)
        self._drop_client()
        self.server.close()


def start_factory_link():
    # Stop the link from a previous run of this script, if any
    old = bpy.app.driver_namespace.get("factory_link")
    if old is not None:
        old.shutdown()

    # Remove products left over from a previous run
    for obj in list(bpy.data.objects):
        if obj.name.startswith("Product_"):
            bpy.data.objects.remove(obj, do_unlink=True)

    link = FactoryLink()
    bpy.app.driver_namespace["factory_link"] = link
    bpy.app.timers.register(link.poll, first_interval=POLL_INTERVAL)
    print(f"Listening for simulation data on {LINK_HOST}:{LINK_PORT}")


start_factory_link()