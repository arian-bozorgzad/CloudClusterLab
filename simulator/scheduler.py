"""Five server selectors; queue discipline will be handeld later by the engine files"""
import random
from .models import Server, Task

ALGORITHMS = ('Random', 'Round Robin', 'Least Loaded', 'First Fit', 'Best Fit')


class Scheduler:
    def __init__(self, algorithm: str, seed: int = 42):

        if algorithm not in ALGORITHMS:
            raise ValueError('Unknown scheduling algorithm . not valid!')
        self.algorithm = algorithm
        self.rng = random.Random(seed)
        self.next_id = 0

    def select(self, task: Task, servers: list[Server]) -> Server | None:
        ordered = sorted(servers, key=lambda s: s.server_id)
        feasible = [s for s in ordered if s.can_fit(task)]
        if not feasible:
            return None
        if self.algorithm == 'Random':
            return self.rng.choice(feasible)
        if self.algorithm == 'Round Robin':
            server = next((s for s in feasible if s.server_id >= self.next_id), feasible[0])
            self.next_id = (server.server_id + 1) % (ordered[-1].server_id + 1)
            return server
        if self.algorithm == 'Least Loaded':
            return min(feasible, key=lambda s: (s.cpu_utilization, s.server_id))
        if self.algorithm == 'Best Fit':
            return min(feasible, key=lambda s: (
                (s.available_cpu - task.cpu) / s.cpu_capacity
                + (s.available_ram - task.ram) / s.ram_capacity, s.server_id))
        return feasible[0]
