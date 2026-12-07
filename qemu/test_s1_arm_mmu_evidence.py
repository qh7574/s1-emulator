import unittest
import s1_arm_mmu_evidence as mmu


class RegisterEvidenceTests(unittest.TestCase):
    def parser(self, xml):
        parse = getattr(mmu, 'translation_registers', None)
        self.assertTrue(callable(parse), 'missing read-only MMU register selector')
        return parse(xml)

    def test_preserves_register_numbers_when_other_regs_are_skipped(self):
        rows = self.parser('<feature><reg name="OTHER" bitsize="32" regnum="80"/>'
                           '<reg name="TTBR0" bitsize="64"/>'
                           '<reg name="SCTLR_S" bitsize="32"/></feature>')
        self.assertEqual([(x['name'], x['regnum'], x['bitsize']) for x in rows],
                         [('TTBR0', 81, 64), ('SCTLR_S', 82, 32)])

    def test_does_not_read_unrelated_potentially_effectful_regs(self):
        self.assertEqual(self.parser('<feature><reg name="PMOVSR" bitsize="32" regnum="80"/></feature>'), [])

    def test_tls_selection_is_explicit_and_preserves_xml_number(self):
        xml='<feature><reg name="TTBR0" bitsize="64" regnum="184"/><reg name="TPIDRURO" bitsize="32"/></feature>'
        self.assertEqual([r['name'] for r in mmu.translation_registers(xml)], ['TTBR0'])
        rows=mmu.translation_registers(xml,names=('TPIDRURO',))
        self.assertEqual([(r['name'],r['regnum']) for r in rows],[('TPIDRURO',185)])

    def test_requires_a_known_initial_register_number(self):
        with self.assertRaises(ValueError):
            self.parser('<feature><reg name="TTBR0" bitsize="64"/></feature>')

    def test_cp15_response_has_verified_width_and_byte_order(self):
        decode = getattr(mmu, 'decode_register', None)
        self.assertTrue(callable(decode), 'missing system register response decoder')
        self.assertEqual(decode('00000000f1000000', 64), 0xf100000000)
        with self.assertRaises(ValueError):decode('E14', 64)
        with self.assertRaises(ValueError):decode('00000000', 64)


    def test_short_xml_fragments_advance_by_actual_received_bytes(self):
        xml = '<feature><reg name="TTBR0" bitsize="64" regnum="80"/></feature>'
        class RSP:
            sent = 0
            def req(self, command):
                if command.startswith('qXfer:'):
                    offset = int(command.rsplit(':', 1)[1].split(',')[0], 16)
                    self_outer.assertEqual(offset, self.sent, 'skipped bytes in short qXfer reply')
                    chunk = xml[offset:offset+7]
                    self.sent += len(chunk)
                    return ('l' if self.sent == len(xml) else 'm') + chunk
                return '00000000f1000000'
        class Emu:
            rsp = RSP()
            def select_thread(self, cpu):pass
        self_outer = self
        result = mmu.read_translation_registers(Emu(), 3)
        self.assertEqual(result['registers'][0]['value'], 0xf100000000)


if __name__ == '__main__':unittest.main()
