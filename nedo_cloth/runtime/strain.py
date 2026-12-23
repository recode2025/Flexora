"""Measure tensile load in parallel on the current NeDO surface.

One Warp thread per original bond. Corner indices stay fixed through splits,
while the model's face indices track the two sides of the crack. Keep the CPU
implementation as a reference and avoid compiling a kernel for small examples.
"""
import numpy as np
import torch
import warp as wp

from nedo.warp_utils import KernelLauncher, warp_stream


@wp.func
def _opening(delta: wp.vec3, tangent: wp.vec3):
    shear = wp.dot(delta, tangent)
    normal = wp.sqrt(wp.max(wp.dot(delta, delta) - shear * shear, 0.0))
    extension = wp.max(normal - 1.0, 0.0)
    return extension * extension + 0.10 * shear * shear


@wp.kernel(enable_backward=False)
def _surface(x: wp.array[wp.vec3], faces: wp.array[int], corners: wp.array[wp.vec4i],
             metric: wp.array[wp.vec4], result: wp.array[float]):
    i = wp.tid()
    c = corners[i]
    rest = metric[i]
    origin = x[faces[c[0]]]
    edge = x[faces[c[1]]] - origin
    axis = edge / wp.max(wp.length(edge), 1.0e-12)
    a = (x[faces[c[2]]] - origin - edge * rest[0]) * rest[2]
    b = (x[faces[c[3]]] - origin - edge * rest[1]) * rest[3]
    result[i] = wp.sqrt(0.5 * (_opening(a, axis) + _opening(b, axis)))


@wp.kernel(enable_backward=False)
def _strands(x: wp.array[wp.vec3], edges: wp.array[wp.vec2i],
             pitch: wp.array[float], result: wp.array[float]):
    i = wp.tid()
    e = edges[i]
    result[i] = wp.max(wp.length(x[e[0]] - x[e[1]]) / pitch[i] - 1.0, 0.0)


class Strain:
    def __init__(self, top, device):
        self.net = top.cfg.yarn
        self.launcher = KernelLauncher()
        self.output = torch.empty(len(top.bonds), dtype=torch.float32, device=device)
        self.host = torch.empty_like(self.output, device="cpu", pin_memory=True)
        if self.net:
            self.edges = torch.as_tensor(top.bonds, dtype=torch.int32, device=device)
            self.pitch = torch.as_tensor(top.pitch, dtype=torch.float32, device=device)
        else:
            c = top.corners
            corners = np.column_stack((c[:, 0, :2], c[:, :, 2]))
            self.corners = torch.as_tensor(corners, dtype=torch.int32, device=device)
            metric = np.column_stack((top.q, top.inv_h))
            self.metric = torch.as_tensor(metric, dtype=torch.float32, device=device)

    def measure(self, x, faces):
        with wp.ScopedStream(warp_stream(x.device), sync_enter=False, sync_exit=False):
            if self.net:
                self.launcher.launch(_strands, len(self.output), [
                    (x, wp.vec3), (self.edges, wp.vec2i), self.pitch, self.output])
            else:
                self.launcher.launch(_surface, len(self.output), [
                    (x, wp.vec3), faces.int().reshape(-1), (self.corners, wp.vec4i),
                    (self.metric, wp.vec4), self.output])
        return self.host.copy_(self.output).numpy()
