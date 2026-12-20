"""replay a trace or run the paired scheduling experiment for the  queue study ."""
import argparse
import csv
import math
from dataclasses import replace
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from simulator import Simulation, SimulationConfig
from simulator.models import Task, make_servers
from simulator.workload import generate_workload


def read_trace(stream, config):
    reader = csv.DictReader(stream)
    columns = {'task_id', 'arrival_time', 'cpu', 'ram', 'duration'}
    if set(reader.fieldnames or []) != columns or len(reader.fieldnames) != 5:
        raise ValueError('Expected columns: task_id,arrival_time,cpu,ram,duration')
    tasks, seen = [], set()
    fleet = make_servers(config)
    for row in reader:
        try:
            task = Task(int(row['task_id']), float(row['arrival_time']), int(row['cpu']),
                        int(row['ram']), float(row['duration']))
            if (None in row or task.task_id in seen or not math.isfinite(task.duration)
                    or not math.isfinite(task.arrival_time) or task.arrival_time < 0
                    or min(task.duration, task.cpu, task.ram) <= 0
                    or not any(s.can_fit(task) for s in fleet)):
                raise ValueError('duplicate ID, invalid value, or task exceeds initial capacity')
        except (TypeError, ValueError) as error:
            raise ValueError(f'CSV row {reader.line_num}: {error}') from error
        seen.add(task.task_id)
        tasks.append(task)
    if not tasks:
        raise ValueError('Trace is empty')
    return tasks


def compare(config, tasks):
    for policy in ('FCFS', 'Backfill'):
        yield Simulation(replace(config, task_count=len(tasks), queue_policy=policy), tasks).run()


def benchmark(output):
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    for rate in (0.3, 0.7, 1.2):
        for seed in range(20):
            config = SimulationConfig(arrival_rate=rate, seed=seed)
            for run in compare(config, generate_workload(config)):
                frame = run.task_frame()
                rows.append(dict(rate=rate, seed=seed, policy=run.config.queue_policy,
                                 mean_wait=frame.waiting_time.mean(),
                                 p95_wait=frame.waiting_time.quantile(.95),
                                 large_wait=frame.loc[frame.cpu >= 6, 'waiting_time'].mean()))
    data = pd.DataFrame(rows)
    data.to_csv(output / 'runs.csv', index=False)
    paired = data.set_index(['rate','seed','policy']).unstack('policy')
    delta = paired.xs('Backfill', axis=1, level=1) - paired.xs('FCFS', axis=1, level=1)
    delta.to_csv(output / 'paired_changes.csv')
    ax = delta.groupby(level='rate').mean().plot.bar(rot=0)
    ax.set(xlabel='Arrival rate', ylabel='Change in wait (backfill minus FCFS)')
    ax.figure.tight_layout()
    ax.figure.savefig(output / 'waiting.png')
    plt.close(ax.figure)
    print(delta.groupby(level='rate').mean().round(2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace', type=Path, help='Replay on five small servers with First Fit')
    parser.add_argument('--output', type=Path, default=Path('results/queue_study'))
    args = parser.parse_args()
    if args.trace:
        config = SimulationConfig(server_configuration='small')
        try:
            with args.trace.open(encoding='utf-8-sig', newline='') as stream:
                tasks = read_trace(stream, config)
        except (OSError, ValueError, csv.Error) as error:
            parser.error(str(error))
        for run in compare(config, tasks):
            print(run.config.queue_policy)
            print(run.task_frame()[['task_id','start_time','completion_time','waiting_time']].to_string(index=False))
            print('Bypasses:', run.bypasses)
    else:
        benchmark(args.output)
