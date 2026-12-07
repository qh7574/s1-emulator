import unittest

import s1_boot_evidence as evidence


class StartupEvidenceTests(unittest.TestCase):
    def ledger(self):
        cls = getattr(evidence, 'StartupEvidence', None)
        self.assertTrue(callable(cls), 'missing transaction-aware startup evidence')
        return cls()

    def request(self, ledger, packet=0x3a63c40, command=0x29, context=(0x125, 0x8d)):
        return ledger.begin(packet=packet, group=0x12000, command=command, context=context)

    def response(self, ledger, status=0, packet=0x3a63c40, command=0x29,
                 context=(0x125, 0x8d)):
        return ledger.respond(packet=packet, group=0x12000, command=command,
                              context=context, status=status)

    def test_c3_timeout_is_incomplete_even_without_observed_error(self):
        ledger = self.ledger()
        self.assertEqual(ledger.outcome(endpoint_hit=False)['outcome'], 'incomplete')

    def test_o_zero_handshake_cannot_complete_pending_command29(self):
        ledger = self.ledger()
        self.response(ledger, command=0x52)
        self.request(ledger)
        self.assertEqual(ledger.outcome(endpoint_hit=True)['outcome'], 'incomplete')

    def test_matched_zero_and_real_endpoint_complete_the_observation(self):
        ledger = self.ledger()
        self.request(ledger)
        self.assertTrue(self.response(ledger))
        self.assertEqual(ledger.outcome(endpoint_hit=True)['outcome'], 'completed_success')

    def test_zero_without_endpoint_does_not_claim_success(self):
        ledger = self.ledger()
        self.request(ledger)
        self.response(ledger)
        self.assertEqual(ledger.outcome(endpoint_hit=False)['outcome'], 'incomplete')

    def test_c2_matched_c201_is_an_observed_failure(self):
        ledger = self.ledger()
        self.request(ledger)
        self.response(ledger, status=0xc201)
        self.assertEqual(ledger.outcome(endpoint_hit=False)['outcome'], 'observed_failure')

    def test_pending_marker_is_not_a_terminal_response(self):
        ledger = self.ledger()
        self.request(ledger)
        self.assertFalse(self.response(ledger, status=0xf11e))
        self.assertEqual(ledger.outcome(endpoint_hit=True)['outcome'], 'incomplete')

    def test_wrong_packet_command_or_context_does_not_match(self):
        for change in [dict(packet=0x3a63a00), dict(command=0x52), dict(context=(0x125, 0x8e))]:
            with self.subTest(change=change):
                ledger = self.ledger()
                self.request(ledger)
                self.assertFalse(self.response(ledger, **change))
                self.assertEqual(ledger.outcome(endpoint_hit=True)['outcome'], 'incomplete')

    def test_reused_buffer_does_not_inherit_previous_success(self):
        ledger = self.ledger()
        first = self.request(ledger)
        self.response(ledger)
        second = self.request(ledger)
        self.assertNotEqual(first, second)
        self.assertEqual(ledger.outcome(endpoint_hit=True)['outcome'], 'incomplete')

    def test_overlapping_request_is_a_harness_error(self):
        ledger = self.ledger()
        self.request(ledger)
        with self.assertRaisesRegex(ValueError, 'pending'):
            self.request(ledger)

    def test_guest_report_is_sticky_even_after_later_success(self):
        ledger = self.ledger()
        self.request(ledger)
        self.response(ledger)
        self.assertEqual(ledger.outcome(endpoint_hit=True, guest_error=0x31000002)['outcome'],
                         'observed_failure')

    def test_unknown_nonzero_status_needs_semantics_not_automatic_failure(self):
        ledger = self.ledger()
        self.request(ledger)
        self.response(ledger, status=0xa009)
        self.assertEqual(ledger.outcome(endpoint_hit=True)['outcome'], 'incomplete')

    def test_known_failure_is_not_erased_by_reusing_buffer(self):
        ledger = self.ledger()
        self.request(ledger)
        self.response(ledger, status=0xc201)
        self.request(ledger)
        self.response(ledger)
        self.assertEqual(ledger.outcome(endpoint_hit=True)['outcome'], 'observed_failure')


class PhysicalMappingTests(unittest.TestCase):
    def parse(self, value):
        check = getattr(evidence, 'decode_gpa', None)
        self.assertTrue(callable(check), 'missing checked monitor translation parser')
        return check(value)

    def test_keeps_page_offset_and_high_physical_bits(self):
        self.assertEqual(self.parse('gpa: 0x1f00050d0\r\n'), 0x1f00050d0)

    def test_zero_is_a_real_mapping(self):
        self.assertEqual(self.parse('gpa: 0x0\n'), 0)

    def test_unmapped_is_explicit(self):
        self.assertIsNone(self.parse('Unmapped\n'))

    def test_monitor_errors_cannot_be_interpreted_as_addresses(self):
        with self.assertRaises(ValueError):
            self.parse("unknown command: 'gva2gpa'\n")


class MonitorCpuSelectionTests(unittest.TestCase):
    def test_translation_does_not_depend_on_previous_temporary_monitor(self):
        from s1_startup_trace import StartupTrace
        class StatelessQMP:
            def hmp(self, line):
                return self.cmd('human-monitor-command', {'command-line': line})
            def cmd(self, method, args):
                if args['command-line'].startswith('cpu '):return ''
                return f"gpa: {0x1000 * (args.get('cpu-index', 0) + 1):#x}\n"
        class Emu:
            qmp = StatelessQMP()
        trace = StartupTrace.__new__(StartupTrace)
        trace.emu = Emu()
        self.assertEqual(trace.translate(3, 0x800050d0)['pa'], 0x4000)


if __name__ == '__main__':
    unittest.main()
