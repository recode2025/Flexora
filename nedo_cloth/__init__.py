"""Blender front end. The solver runs in a separate Python process."""
bl_info = {
    "name": "Flexora",
    "author": "Flexora contributors",
    "version": (1, 10, 0),
    "blender": (3, 6, 0),
    "location": "View3D > Sidebar > Flexora",
    "description": "Simulate garment tears, knit loops and fishnet strands with the NeDO engine",
    "doc_url": "https://github.com/recode2025/Flexora",
    "category": "Physics",
}

PROJECT_URL = "https://github.com/recode2025/Flexora"


def register():
    import bpy
    from . import properties, operators, runtime_ui, arch_tool, run_motion, hook_bake, ui, i18n
    for cls in (*properties.CLASSES, *operators.CLASSES, *runtime_ui.CLASSES, *arch_tool.CLASSES, *run_motion.CLASSES, *hook_bake.CLASSES, *ui.CLASSES):
        bpy.utils.register_class(cls)
    bpy.types.Object.nedo_cloth = bpy.props.PointerProperty(type=properties.NEDO_PG_cloth)
    bpy.types.Scene.nedo_bake = bpy.props.PointerProperty(type=properties.NEDO_PG_scene)
    i18n.register()
    bpy.app.handlers.load_pre.append(operators.stop_job)


def unregister():
    import bpy
    from . import properties, operators, runtime_ui, arch_tool, run_motion, hook_bake, ui, i18n
    i18n.unregister()
    runtime_ui.unregister()
    operators.stop_job(None)
    if operators.stop_job in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(operators.stop_job)
    del bpy.types.Object.nedo_cloth
    del bpy.types.Scene.nedo_bake
    for cls in reversed((*properties.CLASSES, *operators.CLASSES, *runtime_ui.CLASSES, *arch_tool.CLASSES, *run_motion.CLASSES, *hook_bake.CLASSES, *ui.CLASSES)):
        bpy.utils.unregister_class(cls)
