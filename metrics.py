"""Exact integration of piecewise-constant simulation state."""
import numpy as np
import pandas as pd
from simulator.engine import Simulation


def calculate_metrics(sim: Simulation) -> dict:
    if not sim.done.triggered:
        raise ValueError('please run the simulation before calculating final metrics')
    tasks = sim.task_frame()
    history = pd.DataFrame(sim.history)
    # duplicate timestamps have zero weight; the last  state   controls  the next interval.
    dt = np.diff(history['time'].to_numpy(), append=sim.env.now)
    duration = float(sim.env.now)
    responses = tasks.response_time.dropna()


    def average(column: str) -> float:
        if duration:
            avg=np.dot(history[column], dt) / duration 
            return float(avg) 
        else:
            return (0.0)
    return {
        'algorithm': sim.config.algorithm, 'autoscaling': sim.config.autoscaling,
        'duration': duration, 'average_waiting_time': float(tasks.waiting_time.mean()),

        'average_response_time': float(responses.mean()) if not responses.empty else None,
        'maximum_waiting_time': float(tasks.waiting_time.max()),
        'completed_tasks': sim.completed, 'failed_tasks': sim.failed,
        'throughput': sim.completed / duration if duration else 0.0,
        'average_cpu_utilization': average('cpu_utilization'),
        'average_ram_utilization': average('ram_utilization'),
        'maximum_queue_length': int(history.queue_length.max()),
        'average_queue_length': average('queue_length'),
        'autoscaling_actions': len(sim.autoscaler.actions),
        'average_active_servers': average('active_servers')
    }
