#!/usr/bin/env python3
"""Opt-in adapter to the existing official paired evaluator; no action loop."""
import argparse
from pathlib import Path
import sys

import evaluate_coffee_qlora as core
import coffee_state_patch
from coffee_goal_patch import apply as apply_goal
from coffee_training_common import read


original_variant = core.evaluation_runtime_variant


def variant(plan, arm):
    configured = core.evaluation_config(plan).get('runtime_variants', {})
    if any(v not in ('frozen_v2', 'coffee_goal_recovery') for v in configured.values()):
        raise ValueError('This fixed comparison supports only frozen/current and goal recovery')
    if configured.get(arm) == 'coffee_goal_recovery':
        if arm not in core.evaluation_arms(plan):
            raise ValueError('Unknown inference arm')
        return 'coffee_observed_state'
    return 'frozen_v2'


def apply(snapshot, state_module):
    return apply_goal(snapshot, state_module, Path(__file__).with_name('coffee_goal_recovery.py'))


def worker(root, job, arm):
    actual = read(root / 'experiment_plan.json')['evaluation']['runtime_variants'][arm]
    if actual == 'coffee_goal_recovery':
        sys.path.insert(0, str(job / 'benchmark'))
        from AsgardBench.scenario import Scenario
        from AsgardBench.player import Player
        from AsgardBench.Model.coffee_goal_recovery import install
        install(Scenario, Player, job)
    return core.worker(root, job, arm)


def main():
    # The shared evaluator launches its own script for server/worker phases.
    # Route those phases through this adapter, preserving its official loop.
    core.__file__ = __file__
    core.evaluation_runtime_variant = variant
    coffee_state_patch.apply = apply
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', type=Path, required=True)
    parser.add_argument('--server', action='store_true')
    parser.add_argument('--worker-job', type=Path)
    parser.add_argument('--arm')
    parser.add_argument('--port', type=int)
    args = parser.parse_args()
    root = args.job.resolve()
    if args.server:
        core.server(root, args.port)
    elif args.worker_job:
        return worker(root, args.worker_job.resolve(), args.arm)
    else:
        return core.main(root)


if __name__ == '__main__':
    sys.exit(main())
