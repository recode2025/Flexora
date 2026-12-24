"""Verify English RNA, live language switching and cross-language rebaking."""

import re
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nedo_cloth  # noqa: E402
from nedo_cloth import i18n  # noqa: E402


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    view = bpy.context.preferences.view
    nedo_cloth.register()
    scene = bpy.context.scene
    scene.frame_end = 3
    bpy.ops.mesh.primitive_plane_add(size=0.20)
    cloth = bpy.context.object
    props = cloth.nedo_cloth.bl_rna.properties
    language = "zh_HANS" if bpy.app.version >= (4, 0, 0) else "zh_CN"
    for code in ("en_US", language, "en_US"):
        view.language = code
        view.use_translate_interface = True
        cn = code.startswith("zh")
        name = props["arch_spread_strength"].name
        assert name == "Release Strength"
        assert i18n.tr(name) == ("双棒脱圈强度" if cn else name)
        native = bpy.app.translations.pgettext_iface(name)
        op = bpy.app.translations.pgettext_iface("Bake Two-Dowel Tear", "Operator")
        print(
            code,
            bpy.app.translations.locale,
            name,
            native,
            op,
            i18n.tr(name),
            flush=True,
        )
        assert native == i18n.tr(name)
        assert op == i18n.tr("Bake Two-Dowel Tear")
        for prop in props:
            strings = [prop.name, prop.description]
            if prop.type == "ENUM":
                for item in prop.enum_items:
                    strings.extend((item.name, item.description))
            for string in strings:
                assert not re.search("[\u4e00-\u9fff]", string), string
        bpy.ops.object.select_all(action="DESELECT")
        bpy.context.view_layer.objects.active = cloth
        cloth.select_set(True)
        assert bpy.ops.nedo_cloth.arch_tear() == {"FINISHED"}
        target = bpy.context.object
        print("Created", target.name, flush=True)
        assert ("拱形破口" in target.name) == cn
        assert ("Arch Tear" in target.name) != cn
        # Change language after creation. Existing nodes must remain usable.
        view.language = "en_US" if cn else language
        assert bpy.ops.nedo_cloth.bake_hook() == {"FINISHED"}
        assert bpy.ops.nedo_cloth.clear_hook() == {"FINISHED"}
    view.language = language
    view.use_translate_interface = False
    assert i18n.tr("Bake Rim Pull") == "Bake Rim Pull"
    path = r"C:\左手\指尖\挑起强度\test.blend"
    assert i18n.tr("ValueError: 衣物网格为空 " + path).endswith(" " + path)
    assert "衣物网格为空" not in i18n.tr("ValueError: 衣物网格为空 " + path)
    nedo_cloth.unregister()
    nedo_cloth.register()
    nedo_cloth.unregister()
    print("LANGUAGES_PASS", bpy.app.version_string)


if __name__ == "__main__":
    main()
