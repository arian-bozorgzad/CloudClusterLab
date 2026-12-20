"""run fair comparisons using identical immutable workload specifications."""
from dataclasses import replace, asdict
from pathlib import Path
import json
import pandas as pd
import matplotlib.pyplot as plt
from simulator import Simulation, SimulationConfig
from simulator.scheduler import ALGORITHMS
from simulator.workload import generate_workload
from .metrics import calculate_metrics
from .visualization import save_figures, timeline_plot, comparison_plot


def compare_algorithms(config: SimulationConfig) -> tuple[pd.DataFrame, dict]:
    workload = generate_workload(config)
    runs = {name: Simulation(replace(config, algorithm=name), workload).run()
            for name in ALGORITHMS}
    return pd.DataFrame([calculate_metrics(sim) for sim in runs.values()]), runs


def compare_autoscaling(config: SimulationConfig) -> tuple[pd.DataFrame, dict]:
    workload = generate_workload(config)
    runs = {label: Simulation(replace(config, autoscaling=enabled), workload).run()
            for label, enabled in [('OFF', False), ('ON', True)]}
    frame = pd.DataFrame([calculate_metrics(sim) for sim in runs.values()])
    frame['mode'] = list(runs)
    return frame, runs


def export_experiments(config: SimulationConfig, output: Path) -> pd.DataFrame:
    output.mkdir(parents=True, exist_ok=True)
    frame, runs = compare_algorithms(config)
    frame.to_csv(output / 'algorithm_comparison.csv', index=False)
    tasks, timelines, events = [], [], []
    for name, sim in runs.items():
        tasks.append(sim.task_frame().assign(algorithm=name))
        timelines.append(pd.DataFrame(sim.history).assign(algorithm=name))
        events.append(pd.DataFrame(sim.events).assign(algorithm=name))
    pd.concat(tasks).to_csv(output / 'task_execution_results.csv', index=False)
    pd.concat(timelines).to_csv(output / 'simulation_timeline.csv', index=False)
    pd.concat(events).to_csv(output / 'task_events.csv', index=False)
    save_figures(frame, runs, output / 'plots')
    scaling_frame, scaling_runs = compare_autoscaling(config)
    scaling_frame.to_csv(output / 'autoscaling_comparison.csv', index=False)
    pd.concat([frame.assign(experiment='algorithms'),
               scaling_frame.assign(experiment='autoscaling')]).to_csv(
                   output / 'simulation_metrics.csv', index=False)
    pd.concat([sim.task_frame().assign(mode=mode) for mode, sim in scaling_runs.items()]).to_csv(
        output / 'autoscaling_tasks.csv', index=False)
    pd.concat([pd.DataFrame(sim.history).assign(mode=mode) for mode, sim in scaling_runs.items()]).to_csv(
        output / 'autoscaling_timeline.csv', index=False)
    actions = [dict(action, mode=mode) for mode, sim in scaling_runs.items()
               for action in sim.autoscaler.actions]
    pd.DataFrame(actions, columns=['time', 'action', 'server_id', 'mode']).to_csv(
        output / 'autoscaling_actions.csv', index=False)
    for metric in ('queue_length', 'active_servers', 'completed_tasks'):
        fig = timeline_plot(scaling_runs, metric)
        fig.savefig(output / 'plots' / f'autoscaling_{metric}.png', dpi=160)
        plt.close(fig)
    fig = comparison_plot(scaling_frame, 'average_waiting_time', 'mode')
    fig.savefig(output / 'plots' / 'autoscaling_waiting_time.png', dpi=160)
    plt.close(fig)
    (output / 'configuration.json').write_text(json.dumps(asdict(config), indent=2) + '\n')
    return frame
