"""save the exact workload and settings used in an incident replay."""
from dataclasses import asdict, replace
from io import StringIO
import csv
import json

from simulator.models import SimulationConfig, Task
from analysis.queue_study import read_trace


MAX_REPLAY_TASKS = 500
TASK_FIELDS = ('task_id', 'arrival_time', 'cpu', 'ram', 'duration')


def validate_replay_size(tasks):
    if not 1 <= len(tasks) <= MAX_REPLAY_TASKS:
        raise ValueError(f'Incident replay supports 1–{MAX_REPLAY_TASKS} tasks.')


def save_scenario(config, tasks):
    validate_replay_size(tasks)
    return json.dumps({
        'version': 1,
        'config': asdict(config),
        'tasks': [{name: getattr(t, name) for name in TASK_FIELDS} for t in tasks],
    }, indent=2, allow_nan=False)


def load_scenario(content):
    try:
        data = json.loads(content)
        if data['version'] != 1:
            raise ValueError('Unknown scenario version')
        config = SimulationConfig(**data['config'])
        rows = data['tasks']
        validate_replay_size(rows)
        if not all(set(row) == set(TASK_FIELDS) for row in rows):
            raise ValueError('Scenario tasks must contain the five input fields')
        stream = StringIO()
        writer = csv.DictWriter(stream, fieldnames=TASK_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
        stream.seek(0)
        tasks = read_trace(stream, config)
        return replace(config, task_count=len(tasks)), tasks
    except (KeyError, TypeError, AttributeError, csv.Error) as error:
        raise ValueError('Invalid scenario structure') from error


def demo_tasks():
    # At time 3 server 0 is busy with task 0; server 1 can take its retry.
    return [Task(0, 0, 4, 8, 12), Task(1, 1, 2, 2, 6),
            Task(2, 2, 2, 2, 5), Task(3, 4, 4, 8, 4)]
