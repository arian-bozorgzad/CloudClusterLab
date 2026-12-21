""" incident replay using the same simulation class as the experiments."""
import csv
from dataclasses import replace
from io import StringIO

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from simulator import Simulation
from simulator.workload import generate_workload
from analysis.queue_study import read_trace
from scenario import demo_tasks, load_scenario, save_scenario, validate_replay_size


def show_incident(config):
    st.header('Incident walkthrough')
    st.write('Inspect a cluster immediately before and after an outage, then compare recovery policies.')
    mode = st.selectbox('Incident workload', ['Guided example', 'Sidebar workload', 'CSV trace'])
    csv_file = st.file_uploader('Incident workload CSV', type='csv')
    saved_file = st.file_uploader('Saved incident scenario (JSON)', type='json')
    st.caption('A saved JSON file supplies its exact workload, settings and recovery policy.')
    left, right = st.columns(2)
    with left:
        failure_time = st.number_input('Failure time', min_value=0.0, value=3.0)
        repair_delay = st.number_input('Repair delay', min_value=0.1, value=8.0)
    with right:
        server = st.number_input('Server to fail (ID)', min_value=0,
                                 max_value=config.server_count - 1, value=0)
        retry = st.selectbox('Recovery policy', ['Restart once', 'Mark failed'])

    if st.button('Run incident'):
        try:
            settings = replace(config, failure_time=failure_time, failure_server=int(server),
                               repair_delay=repair_delay, retry_failed=retry == 'Restart once')
            if saved_file:
                settings, tasks = load_scenario(saved_file.getvalue().decode('utf-8-sig'))
            elif mode == 'Guided example':
                settings = replace(settings, server_configuration='small', algorithm='First Fit',
                                   autoscaling=False, queue_policy='FCFS')
                tasks = demo_tasks()
            elif mode == 'CSV trace':
                if csv_file is None:
                    raise ValueError('Upload a workload CSV first.')
                tasks = read_trace(StringIO(csv_file.getvalue().decode('utf-8-sig')), settings)
            else:
                if settings.task_count > 500:
                    raise ValueError('Reduce the sidebar task count to at most 500 for replay.')
                tasks = generate_workload(settings)
            validate_replay_size(tasks)
            settings = replace(settings, task_count=len(tasks))
            if settings.failure_time is None:
                raise ValueError('The saved configuration must include a failure time.')
            run = Simulation(settings, tasks, capture_replay=True).run()
            alternate = Simulation(replace(settings, retry_failed=not settings.retry_failed), tasks).run()
            st.session_state.incident_result = (run, alternate, save_scenario(settings, tasks))
            st.session_state.incident_step = 0
        except (ValueError, TypeError, csv.Error) as error:
            st.error(str(error))
            st.session_state.pop('incident_result', None)

    if 'incident_result' not in st.session_state:
        return
    run, alternate, scenario_json = st.session_state.incident_result
    st.caption('Showing the last run. Click Run incident to apply changed settings or an uploaded scenario.')
    st.download_button('Save scenario JSON', scenario_json, 'incident.json', 'application/json')
    comparison = pd.DataFrame([
        {'Policy': 'Restart once' if sim.config.retry_failed else 'Mark failed',
         'Completed': sim.completed, 'Failed': sim.failed, 'End time': round(sim.env.now, 2)}
        for sim in (run, alternate)])
    st.dataframe(comparison, hide_index=True)
    frames = run.replay
    failure_index = next((i for i, frame in enumerate(frames)
                          if frame['event'] == 'server_failure'), None)
    controls = st.columns(3)
    if controls[0].button('Previous event'):
        st.session_state.incident_step = max(0, st.session_state.incident_step - 1)
    if controls[1].button('Next event'):
        st.session_state.incident_step = min(len(frames) - 1, st.session_state.incident_step + 1)
    if controls[2].button('Pause before failure', disabled=failure_index is None):
        st.session_state.incident_step = max(0, failure_index - 1)
    index = st.slider('Replay event', 0, len(frames) - 1, key='incident_step')
    frame = frames[index]
    st.subheader(f"Time {frame['time']:.2f} — {frame['event'].replace('_', ' ')}")
    if failure_index is None:
        st.info('All tasks reached a terminal state before the configured failure occurred.')
    elif index == failure_index - 1:
        st.info('Predict which tasks will be interrupted, then press Next event.')
    fleet = pd.DataFrame(frame['servers'])
    fleet['running tasks'] = fleet.tasks.map(lambda ids: ', '.join(map(str, ids)))
    st.dataframe(fleet.drop(columns='tasks'), hide_index=True)
    fig = go.Figure()
    for resource in ('cpu', 'ram'):
        fig.add_bar(name=resource.upper(), x=fleet.server.astype(str),
                    y=100 * fleet[f'{resource}_used'] / fleet[f'{resource}_capacity'])
    fig.update_layout(barmode='group', yaxis_title='Reserved capacity (%)',
                      xaxis_title='Server ID', height=330)
    st.plotly_chart(fig, use_container_width=True)
    st.write('Waiting queue:', frame['queue'])
    st.dataframe(pd.DataFrame(frame['tasks']), hide_index=True)
    st.download_button('Download incident event CSV',
                       pd.DataFrame(run.events).to_csv(index=False),
                       'incident_events.csv', 'text/csv')
    with st.expander('Full event log'):
        st.dataframe(pd.DataFrame(run.events), hide_index=True)
