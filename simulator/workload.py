"""Independent seeded workload generation, shared across experiments of this project."""
import numpy as np
from .models import SimulationConfig, Task


def generate_workload(config: SimulationConfig) -> list[Task]:
    rng = np.random.default_rng(config.seed)
    intervals = rng.exponential(1 / config.arrival_rate, config.task_count)
    if config.workload_profile == 'spike':
        # Compress the middle third of the arrivals to simulate a burst
        intervals[config.task_count // 3:2 * config.task_count // 3] /= 5
    arrivals = np.cumsum(intervals)
    max_cpu, max_ram = (4, 8) if config.server_configuration == 'small' else (8, 16)
    cpu_choices = [x for x in (1, 2, 4, 6) if x <= max_cpu]
    ram_choices = [x for x in (1, 2, 4, 8, 12) if x <= max_ram]
    tasks = [Task(i, float(arrival), int(rng.choice(cpu_choices)),
                 int(rng.choice(ram_choices)), float(rng.uniform(4, 16)))
            for i, arrival in enumerate(arrivals)]
    if config.workload_profile == 'mixed':
        for task in tasks:
            if task.task_id % 4 == 0:
                task.cpu, task.ram, task.duration = max_cpu, max_ram, 24.0
    return tasks
