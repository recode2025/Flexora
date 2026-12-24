# Flexora

Independent Blender integration. The add-on UI, data bridge, fracture models,
GPU buffer management and playback code are licensed under GPL-3.0-or-later.
See LICENSE.

The engine folder in the installable package contains the official
[Neural Deformable Optimizer](https://github.com/zhojyu/nedo) implementation
by Jingyu Zhou, Chenyang Zhou, Junjie Cao, Miles Macklin and Anka He Chen,
revision 7fdfb8c074c44d8257089f992e37cb431ed58933, and its 2026-12-05
inference checkpoint. The original Apache License 2.0 is in engine/LICENSE.
The runtime retains the copyright notices for Newton collision code
(Copyright (c) 2025-2026 The Newton Developers).

Local changes to nedo/nn/fused.py support an active prefix for pooling,
a dynamic padded vertex stride and fixed device-specific Triton launch
settings. Changes to nedo/energy/kernels.py and nedo/energy/physical.py
provide optional order-independent force accumulation for inference.
The original network weights are unchanged.

This integration adds heuristic material parameters and breakable yarns,
axial filament friction, optional independent 3D strand dynamics with
continuous contact and friction, independent ply failure, simultaneous
contact between garments, and finger contact.
It has no affiliation with or endorsement by the upstream project.
Third-party Python runtime packages are installed separately. On Windows x64,
Install Runtime downloads a private CPython distribution from
[Astral python-build-standalone](https://github.com/astral-sh/python-build-standalone/releases/tag/20261215).
The add-on verifies its SHA-256 before extraction and preserves the included licenses.
