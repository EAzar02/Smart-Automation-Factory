# =====================================================================
#  Smart factory - four-axis gripper robot, work area and light curtains.
#  Do not run this file directly: run blender_main.py.
# =====================================================================
import bpy
import bmesh
import math

from Conveyor import (LENGTH, add_box, add_cyl, join, make_material,
                      rail_outer_y, safety_yellow)


# Base position: beside the conveyor, centred between the two light curtains.
robot_x = -LENGTH / 4    # middle of the belt half on the -X side (-5 m)
base_y = -1.15           # about 0.45 m clearance between base plate and conveyor legs

# Home position (all joints in the YZ plane): the arm reaches over the belt and the
# gripper points straight down above the belt centre, clear of passing products.
shoulder = (robot_x, base_y, 0.80)
elbow = (robot_x, -0.90, 1.80)
wrist = (robot_x, 0.0, 1.95)
tcp = (robot_x, 0.0, 1.78)          # tool flange; the pads end 0.33 m below it


def cleanup():
    """Remove the robot, work area and light curtains of a previous run."""
    # "RobotJoint" removes the joint markers left over from earlier versions
    for obj in list(bpy.data.objects):
        if obj.name.startswith(("Robot_", "RobotJoint", "RobotWorkspace", "LightCurtain")):
            bpy.data.objects.remove(obj, do_unlink=True)


# Colours are linear RGB. The materials are created by build().
def create_materials():
    global robot_shell_mat, robot_dark_mat, robot_metal_mat, robot_rubber_mat, light_curtain_mat
    robot_shell_mat = make_material("RobotShell", (0.85, 0.20, 0.008, 1), 0.15, 0.32)    # orange
    robot_dark_mat = make_material("RobotDark", (0.025, 0.030, 0.038, 1), 0.55, 0.35)    # anthracite
    robot_metal_mat = make_material("RobotMetal", (0.62, 0.65, 0.70, 1), 1.0, 0.25)      # aluminium
    robot_rubber_mat = make_material("RobotRubber", (0.008, 0.008, 0.008, 1), 0.0, 0.85)
    light_curtain_mat = make_material("LightCurtainRed", (1.0, 0.02, 0.01, 1), 0.0, 0.25)


