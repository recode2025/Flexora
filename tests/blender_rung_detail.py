"""Background Blender check of native stocking bundle playback without a GPU."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nedo_cloth  # noqa: E402
from tests.blender_smoke import cpu_fixture  # noqa: E402


def run(folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    nedo_cloth.register()
    context = bpy.context
    context.preferences.filepaths.save_version = 0
    project = folder / "rungs.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(project))
    objects = []
    for strands, filename in ((1, "rungs.pc2"), (4, "rung_fibers.pc2")):
        assert bpy.ops.nedo_cloth.example(fabric="STOCKING") == {"FINISHED"}
        source = context.active_object
        props = source.nedo_cloth
        props.ladders = 1.
        props.rung_fibers = strands
        result = cpu_fixture("nedo_cloth", source, context, folder/str(strands))
        child, = result.children
        assert child.get("nedo_rung_fibers", 1) == strands
        path = Path(bpy.path.abspath(child.modifiers[0].filepath))
        assert path.name == filename and path.is_file()
        with np.load(path.parent / "topology.npz", allow_pickle=False) as data:
            assert len(child.data.edges) == len(data["rung_edges"]) * (48 if strands == 4 else 1)
        birth = min(v.value for v in child.data.attributes["nedo_birth"].data)
        objects.append((child.name, birth))
        props.rung_fibers = 1
    bpy.ops.wm.save_as_mainfile(filepath=str(project))
    nedo_cloth.unregister()
    bpy.ops.wm.open_mainfile(filepath=str(project))
    assert not hasattr(bpy.types.Object, "nedo_cloth")
    for name, birth in objects:
        child = bpy.data.objects[name]
        for frame in (birth+2, birth-1, birth+4, birth-1):
            context.scene.frame_set(frame)
            evaluated = child.evaluated_get(context.evaluated_depsgraph_get())
            assert bool(len(evaluated.data.polygons)) == (frame >= birth)
        print("RUNG_PASS", child.modifiers[0].filepath, len(child.data.edges), flush=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)


if __name__ == "__main__":
    if not bpy.app.background:
        raise RuntimeError("Run in background Blender.")
    with TemporaryDirectory() as work:
        run(Path(work))
