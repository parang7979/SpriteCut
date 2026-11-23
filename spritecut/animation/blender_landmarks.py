"""Worker executed by Blender's Python for the retarget command."""
import json
from pathlib import Path
import sys


def extract(source):
    import bpy
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector

    scene = bpy.context.scene
    armature = scene.objects[source["armature"]]
    if armature.type != "ARMATURE":
        raise ValueError("source.armature must select an armature")
    start, end = scene.frame_start, scene.frame_end
    if "action" in source:
        action = bpy.data.actions[source["action"]]
        animation = armature.animation_data_create()
        animation.use_nla = False
        animation.action = action
        start, end = map(int, action.frame_range)
    start, end = source.get("range", [start, end])
    if type(start) is not int or type(end) is not int or end < start:
        raise ValueError("expected inclusive integer frame range")
    marks = source["bones"]
    if not marks or any(b not in armature.pose.bones or tip not in ("head", "tail") for b, tip in marks.values()):
        raise ValueError("each landmark requires an existing bone and head or tail")
    camera = scene.objects[source["camera"]] if "camera" in source else None
    if camera and (camera.type != "CAMERA" or "axes" in source):
        raise ValueError("select one camera or a pair of screen axes")
    axes = source.get("axes", ["X", "-Z"])
    valid = {"X", "Y", "Z", "-X", "-Y", "-Z"}
    if len(axes) != 2 or any(a not in valid for a in axes) or axes[0][-1] == axes[1][-1]:
        raise ValueError("choose distinct signed world axes for screen right and down")
    surfaces = "arm_surfaces" in source
    if surfaces and camera and camera.data.type not in ("ORTHO", "PERSP"):
        raise ValueError("arm surfaces require an orthographic or perspective camera")
    basis = [Vector(tuple((-1 if a.startswith("-") else 1) if dim == a[-1] else 0
                          for dim in "XYZ")) for a in axes]
    render = scene.render
    period = 1000 * render.fps_base / render.fps
    result = []
    for i, frame in enumerate(range(start, end+1)):
        scene.frame_set(frame)
        deps = bpy.context.evaluated_depsgraph_get()
        rig = armature.evaluated_get(deps)
        points = {}
        world_points = {}
        evaluated_camera = camera.evaluated_get(deps) if camera else None
        for name, (bone, tip) in marks.items():
            world = rig.matrix_world @ getattr(rig.pose.bones[bone], tip)
            if surfaces:
                world_points[name] = list(world)
            if camera:
                uv = world_to_camera_view(scene, evaluated_camera, world)
                if uv.z <= 0:
                    raise ValueError(f"frame {frame}: {name} behind the camera")
                scale = render.resolution_percentage / 100
                point = [uv.x*render.resolution_x*scale, (1-uv.y)*render.resolution_y*scale]
            else:
                point = [world["XYZ".index(a[-1])] * (-1 if a.startswith("-") else 1) for a in axes]
            points[name] = point
        result.append({"ms": round((i+1)*period)-round(i*period), "source_frame": frame, "points": points})
        if surfaces:
            inputs = {"points": world_points}
            if evaluated_camera and evaluated_camera.data.type == "PERSP":
                inputs["camera_position"] = list(evaluated_camera.matrix_world.translation)
            elif evaluated_camera:
                inputs["toward_camera"] = list(evaluated_camera.matrix_world.to_quaternion() @ Vector((0, 0, 1)))
            else:
                inputs["toward_camera"] = list(basis[1].cross(basis[0]))
            result[-1]["_surface_input"] = inputs
    return result


if __name__ == "__main__":
    spec, dest = map(Path, sys.argv[sys.argv.index("--")+1:])
    result = extract(json.loads(spec.read_text(encoding="utf-8-sig"))["source"])
    dest.write_text(json.dumps(result, allow_nan=False), encoding="utf-8")
