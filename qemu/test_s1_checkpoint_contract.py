import unittest

from s1_checkpoint_contract import require_scene


class SceneContractTests(unittest.TestCase):
    def test_accepts_observed_success_endpoints(self):
        cases = [
            ('rtc-release', bytes.fromhex('db7000000002000000000000')),
            ('region-confirm', bytes.fromhex('db700000000200000e000000')),
            ('clock-editor', bytes.fromhex('020000000002000000000000')),
            ('clock-saved', bytes.fromhex('011000000002000000000000')),
        ]
        for stage, state in cases:
            with self.subTest(stage=stage):
                self.assertIsNone(require_scene(stage, state))

    def test_rejects_observed_modal81_before_further_keys(self):
        state = bytes.fromhex('db7000000002000081000000')
        with self.assertRaisesRegex(RuntimeError, 'modal=0x81'):
            require_scene('rtc-release', state)

    def test_a_swap_cannot_replace_the_expected_editor_scene(self):
        with self.assertRaisesRegex(RuntimeError, 'scene=0x70db'):
            require_scene('clock-editor', bytes.fromhex('db7000000002000000000000'))

    def test_region_confirmation_requires_its_original_clock_prompt(self):
        with self.assertRaises(RuntimeError):
            require_scene('region-confirm', bytes.fromhex('db7000000002000000000000'))

    def test_rejects_incomplete_guest_memory(self):
        for state in (b'', bytes(8), bytes(13)):
            with self.subTest(length=len(state)), self.assertRaises(ValueError):
                require_scene('clock-editor', state)

    def test_rejects_unknown_stage(self):
        with self.assertRaises(ValueError):
            require_scene('unknown', bytes(12))


if __name__ == '__main__':
    unittest.main()
