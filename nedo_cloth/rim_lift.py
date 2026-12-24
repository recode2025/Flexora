"""A portable, position-driven contact for the upper edge of a stocking run."""

from math import isfinite

import bpy
from mathutils import Vector

from .i18n import tr


def _input(tree, name, kind, direction="INPUT"):
    if hasattr(tree, "interface"):
        return tree.interface.new_socket(name=name, in_out=direction, socket_type=kind)
    sockets = tree.inputs if direction == "INPUT" else tree.outputs
    return sockets.new(kind, name)


def _build(tree, anchor, normal, along, width, radius, reach, mask):
    def node(kind, x, y):
        n = tree.nodes.new(kind)
        n.location = (x * 205, y * 242)
        return n

    def connect(value, socket):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, socket)
        else:
            socket.default_value = value

    def vector(op, a, b, x, y):
        n = node("ShaderNodeVectorMath", x, y)
        n.operation = op
        connect(a, n.inputs[0])
        if b is not None:
            connect(b, n.inputs["Scale" if op == "SCALE" else 1])
        return n.outputs["Value" if op in {"DOT_PRODUCT", "LENGTH"} else "Vector"]

    def scalar(op, a, b, x, y):
        n = node("ShaderNodeMath", x, y)
        n.operation = op
        connect(a, n.inputs[0])
        if b is not None:
            connect(b, n.inputs[1])
        return n.outputs[0]

    def ramp(value, lo, hi, x, y, *, distance=width, descending=False):
        n = node("ShaderNodeMapRange", x, y)
        n.interpolation_type = "SMOOTHSTEP"
        connect(value, n.inputs["Value"])
        n.inputs["From Min"].default_value = lo * distance
        n.inputs["From Max"].default_value = hi * distance
        n.inputs["To Min"].default_value = float(descending)
        n.inputs["To Max"].default_value = float(not descending)
        return n.outputs["Result"]

    source = node("NodeGroupInput", -2, 3)
    info = node("GeometryNodeObjectInfo", -1, 2)
    info.transform_space = "RELATIVE"
    connect(source.outputs[tr("Fingertip")], info.inputs["Object"])
    point = node("GeometryNodeInputPosition", -1, 0).outputs[0]
    delta = vector("SUBTRACT", info.outputs["Location"], point, 0, 2)
    # Project against the same outward vector on yarn and cloth. Local tube
    # normals point all the way around the yarn and would blow it apart.
    height = vector("DOT_PRODUCT", delta, normal, 1, 2)
    vertical = vector("SCALE", normal, height, 2, 1)
    tangent = vector("SUBTRACT", delta, vertical, 3, 1)
    distance = vector("LENGTH", tangent, None, 4, 1)
    lifted = scalar("MAXIMUM", height, 0., 3, 3)
    release = ramp(height, 0.7, 1., 3, 2, distance=reach, descending=True)
    falloff = ramp(distance, 0.16, 1., 5, 1, distance=radius, descending=True)
    load = scalar("MULTIPLY", lifted, release, 5, 3)
    load = scalar("MULTIPLY", load, falloff, 6, 2)
    # Keep the lower cross threads and the opposite side of a tube fitted.
    rest = vector("SUBTRACT", point, anchor, 0, -1)
    up = vector("DOT_PRODUCT", rest, along, 1, -1)
    across = vector("DOT_PRODUCT", rest, along.cross(normal), 1, -3)
    across = scalar("ABSOLUTE", across, None, 2, -3)
    side = ramp(across, 0.51, 0.75, 3, -3, descending=True)
    above = ramp(up, 0.015, 0.155, 2, -1)
    below = ramp(up, 0.57, 0.81, 3, -1, descending=True)
    band = scalar("MULTIPLY", above, below, 4, -1)
    band = scalar("MULTIPLY", band, side, 5, -1)
    near = vector("DOT_PRODUCT", rest, normal, 1, -5)
    depth = scalar("ABSOLUTE", near, None, 2, -5)
    surface = ramp(depth, 0.30, 0.55, 3, -5, descending=True)
    band = scalar("MULTIPLY", band, surface, 6, -2)
    if mask:
        patch = node("GeometryNodeInputNamedAttribute", 5, -4)
        patch.data_type = "FLOAT"
        patch.inputs["Name"].default_value = mask
        value = next(socket for socket in patch.outputs if socket.enabled and socket.name == "Attribute")
        band = scalar("MULTIPLY", band, value, 7, -2)
    load = scalar("MULTIPLY", load, band, 7, 1)
    load = scalar("MULTIPLY", load, source.outputs[tr("Lift Strength")], 8, 2)
    offset = vector("SCALE", normal, load, 9, 2)
    # A removed Object Info target has zero scale. Never let the world
    # origin take over as a contact point if the artist deletes the control.
    scale = vector("LENGTH", info.outputs["Scale"], None, 4, 5)
    valid = scalar("GREATER_THAN", scale, 0., 6, 5)
    moved = node("GeometryNodeSetPosition", 10, 3)
    connect(source.outputs["Geometry"], moved.inputs["Geometry"])
    connect(valid, moved.inputs["Selection"])
    connect(offset, moved.inputs["Offset"])
    result = node("NodeGroupOutput", 11, 3)
    connect(moved.outputs["Geometry"], result.inputs["Geometry"])


