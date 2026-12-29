"""Explicit passive response pacing for a bounded replay timing experiment.

No simulator action, direct state edit, metadata polling or comparison relaxation
is performed. The simulator may evolve during the declared wall-clock wait before
the actor returns the original response. Physical and temperature checks remain
mandatory.
"""
import copy
import math
import time


PASSIVE_RESPONSE_DELAY_POLICY = {
    'schema': 'coffee-passive-response-delay-v1',
    'phase': 'tape',
    'decision': 1,
    'delay_seconds': 30.0,
    'direct_state_mutation': False,
    'adds_simulator_actions': False,
}


def validate_response_timing_policy(policy):
    """Accept only the single predeclared experiment; None preserves old behavior."""
    if policy is None:
        return None
    if (type(policy) is not dict or set(policy) != set(PASSIVE_RESPONSE_DELAY_POLICY)
            or type(policy.get('decision')) is not int
            or type(policy.get('delay_seconds')) is not float
            or type(policy.get('direct_state_mutation')) is not bool
            or type(policy.get('adds_simulator_actions')) is not bool
            or policy != PASSIVE_RESPONSE_DELAY_POLICY):
        raise ValueError('Invalid passive response timing policy')
    return copy.deepcopy(PASSIVE_RESPONSE_DELAY_POLICY)


def _validate_wait(wait):
    if (type(wait) is not dict or set(wait) != {'requested_seconds', 'elapsed_seconds'}
            or type(wait.get('requested_seconds')) is not float
            or wait['requested_seconds'] != PASSIVE_RESPONSE_DELAY_POLICY['delay_seconds']
            or type(wait.get('elapsed_seconds')) is not float
            or not math.isfinite(wait['elapsed_seconds'])
            or wait['elapsed_seconds'] < wait['requested_seconds']):
        raise ValueError('Invalid passive replay wait evidence')


def apply_response_timing_policy(policy, phase, index, *,
                                 sleep_fn=time.sleep, monotonic_fn=time.monotonic):
    """Sleep only after checking the first tape input, without engine interaction."""
    policy = validate_response_timing_policy(policy)
    if policy is None or phase != policy['phase'] or index != policy['decision']:
        return None
    start = monotonic_fn()
    sleep_fn(policy['delay_seconds'])
    wait = {'requested_seconds': policy['delay_seconds'],
            'elapsed_seconds': float(monotonic_fn() - start)}
    _validate_wait(wait)
    return wait


def verify_response_timing_evidence(policy, live, tape):
    """Require the declared wait exactly once and keep the live recording untouched."""
    policy = validate_response_timing_policy(policy)
    if 'response_timing_policy' in live:
        raise ValueError('Original live recording must not contain replay timing policy')
    if any('passive_replay_wait' in row for row in live.get('decisions', [])):
        raise ValueError('Original live recording must not contain replay waits')
    if policy is None:
        if ('response_timing_policy' in tape
                or any('passive_replay_wait' in row for row in tape.get('decisions', []))):
            raise ValueError('Undeclared passive replay timing evidence')
        return False
    if tape.get('response_timing_policy') != policy:
        raise ValueError('Tape passive response timing policy differs from reference')
    validate_response_timing_policy(tape['response_timing_policy'])
    rows = tape.get('decisions', [])
    if not rows or rows[0].get('index') != 1:
        raise ValueError('Missing first passive replay wait')
    _validate_wait(rows[0].get('passive_replay_wait'))
    if any('passive_replay_wait' in row for row in rows[1:]):
        raise ValueError('Passive replay wait occurs after first decision')
    return True
