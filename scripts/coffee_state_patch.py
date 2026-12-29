"""Add observed coffee state to a writable copy of parser-feedback v2 only.

This changes feedback and audit evidence. The official action execution, limits,
memory handling and goal evaluation remain in their original code paths.
"""
import ast
import difflib
import hashlib
import json
import os
from pathlib import Path
import stat


VARIANT = 'parser-feedback-v2-observed-coffee-state-v1'
PLAYER = 'AsgardBench/player.py'
TESTER = 'AsgardBench/Model/model_tester.py'
RUNTIME = 'AsgardBench/Model/coffee_task_state.py'
FROZEN_SHA256 = {
    PLAYER: '32251bdd97d33c0483e230a374dcab3fb97c7543bb0cbc9aeef4c3f5ea24cc01',
    TESTER: '43706cd1aa46a4fbd0f55bb3407a8fc57492734c96e2964b6ff55aad36574d02',
}


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Expected exactly one frozen-source anchor: {old[:100]!r}')
    return text.replace(old, new, 1)


def _inventory(root):
    """Hash the private tree without following environment or source symlinks."""
    result = {}
    for parent, directories, filenames in os.walk(root, followlinks=False):
        parent = Path(parent)
        for name in [*directories, *filenames]:
            path = parent / name
            relative = str(path.relative_to(root))
            if path.is_symlink():
                result[relative] = 'symlink:' + os.readlink(path)
            elif path.is_file():
                result[relative] = _sha(path.read_bytes())
    return result


def _project():
    configured = os.environ.get('HOUSEHOLD_AGENT_PROJECT')
    if configured:
        return Path(configured).resolve()
    for parent in Path(__file__).resolve().parents:
        if (parent / 'baselines/parser_feedback_v2/lock.json').is_file():
            return parent
    return None


def _check_destination(snapshot):
    project = _project()
    if project is not None:
        protected = [project / 'baselines', project / 'results/frozen_baselines',
                     project.parent / 'AsgardBench']
        lock_path = project / 'baselines/parser_feedback_v2/lock.json'
        if lock_path.is_file():
            lock = json.loads(lock_path.read_text())
            protected += [Path(lock[key]) for key in ('artifact_root', 'source_variant')
                          if lock.get(key)]
        for path in protected:
            path = path.resolve()
            if snapshot == path or path in snapshot.parents:
                raise ValueError(f'Refusing to modify preserved source: {snapshot}')
    if not snapshot.is_dir():
        raise ValueError('Snapshot must be an existing private writable directory')
    for relative in (PLAYER, TESTER, RUNTIME):
        target = snapshot / relative
        for path in (target, *target.parents):
            if path == snapshot:
                break
            if path.is_symlink():
                raise ValueError(f'Patch destination cannot traverse a symlink: {path}')
        if relative != RUNTIME:
            if not target.is_file() or not target.stat().st_mode & 0o222:
                raise ValueError(f'Expected a writable source copy: {relative}')
            if target.stat().st_nlink != 1:
                raise ValueError(f'Patch destination cannot share source hard links: {relative}')
    if (snapshot / RUNTIME).exists():
        raise ValueError('Coffee state module already exists; refusing a second patch')


def _check_module(source):
    tree = ast.parse(source, filename=RUNTIME)
    classes = [node for node in tree.body
               if isinstance(node, ast.ClassDef) and node.name == 'CoffeeTaskState']
    if len(classes) != 1:
        raise ValueError('Module must define exactly one CoffeeTaskState class')
    methods = {node.name: node for node in classes[0].body
               if isinstance(node, ast.FunctionDef)}
    arities = {'observe': 3, 'before_action': 4, 'after_action': 6,
               'block': 3, 'snapshot': 1}
    for name, arity in arities.items():
        method = methods.get(name)
        if method is None or len(method.args.posonlyargs + method.args.args) != arity:
            raise ValueError(f'CoffeeTaskState.{name} has a different API')
    initializer = methods.get('__init__')
    if initializer is not None:
        required = len(initializer.args.posonlyargs + initializer.args.args) - len(initializer.args.defaults)
        if required > 1 or any(default is None for default in initializer.args.kw_defaults):
            raise ValueError('CoffeeTaskState must support construction without arguments')
    compile(tree, RUNTIME, 'exec')


