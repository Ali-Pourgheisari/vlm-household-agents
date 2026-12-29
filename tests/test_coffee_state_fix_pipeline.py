"""Additional state testing must not proceed after a traded or unmatched primary result."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from run_coffee_state_fix import primary_gate


class StateFixGateTests(unittest.TestCase):
    def test_requires_all_three_full_successes_with_matched_starts(self):
        comparison=dict(state='completed',tasks=[dict(matched_start=True,
            observed_state=dict(verified_full_success=True)) for _ in range(3)])
        self.assertTrue(primary_gate(comparison))
        comparison['tasks'][0]['observed_state']['verified_full_success']=False
        self.assertFalse(primary_gate(comparison))
        comparison['tasks'][0]['observed_state']['verified_full_success']=True
        comparison['tasks'][0]['matched_start']=False
        self.assertFalse(primary_gate(comparison))
        comparison['tasks'][0]['matched_start']=True
        comparison['state']='running'
        self.assertFalse(primary_gate(comparison))


if __name__=='__main__':unittest.main()
