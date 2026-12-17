# =====================================================================
#  Smart factory - Blender scene and live link to the OpenModelica simulation
#  Run inside Blender (Scripting workspace -> Run Script).
# =====================================================================

import bpy
import bmesh
import json
import math
import socket
from mathutils import Quaternion


# ---------------- Parameters (meters) ----------------
LENGTH = 10.0            # overall belt length, end to end
WIDTH = 0.6              # belt width
ROLLER_R = 0.15          # end roller radius
BELT_T = 0.01            # belt thickness
TOP_HEIGHT = 0.9         # height of the belt's top surface above the floor
RAIL_OFFSET = 0.03       # gap between belt edge and side rail
LEG_SPACING = 2.5
SEGMENTS = 32            # segments per half circle at the ends

# Belt surface pattern
CLEAT_SIZE = 0.1         # size of one pattern square (m)
BELT_DARK = (0.03, 0.03, 0.03, 1)
BELT_LIGHT = (0.12, 0.12, 0.12, 1)

# Live link to main.py
LINK_HOST = "127.0.0.1"
LINK_PORT = 5005         # must match config.BLENDER_PORT
POLL_INTERVAL = 0.02     # seconds between checks for new data
BELT_DIRECTION = 1.0     # +1: towards +X, -1: towards -X
PRODUCT_SIZE = (0.3, 0.3, 0.2)
PRODUCT_Z = TOP_HEIGHT + PRODUCT_SIZE[2] / 2
START_X = -(LENGTH / 2 - 0.8) * BELT_DIRECTION
END_X = (LENGTH / 2 - 0.8) * BELT_DIRECTION
STATUS_COLORS = {        # keys must match Conveyor_Belt.status_code()
    0: (0.0, 0.8, 0.0, 1),   # green
    1: (1.0, 0.6, 0.0, 1),   # orange
    2: (1.0, 0.0, 0.0, 1),   # red
}
DEFAULT_LAMP_COLOR = (0.3, 0.3, 0.3, 1)


# ---------------- Clean up previous run ----------------
for name in ("ConveyorBelt", "Frame", "Roller_L", "Roller_R", "Motor", "StatusLamp"):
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


steel_mat = make_material("Steel", (0.6, 0.62, 0.65, 1), 0.9, 0.35)

cx = LENGTH / 2 - ROLLER_R       # x position of roller centers (+/-)
cz = TOP_HEIGHT - ROLLER_R       # z position of roller centers


# ---------------- Belt material: cleat pattern driven by UVs ----------------
def make_belt_material(cells_around, cells_across):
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
    bsdf.inputs["Roughness"].default_value = 0.8
    bsdf.inputs["Metallic"].default_value = 0.0
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.name = "BeltMapping"        # Python finds this node by name
    mapping.inputs["Scale"].default_value = (cells_around, cells_across, 1.0)

    checker = nt.nodes.new("ShaderNodeTexChecker")
    checker.inputs["Color1"].default_value = BELT_DARK
    checker.inputs["Color2"].default_value = BELT_LIGHT
    checker.inputs["Scale"].default_value = 1.0

    links.new(coord.outputs["UV"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], checker.inputs["Vector"])
    links.new(checker.outputs["Color"], bsdf.inputs["Base Color"])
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
BELT_CELLS = int(round(BELT_LENGTH / CLEAT_SIZE))
if BELT_CELLS % 2:
    BELT_CELLS += 1                                # even count -> seamless repeat
belt_mat = make_belt_material(BELT_CELLS, round(WIDTH / CLEAT_SIZE))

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


# =====================================================================
#  Live link: receives simulation data from main.py (TCP, JSON lines)
# =====================================================================

# ---------------- Status lamp (sphere above the belt) ----------------
lamp_mat = make_material("StatusLampMat", DEFAULT_LAMP_COLOR, 0.0, 0.3)
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.08, location=(-cx, 0, TOP_HEIGHT + 0.5))
lamp = bpy.context.active_object
lamp.name = "StatusLamp"
lamp.data.materials.append(lamp_mat)


class FactoryLink:
    def __init__(self):
        # Non-blocking TCP server
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind((LINK_HOST, LINK_PORT))
        self.server.listen(1)
        self.server.setblocking(False)
        self.client = None
        self.buffer = b""

        # Simulation state
        self.sim_time = None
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
    def _make_product_mesh(self):
        verts = [(x, y, z) for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)]
        faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
                 (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        mesh = bpy.data.meshes.new("ProductMesh")
        mesh.from_pydata(verts, [], faces)
        mesh.update()
        mesh.materials.append(make_material("Cardboard", (0.6, 0.42, 0.22, 1), 0.0, 0.7))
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

    def advance(self, dt):
        """Move belt surface, rollers and products by the distance covered in dt."""
        step = self.speed * BELT_DIRECTION * dt       # metres the belt moved
        self.belt_travel += step

        # 1) Belt surface: scroll the cleat pattern along the loop
        shift = (BELT_CELLS * self.belt_travel / BELT_LENGTH) % 2.0
        self.belt_mapping.inputs["Location"].default_value[0] = shift

        # 2) Rollers: same surface speed as the belt (spin about world Y)
        angle = self.belt_travel / ROLLER_R
        spin = Quaternion((0.0, 1.0, 0.0), angle)
        for roller, base in zip(self.rollers, self.roller_base):
            roller.rotation_quaternion = spin @ base

        # 3) Products ride on the belt
        for obj in list(self.products):
            obj.location.x += step
            if (obj.location.x - END_X) * BELT_DIRECTION >= 0:    # reached the end
                bpy.data.objects.remove(obj, do_unlink=True)
                self.products.remove(obj)

    # ---------- message handling ----------
    def handle(self, msg):
        if msg.get("type") == "state":
            t = msg["t"]
            if self.sim_time is not None:
                dt = t - self.sim_time
                if 0.0 < dt < 5.0:                # ignore restarts / big jumps
                    self.advance(dt)
            self.sim_time = t
            self.speed = msg["speed"]
            self.set_lamp(msg["status"])
        elif msg.get("type") == "event" and msg.get("name") == "product_placed":
            self.spawn_product()

    def _drop_client(self):
        if self.client is not None:
            try:
                self.client.close()
            except OSError:
                pass
            self.client = None
            self.buffer = b""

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

    # ---------- timer callback ----------
    def poll(self):
        if self.client is None:
            try:
                conn, _ = self.server.accept()
                conn.setblocking(False)
                self.client = conn
                self.buffer = b""
                print("Simulation connected to Blender.")
            except BlockingIOError:
                pass
        else:
            self._read()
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