# ---------- geometry (pure vertex / face lists) ----------
def geo_box(center, size):
    cx_, cy_, cz_ = center
    hx, hy, hz = (s / 2 for s in size)
    v = [(cx_ + i * hx, cy_ + j * hy, cz_ + k * hz)
         for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
         (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return v, f


def geo_prism(ring_a, ring_b):
    """Closed solid between two outlines with the same number of points."""
    k = len(ring_a)
    v = list(ring_a) + list(ring_b)
    f = [tuple(range(k)), tuple(range(k, 2 * k))]
    f += [(i, (i + 1) % k, (i + 1) % k + k, i + k) for i in range(k)]
    return v, f


def geo_cyl(center, radius, length, axis="Z", radius_end=None, seg=48):
    """Cylinder or cone along X, Y or Z, centred on 'center'."""
    def ring(r, offset):
        pts = []
        for i in range(seg):
            a = 2 * math.pi * i / seg
            c, s = r * math.cos(a), r * math.sin(a)
            p = {"X": (offset, c, s), "Y": (c, offset, s), "Z": (c, s, offset)}[axis]
            pts.append(tuple(p[n] + center[n] for n in range(3)))
        return pts
    end = radius if radius_end is None else radius_end
    return geo_prism(ring(radius, -length / 2), ring(end, length / 2))


def geo_link(p0, p1, r0, r1, width, seg=20):
    """Tapered arm segment with rounded ends, lying in the YZ plane."""
    y0, z0, y1, z1 = p0[1], p0[2], p1[1], p1[2]
    heading = math.atan2(z1 - z0, y1 - y0)
    open_a = math.acos((r0 - r1) / math.hypot(y1 - y0, z1 - z0))   # tangent angle
    outline = []
    for i in range(seg + 1):          # rounded end at p1
        a = heading - open_a + 2 * open_a * i / seg
        outline.append((y1 + r1 * math.cos(a), z1 + r1 * math.sin(a)))
    for i in range(seg + 1):          # rounded end at p0
        a = heading + open_a + 2 * (math.pi - open_a) * i / seg
        outline.append((y0 + r0 * math.cos(a), z0 + r0 * math.sin(a)))
    return geo_prism([(p0[0] - width / 2, y, z) for y, z in outline],
                     [(p0[0] + width / 2, y, z) for y, z in outline])


# ---------- object creation ----------
def robot_part(name, geo, mat, bevel=0.008):
    """Mesh object with softly rounded edges. The vertices are stored directly in
    scene coordinates, so the object itself needs no offset (nothing can drift)."""
    verts, faces = geo
    mesh_ = bpy.data.meshes.new(name + "Mesh")
    mesh_.from_pydata(verts, [], faces)
    bm_ = bmesh.new()
    bm_.from_mesh(mesh_)
    bmesh.ops.recalc_face_normals(bm_, faces=bm_.faces)
    bm_.to_mesh(mesh_)
    bm_.free()
    mesh_.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh_)
    bpy.context.collection.objects.link(obj)
    if bevel > 0:
        for p in mesh_.polygons:
            p.use_smooth = True
        if hasattr(mesh_, "use_auto_smooth"):        # Blender < 4.1
            mesh_.use_auto_smooth = True
        mod = obj.modifiers.new("Edge radius", "BEVEL")
        mod.width = bevel
        mod.segments = 3
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(35)
        obj.modifiers.new("Weighted normals", "WEIGHTED_NORMAL").keep_sharp = True
    return obj


def add_joint_drum(prefix, center, radius, width):
    """Visible hinge: dark drum with an aluminium cover and hub on both sides."""
    x, y, z = center
    robot_part(f"{prefix}_Drum", geo_cyl(center, radius, width, "X"), robot_dark_mat, 0.018)
    for side, label in ((-1, "L"), (1, "R")):
        robot_part(f"{prefix}_Cover_{label}",
                   geo_cyl((x + side * (width / 2 + 0.008), y, z), radius * 0.68, 0.022, "X"),
                   robot_metal_mat, 0.005)
        robot_part(f"{prefix}_Hub_{label}",
                   geo_cyl((x + side * (width / 2 + 0.026), y, z), radius * 0.28, 0.020, "X"),
                   robot_shell_mat, 0.005)


def build_arm():
    # ---------- joint 1: base and rotating column ----------
    robot_part("Robot_Base", geo_cyl((robot_x, base_y, 0.035), 0.36, 0.07), robot_dark_mat, 0.012)
    for i in range(8):                                     # anchor bolts
        a = 2 * math.pi * (i + 0.5) / 8
        robot_part(f"Robot_BaseBolt_{i + 1}",
                   geo_cyl((robot_x + 0.31 * math.cos(a), base_y + 0.31 * math.sin(a), 0.08),
                           0.022, 0.025, seg=6), robot_metal_mat, 0.003)
    robot_part("Robot_BasePedestal",
               geo_cyl((robot_x, base_y, 0.205), 0.26, 0.27, radius_end=0.21), robot_dark_mat, 0.02)
    robot_part("Robot_BaseAccentRing", geo_cyl((robot_x, base_y, 0.355), 0.215, 0.03),
               robot_metal_mat, 0.006)
    robot_part("Robot_BaseBody",
               geo_cyl((robot_x, base_y, 0.50), 0.205, 0.26, radius_end=0.17), robot_shell_mat, 0.03)
    for side, label in ((-1, "L"), (1, "R")):              # shoulder yoke
        robot_part(f"Robot_BaseShoulderNeck_{label}",
                   geo_link((robot_x + side * 0.145, base_y, 0.64),
                            (robot_x + side * 0.145, base_y, 0.80), 0.15, 0.12, 0.07),
                   robot_shell_mat, 0.018)

    # ---------- joint 2: shoulder and upper arm ----------
    add_joint_drum("Robot_Shoulder", shoulder, 0.135, 0.36)
    robot_part("Robot_ShoulderElbow_Link", geo_link(shoulder, elbow, 0.125, 0.095, 0.17),
               robot_shell_mat, 0.035)

    # ---------- joint 3: elbow and forearm ----------
    add_joint_drum("Robot_Elbow", elbow, 0.115, 0.25)
    robot_part("Robot_ElbowTCP_Link", geo_link(elbow, wrist, 0.09, 0.062, 0.13),
               robot_shell_mat, 0.028)

    # ---------- joint 4: wrist and ball joint above the gripper ----------
    add_joint_drum("Robot_Wrist", wrist, 0.075, 0.17)
    robot_part("Robot_WristNeck",
               geo_cyl((robot_x, wrist[1], (wrist[2] + tcp[2] - 0.06) / 2), 0.048,
                       wrist[2] - tcp[2] + 0.06),
               robot_metal_mat, 0.008)
    robot_part("Robot_TCP_BallJoint", geo_cyl(tcp, 0.062, 0.05), robot_dark_mat, 0.018)


def build_gripper():
    # Ball joint of the gripper: rotate this empty to tilt or turn the gripper.
    gripper_root = bpy.data.objects.new("Robot_GripperBallRoot", None)
    gripper_root.empty_display_type = "SPHERE"
    gripper_root.empty_display_size = 0.09
    gripper_root.location = tcp
    bpy.context.collection.objects.link(gripper_root)

    def gripper_part(name, geo, mat, bevel):
        """Robot part that follows the spherical gripper root."""
        verts, faces = geo
        local = [tuple(p[n] - tcp[n] for n in range(3)) for p in verts]
        obj = robot_part(name, (local, faces), mat, bevel)
        obj.parent = gripper_root             # the root sits at the TCP
        return obj

    # Parallel gripper, open wide enough (0.336 m) for the 0.3 m products.
    tx, ty, tz = tcp
    gripper_part("Robot_GripperMount", geo_cyl((tx, ty, tz - 0.07), 0.078, 0.045),
                 robot_metal_mat, 0.006)
    gripper_part("Robot_TCPGripper", geo_box((tx, ty, tz - 0.132), (0.45, 0.14, 0.085)),
                 robot_dark_mat, 0.022)
    gripper_part("Robot_GripperStripe", geo_box((tx, ty, tz - 0.132), (0.30, 0.146, 0.022)),
                 robot_shell_mat, 0.004)
    for side, label in ((-1, "L"), (1, "R")):
        gripper_part(f"Robot_GripperJaw_{label}",
                     geo_box((tx + side * 0.195, ty, tz - 0.25), (0.030, 0.09, 0.17)),
                     robot_metal_mat, 0.008)
        gripper_part(f"Robot_GripperPad_{label}",
                     geo_box((tx + side * 0.174, ty, tz - 0.29), (0.012, 0.08, 0.08)),
                     robot_rubber_mat, 0.003)


# ---------- enlarged robot work area ----------
ZONE_Y0, ZONE_Y1 = -3.10, 1.10
ZONE_X, ZONE_LINE = 2.35, 0.07


# ---------- package basket in the far corner of the robot work area ----------
# The basket is placed fully inside (+X / -Y corner), with margin to the outline.
BASKET_W, BASKET_D = 1.55, 1.05     # larger outer size in X and Y
BASKET_H = 0.68                     # larger height of the rim above the floor
WORK_AREA_MARGIN = 0.12
BASKET_X = robot_x + ZONE_X - BASKET_W / 2 - WORK_AREA_MARGIN
BASKET_Y = ZONE_Y0 + BASKET_D / 2 + WORK_AREA_MARGIN


def geo_merge(geos):
    """Combine several solids into one mesh."""
    verts, faces = [], []
    for v, f in geos:
        faces += [tuple(i + len(verts) for i in face) for face in f]
        verts += v
    return verts, faces


def build_basket():
    """Open wire basket for four packages (two side by side, two layers)."""
    hx, hy, post = BASKET_W / 2, BASKET_D / 2, 0.04
    corners = [(BASKET_X + sx * (hx - post / 2), BASKET_Y + sy * (hy - post / 2))
               for sx in (-1, 1) for sy in (-1, 1)]

    # feet, floor plate and corner posts
    frame = [geo_box((x, y, 0.025), (0.07, 0.07, 0.05)) for x, y in corners]
    frame.append(geo_box((BASKET_X, BASKET_Y, 0.065), (BASKET_W, BASKET_D, 0.03)))
    frame += [geo_box((x, y, (BASKET_H + 0.05) / 2), (post, post, BASKET_H - 0.05))
              for x, y in corners]
    robot_part("Robot_Basket", geo_merge(frame), robot_dark_mat, 0.006)

    # walls: vertical rods and one rail half way up
    bars = []
    rod_z, rod_len = (0.08 + BASKET_H) / 2, BASKET_H - 0.08
    for side in (-1, 1):
        y = BASKET_Y + side * (hy - post / 2)
        bars += [geo_cyl((BASKET_X - hx + i * BASKET_W / 9, y, rod_z), 0.008, rod_len, seg=12)
                 for i in range(1, 9)]
        bars.append(geo_box((BASKET_X, y, BASKET_H * 0.5),
                            (BASKET_W - 2 * post, 0.016, 0.022)))
        x = BASKET_X + side * (hx - post / 2)
        bars += [geo_cyl((x, BASKET_Y - hy + i * BASKET_D / 6, rod_z), 0.008, rod_len, seg=12)
                 for i in range(1, 6)]
        bars.append(geo_box((x, BASKET_Y, BASKET_H * 0.5),
                            (0.016, BASKET_D - 2 * post, 0.022)))
    robot_part("Robot_BasketBars", geo_merge(bars), robot_metal_mat, 0.002)

    # orange rim around the opening
    rim = []
    for side in (-1, 1):
        rim.append(geo_box((BASKET_X, BASKET_Y + side * (hy - post / 2), BASKET_H),
                           (BASKET_W + 0.01, post + 0.01, 0.045)))
        rim.append(geo_box((BASKET_X + side * (hx - post / 2), BASKET_Y, BASKET_H),
                           (post + 0.01, BASKET_D - 2 * post - 0.01, 0.045)))
    robot_part("Robot_BasketRim", geo_merge(rim), robot_shell_mat, 0.01)


def build_workspace():
    # Enlarged safety/work envelope between the light curtains, reaching across the belt.
    # Only the outline is drawn, so the floor, the robot and the conveyor stay visible.
    yellow_mat = safety_yellow()
    zone_parts = []
    for y in (ZONE_Y0, ZONE_Y1):
        add_box(zone_parts, (robot_x, y, 0.008), (2 * ZONE_X + ZONE_LINE, ZONE_LINE, 0.008), yellow_mat)
    zone_xs = (robot_x - ZONE_X, robot_x + ZONE_X)
    for x in zone_xs:
        add_box(zone_parts, (x, (ZONE_Y0 + ZONE_Y1) / 2, 0.008),
                (ZONE_LINE, ZONE_Y1 - ZONE_Y0 - ZONE_LINE, 0.008), yellow_mat)
    join(zone_parts, "RobotWorkspace_Floor")

    for i, (x, y) in enumerate(((x, y) for y in (ZONE_Y0, ZONE_Y1) for x in zone_xs)):
        add_box([], (x, y, 0.025), (0.18, 0.18, 0.05), yellow_mat)
        bpy.context.active_object.name = f"RobotWorkspace_Corner_{i + 1}"


def build_light_curtains():
    # Two light curtains follow the enlarged longitudinal boundaries of the work area.
    for curtain_index, curtain_x in enumerate((robot_x - 2.35, robot_x + 2.35), 1):
        for side in (-1, 1):
            y = side * (rail_outer_y + 0.10)
            add_cyl([], (curtain_x, y, 0.55), 0.055, 1.10, robot_dark_mat, "Z")
            bpy.context.active_object.name = f"LightCurtain_{curtain_index}_Post_{side}"
            add_cyl([], (curtain_x, y, 1.12), 0.065, 0.10, light_curtain_mat, "Z")
            bpy.context.active_object.name = f"LightCurtain_{curtain_index}_Head_{side}"

        for beam_index, z in enumerate((0.72, 0.92, 1.12), 1):
            add_cyl([], (curtain_x, 0, z), 0.012, 2 * (rail_outer_y + 0.10),
                    light_curtain_mat, "Y")
            bpy.context.active_object.name = f"LightCurtain_{curtain_index}_Beam_{beam_index}"


def build():
    """Create the robot, its work area and the light curtains."""
    create_materials()
    build_arm()
    build_gripper()
    build_basket()
    build_workspace()
    build_light_curtains()
