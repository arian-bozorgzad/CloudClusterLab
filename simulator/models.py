"""Plain data models and resource accounting.  base classes for the whole project , defined types for variables too """
from dataclasses import dataclass, field
import math


@dataclass
class Task:
    task_id: int
    arrival_time: float
    cpu: int

    #gpu ? : adding it later 
    ram: int
    duration: float
    start_time: float | None = None
    completion_time: float | None = None
    assigned_server: int | None = None
    status: str = 'created'
    attempts: int = 0
    retry_wait: float = 0.0
    requeued_at: float | None = None
    failed_at: float | None = None

    @property
    def waiting_time(self) -> float | None:
        return (None if self.start_time is None else
                self.start_time - self.arrival_time + self.retry_wait)

#this will be a abstract version of a real server 
@dataclass
class Server:
    server_id: int
    cpu_capacity: int
    ram_capacity: int
    state: str = 'active'
    running_tasks: dict[int, Task] = field(default_factory=dict)
    idle_since: float = 0.0

    @property
    def available_cpu(self) -> int:
        return self.cpu_capacity - sum(t.cpu for t in self.running_tasks.values())

    @property
    def available_ram(self) -> int:
        return self.ram_capacity - sum(t.ram for t in self.running_tasks.values())

    @property
    def cpu_utilization(self) -> float:
        return 1 - self.available_cpu / self.cpu_capacity

    @property
    def ram_utilization(self) -> float:
        return 1 - self.available_ram / self.ram_capacity

    def fits_type(self, task: Task) -> bool:
        return task.cpu <= self.cpu_capacity and task.ram <= self.ram_capacity

    def can_fit(self, task: Task) -> bool:
        return (self.state == 'active' and task.cpu <= self.available_cpu
                and task.ram <= self.available_ram)

    def allocate(self, task: Task) -> None:
        if task.cpu <= 0 or task.ram <= 0 or not self.can_fit(task):
            raise ValueError('Task does not fit server resources')
        if task.task_id in self.running_tasks:
            raise ValueError('Task is already running')
        self.running_tasks[task.task_id] = task

    def release(self, task: Task, now: float) -> None:
        del self.running_tasks[task.task_id]
        if not self.running_tasks:
            self.idle_since = now


@dataclass(frozen=True)
class SimulationConfig:
    task_count: int = 300
    server_count: int = 5
    arrival_rate: float = 1.0
    seed: int = 42
    algorithm: str = 'First Fit'
    autoscaling: bool = False
    server_configuration: str = 'mixed'
    scale_up_threshold: int = 5
    idle_threshold: float = 20.0
    cooldown: float = 10.0
    startup_delay: float = 3.0
    check_interval: float = 5.0

    queue_policy: str = 'FCFS'
    workload_profile: str = 'normal'
    failure_time: float | None = None
    failure_server: int = 0
    repair_delay: float = 10.0
    retry_failed: bool = True

    def __post_init__(self) -> None:
        if self.queue_policy not in ('FCFS', 'Backfill'):
            raise ValueError('Unknown queue policy')
        if self.workload_profile not in ('normal', 'spike', 'mixed'):
            raise ValueError('Unknown workload profile')
        from .scheduler import ALGORITHMS
        if not isinstance(self.task_count, int) or self.task_count < 1:
            raise ValueError('task_count must be a positive integer')
        if not isinstance(self.server_count, int) or not 5 <= self.server_count <= 10:
            raise ValueError('server_count must be between 5 and 10')
        if not isinstance(self.failure_server, int) or not 0 <= self.failure_server < self.server_count:
            raise ValueError('Failure server must be initially active')
        if self.failure_time is not None and (not math.isfinite(self.failure_time) or self.failure_time < 0):
            raise ValueError('Failure time must be finite and nonnegative')
        if not math.isfinite(self.repair_delay) or self.repair_delay <= 0:
            raise ValueError('Repair delay must be finite and positive')
        if not isinstance(self.retry_failed, bool):
            raise ValueError('retry_failed must be true or false')
        if self.algorithm not in ALGORITHMS:
            raise ValueError('Unknown algorithm')
        if self.server_configuration not in ('small', 'large', 'mixed'):
            raise ValueError('Unknown server configuration')
        if not isinstance(self.seed, int) or self.seed < 0:
            raise ValueError('seed must be a nonnegative integer')
        if not isinstance(self.scale_up_threshold, int) or self.scale_up_threshold < 1:
            raise ValueError('scale_up_threshold must be positive')
        for name in ('arrival_rate', 'idle_threshold', 'cooldown', 'startup_delay', 'check_interval'):
            value = getattr(self, name)
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f'{name} must be finite and positive')


def make_servers(config: SimulationConfig) -> list[Server]:
    servers = []
    for i in range(10):
        large = config.server_configuration == 'large' or (
            config.server_configuration == 'mixed' and i % 2 == 0)
        servers.append(Server(i, 8 if large else 4, 16 if large else 8,
                              'active' if i < config.server_count else 'off'))
    return servers
