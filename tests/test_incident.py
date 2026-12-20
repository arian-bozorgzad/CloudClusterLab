import json
from dataclasses import replace

import pytest
from simulator import Simulation, SimulationConfig, Task
from simulator.scheduler import ALGORITHMS
from simulator.workload import generate_workload
from analysis.metrics import calculate_metrics
from scenario import demo_tasks, load_scenario, save_scenario


def test_retry_releases_resources_and_restarts():
    cfg = SimulationConfig(task_count=4, server_configuration='small', failure_time=3)
    sim = Simulation(cfg, demo_tasks(), capture_replay=True).run()
    job = sim.tasks[0]
    assert job.attempts == 2
    assert job.completion_time == 15
    assert sim.completed == 4 and sim.failed == 0
    failure = next(f for f in sim.replay if f['event'] == 'server_failure')
    assert failure['servers'][0]['state'] == 'failed'
    assert failure['servers'][0]['cpu_used'] == 0
    assert 0 in failure['queue']
    assert all(not server.running_tasks for server in sim.servers)
    assert sum(e['event'] == 'complete' and e['task_id'] == 0 for e in sim.events) == 1


def test_mark_failed_stops_even_when_every_task_fails():
    cfg = SimulationConfig(task_count=1, failure_time=2, retry_failed=False)
    sim = Simulation(cfg, [Task(0, 0, 1, 1, 10)]).run()
    assert sim.completed == 0 and sim.failed == 1
    assert sim.env.now == 2
    assert sim.tasks[0].failed_at == 2
    assert sim.tasks[0].completion_time is None
    assert not sim.servers[0].running_tasks


def test_retry_wait_counts_both_queue_periods():
    cfg = SimulationConfig(task_count=5, server_configuration='small', failure_time=2,
                           repair_delay=3)
    tasks = [Task(i, 0, 4, 8, 10) for i in range(5)]
    sim = Simulation(cfg, tasks).run()
    assert sim.tasks[0].completion_time == 15
    assert sim.tasks[0].waiting_time == 3
    metrics = calculate_metrics(sim)
    assert metrics['average_queue_length'] * sim.env.now == pytest.approx(
        sum(t.waiting_time for t in sim.tasks))


@pytest.mark.parametrize('algorithm', ALGORITHMS)
@pytest.mark.parametrize('queue', ['FCFS', 'Backfill'])
@pytest.mark.parametrize('scaling', [False, True])
@pytest.mark.parametrize('retry', [False, True])
def test_incident_under_all_policies(algorithm, queue, scaling, retry):
    config = SimulationConfig(task_count=40, seed=23, arrival_rate=3,
                              algorithm=algorithm, queue_policy=queue, autoscaling=scaling,
                              failure_time=7, retry_failed=retry)
    sim = Simulation(config, capture_replay=True).run()
    assert sim.completed + sim.failed == 40
    assert all(not server.running_tasks for server in sim.servers)
    for state in sim.replay:
        for server in state['servers']:
            assert 0 <= server['cpu_used'] <= server['cpu_capacity']
            assert 0 <= server['ram_used'] <= server['ram_capacity']
            if server['state'] != 'active':
                assert not server['tasks']
        allocated = [task for s in state['servers'] for task in s['tasks']]
        assert len(allocated) == len(set(allocated))
    assert calculate_metrics(sim)['average_queue_length'] * sim.env.now == pytest.approx(
        sum(t.waiting_time for t in sim.tasks))


def test_seed_and_scenario_round_trip():
    config = SimulationConfig(task_count=30, workload_profile='spike', failure_time=5)
    tasks = generate_workload(config)
    assert generate_workload(config) == tasks
    normal = generate_workload(replace(config, workload_profile='normal'))
    assert tasks[-1].arrival_time < normal[-1].arrival_time
    saved = save_scenario(config, tasks)
    loaded, loaded_tasks = load_scenario(saved)
    assert loaded == config and loaded_tasks == tasks
    assert Simulation(config, tasks).run().events == Simulation(loaded, loaded_tasks).run().events
    bad = json.loads(saved)
    bad['tasks'][0]['cpu'] = 900
    with pytest.raises(ValueError):
        load_scenario(json.dumps(bad))


def test_failure_before_arrival_and_after_completion():
    config = SimulationConfig(task_count=1, failure_time=0, repair_delay=1)
    sim = Simulation(config, [Task(0, 2, 1, 1, 3)]).run()
    assert sim.tasks[0].attempts == 1
    assert any(e['event'] == 'server_repair' for e in sim.events)
    late = Simulation(replace(config, failure_time=99), [Task(0, 2, 1, 1, 3)]).run()
    assert late.env.now == 5
    assert not any(e['event'] == 'server_failure' for e in late.events)


def test_zero_time_terminal_failure():
    config = SimulationConfig(task_count=1, failure_time=0, retry_failed=False)
    sim = Simulation(config, [Task(0, 0, 1, 1, 3)]).run()
    assert sim.failed == 1 and sim.env.now == 0
    assert calculate_metrics(sim)['throughput'] == 0


@pytest.mark.parametrize('retry', [False, True])
def test_completion_wins_exact_failure_tie(retry):
    cfg = SimulationConfig(task_count=2, failure_time=5, retry_failed=retry)
    tasks = [Task(0, 0, 1, 1, 5), Task(1, 0, 1, 1, 10)]
    sim = Simulation(cfg, tasks).run()
    assert sim.tasks[0].completion_time == 5
    assert sim.tasks[0].attempts == 1
    assert sim.tasks[1].status == ('completed' if retry else 'failed')
    events = [e['event'] for e in sim.events if e['time'] == 5]
    assert events.index('complete') < events.index('server_failure')
    assert all(not s.running_tasks for s in sim.servers)


def test_undefined_response_metric_json_and_chart():
    import pandas as pd
    import matplotlib.pyplot as plt
    from analysis.visualization import comparison_plot
    cfg = SimulationConfig(task_count=1, failure_time=2, retry_failed=False)
    sim = Simulation(cfg, [Task(0, 0, 1, 1, 10)]).run()
    metrics = calculate_metrics(sim)
    assert metrics['average_response_time'] is None
    json.dumps(metrics, allow_nan=False)
    fig = comparison_plot(pd.DataFrame([metrics]), 'average_response_time')
    assert any(t.get_text() == 'N/A' for t in fig.axes[0].texts)
    plt.close(fig)
