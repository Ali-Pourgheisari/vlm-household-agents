"""Ensure the validator rejects silent supervision and truncation errors."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from validate_coffee_training_loader import validate_label_span


class ActionLabelValidationTests(unittest.TestCase):
    def test_accepts_exact_assistant_tail_with_prompt_and_images_masked(self):
        self.assertEqual(validate_label_span([10,99,20,30], [-100,-100,20,30], [20,30],99),2)

    def test_rejects_prompt_supervision(self):
        with self.assertRaisesRegex(ValueError,'unintended supervision'):
            validate_label_span([10,99,20,30],[10,-100,20,30],[20,30],99)

    def test_rejects_masked_action_target(self):
        with self.assertRaisesRegex(ValueError,'masked or has incorrect labels'):
            validate_label_span([10,20,30],[-100,-100,-100],[20,30],99)

    def test_rejects_truncated_or_misaligned_answer(self):
        with self.assertRaisesRegex(ValueError,'suffix differs'):
            validate_label_span([10,20],[-100,20],[20,30],99)
        with self.assertRaisesRegex(ValueError,'suffix differs'):
            validate_label_span([10,20,30],[-100,20],[20,30],99)

    def test_rejects_image_token_in_supervised_tail(self):
        with self.assertRaisesRegex(ValueError,'Image token receives supervision'):
            validate_label_span([10,99,30],[-100,99,30],[99,30],99)


if __name__ == '__main__':
    unittest.main()
