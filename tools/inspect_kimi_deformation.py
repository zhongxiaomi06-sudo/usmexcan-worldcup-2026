from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent.parent
bpy.ops.wm.open_mainfile(filepath=str(ROOT / "build" / "fresh-world" / "assets" / "kimi-player-home-rig.blend"))
rig = bpy.data.objects["KimiPlayerRig"]
player = next(obj for obj in bpy.context.scene.objects if obj.type == "MESH" and obj.find_armature())


def evaluated():
    depsgraph = bpy.context.evaluated_depsgraph_get()
    obj = player.evaluated_get(depsgraph)
    mesh = obj.to_mesh()
    points = [obj.matrix_world @ vertex.co for vertex in mesh.vertices]
    obj.to_mesh_clear()
    return points

before = evaluated()
bone = rig.pose.bones["UpperLeg.R"]
bone.rotation_mode = "XYZ"
bone.rotation_euler = (0.5, 0, 0)
bpy.context.view_layer.update()
after = evaluated()
for group in player.vertex_groups:
    indices = [vertex.index for vertex in player.data.vertices if any(item.group == group.index and item.weight > 0 for item in vertex.groups)]
    maximum = max((before[index] - after[index]).length for index in indices) if indices else 0
    print(group.name, len(indices), maximum)
print("modifiers", [(modifier.type, modifier.show_viewport) for modifier in player.modifiers])
print("parents", player.parent, player.matrix_parent_inverse)
