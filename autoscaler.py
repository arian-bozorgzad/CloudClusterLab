"""Periodic, threshold-based scaling with a single shared cooldown."""
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from .engine import Simulation


class Autoscaler:
    MIN_SERVERS = 5
    MAX_SERVERS = 10

    def __init__(self, simulation: 'Simulation'):
        self.sim = simulation
        self.last_action = float('-inf')
        self.actions: list[dict] = []
        self.startups = {}

    def run(self):
        while True:
            yield self.sim.env.timeout(self.sim.config.check_interval)
            self.check()

    def check(self) -> None:
        sim, now = self.sim, self.sim.env.now
        if now - self.last_action < sim.config.cooldown:
            return
        active = [s for s in sim.servers if s.state == 'active']
        powered = [s for s in sim.servers if s.state != 'off']
        off = [s for s in sim.servers if s.state == 'off']
        if len(sim.queue) >= sim.config.scale_up_threshold and len(powered) < self.MAX_SERVERS:
            # Prefer a server that can fit the FCFS head task at full capacity.
            candidates = [s for s in off if s.fits_type(sim.queue[0])]
            if candidates:
                server = candidates[0]
                server.state = 'starting'
                self.record('up', server.server_id)
                sim.log('scale_up', server_id=server.server_id)
                sim.env.process(self.start(server))
                sim.snapshot()
        elif not sim.queue and len(active) > self.MIN_SERVERS:
            for server in reversed(active):
                # Preserve an active type that can fit every workload task.
                remaining = [s for s in active if s is not server]
                safe = all(any(s.fits_type(t) for s in remaining) for t in sim.tasks)
                if (not server.running_tasks and safe
                        and now - server.idle_since >= sim.config.idle_threshold):
                    server.state = 'off'
                    self.record('down', server.server_id)
                    sim.log('scale_down', server_id=server.server_id)
                    sim.snapshot()
                    break

    def record(self, action: str, server_id: int) -> None:
        self.last_action = self.sim.env.now
        self.actions.append({'time': self.last_action, 'action': action, 'server_id': server_id})

    def start(self, server):
        token = object()
        self.startups[server.server_id] = token
        yield self.sim.env.timeout(self.sim.config.startup_delay)
        if self.startups.get(server.server_id) is not token or server.state != 'starting':
            return
        self.startups.pop(server.server_id)
        server.state = 'active'
        server.idle_since = self.sim.env.now
        self.sim.log('server_ready', server_id=server.server_id)
        self.sim.dispatch()
        self.sim.snapshot()
