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

    def test_accepts_observed_clock_save_acknowledgement_prompt(self):
        # Observed in run 05: the stock firmware acknowledges a completed clock
        # save with a modal message while still on scene 2, before leaving the
        # wizard. This is an intermediate endpoint, not the main HUD.
        state = bytes.fromhex('02000000000200009c000000')
        self.assertIsNone(require_scene('clock-save-ack', state))

    def test_save_acknowledgement_prompt_is_not_the_editor_page(self):
        state = bytes.fromhex('020000000002000000000000')
        with self.assertRaises(RuntimeError):
            require_scene('clock-save-ack', state)

    def test_save_acknowledgement_prompt_cannot_stand_in_for_the_main_hud(self):
        state = bytes.fromhex('02000000000200009c000000')
        with self.assertRaisesRegex(RuntimeError, 'modal=0x9c'):
            require_scene('clock-saved', state)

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


class CenterReleaseContractTests(unittest.TestCase):
    def require_release(self, samples):
        import s1_checkpoint_contract as contract
        check = getattr(contract, 'require_center_released', None)
        self.assertTrue(callable(check), 'missing physical CENTER release evidence gate')
        return check(samples)

    @staticmethod
    def sample(tick=100, gpio=0x10, raw=0, logical=0):
        return dict(tick=tick, gpio=gpio, raw=raw, logical=logical)

    def test_two_distinct_released_scans(self):
        self.assertIsNone(self.require_release([self.sample(), self.sample(tick=101)]))

    def test_previous_observed_raw_center_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'CENTER'):
            self.require_release([self.sample(), self.sample(tick=101, raw=0x10)])

    def test_gpio_and_logical_must_both_be_released(self):
        for change in (dict(gpio=0), dict(logical=0x10)):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                self.require_release([self.sample(), self.sample(tick=101, **change)])

    def test_duplicate_tick_or_single_scan_is_not_evidence(self):
        for samples in ([self.sample()], [self.sample(), self.sample()]):
            with self.subTest(samples=samples), self.assertRaises(RuntimeError):
                self.require_release(samples)

    def test_old_clean_samples_cannot_hide_a_new_held_sample(self):
        with self.assertRaises(RuntimeError):
            self.require_release([self.sample(tick=98), self.sample(tick=99),
                                  self.sample(raw=0x10)])

    def test_counter_wrap_and_unrelated_keys_are_allowed(self):
        self.assertIsNone(self.require_release([
            self.sample(tick=0xffffffff, raw=8, logical=8), self.sample(tick=0)]))


class KeyRouteContractTests(unittest.TestCase):
    def require_route(self, index, handler):
        import s1_checkpoint_contract as contract
        check = getattr(contract, 'require_key_route_ready', None)
        self.assertTrue(callable(check), 'missing UI key route readiness gate')
        return check(index, handler)

    def test_accepts_an_installed_original_handler(self):
        self.assertIsNone(self.require_route(3, 0x00621E03))

    def test_rejects_the_empty_slot_that_swallowed_the_region_key(self):
        with self.assertRaisesRegex(RuntimeError, 'handler'):
            self.require_route(3, 0)

    def test_rejects_indexes_outside_the_route_table(self):
        for index in (-1, 0xfa):
            with self.subTest(index=index), self.assertRaises(RuntimeError):
                self.require_route(index, 0x00621E03)


if __name__ == '__main__':
    unittest.main()
