"""reusable Matplotlib charts for the CLI and later  dashboard."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd

LABELS = {
    'average_waiting_time': 'Average waiting time (time units)',
    'average_response_time': 'Average response time (time units)',
    'average_cpu_utilization': 'Average CPU utilization (%)',
    'average_ram_utilization': 'Average RAM utilization (%)',
    'queue_length': 'Waiting tasks', 'active_servers': 'Active servers',
    'cpu_utilization': 'CPU utilization (%)', 'ram_utilization': 'RAM utilization (%)',
    'completed_tasks': 'Completed tasks'}


def comparison_plot(frame: pd.DataFrame, metric: str, label: str = 'algorithm'):
    fig, ax = plt.subplots(figsize=(8, 4.5), layout='constrained')
    values = pd.to_numeric(frame[metric], errors='raise').astype(float)
    values = values * (100 if 'utilization' in metric else 1)
    bars = ax.bar(frame[label].astype(str), values, color='#287c9c', width=0.65)
    ax.bar_label(bars, fmt='%.2f', padding=3, fontsize=9)
    for index, missing in enumerate(values.isna()):
        if missing:
            ax.annotate('N/A', (index, 0), xytext=(0, 5), textcoords='offset points',
                        ha='center', fontsize=9)
    ax.set_ylabel(LABELS.get(metric, metric))
    ax.set_title(LABELS.get(metric, metric).split(' (')[0], loc='left', weight='bold')
    ax.margins(y=0.18)
    ax.spines[['top', 'right']].set_visible(False)
    ax.tick_params(axis='x', labelrotation=15)
    return fig


def timeline_plot(simulations: dict, metric: str):
    fig, ax = plt.subplots(figsize=(8, 4.5), layout='constrained')
    for name, sim in simulations.items():
        data = pd.DataFrame(sim.history).drop_duplicates('time', keep='last')
        values = data[metric] * (100 if 'utilization' in metric else 1)
        ax.step(data.time, values, where='post', label=name, linewidth=1.4)
    ax.set(xlabel='Simulated time (time units)', ylabel=LABELS[metric])
    ax.set_title(LABELS[metric], loc='left', weight='bold')
    ax.spines[['top', 'right']].set_visible(False)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.15)
    return fig


def save_figures(frame, simulations, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for metric in ('average_waiting_time', 'average_response_time',
                   'average_cpu_utilization', 'average_ram_utilization'):
        fig = comparison_plot(frame, metric)
        fig.savefig(folder / f'{metric}.png', dpi=160)
        plt.close(fig)
    for metric in ('queue_length', 'active_servers', 'cpu_utilization', 'ram_utilization'):
        fig = timeline_plot(simulations, metric)
        fig.savefig(folder / f'{metric}_over_time.png', dpi=160)
        plt.close(fig)
