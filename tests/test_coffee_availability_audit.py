import copy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from verify_coffee_availability_audit import normalize_counter,require_exclusion_evidence

ERROR='No candidate objects for action find with specifier Types: SaltShaker'


class CounterRepairTests(unittest.TestCase):
    def raw(self):
        return dict(variant='explicit-find-availability-v1',master_vocabulary=['Mug','SaltShaker'],
                    allowed_types=['Mug'],blocked={'SaltShaker':dict(decision=29,error=ERROR)},
                    events=[dict(event='excluded',object_type='SaltShaker',decision=29,evidence=ERROR)])

    def test_only_proven_postaction_timestamps_change_without_mutating_original(self):
        raw=self.raw();original=copy.deepcopy(raw);fixed=normalize_counter(raw)
        self.assertEqual(raw,original)
        self.assertEqual(fixed['blocked']['SaltShaker']['decision'],28)
        self.assertEqual(fixed['events'][0]['decision'],28)
        fixed['blocked']['SaltShaker']['decision']=29;fixed['events'][0]['decision']=29
        self.assertEqual(fixed,raw)

    def test_preaction_restore_timestamps_are_never_shifted(self):
        raw=self.raw();raw['blocked']={};raw['allowed_types']=raw['master_vocabulary']
        raw['events'].append(dict(event='restored',object_type='SaltShaker',decision=30,evidence='currently visible or held candidate'))
        fixed=normalize_counter(raw)
        self.assertEqual(fixed['events'][0]['decision'],28)
        self.assertEqual(fixed['events'][1]['decision'],30)

    def test_unknown_schema_or_invalid_offset_is_rejected(self):
        for mutate in [lambda x:x.update(variant='unknown'),lambda x:x['events'][0].update(decision=1),
                       lambda x:x['events'][0].update(event='unknown')]:
            x=self.raw();mutate(x)
            with self.assertRaises(ValueError):normalize_counter(x)

    def test_known_bad_index_still_fails_until_exact_normalization(self):
        raw=self.raw()['events'][0]
        steps=[dict(action='find',object='Mug',action_success=True,log='') for _ in range(29)]
        steps[27]=dict(action='find',object='SaltShaker',action_success=False,log='[STEP ERROR] '+ERROR+'\n')
        steps[28]=dict(action='invalid_response',object='SaltShaker',action_success=False,log='parser rejected')
        with self.assertRaises(ValueError):require_exclusion_evidence(raw,steps)
        require_exclusion_evidence(normalize_counter(self.raw())['events'][0],steps)

    def test_visibility_errors_successful_find_and_wrong_targets_cannot_pass(self):
        event=normalize_counter(self.raw())['events'][0]
        steps=[dict(action='find',object='SaltShaker',action_success=False,log='[STEP ERROR] '+ERROR+'\n') for _ in range(28)]
        for mutate in [lambda s:s.update(action_success=True),lambda s:s.update(object='Mug'),
                       lambda s:s.update(log='[STEP ERROR] Cannot pick up SaltShaker as it is not visible.\n'),
                       lambda s:s.update(log='[STEP ERROR] prefix '+ERROR+'\n')]:
            modified=copy.deepcopy(steps);mutate(modified[27])
            with self.assertRaises(ValueError):require_exclusion_evidence(event,modified)


if __name__=='__main__':unittest.main()
