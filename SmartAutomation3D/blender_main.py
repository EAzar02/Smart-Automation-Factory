# =====================================================================
#  Smart factory - entry point. Run THIS file in Blender
#  (Scripting workspace -> Text -> Open -> blender_main.py -> Run Script).
#  Conveyor.py and Robot.py must be in the subfolder "modules" next to this file.
# =====================================================================
import importlib
import math
import os
import sys

import bpy

# tell Python where Conveyor.py and Robot.py are (no settings, no restart)
SUBFOLDER = "modules"
folder = os.path.dirname(bpy.path.abspath(bpy.context.space_data.text.filepath))
sys.path.insert(0, os.path.join(folder, SUBFOLDER))

import Conveyor  # noqa: E402
import Robot     # noqa: E402

importlib.reload(Conveyor)     # pick up saved changes on every run
importlib.reload(Robot)


# ---------------- Floor, floor markings, light ----------------
def build_environment():
    for name in ("Floor", "FloorMarks", "SunLight"):     # previous run
        obj = bpy.data.objects.get(name)
        if obj:
            bpy.data.objects.remove(obj, do_unlink=True)

    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0, 0, 0))
    floor = bpy.context.active_object
    floor.name = "Floor"
    floor.scale = (24, 14, 1)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    floor.data.materials.append(
        Conveyor.make_material("Concrete", (0.32, 0.32, 0.33, 1), 0.0, 0.85))

    yellow_mat = Conveyor.safety_yellow()
    mark_parts = []
    for sy in (-1, 1):
        Conveyor.add_box(mark_parts, (0, sy * 1.3, 0.002), (Conveyor.LENGTH + 2, 0.08, 0.004), yellow_mat)
    Conveyor.join(mark_parts, "FloorMarks")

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


def show_materials():
    """Show the materials in the 3D viewport."""
    screen = getattr(bpy.context, "screen", None)
    if screen:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                area.spaces.active.shading.type = "MATERIAL"


def main():
    Conveyor.cleanup()
    Robot.cleanup()

    Conveyor.build()
    build_environment()
    Robot.build()

    show_materials()
    Conveyor.start_factory_link()


if __name__ == "__main__":
    main()
