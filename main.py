"""Command-line entry point ,  you can run comparisons and save actual results."""
import argparse
from pathlib import Path
from simulator import SimulationConfig
from simulator.scheduler import ALGORITHMS
from analysis.experiments import export_experiments


def main() -> None:
    parser = argparse.ArgumentParser(
    description='CloudClusterLab experiment runner'
)
    parser.add_argument('--tasks', type=int, default=300)
    parser.add_argument('--servers', type=int, default=5)
    parser.add_argument('--arrival-rate', type=float, default=1.0)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--configuration', choices=['small', 'large', 'mixed'], default='mixed')
    parser.add_argument('--algorithm', choices=ALGORITHMS, default='First Fit',
                        help='Algorithm used in the separate autoscaling comparison')
    parser.add_argument('--queue-policy', choices=['FCFS', 'Backfill'], default='FCFS')
    parser.add_argument('--workload-profile', choices=['normal', 'spike', 'mixed'], default='normal')
    parser.add_argument('--failure-time', type=float, help='Optional simulated outage time')
    parser.add_argument('--failure-server', type=int, default=0)
    parser.add_argument('--repair-delay', type=float, default=10)
    parser.add_argument('--drop-interrupted', action='store_true',
                        help='Mark interrupted jobs failed instead of restarting them')
    parser.add_argument('--autoscaling', action='store_true',
                        help='Enable scaling in the five-algorithm comparison')
    parser.add_argument('--scale-up-threshold', type=int, default=5)
    parser.add_argument('--idle-threshold', type=float, default=20)
    parser.add_argument('--cooldown', type=float, default=10)
    parser.add_argument('--startup-delay', type=float, default=3)
    parser.add_argument('--output', type=Path, default=Path(__file__).parent / 'results')
    args = parser.parse_args()
    try:
        config = SimulationConfig(queue_policy=args.queue_policy, task_count=args.tasks, server_count=args.servers,
            arrival_rate=args.arrival_rate, seed=args.seed, algorithm=args.algorithm,
            server_configuration=args.configuration, autoscaling=args.autoscaling,
            scale_up_threshold=args.scale_up_threshold, idle_threshold=args.idle_threshold,
            cooldown=args.cooldown, startup_delay=args.startup_delay,
            workload_profile=args.workload_profile, failure_time=args.failure_time,
            failure_server=args.failure_server, repair_delay=args.repair_delay,
            retry_failed=not args.drop_interrupted
            
            )
    except ValueError as error:
        parser.error(str(error))
    frame = export_experiments(config, args.output)
    print(frame.to_string(index=False, float_format=lambda x: f'{x:.3f}'))
    print(f'\n\nSaved CSV files and PNG charts to {args.output.resolve()} \n')


if __name__ == '__main__':
    main()