def attach(obj, finger, anchor, normal, along, width, *, radius=None, reach=None, strength=1.0):
    """Add a live contact modifier. The contact point is the finger object's origin.

    Supply the opening's chord centre, outward direction, long axis and width
    in the garment's local frame. A matching modifier can follow on the yarn.
    """
    anchor, normal, along = map(Vector, (anchor, normal, along))
    radius = 0.40 * width if radius is None else radius
    reach = 0.85 * width if reach is None else reach
    if not all(map(isfinite, (*anchor, *normal, *along, width, radius, reach, strength))):
        raise ValueError(tr("Tear position and dimensions must be finite"))
    if min(width, radius, reach) <= 0 or not 0 <= strength <= 1:
        raise ValueError(tr("Use positive width and radius, and a lift strength from 0 to 1"))
    if not finger or obj == finger:
        raise ValueError(tr("Choose a separate fingertip object"))
    normal.normalize()
    along -= normal * along.dot(normal)
    if not normal.length or along.length < 1e-6:
        raise ValueError(tr("Provide a valid surface normal and run direction"))
    along.normalize()
    tree = bpy.data.node_groups.new(tr("Flexora · Lift Rim"), "GeometryNodeTree")
    modifier = None
    try:
        _input(tree, "Geometry", "NodeSocketGeometry")
        target = _input(tree, tr("Fingertip"), "NodeSocketObject")
        amount = _input(tree, tr("Lift Strength"), "NodeSocketFloat")
        amount.min_value, amount.max_value, amount.default_value = 0., 1., strength
        _input(tree, "Geometry", "NodeSocketGeometry", "OUTPUT")
        mask = obj.data.attributes.get("flexora_tear_patch")
        _build(tree, anchor, normal, along, width, radius, reach, mask.name if mask else None)
        modifier = obj.modifiers.new(tr("Flexora · Lift Rim"), "NODES")
        modifier.node_group = tree
        if hasattr(modifier, "properties") and hasattr(modifier.properties, "inputs"):
            # Blender 5.2 uses RNA socket properties rather than ID properties.
            inputs = modifier.properties.inputs
            getattr(inputs, target.identifier).value = finger
            getattr(inputs, amount.identifier).value = strength
        else:
            modifier[target.identifier] = finger
            modifier[amount.identifier] = float(strength)
        obj.update_tag()
        return modifier
    except Exception:
        if modifier:
            obj.modifiers.remove(modifier)
        bpy.data.node_groups.remove(tree, do_unlink=True)
        raise
