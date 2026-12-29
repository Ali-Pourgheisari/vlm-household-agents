#!/usr/bin/env python3
"""One opt-in feedback-availability arm, using the existing official evaluator."""
import argparse
from pathlib import Path
import sys
import evaluate_coffee_qlora as core
import coffee_state_patch
from candidate_availability_patch import apply as apply_availability


def variant(plan, arm):
    configured=core.evaluation_config(plan).get('runtime_variants',{})
    if arm not in core.evaluation_arms(plan) or any(v not in ('frozen_v2','candidate_availability') for v in configured.values()):
        raise ValueError('Invalid availability comparison arm')
    return 'coffee_observed_state' if configured.get(arm)=='candidate_availability' else 'frozen_v2'


def apply(snapshot, unused_state_module):
    return apply_availability(snapshot,Path(__file__).with_name('candidate_availability.py'))


def main():
    core.__file__=__file__
    core.evaluation_runtime_variant=variant
    coffee_state_patch.apply=apply
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job',type=Path,required=True)
    parser.add_argument('--server',action='store_true')
    parser.add_argument('--worker-job',type=Path)
    parser.add_argument('--arm')
    parser.add_argument('--port',type=int)
    args=parser.parse_args();root=args.job.resolve()
    if args.server:return core.server(root,args.port)
    if args.worker_job:return core.worker(root,args.worker_job.resolve(),args.arm)
    return core.main(root)


if __name__=='__main__':sys.exit(main())