def _player_source(text):
    text = _replace_once(text, 'import copy\n',
        'from pathlib import Path\n'
        'from AsgardBench.Model.coffee_task_state import CoffeeTaskState\n\n'
        'import copy\n')
    text = _replace_once(text,
        '        self.plan.steps = []\n        self.step_number = 0\n',
        '        self.plan.steps = []\n        self.step_number = 0\n'
        '        self.coffee_task_state = CoffeeTaskState()\n'
        '        self.coffee_task_state.observe(\n'
        '            self.scenario.controller.last_event.metadata, 0)\n')
    text = _replace_once(text, '    def step(self, action, object_type):\n',
        '    def step(self, action, object_type):\n'
        '        coffee_action_target = object_type\n'
        '        self.coffee_task_state.before_action(\n'
        '            action, coffee_action_target, self.scenario.controller.last_event.metadata)\n')
    text = _replace_once(text,
        '        new_step.action_success = self.scenario.step_error is None\n',
        '        new_step.action_success = self.scenario.step_error is None\n'
        '        self.coffee_task_state.after_action(\n'
        '            action, coffee_action_target, new_step.action_success,\n'
        '            self.scenario.controller.last_event.metadata, len(self.plan.steps))\n'
        '        coffee_evidence_dir = Path(self.scenario.save_dir) / "coffee_task_state"\n'
        '        coffee_evidence_dir.mkdir(exist_ok=True)\n'
        '        (coffee_evidence_dir / f"step_{len(self.plan.steps):04d}.json").write_text(\n'
        '            json.dumps({\n'
        '                "completed_steps": len(self.plan.steps),\n'
        '                "action": getattr(action, "value", action),\n'
        '                "target": coffee_action_target,\n'
        '                "action_success": new_step.action_success,\n'
        '                "coffee_task_state": self.coffee_task_state.snapshot(),\n'
        '            }, indent=2) + "\\n")\n')
    return text


def _tester_source(text):
    text = _replace_once(text,
        '            verified_state_text = state_block(\n'
        '                verified_state, step_error_msgs[-1] if step_error_msgs else None)\n',
        '            verified_state_text = state_block(\n'
        '                verified_state, step_error_msgs[-1] if step_error_msgs else None)\n'
        '            verified_state_text += "\\n\\n" + player.coffee_task_state.block(\n'
        '                player.scenario.controller.last_event.metadata, len(player.plan.steps))\n')
    text = _replace_once(text,
        '                "state": verified_state, "last_failure": step_error_msgs[-1] if step_error_msgs else None,\n',
        '                "state": verified_state, "last_failure": step_error_msgs[-1] if step_error_msgs else None,\n'
        '                "coffee_task_state": player.coffee_task_state.snapshot(),\n')
    return text


def apply(snapshot: Path, module_source: Path):
    """Patch exactly three files; reject preserved paths, drift and repeat calls.

    Call immediately after making the private writable baseline copy, before
    importing it or applying any other runtime patches. No source module is
    imported during preparation. The returned manifest includes the full diff.
    """
    snapshot = Path(snapshot).resolve()
    _check_destination(snapshot)
    before = _inventory(snapshot)
    for relative, expected in FROZEN_SHA256.items():
        if before.get(relative) != expected:
            raise ValueError(f'Frozen parser-feedback v2 source drift: {relative}')
    originals = {relative: (snapshot / relative).read_text()
                 for relative in FROZEN_SHA256}
    module_data = Path(module_source).read_bytes()
    module_text = module_data.decode('utf-8')
    _check_module(module_text)
    changed = {PLAYER: _player_source(originals[PLAYER]),
               TESTER: _tester_source(originals[TESTER]), RUNTIME: module_text}
    for relative, source in changed.items():
        compile(source, str(snapshot / relative), 'exec')
    # All source/API validation precedes the first mutation. Atomic replacement
    # also prevents modifying another file through an unexpected shared inode.
    for relative, source in changed.items():
        destination = snapshot / relative
        temporary = destination.with_name(destination.name + '.coffee_state.tmp')
        if temporary.exists() or temporary.is_symlink():
            raise ValueError(f'Temporary patch file already exists: {temporary}')
    for relative, source in changed.items():
        destination = snapshot / relative
        temporary = destination.with_name(destination.name + '.coffee_state.tmp')
        temporary.write_bytes(source.encode('utf-8'))
        if destination.exists():
            temporary.chmod(stat.S_IMODE(destination.stat().st_mode))
        temporary.replace(destination)
    after = _inventory(snapshot)
    actual = sorted(relative for relative in before.keys() | after.keys()
                    if before.get(relative) != after.get(relative))
    if actual != sorted(changed):
        raise RuntimeError(f'Unexpected snapshot mutations: {actual}')
    patch = ''.join(''.join(difflib.unified_diff(
        originals.get(relative, '').splitlines(keepends=True),
        source.splitlines(keepends=True),
        fromfile='frozen/' + relative, tofile='intervention/' + relative))
        for relative, source in changed.items())
    return {'variant': VARIANT, 'changed_files': actual,
            'before_sha256': {relative: before.get(relative) for relative in actual},
            'after_sha256': {relative: after[relative] for relative in actual},
            'module_source_sha256': _sha(module_data), 'patch': patch}
