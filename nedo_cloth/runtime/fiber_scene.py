"""One simultaneous contact solve for the yarn objects in a Blender take."""
from math import gcd
from weakref import proxy

import torch
import warp as wp

from nedo.warp_utils import warp_stream
from .filament_contact import FilamentContacts


class FiberScene:
    """Share only contact data. Every object keeps its own NeDO network
    state, anchors, material, damage, and cache coordinates in world space.
    """

    def __init__(self, members):
        if not members:
            raise ValueError("Missing filament objects")
        self.members = [proxy(f) for f in members]
        first = members[0]
        self.device = first.device
        self.iterations = max(f.top.cfg.fiber_iterations for f in members)
        # Tight folds may need another full query as the outer layer
        # separates. The GPU exits immediately when all gaps are clear.
        self.clearance_limit = 44*self.iterations
        self.revisions = {}
        if len(members) == 1:
            cfg = first.top.cfg
            self.x, self.prev = first.x, first.prev
            self.contacts = FilamentContacts(
                first.x, first.links, first.owner, first.inv, first.n, first.radius, cfg.fiber_friction,
                graph=cfg.graph, fingers=first.fingers, yarn_radius=cfg.radius,
                endpoints=first.endpoints, mobility=first.mobility)
        else:
            self._pack(members)
        self.contacts.clearance_reserve = min(192, self.clearance_limit)
        packets = iter(self.contacts.finger_ranges)
        start = 0
        for f in members:
            f.scene = self
            f.contacts = self.contacts
            f.dirty = self.contacts.dirty[start:start+len(f.x)]
            f.packet = None
            if f.fingers is not None:
                *_, offset, length = next(packets)
                f.packet = self.contacts.packet[offset:offset+length]
            start += len(f.x)
        # Relax crossings *together* before measuring the reference arcs.
        self.contacts.solve(self.x, self.x, len(self.x), self.clearance_limit, sweep=False, collect=False)
        for f in members:
            f.relaxed()

    def _pack(self, members):
        # The common divisor partitions all sections exactly. Even a
        # 3-ply knit against an 8-ply net needs no padding or fake edges.
        self.width = gcd(*(f.n for f in members))
        particles = sum(len(f.x) for f in members)
        segments = sum(len(f.endpoints) for f in members)
        if max(particles, segments, sum(2*len(f.spans) for f in members)) >= 2**31:
            raise ValueError("联合微纤维网格超过索引上限，请降低针数或股数")
        groups = segments//self.width
        self.x = torch.cat([f.x for f in members])
        self.prev = torch.empty_like(self.x)
        self.endpoints = members[0].links.new_empty((segments, 2))
        self.owners = members[0].links.new_empty(groups)
        self.mobility = self.x.new_empty(particles)
        radii = torch.empty_like(self.mobility)
        profiles = self.x.new_empty((groups, 4))
        self.parts = []
        ranges = []
        first = start = owner = 0
        for i, f in enumerate(members):
            cfg = f.top.cfg
            end = first + len(f.x)
            stop = start + len(f.endpoints)
            f.x, f.prev = self.x[first:end], self.prev[first:end]
            self.parts.append((first, end, start, stop, owner))
            radii[first:end].fill_(f.radius)
            if f.fingers is not None:
                ranges.append((start, stop-start, f.fingers, f.radius, cfg.radius))
            profiles[start//self.width:stop//self.width] = self.x.new_tensor(
                [f.radius, cfg.fiber_friction, i, cfg.radius])
            first, start = end, stop
            owner += 2*len(f.spans)
        self.sync()
        # For explicit particle endpoints the section buffer is used only
        # for its row count. No synthetic carrier links are needed.
        self.contacts = FilamentContacts(
            self.x, self.owners, self.owners, self.mobility, self.width, max(f.radius for f in members),
            1., graph=all(f.top.cfg.graph for f in members), profiles=profiles,
            endpoints=self.endpoints, mobility=self.mobility, finger_ranges=ranges, radii=radii)

    def sync(self):
        if len(self.members) == 1:
            return
        for i, (f, part) in enumerate(zip(self.members, self.parts)):
            stamp = f.failures, f.completed
            if self.revisions.get(i) == stamp:
                continue
            self.revisions[i] = stamp
            first, end, start, stop, owner = part
            torch.add(f.endpoints, first, out=self.endpoints[start:stop])
            # Local inverse masses were normalized independently. Restore
            # the physical mass ratio across different densities and counts.
            torch.mul(f.mobility, self.members[0].scale/f.scale, out=self.mobility[first:end])
            target = self.owners[start//self.width:stop//self.width]
            torch.add(f.owner[:, None].expand(-1, f.n//self.width), owner,
                      out=target.view(-1, f.n//self.width))

    def step(self, controls):
        self.sync()
        with wp.ScopedStream(warp_stream(self.device), sync_enter=False, sync_exit=False):
            for f, (state, _, packet) in zip(self.members, controls, strict=True):
                f.predict(state, packet)
            self.contacts.solve(self.x, self.prev, len(self.x), 1)
            if self.iterations > 1:
                for f in self.members:
                    f._stage(f._limit_strain)
                self.contacts.solve(self.x, self.prev, len(self.x), self.iterations-1, collect=False, reuse=True)
            for f, (state, solver, _) in zip(self.members, controls):
                f.feedback(state, solver)

    def finish(self):
        # Also resolves tips created at the very last damage check.
        self.sync()
        with wp.ScopedStream(warp_stream(self.device), sync_enter=False, sync_exit=False):
            self.contacts.tree.rebuild()
        for f in self.members:
            f.free[:f.particles].copy_(f.x[:f.particles])
        self.contacts.solve(self.x, self.x, len(self.x), self.clearance_limit, sweep=False, collect=False)
        for f in self.members:
            p = f.particles
            f.velocity[:p].add_(f.x[:p]-f.free[:p], alpha=1./f.top.cfg.dt)
