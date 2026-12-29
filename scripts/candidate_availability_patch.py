"""Apply one feedback-derived availability change to a private frozen copy."""
import difflib
from pathlib import Path
from coffee_state_patch import _inventory, _replace_once, _check_destination, FROZEN_SHA256

TESTER = 'AsgardBench/Model/model_tester.py'
RUNTIME = 'AsgardBench/Model/candidate_availability.py'


def apply(snapshot, module_source):
    snapshot = Path(snapshot).resolve()
    _check_destination(snapshot)
    if (snapshot/RUNTIME).exists():
        raise ValueError('Availability patch already applied')
    before = _inventory(snapshot)
    if before[TESTER] != FROZEN_SHA256[TESTER]:
        raise ValueError('Frozen official tester source changed')
    original = (snapshot/TESTER).read_text()
    text = _replace_once(original,
        'from AsgardBench.Model.state_feedback import capture_state, state_block\n',
        'from AsgardBench.Model.state_feedback import capture_state, state_block\n'
        'from AsgardBench.Model.candidate_availability import CandidateAvailability\n')
    text = _replace_once(text,
        '        objects_in_scene_str = ", ".join(objects_in_scene_list)\n',
        '        objects_in_scene_str = ", ".join(objects_in_scene_list)\n'
        '        target_availability = CandidateAvailability(objects_in_scene_list)\n')
    text = _replace_once(text, '            prompt_params = PromptParams(\n',
        '            target_availability.observe(\n'
        '                player.scenario.controller.last_event.metadata, step_count + 1)\n'
        '            objects_in_scene_list = target_availability.allowed_types()\n'
        '            objects_in_scene_str = ", ".join(objects_in_scene_list)\n'
        '            prompt_params = PromptParams(\n')
    text = _replace_once(text,
        '                "state": verified_state, "last_failure": step_error_msgs[-1] if step_error_msgs else None,\n',
        '                "state": verified_state, "last_failure": step_error_msgs[-1] if step_error_msgs else None,\n'
        '                "target_availability": target_availability.snapshot(),\n')
    text = _replace_once(text,
        '                step_error_msgs.append(None)\n',
        '                step_error_msgs.append(None)\n'
        '\n'
        '            target_availability.after_action(\n'
        '                action, object_type, player.scenario.step_error, len(player.plan.steps))\n'
        '            evidence_prefix.with_name(f"availability_after_{len(player.plan.steps):04d}.json").write_text(\n'
        '                json.dumps(target_availability.snapshot(), indent=2) + "\\n")\n')
    module = Path(module_source).read_text()
    for name,value in [(TESTER,text),(RUNTIME,module)]:
        compile(value,name,'exec')
    for name,value in [(TESTER,text),(RUNTIME,module)]:
        path=snapshot/name
        temporary=path.with_name(path.name+'.availability.tmp')
        if temporary.exists():raise ValueError('Unexpected patch temporary file')
        temporary.write_text(value);temporary.replace(path)
    after=_inventory(snapshot)
    changed=sorted(name for name in before.keys()|after.keys() if before.get(name)!=after.get(name))
    if changed != sorted([TESTER,RUNTIME]):
        raise ValueError('Unexpected availability snapshot mutations')
    return dict(variant='explicit-find-availability-v1',changed_files=changed,
        before_sha256={k:before.get(k) for k in changed},after_sha256={k:after[k] for k in changed},
        patch=''.join(difflib.unified_diff(original.splitlines(True),text.splitlines(True))),
        scope='cached vocabulary filtered after exact FIND no-candidate feedback; official loop/limits retained')
