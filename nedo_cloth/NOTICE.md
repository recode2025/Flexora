# NeDO Cloth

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

The only integration change within the upstream engine is in
nedo/nn/fused.py. It supports an active prefix for pooling and a dynamic
padded vertex stride to avoid repeated Triton compilation on mesh changes.
The original network weights are unchanged.

This integration adds heuristic material parameters and breakable yarns.
It has no affiliation with or endorsement by the upstream project.
Third-party Python runtime packages are installed separately.
