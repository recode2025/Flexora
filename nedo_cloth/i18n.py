# SPDX-License-Identifier: GPL-3.0-or-later
"""English RNA defaults and Chinese translations for Blender 3.6 through 5.x."""

from .interface_zh import ZH as INTERFACE
from .messages_zh import ZH as MESSAGES
from .property_zh import ZH as PROPERTIES

ZH = {**MESSAGES, **INTERFACE, **PROPERTIES}
# The external runtime has no Blender context. Translate its diagnostic
# strings only at the UI boundary. Never rename existing scene data.
_WORKER = {zh: en for en, zh in MESSAGES.items() if "{" not in en and len(zh) >= 5}
_WORKER.update({zh: en for en, zh in INTERFACE.items() if zh.startswith("正在")})


def tr(message):
    """Resolve dynamic messages at use time, including in background mode."""
    try:
        import bpy
    except ImportError:
        return message
    view = bpy.context.preferences.view
    language = view.language
    if language == "DEFAULT":
        language = bpy.app.translations.locale
    if view.use_translate_interface and language.startswith("zh"):
        return ZH.get(message, message)
    if not message.isascii() and any("\u4e00" <= c <= "\u9fff" for c in message):
        # A worker can prefix a message with an exception type or append
        # a local path. Leave paths and all unrelated text untouched.
        for source, english in _WORKER.items():
            before, match, after = message.partition(source)
            if match and not any(sep in before for sep in ("/", "\\")):
                message = before + english + after
    return message


def register():
    import bpy

    # RNA labels/descriptions, operator search and UILayout text are
    # translated by Blender itself, so language changes need no reload.
    catalog = {(ctx, en): zh for en, zh in ZH.items() for ctx in ("*", "Operator")}
    bpy.app.translations.register(
        __package__,
        {code: catalog for code in ("zh_HANS", "zh_CN", "zh_HANT", "zh_TW")},
    )


def unregister():
    import bpy

    bpy.app.translations.unregister(__package__)
