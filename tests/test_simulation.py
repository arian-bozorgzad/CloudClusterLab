from dataclasses import replace
import numpy as np
import pandas as pd
import pytest
from simulator import Simulation, SimulationConfig, Task, Server
from simulator.scheduler import ALGORITHMS
from simulator.workload import generate_workload
from analysis.metrics import calculate_metrics
from analysis.experiments import compare_algorithms


def test_resource_limits_and_release():
    server = Server(0, 4, 8)
    a, b = Task(0, 0, 3, 2, 1), Task(1, 0, 1, 6, 1)
    server.allocate(a)
    with pytest.raises(ValueError):
        server.allocate(Task(2, 0, 2, 1, 1))
    with pytest.raises(ValueError):
        server.allocate(Task(3, 0, 1, 7, 1))
    server.allocate(b)
    assert server.available_cpu == server.available_ram == 0
    server.release(a, 1)
    server.release(b, 2)
    assert (server.available_cpu, server.available_ram, server.idle_since) == (4, 8, 2)


@pytest.mark.parametrize('configuration', ['small', 'large', 'mixed'])
@pytest.mark.parametrize('rate', [0.02, 8.0])
@pytest.mark.parametrize('scaling', [False, True])
@pytest.mark.parametrize('algorithm', ALGORITHMS)
def test_full_lifecycle_and_capacity(configuration, rate, scaling, algorithm):
    config = SimulationConfig(task_count=45, arrival_rate=rate,
        server_configuration=configuration, autoscaling=scaling, algorithm=algorithm)
    sim = Simulation(config).run()
    assert sim.completed == 45 and not sim.queue
    assert all(not s.running_tasks for s in sim.servers)
    assert all(t.status == 'completed' and t.start_time >= t.arrival_time
               and t.completion_time - t.start_time == pytest.approx(t.duration) for t in sim.tasks)
    # Independently reconstruct allocations from the event log, including same-time ordering.
    used = {s.server_id: [0, 0] for s in sim.servers}
    tasks = {t.task_id: t for t in sim.tasks}
    for event in sim.events:
        if event['event'] not in ('start', 'complete'):
            continue
        task = tasks[event['task_id']]
        sign = 1 if event['event'] == 'start' else -1
        server = sim.servers[event['server_id']]
        used[server.server_id][0] += sign * task.cpu
        used[server.server_id][1] += sign * task.ram
        assert 0 <= used[server.server_id][0] <= server.cpu_capacity
        assert 0 <= used[server.server_id][1] <= server.ram_capacity
    metrics = calculate_metrics(sim)
    assert metrics['completed_tasks'] == 45
    assert metrics['throughput'] == pytest.approx(45 / sim.env.now)
    for name in ('average_cpu_utilization', 'average_ram_utilization'):
        assert 0 <= metrics[name] <= 1
    assert all(np.isfinite(v) for v in metrics.values() if isinstance(v, (int, float)))
    assert all(5 <= h['active_servers'] <= 10 for h in sim.history)
    assert all(h['active_servers'] + h['starting_servers'] <= 10 for h in sim.history)
    # Queue area must equal the sum of all individual waiting times.
    assert metrics['average_queue_length'] * sim.env.now == pytest.approx(sum(t.waiting_time for t in sim.tasks))


def test_hand_calculated_metrics_and_strict_fcfs():
    tasks = [Task(i, 0, 4, 8, 10) for i in range(5)]
    tasks += [Task(5, 1, 4, 8, 2), Task(6, 2, 1, 1, 1)]
    sim = Simulation(SimulationConfig(task_count=7, server_configuration='small'), tasks).run()
    metrics = calculate_metrics(sim)
    assert [t.start_time for t in sim.tasks] == [0, 0, 0, 0, 0, 10, 10]
    assert metrics['duration'] == 12
    assert metrics['average_waiting_time'] == pytest.approx(17 / 7)
    assert metrics['average_response_time'] == pytest.approx(70 / 7)
    assert metrics['average_queue_length'] == pytest.approx(17 / 12)
    assert metrics['average_cpu_utilization'] == pytest.approx(209 / 240)
    assert metrics['average_ram_utilization'] == pytest.approx(417 / 480)
    assert metrics['maximum_queue_length'] == 2


def test_no_backfill_around_blocked_head():
    tasks = [Task(i, 0, 3, 1, 10) for i in range(5)]
    tasks += [Task(5, 1, 4, 8, 2), Task(6, 2, 1, 1, 1)]
    sim = Simulation(SimulationConfig(task_count=7, server_configuration='small'), tasks).run()
    assert sim.tasks[6].start_time == 10  # Could fit earlier, but must wait behind task 5.


def test_workload_reproducibility_and_independent_runs():
    config = SimulationConfig(task_count=30)
    assert generate_workload(config) == generate_workload(config)
    assert generate_workload(config) != generate_workload(replace(config, seed=7))
    workload = generate_workload(config)
    a = Simulation(config, workload).run()
    b = Simulation(config, workload).run()
    pd.testing.assert_frame_equal(a.task_frame(), b.task_frame())
    assert all(t.status == 'created' for t in workload)
    _, runs = compare_algorithms(config)
    specifications = ['task_id', 'arrival_time', 'cpu', 'ram', 'duration']
    for sim in runs.values():
        pd.testing.assert_frame_equal(a.task_frame()[specifications], sim.task_frame()[specifications])


@pytest.mark.parametrize('changes', [{'task_count': 0}, {'server_count': 4}, {'arrival_rate': 0},
    {'arrival_rate': float('nan')}, {'seed': -1}, {'startup_delay': 0}, {'algorithm': 'wrong'}])
def test_invalid_config(changes):
    with pytest.raises(ValueError):
        SimulationConfig(**changes)


def test_invalid_workload_and_rerun():
    config = SimulationConfig(task_count=1, server_configuration='small')
    for task in [Task(0, 0, 5, 1, 1), Task(0, 0, 1, 1, -1), Task(0, -1, 1, 1, 1)]:
        with pytest.raises(ValueError):
            Simulation(config, [task])
    sim = Simulation(config, [Task(0, 0, 1, 1, 2)]).run()
    assert sim.env.now == 2
    with pytest.raises(RuntimeError):
        sim.run()
