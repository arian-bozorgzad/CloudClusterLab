"""streamlit dashboard """
from dataclasses import asdict
import csv
from io import StringIO
from pathlib import Path
from analysis.queue_study import read_trace, compare
import matplotlib.pyplot as plt
import streamlit as st
from simulator import Simulation, SimulationConfig
from simulator.scheduler import ALGORITHMS
from analysis.metrics import calculate_metrics
from analysis.experiments import compare_algorithms, compare_autoscaling
from analysis.visualization import comparison_plot, timeline_plot
from incident_dashboard import show_incident

st.set_page_config(
    page_title='CloudClusterLab',
    page_icon='☁️',
    layout='wide'
)

st.title('CloudClusterLab')
st.subheader('Cloud scheduling, autoscaling and incident replay')
st.write('Explore how five simple server selection algorithms handle the same workload. '
         'Tasks share CPU and RAM capacity. Explore queue ordering and server failures.')
with st.sidebar:
    st.header('Experiment settings')
    servers = st.slider('Initial server count', 5, 10, 5)
    tasks = st.number_input('Task count', 1, 10000, 300, step=1)
    rate = st.number_input('Arrival rate (tasks / time unit)', 0.01, 20.0, 1.0, step=0.1)
    seed = st.number_input('Random seed', 0, 2**31 - 1, 42)
    algorithm = st.selectbox('Scheduling algorithm', ALGORITHMS, index=3)
    scaling = st.toggle('Autoscaling', value=False)
    configuration = st.selectbox('Server configuration', ['mixed', 'small', 'large'])
    queue_policy = st.selectbox('Queue policy', ['FCFS', 'Backfill'])
    workload_profile = st.selectbox('Workload profile', ['normal', 'spike', 'mixed'])
    with st.expander('Autoscaling settings'):
        threshold = st.number_input('Scale-up queue threshold', 1, 1000, 5)
        idle = st.number_input('Idle duration (time units)', 1.0, 1000.0, 20.0)
        cooldown = st.number_input('Cooldown (time units)', 1.0, 1000.0, 10.0)
        startup = st.number_input('Startup delay (time units)', 0.1, 100.0, 3.0)
    st.caption('Small: 4 CPU / 8 GB. Large: 8 CPU / 16 GB. '
               'Mixed alternates large and small servers. Scaling checks occur every 5 time units.')
config = SimulationConfig(int(tasks), int(servers), float(rate), int(seed), algorithm,
                          scaling, configuration, int(threshold), idle, cooldown, startup,
                          queue_policy=queue_policy, workload_profile=workload_profile)
# Results are retained across reruns but cleared when their input settings change.
if st.session_state.get('config') != asdict(config):
    for key in ('single', 'algorithms', 'scaling'):
        st.session_state.pop(key, None)
    st.session_state['config'] = asdict(config)


def show_figure(fig):
    st.pyplot(fig)
    plt.close(fig)


single_tab, algorithms_tab, scaling_tab, incident_tab = st.tabs(
    ['Simulation', 'Compare algorithms', 'Autoscaling ON vs OFF', 'Incident walkthrough'])
with incident_tab:
    show_incident(config)
