import pytest
from simulator import Server, Task
from simulator.scheduler import Scheduler, ALGORITHMS


@pytest.mark.parametrize('algorithm', ALGORITHMS)
def test_selects_only_feasible_active_server(algorithm):
    servers = [Server(0, 4, 8, 'off'), Server(1, 4, 8, 'starting'), Server(2, 8, 16)]
    assert Scheduler(algorithm).select(Task(0, 0, 6, 12, 1), servers).server_id == 2
    assert Scheduler(algorithm).select(Task(1, 0, 9, 1, 1), servers) is None


def test_policies_have_expected_choices():
    servers = [Server(0, 4, 8), Server(1, 8, 16)]
    servers[0].allocate(Task(99, 0, 2, 2, 1))
    task = Task(0, 0, 1, 1, 1)
    assert Scheduler('First Fit').select(task, servers).server_id == 0
    assert Scheduler('Least Loaded').select(task, servers).server_id == 1
    assert Scheduler('Best Fit').select(task, servers).server_id == 0
    rr = Scheduler('Round Robin')
    assert [rr.select(task, servers).server_id for _ in range(4)] == [0, 1, 0, 1]
    a, b = Scheduler('Random', 10), Scheduler('Random', 10)
    assert [a.select(task, servers).server_id for _ in range(20)] == [b.select(task, servers).server_id for _ in range(20)]


@pytest.mark.parametrize('algorithm', ['Least Loaded', 'Best Fit', 'First Fit'])
def test_ties_use_server_id(algorithm):
    assert Scheduler(algorithm).select(Task(0, 0, 1, 1, 1),
        [Server(2, 4, 8), Server(0, 4, 8)]).server_id == 0


def test_round_robin_skips_and_wraps():
    servers = [Server(0, 4, 8), Server(1, 4, 8, 'off'), Server(2, 4, 8)]
    rr = Scheduler('Round Robin')
    assert [rr.select(Task(0, 0, 1, 1, 1), servers).server_id for _ in range(4)] == [0, 2, 0, 2]
