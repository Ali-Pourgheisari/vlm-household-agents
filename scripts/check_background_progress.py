#!/usr/bin/env python3
"""Local scheduled checks; resume the existing Codex session once per terminal job."""
import argparse
from datetime import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_ROOT = PROJECT / 'results/background_followup'
TERMINAL = {'completed', 'failed', 'error', 'completed_with_unmatched_starts'}
BUSY_THREAD_MESSAGE = 'already has an active writer'


def now():
    return datetime.now(ZoneInfo('Europe/Berlin')).isoformat(timespec='seconds')


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    path = Path(path);path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n');temporary.replace(path)


def fingerprint(status):
    # Ignore periodic timestamps so an unchanged terminal outcome never causes retries.
    value = {k:status.get(k) for k in ('state','phase','finished_berlin','exception','outcome')}
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def acknowledgement_path(root, job):
    key = hashlib.sha256(str(Path(job).resolve()).encode()).hexdigest()
    return Path(root) / 'acknowledgements' / (key + '.json')


def acknowledged(root, job, event):
    # A running checker can hold an old status.json across a resumed session.
    # Keep acknowledgements separate so its final write cannot erase them.
    try:
        value = read(acknowledgement_path(root, job))
    except FileNotFoundError:
        return False
    return value.get('job') == str(Path(job).resolve()) and value.get('fingerprint') == event


def track(root, job, acknowledge=False):
    root = Path(root);root.mkdir(parents=True, exist_ok=True)
    job = Path(job).resolve()
    if not job.is_relative_to(PROJECT / 'results') or not (job / 'status.json').is_file():
        raise ValueError('Track an existing project result directory with status.json')
    config_path = root / 'config.json'
    if config_path.exists():
        config = read(config_path)
        # An IDE extension update can remove the versioned CLI between runs.
        # Refresh only from the same active chat during an explicit registration.
        if (not acknowledge and config.get('session_id')
                and config['session_id'] == os.environ.get('CODEX_THREAD_ID')
                and not os.access(config['codex'], os.X_OK)):
            binary = shutil.which('codex')
            if binary and Path(binary).is_absolute():
                config['codex'] = binary
    else:
        session = os.environ.get('CODEX_THREAD_ID')
        binary = shutil.which('codex')
        if not session or not binary:
            raise ValueError('Initialize from the existing authenticated Codex session')
        config = dict(project=str(PROJECT), session_id=session, codex=binary, jobs=[])
    config['enabled'] = True
    if str(job) not in config['jobs']:config['jobs'].append(str(job))
    write(config_path, config)
    status_path = root / 'status.json'
    state = read(status_path) if status_path.exists() else dict(attempted={})
    if acknowledge:
        value = read(job / 'status.json')
        if value['state'] not in TERMINAL:raise ValueError('Only a reported terminal outcome can be acknowledged')
        event = fingerprint(value)
        record = dict(job=str(job), fingerprint=event, time=now(), reason='Already reported in the active chat')
        write(acknowledgement_path(root, job), record)
        state['attempted'][str(job)] = event
        state['acknowledgement'] = record
    write(status_path, state)


def prompt_for(job):
    return f'''Scheduled follow-up explicitly requested by the user. Work in {PROJECT}.
Read AGENTS.md and the newest progress.md entries. The tracked job {job} has reached a terminal state.
Verify its saved results, logs, integrity checks and process state. If it succeeded, proceed with
the next ALREADY AUTHORIZED step if the supervisor has not already launched it. Never launch duplicate
workers or overlapping GPU jobs. Run long steps detached, record results and track the new job with
python3 -B scripts/check_background_progress.py --track NEW_JOB.
For an implementation/setup failure that is repairable within the existing authorization, preserve
the failed attempt, diagnose and test the fix, and continue in a separately documented job. Do not
retry genuine failed task/model outcomes to find a favorable result, change fixed tasks/seeds or
training settings, or weaken gates. The user authorized launching necessary follow-up work for
the coffee comparison without further supervision. Honor the latest scope in progress.md.
Report genuine failed prerequisites as
blockers rather than skipping them. Acknowledge and report complete verified outcomes, not just exit
codes. Update progress.md with changes/results/next steps, then give a concise update in this existing
session, including the report link. Do not send routine unchanged/running updates. Keep the local
follow-up timer available for later authorized jobs. This task continues the user's existing project;
it does not authorize unrelated work, external messages, commits/pushes, or a new training search.'''


