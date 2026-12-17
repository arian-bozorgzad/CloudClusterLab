"""SimPy events(des) with a configurable task queue and explicit resource reservations."""
from collections import deque
from dataclasses import asdict
import math
import pandas as pd
import simpy
from .models import SimulationConfig, Task, make_servers
from .scheduler import Scheduler
from .workload import generate_workload
from .autoscaler import Autoscaler


class Simulation:
    def __init__(self, config: SimulationConfig, workload: list[Task] | None = None,
                 capture_replay: bool = False):
        self.config = config
        self.env = simpy.Environment()
        source = generate_workload(config) if workload is None else workload
        # Copy input specifications only: comparisons cannot mutate one another.
        self.tasks = [Task(t.task_id, t.arrival_time, t.cpu, t.ram, t.duration) for t in source]
        self.servers = make_servers(config)
        self.validate_tasks()
        self.queue: deque[Task] = deque()
        self.scheduler = Scheduler(config.algorithm, config.seed)
        self.autoscaler = Autoscaler(self)
        self.head_bypasses = 0
        self.bypasses = []
        self.completed = 0
        self.failed = 0
        self.processes = {}
        self.capture_replay = capture_replay
        self.replay = []
        self.done = self.env.event()
        self.history: list[dict] = []
        self.events: list[dict] = []
        self.has_run = False

    def validate_tasks(self) -> None:
        if len(self.tasks) != self.config.task_count:
            raise ValueError('Workload length must match task count!!')
        if len({t.task_id for t in self.tasks}) != len(self.tasks):
            raise ValueError('Task IDs must be unique !!')
        for t in self.tasks:
            if (not all(math.isfinite(x) for x in (t.arrival_time, t.duration, t.cpu, t.ram))
                    or t.arrival_time < 0 or min(t.duration, t.cpu, t.ram) <= 0):
                raise ValueError('Invalid task specification ')
            if not any(s.state == 'active' and s.fits_type(t) for s in self.servers):
                raise ValueError('Each task must fit an initially active server type')
        self.tasks.sort(key=lambda t: (t.arrival_time, t.task_id))

    def log(self, event: str, task: Task | None = None, server_id=None) -> None:
        row = {'time': self.env.now, 'event': event,
               'task_id': task.task_id if task else None,
               'server_id': server_id if server_id is not None else
                            (task.assigned_server if task else None)}
        self.events.append(row)
        if self.capture_replay:
            self.replay.append({
                **row, 'queue': [t.task_id for t in self.queue],
                'servers': [{'server': s.server_id, 'state': s.state,
                             'cpu_used': s.cpu_capacity - s.available_cpu,
                             'cpu_capacity': s.cpu_capacity,
                             'ram_used': s.ram_capacity - s.available_ram,
                             'ram_capacity': s.ram_capacity,
                             'tasks': list(s.running_tasks)} for s in self.servers],
                'tasks': [{'task_id': t.task_id, 'status': t.status,
                           'server_id': t.assigned_server, 'attempts': t.attempts}
                          for t in self.tasks]})

    def arrivals(self):
        for task in self.tasks:
            yield self.env.timeout(task.arrival_time - self.env.now)
            task.status = 'waiting'
            self.queue.append(task)
            self.log('arrival', task)
            self.snapshot()  # Preserve instant  peak queue lengths.
            self.dispatch()
            self.snapshot()

    def dispatch(self) -> None:
        while self.queue:
            task = self.queue[0]
            server = self.scheduler.select(task, self.servers)
            if server is None:
                if self.config.queue_policy == 'FCFS' or self.head_bypasses >= 2:
                    break
                head = task
                task = next((candidate for candidate in self.queue
                             if any(s.can_fit(candidate) for s in self.servers)), None)
                if task is None:
                    break
                server = self.scheduler.select(task, self.servers)
                self.queue.remove(task)
                self.head_bypasses += 1
                self.bypasses.append(dict(time=self.env.now, head=head.task_id,
                                          passing=task.task_id, count=self.head_bypasses))
            else:
                self.queue.popleft()
                self.head_bypasses = 0
            server.allocate(task)
            if task.start_time is None:
                task.start_time = self.env.now
            if task.requeued_at is not None:
                task.retry_wait += self.env.now - task.requeued_at
                task.requeued_at = None
            task.assigned_server = server.server_id
            task.status = 'running'
            task.attempts += 1
            self.log('start', task)
            self.processes[task.task_id] = self.env.process(self.execute(task, server))

    def execute(self, task, server):
        try:
            yield self.env.timeout(task.duration)
        except simpy.Interrupt:
         # The failure handler owns resource release and requeueing. so it must return 

            return
        server.release(task, self.env.now)
        self.processes.pop(task.task_id)
        task.completion_time = self.env.now
        task.status = 'completed'
        self.completed += 1
        self.log('complete', task)
        self.dispatch()
        self.snapshot()
        self.finish_if_done()

    def finish_if_done(self):
        if self.completed + self.failed == len(self.tasks) and not self.done.triggered:
            self.done.succeed()


    def incident(self):
        yield self.env.timeout(self.config.failure_time)
        # Let already scheduled events at this time finish before the outage happenss.
        # in particular, a task whose service ends now has completed successfully.
        yield self.env.timeout(0)
        server = self.servers[self.config.failure_server]
        previous_state = server.state
        server.state = 'failed'
        self.autoscaler.startups.pop(server.server_id, None)
        # interrupt all affected tasks before allowing any new dispatch.
        interrupted = list(server.running_tasks.values())
        for task in interrupted:
            self.processes.pop(task.task_id).interrupt()
            server.release(task, self.env.now)
            if self.config.retry_failed and task.attempts == 1:
                task.status = 'waiting'
                task.requeued_at = self.env.now
                task.assigned_server = None
                self.queue.append(task)
            else:
                task.status = 'failed'
                task.failed_at = self.env.now
                self.failed += 1
        self.log('server_failure', server_id=server.server_id)
        for task in interrupted:
            self.log('requeue' if task.status == 'waiting' else 'task_failed',
                     task, server_id=server.server_id)
        self.snapshot()
        self.dispatch()
        self.snapshot()
        self.finish_if_done()
        yield self.env.timeout(self.config.repair_delay)
        # A failed standby stays off after repair.! A starting server becomes active.
        server.state = 'off' if previous_state == 'off' else 'active'
        server.idle_since = self.env.now
        self.log('server_repair', server_id=server.server_id)
        self.dispatch()
        self.snapshot()

    def snapshot(self) -> None:
        active = [s for s in self.servers if s.state == 'active']
        cpu_capacity = sum(s.cpu_capacity for s in active)
        ram_capacity = sum(s.ram_capacity for s in active)
        cpu_used = sum(s.cpu_capacity - s.available_cpu for s in active)
        ram_used = sum(s.ram_capacity - s.available_ram for s in active)
        self.history.append({
            'time': float(self.env.now), 'queue_length': len(self.queue),
            'active_servers': len(active),
            'starting_servers': sum(s.state == 'starting' for s in self.servers),
            'cpu_used': cpu_used, 'ram_used': ram_used,
            'cpu_capacity': cpu_capacity, 'ram_capacity': ram_capacity,
            'cpu_utilization': cpu_used / cpu_capacity if cpu_capacity else 0.0,
            'ram_utilization': ram_used / ram_capacity if ram_capacity else 0.0,
            'completed_tasks': self.completed, 'failed_tasks': self.failed})

    def run(self) -> 'Simulation':
        if self.has_run:
            raise RuntimeError('Create a new Simulation for each run')
        self.has_run = True
        if self.capture_replay:
            self.log('initial')
        self.snapshot()
        self.env.process(self.arrivals())
        if self.config.failure_time is not None:
            self.env.process(self.incident())
        if self.config.autoscaling:
            self.env.process(self.autoscaler.run())
        self.env.run(until=self.done)
        return self

    def task_frame(self) -> pd.DataFrame:
        rows = []
        for task in self.tasks:
            row = asdict(task)
            row['waiting_time'] = task.waiting_time
            row['response_time'] = (None if task.completion_time is None
                                    else task.completion_time - task.arrival_time)
            rows.append(row)
        return pd.DataFrame(rows)
