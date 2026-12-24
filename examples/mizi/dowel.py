# SPDX-License-Identifier: GPL-3.0-or-later
"""A turned beech rod with a hemispherical working end and a satin finish."""

import bpy
import numpy as np

from pinch import loft, mesh


def beech():
    # The grain is in the wood's own coordinates. Intersecting growth rings
    # with the rounded end produces end grain without any planar UV seams.
    mat = bpy.data.materials.new("Flexora · Satin beech")
    mat.diffuse_color = (0.62, 0.34, 0.115, 1)
    mat.use_nodes = True
    tree = mat.node_tree
    link = tree.links.new

    def node(kind, col, row):
        n = tree.nodes.new("ShaderNode" + kind)
        n.location = (col * 232 - 1520, row * 260)
        return n

    coords = node("TexCoord", 0, 0)
    stretch = node("VectorMath", 1, 0)
    stretch.operation = "MULTIPLY"
    stretch.inputs[1].default_value = (28.0, 400.0, 400.0)
    link(coords.outputs["Object"], stretch.inputs[0])
    origin = node("VectorMath", 2, 1)
    origin.operation = "ADD"
    origin.inputs[1].default_value = (0.0, 4.5, -1.0)
    link(stretch.outputs[0], origin.inputs[0])
    grain = node("TexWave", 3, 1)
    grain.wave_type = "RINGS"
    grain.rings_direction = "X"
    grain.inputs["Scale"].default_value = 1.75
    grain.inputs["Distortion"].default_value = 3.4
    grain.inputs["Detail"].default_value = 4
    grain.inputs["Detail Scale"].default_value = 0.5
    link(origin.outputs[0], grain.inputs[0])
    pores = node("TexNoise", 3, -1)
    pores.inputs["Scale"].default_value = 5.4
    pores.inputs["Detail"].default_value = 3
    link(stretch.outputs[0], pores.inputs[0])
    fine = node("Math", 4, -1)
    fine.operation = "POWER"
    fine.inputs[1].default_value = 3.2
    link(grain.outputs["Fac"], fine.inputs[0])
    blend = node("Math", 5, 0)
    blend.operation = "MULTIPLY_ADD"
    blend.inputs[1].default_value = 0.18
    link(fine.outputs[0], blend.inputs[0])
    link(pores.outputs["Fac"], blend.inputs[2])
    ramp = node("ValToRGB", 6, 1)
    ramp.color_ramp.elements[0].position = 0.23
    ramp.color_ramp.elements[0].color = (0.78, 0.495, 0.237, 1)
    ramp.color_ramp.elements[1].position = 0.91
    ramp.color_ramp.elements[1].color = (0.355, 0.135, 0.037, 1)
    link(blend.outputs[0], ramp.inputs[0])
    bump = node("Bump", 6, -1)
    bump.inputs["Strength"].default_value = 0.18
    bump.inputs["Distance"].default_value = 0.000045
    link(blend.outputs[0], bump.inputs["Height"])
    bsdf = tree.nodes.get("Principled BSDF")
    bsdf.location.x = 180
    tree.nodes.get("Material Output").location.x = 550
    bsdf.inputs["Roughness"].default_value = 0.45
    bsdf.inputs["Specular IOR Level"].default_value = 0.28
    link(ramp.outputs[0], bsdf.inputs["Base Color"])
    link(ramp.outputs[0], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.12
    link(bump.outputs[0], bsdf.inputs["Normal"])
    # The stylized skin in this scene has a very saturated shadow ramp.
    # Soften only the cast shadow, keeping the dowel fully opaque on camera.
    light = node("LightPath", 7, -3)
    strength = node("Math", 8, -2)
    strength.operation = "MULTIPLY"
    strength.inputs[1].default_value = 0.84
    link(light.outputs["Is Shadow Ray"], strength.inputs[0])
    mix = node("MixShader", 9, 0)
    clear = node("BsdfTransparent", 8, -1)
    link(strength.outputs[0], mix.inputs[0])
    link(bsdf.outputs[0], mix.inputs[1])
    link(clear.outputs[0], mix.inputs[2])
    out = tree.nodes.get("Material Output")
    out.location.x = 880
    link(mix.outputs[0], out.inputs[0])
    return mat


def dowel(collection, tip, normal, radius):
    arc = np.linspace(-np.pi / 2, 0, 32)[1:]
    bevel = np.linspace(0, np.pi / 2, 8)[1:]
    x = np.r_[radius * np.sin(arc), 0.212 + 0.001 * np.sin(bevel)]
    r = np.r_[radius * np.cos(arc), radius - 0.001 + 0.001 * np.cos(bevel)]
    columns = 96
    t = np.arange(columns) * 2 * np.pi / columns
    xyz = np.stack(
        np.broadcast_arrays(x[:, None], r[:, None] * np.cos(t), r[:, None] * np.sin(t)),
        axis=-1,
    )
    faces = loft(len(x), columns)
    faces.append(list(reversed(range(columns))))
    faces.append(list(range((len(x) - 1) * columns, len(x) * columns)))
    rod = mesh(collection, "Flexora · Beech dowel", xyz.reshape(-1, 3), faces, beech())
    rod.data.polygons[-1].use_smooth = False
    rod.parent = tip
    rod.location = -normal * (radius + 0.00025)
    return rod
