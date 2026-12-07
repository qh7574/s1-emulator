from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import s1_kernel_log as strict


class KernelPhysicalLogSpec(unittest.TestCase):
    def test_cpu_specific_translation_precedes_physical_log_read(self):
        with tempfile.TemporaryDirectory() as temp:
            calls = []
            class QMP:
                def cmd(self, method, args):
                    calls.append((method, args))
                    if args['command-line'].startswith('gva2gpa'):
                        return 'gpa: 0x804fd984\n'
                    import shlex
                    file = Path(shlex.split(args['command-line'])[-1])
                    file.write_bytes(b'NVMe: original probe\0')
                    return ''
            result = strict.capture_kernel_log(SimpleNamespace(qmp=QMP()), Path(temp), cpu=3, size=21)
            self.assertEqual(result['pa'], 0x804fd984)
            self.assertEqual(result['text'], 'NVMe: original probe\x00')
            self.assertEqual(calls[0][1]['cpu-index'], 3)
            self.assertTrue(calls[1][1]['command-line'].startswith('pmemsave 0x804fd984 21 '))

    def test_unmapped_kernel_log_is_recorded_without_virtual_rsp_read(self):
        with tempfile.TemporaryDirectory() as temp:
            class QMP:
                def cmd(self, method, args):
                    return 'Unmapped\n'
            result = strict.capture_kernel_log(SimpleNamespace(qmp=QMP()), Path(temp), cpu=3)
            self.assertIsNone(result['pa'])
            self.assertNotIn('text', result)


if __name__ == '__main__': unittest.main()
