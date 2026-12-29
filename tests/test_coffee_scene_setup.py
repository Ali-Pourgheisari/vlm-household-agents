"""A fixture repair cannot force task actions or alter other task states/scenes."""
import copy
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import coffee_scene_setup as setup
from coffee_training_common import write,sha


class SceneSetupTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup)
        self.root=Path(self.folder.name)
        self.machine=dict(name=setup.MACHINE,objectType='CoffeeMachine',objectId='machine',moveable=True,
            position=dict(x=1.5,y=0.8,z=-0.7),rotation=dict(x=354.4,y=0,z=0),
            receptacleObjectIds=['support'],isToggled=False,
            axisAlignedBoundingBox=dict(cornerPoints=[[1,.8,-1],[2,1.2,0]]))
        self.support=dict(name=setup.SUPPORT,objectType='CounterTop',objectId='support',
            position=dict(x=1,y=.9,z=-.6),rotation=dict(x=0,y=0,z=0),receptacleObjectIds=['machine'],
            axisAlignedBoundingBox=dict(cornerPoints=[[0,.88,-1],[3,.9,0]]))
        self.mug=dict(name='Mug_real',objectType='Mug',objectId='mug',isDirty=False)
        self.metadata=dict(sceneName='FloorPlan9',lastActionSuccess=True,agent=dict(x=0),inventoryObjects=[],
            objects=[self.machine,self.support,self.mug])
        source=self.root/'diagnostic.json';write(source,self.metadata)
        self.data=setup.build_spec(source);path=self.root/'spec.json';write(path,self.data)
        self.spec=dict(path=str(path),sha256=sha(path))

    def scenario(self,collision=False,change_other=False,scene='FloorPlan9'):
        controller=SimpleNamespace(last_event=SimpleNamespace(metadata=copy.deepcopy(self.metadata)),calls=[])
        def step(**kwargs):
            controller.calls.append(kwargs)
            current=controller.last_event.metadata
            if kwargs['action']=='TeleportObject':
                if collision:
                    current.update(lastActionSuccess=False,errorMessage='collision');return controller.last_event
                obj=current['objects'][0];delta=kwargs['position']['y']-obj['position']['y']
                obj['position']=copy.deepcopy(kwargs['position']);obj['rotation']=copy.deepcopy(kwargs['rotation'])
                for point in obj['axisAlignedBoundingBox']['cornerPoints']:point[1]+=delta
                obj['receptacleObjectIds']=[]
                if change_other:current['objects'][2]['isDirty']=True
            current['lastActionSuccess']=True
            return controller.last_event
        controller.step=step
        return SimpleNamespace(raw_plan=SimpleNamespace(scene=scene),controller=controller)

    def test_fixed_lift_is_derived_before_outcomes_and_only_changes_vertical_position(self):
        self.assertAlmostEqual(self.data['vertical_lift_m'],.105)
        self.assertEqual(self.data['position']['x'],self.machine['position']['x'])
        self.assertEqual(self.data['position']['z'],self.machine['position']['z'])
        self.assertEqual(self.data['rotation'],self.machine['rotation'])
        self.assertEqual(setup.load_spec(self.spec),self.data)

    def test_repair_is_collision_checked_before_agent_actions_and_preserves_task_states(self):
        scenario=self.scenario()
        audit=setup.repair(scenario,self.spec,self.root/'audit')
        self.assertEqual(len(scenario.controller.calls),2)
        command=scenario.controller.calls[0]
        self.assertEqual(command['action'],'TeleportObject')
        self.assertFalse(command['forceAction']);self.assertTrue(command['forceKinematic'])
        self.assertEqual(command['objectId'],'machine')
        self.assertTrue(audit['task_states_unchanged']);self.assertEqual(audit['agent_actions'],0)
        self.assertEqual(audit['other_pose_changes'],[])
        with self.assertRaisesRegex(ValueError,'twice'):setup.repair(scenario,self.spec,self.root/'audit')

    def test_collision_failure_stops_and_never_uses_forced_placement(self):
        scenario=self.scenario(collision=True)
        with self.assertRaisesRegex(ValueError,'Collision-checked'):setup.repair(scenario,self.spec,self.root/'audit')
        self.assertEqual(len(scenario.controller.calls),1)
        self.assertFalse(scenario.controller.calls[0]['forceAction'])

    def test_other_kitchens_receive_no_setup_action(self):
        scenario=self.scenario(scene='FloorPlan7')
        self.assertIsNone(setup.repair(scenario,self.spec,self.root/'audit'))
        self.assertEqual(scenario.controller.calls,[])

    def test_semantic_state_change_or_occupied_hand_stops_repair(self):
        with self.assertRaisesRegex(ValueError,'task-relevant'):
            setup.repair(self.scenario(change_other=True),self.spec,self.root/'audit')
        scenario=self.scenario();scenario.controller.last_event.metadata['inventoryObjects']=[{'objectId':'mug'}]
        with self.assertRaisesRegex(ValueError,'empty hand'):setup.repair(scenario,self.spec,self.root/'audit')
        self.assertEqual(scenario.controller.calls,[])

    def test_modified_or_retargeted_spec_is_rejected(self):
        data=copy.deepcopy(self.data);data['forceAction']=True
        write(self.spec['path'],data);self.spec['sha256']=sha(self.spec['path'])
        with self.assertRaisesRegex(ValueError,'predeclared'):setup.load_spec(self.spec)
        write(self.spec['path'],self.data)
        with self.assertRaisesRegex(ValueError,'hash changed'):setup.load_spec(self.spec)


if __name__=='__main__':unittest.main()
