# CloudClusterLab

**Cloud Data Center Simulation and Performance Analysis**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![SimPy](https://img.shields.io/badge/Simulation-SimPy-blue)
![Streamlit](https://img.shields.io/badge/Dashboard-Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green.svg)
[![Project checks](https://github.com/arian-bozorgzad/CloudClusterLab/actions/workflows/tests.yml/badge.svg?branch=Main)](https://github.com/arian-bozorgzad/CloudClusterLab/actions/workflows/tests.yml)

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://cloudclusterlab.streamlit.app)

## Overview

CloudClusterLab is a Python-based discrete-event simulator for studying workload scheduling, resource allocation, autoscaling and failure recovery in cloud data centers.

The motivation behind this project is to better understand how cloud infrastructure behaves under limited resources, changing workloads and unexpected server failures. Instead of deploying a real cloud environment, the simulator models a configurable fleet of servers and incoming computational tasks that compete for CPU and RAM.

The project combines a simulation engine built with SimPy, an interactive Streamlit dashboard and a command-line interface for running reproducible experiments. It connects theoretical concepts from cloud computing and operating systems with practical software implementation and performance analysis.

## Objectives

The project explores several questions:

- How do different placement algorithms affect task waiting time and resource utilization?
- How does head-of-line blocking influence scheduling performance?
- How does dynamic autoscaling respond to changes in workload demand?
- What happens to running tasks when a server fails?
- What are the trade-offs between restarting interrupted tasks and marking them as failed?

## Features

- Five server placement algorithms: Random, Round Robin, Least Loaded, First Fit and Best Fit.
- FCFS and bounded backfilling queue policies.
- CPU and RAM allocation across a configurable server fleet.
- Normal, burst and mixed workload profiles.
- Threshold-based autoscaling with startup delay, cooldown and idle shutdown.
- Configurable server failure, repair and task recovery policies.
- Event-by-event incident replay with task, queue and server states.
- Performance comparisons using identical workload specifications.
- JSON scenario import/export and CSV workload and event data.
- Automated tests and GitHub Actions integration.

## System Architecture

The simulation engine is shared by the dashboard and command-line experiments. This separation allows scheduling and resource management logic to be tested independently of the user interface.

```mermaid
flowchart TD
    A[Streamlit Dashboard] --> C[Simulation Configuration]
    B[Command-Line Interface] --> C
    C --> D[SimPy Simulation Engine]
    W[Workload Generator] --> D
    D --> E[Queue Management]
    E --> F[Placement Scheduler]
    F --> G[Server Fleet]
    D --> H[Autoscaling]
    D --> I[Failure and Recovery]
    H --> G
    I --> G
    D --> J[Event Log and Metrics]
    G --> J
    J --> K[Performance Analysis]
    J --> L[Incident Replay]
```

Each task has an arrival time, CPU requirement, RAM requirement and execution duration. Tasks enter a shared waiting queue and are assigned to active servers with sufficient available resources. Resources remain reserved until execution completes or is interrupted.

SimPy advances the simulation clock between events such as task arrivals, completions, scaling decisions, server failures and repairs.

## Scheduling and Resource Management

### Placement algorithms

| Algorithm | Description |
| --- | --- |
| Random | Selects an eligible server randomly. |
| Round Robin | Rotates through servers when selecting an eligible destination. |
| Least Loaded | Prefers a server with lower resource load. |
| First Fit | Selects the first server with sufficient resources. |
| Best Fit | Prefers a tighter fit between task requirements and available capacity. |

### Queue policies

**First Come, First Served (FCFS)** processes tasks in arrival order. If the task at the front of the queue cannot be scheduled, subsequent tasks must wait.

**Bounded backfilling** allows smaller tasks to bypass a blocked head task when resources are available. Each blocked head task can be overtaken at most twice, limiting repeated bypasses while allowing better use of available capacity.

### Autoscaling

The autoscaling mechanism adjusts active server capacity according to configured thresholds. It models server startup delays, cooldown periods and idle shutdown rather than assuming that additional capacity is available immediately.

## Failure Simulation and Recovery

A configurable server outage interrupts tasks running on the affected server and releases their CPU and RAM reservations. Failed servers cannot accept new tasks until repaired.

Two recovery policies are supported:

- **Restart once:** Interrupted tasks return to the waiting queue and execute their full original duration again.
- **Mark failed:** Interrupted tasks enter a terminal failed state without being retried.

The incident walkthrough makes it possible to inspect the system immediately before and after a failure, follow individual task attempts and compare the two recovery policies under identical conditions.

## Getting Started

### Requirements

- Python 3.12
- pip
- Git (optional if downloading the repository as a ZIP)

Clone the repository:

```bash
git clone -b Main https://github.com/arian-bozorgzad/CloudClusterLab.git
cd CloudClusterLab
```

### Windows (Command Prompt)

```cmd
py -3.12 -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python -m pip check
```

### macOS / Linux

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
```

### Launch the dashboard

```bash
python -m streamlit run app.py --server.port 8501
```

Open [http://localhost:8501](http://localhost:8501) in your browser. Keep the terminal running while using the application. No cloud account or API credentials are required.

## Example Experiments

### Server failure and recovery

1. Open the **Incident walkthrough** tab and select **Guided example**.
2. Set the failure time to `3`, server ID to `0` and repair delay to `8`.
3. Select **Restart once** and click **Run incident**.
4. Use **Pause before failure** to inspect running tasks, then advance with **Next event**.
5. Compare the recovery policies and inspect the resulting event log.

The default guided scenario illustrates the following outcomes:

| Recovery policy | Completed tasks | Failed tasks |
| --- | ---: | ---: |
| Restart once | 4 | 0 |
| Mark failed | 3 | 1 |

Restarting improves completion in this particular scenario, but requires additional execution time. These results illustrate the recovery mechanism rather than establish a general performance advantage.

### Command-line experiments

Run a scheduling experiment with backfilling:

```bash
python main.py --tasks 100 --queue-policy Backfill --output results/local
```

Run a burst workload with autoscaling and a server outage:

```bash
python main.py --tasks 100 --workload-profile spike --failure-time 20 --autoscaling --output results/incident
```

Compare queue policies using a workload trace:

```bash
python -m analysis.queue_study --trace examples/long.csv
```

View available options:

```bash
python main.py --help
python -m analysis.queue_study --help
```

### Custom workloads

CSV traces use the following format:

```csv
task_id,arrival_time,cpu,ram,duration
0,0,4,8,12
1,1,2,2,6
2,2,2,2,5
```

Task IDs must be unique, resource requests and durations must be positive, and each task must fit at least one initially active server type. JSON scenarios preserve the exact workload and simulation configuration for repeatable experiments.

## Performance Metrics

| Metric | Description |
| --- | --- |
| Waiting time | Total time spent in the queue, including waiting for retries. |
| Response time | Time from arrival to successful completion. |
| Throughput | Completed tasks per simulated time unit. |
| CPU utilization | Time-weighted CPU resource utilization. |
| RAM utilization | Time-weighted RAM resource utilization. |
| Queue length | Time-weighted number of waiting tasks. |
| Task outcomes | Number of completed and failed tasks. |

Response time is undefined when no task completes. Time-based rates and averages are zero for a simulation ending at time zero. Failed tasks are not treated as successfully completed tasks when calculating throughput.

## Project Structure

```text
CloudClusterLab/
├── app.py                  # Streamlit dashboard
├── main.py                 # Command-line experiment runner
├── incident_dashboard.py   # Incident comparison and replay
├── scenario.py             # Scenario import and export
├── simulator/
│   ├── models.py           # Task, server and configuration models
│   ├── engine.py           # Discrete-event simulation engine
│   ├── scheduler.py        # Placement algorithms
│   ├── autoscaler.py       # Scaling logic
│   └── workload.py         # Workload generation
├── analysis/
│   ├── queue_study.py       # Queue policy comparison and trace parsing
│   └── ...                 # Metrics and visualization modules
├── examples/               # Example workload traces
├── tests/                  # Automated tests
├── .github/workflows/       # Continuous integration
└── requirements.txt        # Python dependencies
```

## Testing 

Run the test suite from the project root with the virtual environment activated:

```bash
python -m pytest -q
```


Seeded workload generation and saved scenarios allow experiments to be repeated under the same conditions. Comparing policies using identical task specifications helps isolate the effects of scheduling and recovery decisions.

## Model Assumptions and Limitations

CloudClusterLab is a simplified simulation model.


- Network latency, storage performance, virtual machine migration and real provisioning are not modeled.
- A simulation supports one configurable server outage.
- Restarted tasks begin execution again rather than resume from a checkpoint.
- Incident replay is limited to 500 tasks because event states are retained in memory.

The simulation ends when all tasks reach a completed or failed state, even  if a repair event is scheduled for a later time. Tasks completing exactly at the failure timestamp are treated as successful.


## Future Work

Possible extensions for the next version include :

- Multiple simultaneous server failures and checkpoint-based recovery.
- Energy consumption and infrastructure cost models.

## Technologies

Python · SimPy · Streamlit · NumPy · pandas · Matplotlib · Plotly · pytest · GitHub Actions

