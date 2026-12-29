"""Missing-kitchen provisioning must preserve scene identity and common evaluation inputs."""
import copy
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import coffee_scene_cache as cache
import run_coffee_takeover_training as pipeline
from coffee_training_common import read, write, sha


class SceneCacheTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.base = dict(names={'FloorPlan2':['Mug_old']}, types={'FloorPlan2':['Mug']})
        self.mapping = {'Apple':'AppleSliced', 'Egg':'EggCracked'}
        self.metadata = dict(sceneName='FloorPlan9', lastActionSuccess=True, objects=[
            dict(name='Mug_real', objectType='Mug', objectId='mug|real'),
            dict(name='CoffeeMachine_real', objectType='CoffeeMachine', objectId='machine|real')])
        self.benchmark = self.root / 'benchmark'
        self.base_path = self.benchmark / cache.CACHE
        write(self.base_path, self.base)
        write(self.root / 'metadata.json', self.metadata)
        constants = self.benchmark / 'AsgardBench/constants.py'
        constants.write_text('SLICED_TYPES = ' + repr(self.mapping) + '\n')
        self.extension = dict(schema=cache.SCHEMA, scene='FloorPlan9',
            base_cache_sha256=sha(self.base_path), metadata_path=str(self.root/'metadata.json'),
            metadata_sha256=sha(self.root/'metadata.json'), constants_path=str(constants),
            constants_sha256=sha(constants), sliced_types=self.mapping,
            entry=cache.build_extension(self.base, self.metadata, 'FloorPlan9', self.mapping))
        self.save_extension()

    def save_extension(self):
        path=self.root/'extension.json';write(path,self.extension)
        self.spec=dict(path=str(path), sha256=sha(path))

    def test_only_actual_object_names_and_official_dynamic_types_are_added(self):
        entry=self.extension['entry']
        self.assertEqual(entry['names'],['Mug_real','CoffeeMachine_real'])
        self.assertEqual(set(entry['types']),{'Mug','CoffeeMachine','AppleSliced','EggCracked'})
        self.assertEqual(self.base,read(self.base_path))

    def test_both_model_arms_receive_identical_extension_and_existing_scenes_stay_equal(self):
        original=self.base_path.read_bytes();digests=[]
        for arm in ('current_adapter','takeover_candidate'):
            target=self.root/arm;shutil.copytree(self.benchmark,target)
            result=cache.apply_extension(target,self.spec,'FloorPlan9')
            merged=read(target/cache.CACHE)
            for kind in ('names','types'):
                self.assertEqual(merged[kind]['FloorPlan2'],self.base[kind]['FloorPlan2'])
            self.assertEqual(result['changed_files'],[cache.CACHE])
            digests.append(result['after_sha256'])
        self.assertEqual(digests[0],digests[1])
        self.assertEqual(original,self.base_path.read_bytes())

    def test_preflight_fails_before_launch_without_missing_scene_provisioning(self):
        with self.assertRaisesRegex(ValueError,'Missing scene cache for FloorPlan9'):
            cache.preflight(self.benchmark,['FloorPlan2','FloorPlan9'],{})
        cache.preflight(self.benchmark,['FloorPlan2','FloorPlan9'],{'FloorPlan9':self.spec})
        with self.assertRaises(ValueError):
            cache.preflight(self.benchmark,['FloorPlan2'],{'FloorPlan9':self.spec})

    def test_existing_or_partially_cached_scenes_cannot_be_overwritten(self):
        for kind in ('names','types'):
            changed=copy.deepcopy(self.base);changed[kind]['FloorPlan9']=[]
            with self.assertRaisesRegex(ValueError,'wholly absent'):
                cache.build_extension(changed,self.metadata,'FloorPlan9',self.mapping)
        cache.apply_extension(self.benchmark,self.spec,'FloorPlan9')
        with self.assertRaises(ValueError):cache.apply_extension(self.benchmark,self.spec,'FloorPlan9')

    def test_wrong_scene_failed_initialization_missing_coffee_objects_and_duplicates_rejected(self):
        variants=[dict(sceneName='FloorPlan10'),dict(lastActionSuccess=False),
                  dict(objects=self.metadata['objects'][:1]),dict(objects=self.metadata['objects']*2)]
        for change in variants:
            with self.subTest(change=change),self.assertRaises(ValueError):
                cache.build_extension(self.base,dict(self.metadata,**change),'FloorPlan9',self.mapping)

    def test_metadata_constants_and_extension_tampering_fail_closed(self):
        for path in (self.root/'metadata.json',Path(self.extension['constants_path']),self.root/'extension.json'):
            old=path.read_bytes();path.write_bytes(old+b' ')
            with self.subTest(path=path),self.assertRaises(ValueError):
                cache.load_extension(self.spec,self.base_path,'FloorPlan9')
            path.write_bytes(old)
        self.extension['sliced_types']={'Fake':'FakeSliced'};self.save_extension()
        with self.assertRaisesRegex(ValueError,'official constants'):
            cache.load_extension(self.spec,self.base_path,'FloorPlan9')

    def test_fabricated_names_cannot_pass_even_with_a_new_extension_hash(self):
        self.extension['entry']['names'].append('Mug_fabricated');self.save_extension()
        with self.assertRaisesRegex(ValueError,'actual simulator'):
            cache.load_extension(self.spec,self.base_path,'FloorPlan9')

    def test_completed_reference_is_reused_and_preserves_original_budget_and_pose(self):
        previous=self.root/'previous/heldout_references/heldout_dirty_2/generate'
        shutil.copytree(self.benchmark,previous/'benchmark')
        goal=dict(action_goals={'Drink Coffee':True},state_goals=[{'outcome':'success'}],
                  put_away_goals=[{'outcome':'success'}])
        native=dict(name='coffee_dirty2',scene='FloorPlan2',task_failed=False,goal=goal,
                    steps=[dict(pose={'x':1,'z':2})],setup_actions=[])
        write(previous/'dataset/coffee_dirty2/plan.json',native)
        mug=dict(name='Mug_old',objectType='Mug',isPickedUp=True,isFilledWithLiquid=True,fillLiquid='coffee')
        audit=dict(status='complete',drink_events=[dict(object_name='Mug_old',admin_task=False,
            action_context='drink',result=True,before=dict(objects=[mug]),
            after=dict(objects=[dict(mug,isFilledWithLiquid=False)]))])
        write(previous/'audit.json',audit)
        intent=dict(retention_tasks=[],heldout_tasks=[dict(id='heldout_dirty_2',scene='FloorPlan2',
            condition='Mug(d)',seed=2026122401)],resume_inputs_from=str(self.root/'previous'))
        status=dict(stages={});preserved={}
        with mock.patch.object(pipeline,'verify_archive',return_value=(self.benchmark,None)), \
                mock.patch.object(pipeline,'read',side_effect=lambda p:{} if p==pipeline.LOCK else read(p)), \
                mock.patch.object(pipeline,'persist'),mock.patch.object(pipeline,'run_command') as run, \
                mock.patch('verify_coffee_teacher.snapshot',side_effect=lambda a,b:shutil.copytree(a,b)):
            tasks=pipeline.heldout_references(self.root/'new',status,intent,{},preserved)
        run.assert_not_called()
        reference=read(tasks[0]['reference_plan'])
        self.assertEqual(reference['initial_pose'],native['steps'][0]['pose'])
        self.assertEqual(reference['step_count'],1)
        self.assertNotIn('steps',reference)
        self.assertIn(str(previous/'audit.json'),preserved)


if __name__=='__main__':unittest.main()
