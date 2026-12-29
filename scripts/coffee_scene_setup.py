"""Explicit, hash-pinned FloorPlan9 fixture repair; original benchmark stays intact."""
import copy
import json
from pathlib import Path

from coffee_training_common import read, write, sha

SCHEMA = 'floorplan9-coffee-fixture-lift-v1'
MACHINE = 'CoffeeMachine_16550f4d'
SUPPORT = 'CounterTop_93a0498e'
CLEARANCE = 0.005
SEMANTIC = ('objectType','isDirty','isFilledWithLiquid','fillLiquid','isPickedUp','isOpen','isToggled')


def build_spec(metadata_path):
    metadata_path = Path(metadata_path).resolve()
    metadata = read(metadata_path)
    if metadata.get('sceneName') not in ('FloorPlan9','FloorPlan9_physics'):
        raise ValueError('Fixture repair is declared only for FloorPlan9')
    objects = {o['name']:o for o in metadata['objects']}
    machine, support = objects[MACHINE], objects[SUPPORT]
    if machine['objectType']!='CoffeeMachine' or support['objectType']!='CounterTop' or not machine['moveable']:
        raise ValueError('Wrong fixture/support identity')
    top = max(p[1] for p in support['axisAlignedBoundingBox']['cornerPoints'])
    bottom = min(p[1] for p in machine['axisAlignedBoundingBox']['cornerPoints'])
    lift = top - bottom + CLEARANCE
    if not 0.01 < lift < 0.2 or support['objectId'] not in machine['receptacleObjectIds']:
        raise ValueError('Source must document the specific embedded-machine defect')
    position = copy.deepcopy(machine['position']);position['y'] += lift
    return dict(schema=SCHEMA,scene='FloorPlan9',machine=MACHINE,support=SUPPORT,
        diagnostic_metadata=str(metadata_path),diagnostic_sha256=sha(metadata_path),
        position=position,rotation=machine['rotation'],vertical_lift_m=lift,clearance_m=CLEARANCE,
        action='TeleportObject',forceAction=False,forceKinematic=True,
        application='once after official initialization, before first agent observation/action',
        scope='explicit corrected evaluation setup; not the original failed scene or a training label')


def load_spec(spec):
    path = Path(spec['path'])
    if not path.is_absolute() or sha(path)!=spec['sha256']:
        raise ValueError('Scene setup repair path/hash changed')
    data = read(path)
    if data!=build_spec(data['diagnostic_metadata']):
        raise ValueError('Fixture repair differs from the predeclared metadata-derived correction')
    return data


def raw(controller):
    return json.loads(json.dumps(dict(controller.last_event.metadata),allow_nan=False))


def repair(scenario,spec,audit_dir):
    data = load_spec(spec)
    if scenario.raw_plan.scene != data['scene']:return None
    if getattr(scenario,'_coffee_fixture_repaired',False):
        raise ValueError('Refuse to apply a fixture correction twice')
    controller = scenario.controller
    before = raw(controller);by_name = {o['name']:o for o in before['objects']}
    machine = by_name[data['machine']]
    if before.get('inventoryObjects'):
        raise ValueError('Scene setup repair must precede all agent actions with an empty hand')
    command = dict(action='TeleportObject',objectId=machine['objectId'],position=data['position'],
                   rotation=data['rotation'],forceAction=False,forceKinematic=True)
    event = controller.step(**command)
    if event.metadata.get('lastActionSuccess') is not True:
        write(Path(audit_dir)/'rejected_repair.json',dict(command=command,metadata=raw(controller)))
        raise ValueError('Collision-checked fixture correction failed: '+str(event.metadata.get('errorMessage')))
    event = controller.step(action='Pass')
    if event.metadata.get('lastActionSuccess') is not True:raise ValueError('Fixture refresh failed')
    after = raw(controller);new = {o['name']:o for o in after['objects']}
    if set(by_name)!=set(new) or before['inventoryObjects']!=after['inventoryObjects'] or before['agent']!=after['agent']:
        raise ValueError('Setup repair changed object identities, inventory or agent pose')
    for name in by_name:
        if any(by_name[name].get(k)!=new[name].get(k) for k in SEMANTIC):
            raise ValueError('Setup repair changed a task-relevant object state')
    fixed, support = new[MACHINE],new[SUPPORT]
    bottom = min(p[1] for p in fixed['axisAlignedBoundingBox']['cornerPoints'])
    top = max(p[1] for p in support['axisAlignedBoundingBox']['cornerPoints'])
    if (bottom-top < 0.003 or support['objectId'] in (fixed['receptacleObjectIds'] or [])
            or any(abs(fixed['position'][axis]-data['position'][axis])>1e-5 for axis in ('x','y','z'))):
        raise ValueError('Fixed machine still intersects the support or differs from declared pose')
    other_pose_changes = [name for name in new if name!=MACHINE and
        any(by_name[name].get(k)!=new[name].get(k) for k in ('position','rotation'))]
    audit = dict(schema=SCHEMA,spec=spec,command=command,minimum_clearance_m=bottom-top,
        machine_before=machine,machine_after=fixed,other_pose_changes=other_pose_changes,
        task_states_unchanged=True,agent_pose_unchanged=True,
        setup_engine_actions=2,agent_actions=0)
    write(Path(audit_dir)/'before_setup.json',before);write(Path(audit_dir)/'after_setup.json',after)
    write(Path(audit_dir)/'scene_setup_repair.json',audit)
    scenario._coffee_fixture_repaired = True
    return audit


def install(scenario_class,spec,audit_dir):
    load_spec(spec)
    original = scenario_class.__init__
    def initialize(self,*args,**kwargs):
        original(self,*args,**kwargs)
        repair(self,spec,audit_dir)
    scenario_class.__init__ = initialize