with single_tab:
    if st.button('Run Simulation', type='primary'):
        with st.spinner('Running discrete events…'):
            st.session_state.single = Simulation(config).run()
    if 'single' in st.session_state:
        sim = st.session_state.single
        metrics = calculate_metrics(sim)
        columns = st.columns(4)
        response = metrics['average_response_time']
        for column, label, value in zip(columns,
            ['Average wait', 'Average response', 'Completed tasks', 'Throughput'],
            [f"{metrics['average_waiting_time']:.2f} tu", f"{response:.2f} tu" if response is not None else 'N/A',
             str(metrics['completed_tasks']), f"{metrics['throughput']:.3f} tasks/tu"]):
            column.metric(label, value)
        left, right = st.columns(2)
        with left:
            show_figure(timeline_plot({'Simulation': sim}, 'cpu_utilization'))
            show_figure(timeline_plot({'Simulation': sim}, 'queue_length'))
        with right:
            show_figure(timeline_plot({'Simulation': sim}, 'ram_utilization'))
            show_figure(timeline_plot({'Simulation': sim}, 'active_servers'))
        show_figure(timeline_plot({'Simulation': sim}, 'completed_tasks'))
        st.write('Final task status counts', sim.task_frame().status.value_counts())
        st.dataframe(sim.task_frame(), use_container_width=True)
        st.download_button('Download task CSV', sim.task_frame().to_csv(index=False),
                           'task_execution_results.csv', 'text/csv')
        with st.expander('All metrics and units'):
            st.json(metrics)
            st.caption('tu = simulated time unit. Utilization metrics are fractions (0–1). '
                       'Averages are time-weighted from time zero to final completion; '
                       'throughput uses the same duration. Off/starting capacity is excluded.')
    else:
        st.info('Choose settings and run a simulation to inspect resource usage and waiting times.')
with algorithms_tab:
    st.write('All five runs reuse exactly the same generated workload and selected scaling mode.')
    if st.button('Compare all five algorithms'):
        with st.spinner('Comparing algorithms…'):
            st.session_state.algorithms = compare_algorithms(config)
    if 'algorithms' in st.session_state:
        frame, runs = st.session_state.algorithms
        st.dataframe(frame, use_container_width=True)
        for metric in ('average_waiting_time', 'average_response_time',
                       'average_cpu_utilization', 'average_ram_utilization'):
            show_figure(comparison_plot(frame, metric))
        st.download_button('Download algorithm comparison CSV', frame.to_csv(index=False),
                           'algorithm_comparison.csv', 'text/csv')
with scaling_tab:
    st.write(f'Autoscaling OFF versus ON using {algorithm}, the same workload, and the same initial fleet.')
    if st.button('Compare autoscaling ON vs OFF'):
        with st.spinner('Comparing autoscaling…'):
            st.session_state.scaling = compare_autoscaling(config)
    if 'scaling' in st.session_state:
        frame, runs = st.session_state.scaling
        st.dataframe(frame, use_container_width=True)
        show_figure(comparison_plot(frame, 'average_waiting_time', 'mode'))
        for metric in ('queue_length', 'active_servers', 'completed_tasks'):
            show_figure(timeline_plot(runs, metric))
        st.download_button('Download autoscaling comparison CSV', frame.to_csv(index=False),
                           'autoscaling_comparison.csv', 'text/csv')
st.caption('Educational model • fixed task durations • no migration or preemption • no real cloud services')

st.header('Queue policy replay')
st.caption('Compare both policies on identical tasks with five small servers and First Fit.')

example = st.selectbox('Example trace', ['short', 'long'])
upload = st.file_uploader('Or upload a workload CSV', type='csv')
if st.button('Replay both queues'):
    replay_config = SimulationConfig(server_configuration='small')
    try:
        content = (upload.getvalue().decode('utf-8-sig') if upload else
                   (Path(__file__).parent / 'examples' / (example + '.csv')).read_text())
        trace = read_trace(StringIO(content), replay_config)
        for run in compare(replay_config, trace):
            st.subheader(run.config.queue_policy)
            frame = run.task_frame()
            if len(frame) <= 30:
                fig, ax = plt.subplots()
                ax.barh(frame.task_id.astype(str), frame.duration, left=frame.start_time)
                ax.set(xlabel='Simulated time', ylabel='Task ID')
                show_figure(fig)
            st.dataframe(frame[['task_id','arrival_time','start_time','completion_time','waiting_time']])
            st.write('Bypasses', run.bypasses)
    except (ValueError, csv.Error) as error:
        st.error(str(error))

st.divider()
st.caption(
    "Developed by Arian Bozorgzad | "
    "[GitHub Repository](https://github.com/arian-bozorgzad/CloudClusterLab)"
)
