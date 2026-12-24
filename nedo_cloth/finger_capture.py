"""Read animated finger capsules on Blender's main thread, in NeDO metres."""
import re

import numpy as np

from .i18n import tr


_Y_UP = np.array(((1, 0, 0), (0, 0, 1), (0, -1, 0)), dtype=np.float64)
_DIGITS = (("thumb", "拇指"), ("index", "食指"), ("middle", "中指"),
           ("ring", "无名指"), ("pinky", "pinkie", "little", "小指"))


def _id(value, name):
    if not isinstance(value, (int, float)) or not 0 <= value < 2**24 or value != int(value):
        raise ValueError(tr("The nedo_finger_id on {name} must be an integer from 0 to 2²⁴ − 1").format(name=name))
    return int(value)


def _pose_prop(bone, key, default=None):
    return bone.get(key, bone.bone.get(key, default))


def _bone_digit(bone):
    """Recognise DEF-f_index.01.L, LeftHandIndex1, 右手食指 etc."""
    explicit = _pose_prop(bone, "nedo_finger_id")
    if explicit is not None:
        return _id(explicit, bone.name)
    if not bone.bone.use_deform:
        return None
    split = re.sub(r"([a-z])([A-Z])", r"\1 \2", bone.name).lower()
    tokens = set(re.findall("[a-z]+", split))
    # Some exporters lowercase the entire Mixamo name.
    for word in tuple(tokens):
        if word.startswith(("lefthand", "righthand")):
            side, digit = word.split("hand", 1)
            tokens.update((side, digit))
    for i, names in enumerate(_DIGITS):
        if names[-1] in split or tokens.intersection(names):
            right = "右" in split or tokens.intersection(("right", "r"))
            return i + (5 if right else 0)
    return None


def _world(obj, unit):
    # Compute the conversion once for every hand / whole armature.
    return (_Y_UP @ np.asarray(obj.matrix_world)[:3, :]) * unit


class FingerCapture:
    """Resolve sources once. Each sample returns rows A, B, (radius, digit, 0).

    An explicit collection overrides the grip children. Its empties are
    capsules along local Z. 'nedo_half_length' and 'nedo_radius' are in
    local Blender units. On bones the head and tail give the two endpoints.
    """
    def __init__(self, obj, unit):
        self.unit = unit
        self.gloves = []
        self.rods = []
        self.rigs = []
        opts = obj.nedo_cloth
        collection = opts.finger_collection
        if collection is None:
            for ctrl in (opts.grip_left, opts.grip_right):
                if ctrl is not None:
                    for child in ctrl.children:
                        if child.get("nedo_glove_side"):
                            self._glove(child)
        else:
            objects = sorted(collection.all_objects, key=lambda ob: ob.name)
            for ob in objects:
                if ob.get("nedo_glove_side"):
                    self._glove(ob)
                elif ob.type == "ARMATURE":
                    bones = []
                    for bone in ob.pose.bones:
                        digit = _bone_digit(bone)
                        if digit is not None:
                            bones.append((bone.name, digit))
                    if bones:
                        self.rigs.append((ob, bones))
                elif ob.type == "EMPTY" or "nedo_radius" in ob:
                    digit = _id(ob.get("nedo_finger_id", 10 + len(self.rods)), ob.name)
                    self.rods.append((ob, digit))
        self.count = (sum(len(base) for _, base, _ in self.gloves)
                      + len(self.rods) + sum(len(bones) for _, bones in self.rigs))
        if collection is not None and not self.count:
            raise ValueError(tr("No finger proxies or matching deform bones in {collection_name}").format(collection_name=collection.name))

    def _glove(self, ob):
        data = ob.data
        if ob.type != "MESH" or "nedo_pinch" not in data or "nedo_release" not in data:
            raise ValueError(tr("Missing finger data on {ob_name}. Regenerate the sample glove").format(ob_name=ob.name))
        base = np.asarray(data["nedo_pinch"], dtype=np.float64)
        opened = np.asarray(data["nedo_release"], dtype=np.float64)
        if not base.size or base.size % 9 or base.shape != opened.shape:
            raise ValueError(tr("Incomplete joint data on {ob_name}. Regenerate the sample glove").format(ob_name=ob.name))
        base, opened = base.reshape(-1, 3, 3), opened.reshape(-1, 3, 3)
        self.gloves.append((ob, base, opened[:, :2] - base[:, :2]))

    def sample(self, depsgraph):
        out = np.zeros((self.count, 3, 3), np.float32)
        row = 0
        for ob, base, delta in self.gloves:
            world = _world(ob.evaluated_get(depsgraph), self.unit)
            keys = ob.data.shape_keys
            if not keys or len(keys.key_blocks) < 2:
                raise ValueError(tr("Missing finger shape keys on {ob_name}. Regenerate the sample glove").format(ob_name=ob.name))
            release = keys.evaluated_get(depsgraph).key_blocks[1]
            local = base[:, :2] + delta * (0. if release.mute else release.value)
            slab = out[row:row+len(base)]
            slab[:, :2] = local @ world[:, :3].T + world[:, 3]
            slab[:, 2, 0] = base[:, 2, 0] * np.linalg.norm(world[:, :3], axis=0).max()
            slab[:, 2, 1] = base[:, 2, 1]
            row += len(base)
        for ob, digit in self.rods:
            rod = ob.evaluated_get(depsgraph)
            world = _world(rod, self.unit)
            half = rod.get("nedo_half_length", rod.empty_display_size)
            radius = rod.get("nedo_radius", .008 / self.unit)
            if not isinstance(half, (int, float)) or half <= 0:
                raise ValueError(tr("The nedo_half_length on {ob_name} must be positive").format(ob_name=ob.name))
            if not isinstance(radius, (int, float)) or radius <= 0:
                raise ValueError(tr("The nedo_radius on {ob_name} must be positive").format(ob_name=ob.name))
            offset = half * world[:, 2]
            out[row, 0] = world[:, 3] - offset
            out[row, 1] = world[:, 3] + offset
            out[row, 2, :2] = radius * np.linalg.norm(world[:, :2], axis=0).max(), digit
            row += 1
        for ob, bones in self.rigs:
            rig = ob.evaluated_get(depsgraph)
            world = _world(rig, self.unit)
            for name, digit in bones:
                bone = rig.pose.bones.get(name)
                if bone is None:
                    raise ValueError(tr("Finger bone {name} was not found").format(name=name))
                out[row, :2] = np.asarray((bone.head, bone.tail)) @ world[:, :3].T + world[:, 3]
                radius = _pose_prop(bone, "nedo_radius")
                if radius is None:
                    radius = .008
                elif isinstance(radius, (int, float)) and radius > 0:
                    # Pose-bone local Y is the longitudinal axis in Blender.
                    radial = world[:, :3] @ np.asarray(bone.matrix)[:3, (0, 2)]
                    radius *= np.linalg.norm(radial, axis=0).max()
                else:
                    raise ValueError(tr("The nedo_radius on {name} must be positive").format(name=name))
                out[row, 2, :2] = radius, digit
                row += 1
        if (not np.isfinite(out).all() or np.any(out[:, 2, 0] <= 0) or
                np.any(np.sum((out[:, 1] - out[:, 0]) ** 2, axis=1) < 1e-16)):
            raise ValueError(tr("Invalid finger capsule dimensions or position. Check proxy scale and animation"))
        return out