def check(root, dispatch=True, runner=subprocess.run):
    root = Path(root)
    with (root / 'check.lock').open('a') as lock:
        try:fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:return dict(state='another_check_active')
        config = read(root / 'config.json')
        if not config.get('enabled'):return dict(state='disabled')
        state = read(root / 'status.json')
        state.update(last_checked_berlin=now(), checks=[])
        for job_name in config['jobs']:
            job = Path(job_name)
            try:value = read(job / 'status.json')
            except (OSError, ValueError) as error:
                state['checks'].append(dict(job=job_name,state='unreadable',error=str(error)));continue
            terminal = value.get('state') in TERMINAL
            event = fingerprint(value)
            if terminal and acknowledged(root, job_name, event):
                state['attempted'][job_name] = event
                state.setdefault('deferred', {}).pop(job_name, None)
            row = dict(job=job_name,state=value.get('state'),phase=value.get('phase'),
                followup_needed=terminal and state['attempted'].get(job_name) != event)
            state['checks'].append(row)
            if not row['followup_needed'] or not dispatch:continue
            # Record before launch. Only the pre-model thread-busy response stays queued.
            state['attempted'][job_name] = event
            row['dispatch_started_berlin'] = now();write(root / 'status.json', state)
            attempt = str(time.time_ns())
            output = root / ('followup_' + job.name + '_' + attempt + '.md')
            log = root / ('followup_' + job.name + '_' + attempt + '.log')
            command = [config['codex'],'exec','--approve-for-me','resume',config['session_id'],
                       '--output-last-message',str(output),'-']
            with log.open('w') as stream:
                try:
                    done = runner(command,input=prompt_for(job_name),text=True,cwd=config['project'],
                        stdin=None,stdout=stream,stderr=subprocess.STDOUT,timeout=1800,
                        start_new_session=True)
                    row.update(dispatch_exit_code=done.returncode,output=str(output),log=str(log))
                except (OSError, subprocess.SubprocessError) as error:
                    row.update(dispatch_error=str(error),log=str(log))
            row['dispatch_finished_berlin'] = now()
            if row.get('dispatch_exit_code', 0) != 0 and BUSY_THREAD_MESSAGE in log.read_text():
                # Do not bypass the active writer or lose the pending work. Retry only
                # at the next scheduled check, after this process has released its lock.
                state['attempted'].pop(job_name, None)
                previous = state.setdefault('deferred', {}).get(job_name, {})
                row.update(followup_needed=True,
                    dispatch_deferred_reason='Existing IDE session owns this thread; no model ran',
                    deferred_attempts=previous.get('deferred_attempts', 0) + 1)
                state['deferred'][job_name] = dict(row)
            else:
                state.setdefault('deferred', {}).pop(job_name, None)
            state.setdefault('dispatches', {})[job_name] = dict(row)
            # The resumed session may have tracked a new job; do not overwrite config.json.
        write(root / 'status.json', state)
        return state


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=DEFAULT_ROOT)
    parser.add_argument('--track',type=Path)
    parser.add_argument('--acknowledge',action='store_true')
    parser.add_argument('--inspect',action='store_true',help='Check without dispatching a Codex continuation')
    args = parser.parse_args()
    if args.track:track(args.root,args.track,args.acknowledge)
    # Registering from an active chat must never resume that same chat concurrently.
    print(json.dumps(check(args.root,dispatch=not args.inspect and not bool(args.track))))
