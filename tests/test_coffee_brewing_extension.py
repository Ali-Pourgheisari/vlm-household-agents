"""Preserve earlier outcomes and exact labels while extending TRAIN seeds once."""
import copy
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import extend_coffee_brewing_collection as extension
from coffee_training_common import read,write,sha


class BrewingExtensionTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name)

    def test_exact_four_fresh_train_cases_and_deepcopy(self):
        cases=extension.declared_cases()
        self.assertEqual([(c['id'],c['scene'],c['seed']) for c in cases],
            [('takeover_10','FloorPlan7',2026122410),('takeover_11','FloorPlan12',2026122411),
             ('takeover_12','FloorPlan13',2026122412),('takeover_13','FloorPlan14',2026122413)])
        self.assertTrue(all(c['phase']=='brewing' and c['split']=='train' and c['condition']=='empty' for c in cases))
        cases[0]['seed']=0
        self.assertEqual(extension.declared_cases()[0]['seed'],2026122410)

    def prior(self):
        rows=[]
        accepted={1,2,3,5,6}
        for n in range(1,10):
            phase='preparation' if n<3 else 'cleanup' if n in (5,6) else 'brewing'
            rows.append(dict(id=f'takeover_{n:02d}',phase=phase,state='accepted' if n in accepted else 'no_takeover'))
        write(self.root/'status.json',dict(state='completed',phase='finished',training_started=False,results=rows))
        write(self.root/'collection_plan.json',dict(runtime_interface='frozen_v2',
            verification_protocol='functional_tape_v3',forced_student_errors=False))
        write(self.root/'manifest.json',{})

    def test_prior_outcomes_and_integrity_cannot_be_replaced(self):
        self.prior()
        with mock.patch.object(extension.collector,'integrity_checks',return_value={'ok':True}):
            self.assertEqual(len(extension.verify_prior(self.root)[0]['results']),9)
            data=read(self.root/'status.json');data['results'][6]['state']='accepted'
            write(self.root/'status.json',data)
            with self.assertRaisesRegex(ValueError,'preserved outcomes'):
                extension.verify_prior(self.root)
        self.prior()
        with mock.patch.object(extension.collector,'integrity_checks',return_value={'ok':False}):
            with self.assertRaisesRegex(ValueError,'integrity'):
                extension.verify_prior(self.root)

    def test_old_forced_error_or_training_cannot_be_hidden(self):
        self.prior()
        with mock.patch.object(extension.collector,'integrity_checks',return_value={'ok':True}):
            path=self.root/'collection_plan.json';value=read(path);value['forced_student_errors']=True;write(path,value)
            with self.assertRaises(ValueError):extension.verify_prior(self.root)
            self.prior();path=self.root/'status.json';value=read(path);value['training_started']=True;write(path,value)
            with self.assertRaises(ValueError):extension.verify_prior(self.root)

    def test_preserves_verified_bytes_and_rejects_changed_target_or_unattested_origin(self):
        import test_coffee_functional_tape_protocol as functional
        from coffee_takeover_export import export_bundle
        test=functional.CoffeeFunctionalTapeProtocolTests(methodName='runTest');test.setUp()
        self.addCleanup(test.doCleanups);fixture=test.fixture
        old=self.root/'old';new=self.root/'new';identity=fixture.episode['id']
        source=old/'episodes'/identity;target=new/'episodes'/identity
        shutil.copytree(fixture.bundle,source);shutil.copytree(source,target)
        result=export_bundle(source,old/'dataset',fixture.episode,fixture.native)
        preserved={}
        extension.preserve_export(old,new,fixture.episode,result,{},preserved,validate_only=True)
        self.assertFalse((new/'dataset').exists())
        extension.preserve_export(old,new,fixture.episode,result,{},preserved)
        for path in (old/'dataset').rglob('*'):
            if path.is_file():self.assertEqual(path.read_bytes(),(new/'dataset'/path.relative_to(old/'dataset')).read_bytes())
        self.assertTrue(all(sha(path)==value for path,value in preserved.items()))
        exported=old/'dataset/episodes'/(identity+'.json');original=read(exported)
        for field in ('target','origin'):
            changed=copy.deepcopy(original)
            if field=='target':changed['samples'][0]['conversations'][1]['value']='Action: FIND Cabinet'
            else:changed['provenance'][0]['source_bundle']='/unattested/source'
            write(exported,changed)
            with self.assertRaisesRegex(ValueError,'actual teacher inputs'):
                extension.preserve_export(old,new,fixture.episode,result,{},preserved)

    def test_custom_status_writer_is_used_during_server_startup(self):
        server=mock.Mock();server.poll.return_value=None
        root=self.root;(root/'evaluation').mkdir()
        response=mock.MagicMock();response.__enter__.return_value.status=200
        callback=mock.Mock()
        with mock.patch.object(extension.completion.subprocess,'Popen',return_value=server), \
             mock.patch.object(extension.completion.urllib.request,'urlopen',return_value=response), \
             mock.patch.object(extension.completion,'persist',side_effect=AssertionError('wrong report')):
            self.assertIs(extension.completion.start_server(root,1234,{}, {},persist_fn=callback),server)
        callback.assert_called_once()


if __name__=='__main__':unittest.main()
