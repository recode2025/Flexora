"""Optional foreground Blender test. Run with an isolated factory profile.

The script only launches the add-on; Blender dispatches real UI timer events.
It cancels one worker, then completes the next bake and quits this test instance.
"""
# ruff: noqa: E402 -- Blender CLI does not add the source tree to sys.path.
import importlib
import sys
import time
import traceback
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(sys.argv[sys.argv.index("--") + 1])
INSTALLED = "--installed" in sys.argv[sys.argv.index("--") + 2:]
module = "bl_ext.user_default.nedo_cloth" if bpy.app.version >= (4, 2, 0) else "nedo_cloth"
end = time.monotonic() + 180
stage = 0
first_job = None
source = None


def tick():
    global stage, first_job, source
    try:
        if time.monotonic() > end:
            raise TimeoutError(f"Stage {stage} timed out")
        win = bpy.context.window_manager.windows[0]
        area = next(area for area in win.screen.areas if area.type == "VIEW_3D")
        region = next(region for region in area.regions if region.type == "WINDOW")
        with bpy.context.temp_override(window=win, area=area, region=region):
            c = bpy.context
            if stage == 0:
                c.scene.nedo_bake.cache_directory = str(WORK)
                assert bpy.ops.nedo_cloth.example(fabric="STOCKING") == {"FINISHED"}
                source = c.active_object
                source.nedo_cloth.refine = 1
                c.scene.frame_set(13, subframe=.125)
                assert bpy.ops.nedo_cloth.bake("INVOKE_DEFAULT") == {"RUNNING_MODAL"}
                first_job = operators.active_job
                stage = 1
            elif stage == 1:
                if not operators.active_job:
                    raise RuntimeError(operators.last_message)
                # Cancel while the solver is actively using memory-mapped
                # inputs. An immediate launcher-only cancellation misses this.
                if first_job.process and first_job.fraction >= .15:
                    assert bpy.ops.nedo_cloth.cancel() == {"FINISHED"}
                    stage = 2
            elif stage == 2 and not operators.active_job:
                assert first_job.process.poll() is not None
                assert not list(first_job.folder.glob("*.npy"))
                assert not list(first_job.folder.glob("*.part"))
                assert not (first_job.folder / "mesh.npz").exists()
                assert c.active_object == source and not source.hide_get()
                assert c.scene.frame_current == 13 and c.scene.frame_subframe == .125
                assert bpy.ops.nedo_cloth.bake("INVOKE_DEFAULT") == {"RUNNING_MODAL"}
                stage = 3
            elif stage == 3 and not operators.active_job:
                result = c.active_object
                assert result.get("nedo_source") == source, operators.last_message
                assert source.hide_get() and result["nedo_cuts"] > 0
                actual = (c.scene.frame_current, c.scene.frame_subframe)
                assert actual == (13, .125), actual
                print("NEDO_MODAL_PASS", bpy.app.version_string, operators.last_message, flush=True)
                (WORK / "ui-pass.txt").write_text(bpy.app.version_string)
                stage = 4
    except Exception:
        (WORK / "ui-failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
        traceback.print_exc()
        stage = 4
    if stage == 4:
        if INSTALLED:
            addon_utils.disable(module, default_set=True)
        else:
            nedo_cloth.unregister()
        bpy.ops.wm.quit_blender()
        return None
    return .06


if __name__ == "__main__":
    assert not bpy.app.background
    assert not bpy.data.filepath
    WORK.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.view.show_splash = False
    if hasattr(bpy.context.preferences.view, "use_save_prompt"):
        bpy.context.preferences.view.use_save_prompt = False
    if INSTALLED:
        assert bpy.ops.preferences.addon_enable(module=module) == {"FINISHED"}
        nedo_cloth = importlib.import_module(module)
        assert Path(nedo_cloth.__file__).resolve().is_relative_to(WORK.parent.resolve())
    else:
        sys.path.insert(0, str(ROOT))
        import nedo_cloth
        nedo_cloth.register()
    operators = importlib.import_module(nedo_cloth.__name__ + ".operators")
    bpy.app.timers.register(tick, first_interval=.7)
