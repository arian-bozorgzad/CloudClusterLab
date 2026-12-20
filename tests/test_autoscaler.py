import pytest
from simulator import Simulation, SimulationConfig, Task


def test_scale_up_delay_cooldown_and_maximum():
    tasks = [Task(i, 0, 4, 8, 100) for i in range(50)]
    config = SimulationConfig(task_count=50, server_configuration='small', autoscaling=True,
        scale_up_threshold=1, startup_delay=7, cooldown=10)
    sim = Simulation(config, tasks).run()
    actions = sim.autoscaler.actions
    up = [a for a in actions if a['action'] == 'up']
    assert len(up) == 5
    assert max(h['active_servers'] for h in sim.history) == 10
    assert all(b['time'] - a['time'] >= config.cooldown for a, b in zip(actions, actions[1:]))
    for action in up:
        assigned = [t for t in sim.tasks if t.assigned_server == action['server_id']]
        assert min(t.start_time for t in assigned) >= action['time'] + config.startup_delay
    assert sim.completed == 50


def test_scale_down_minimum_and_no_busy_shutdown():
    # Long final gap allows scale down to be observed before the final completion.
    tasks = [Task(0, 0, 8, 16, 80), Task(1, 150, 8, 16, 1)]
    sim = Simulation(SimulationConfig(task_count=2, server_count=10, autoscaling=True,
        server_configuration='mixed', idle_threshold=10, cooldown=5), tasks).run()
    down = [a for a in sim.autoscaler.actions if a['action'] == 'down']
    assert len(down) == 5
    assert min(h['active_servers'] for h in sim.history) == 5
    assert all(not (t.assigned_server == a['server_id'] and t.start_time <= a['time'] < t.completion_time)
               for a in down for t in sim.tasks)
    assert any(s.state == 'active' and s.cpu_capacity == 8 for s in sim.servers)


def test_disabled_scaling_keeps_fleet_fixed():
    sim = Simulation(SimulationConfig(task_count=30, arrival_rate=10)).run()
    assert not sim.autoscaler.actions
    assert {h['active_servers'] for h in sim.history} == {5}


def test_scale_up_prefers_type_for_head():
    sim = Simulation(SimulationConfig(task_count=1, autoscaling=True, scale_up_threshold=1),
                     [Task(0, 10, 6, 12, 1)])
    sim.queue.append(sim.tasks[0])
    sim.autoscaler.check()
    assert sim.servers[5].state == 'off'  # Small cannot fit this task.
    assert sim.servers[6].state == 'starting'
