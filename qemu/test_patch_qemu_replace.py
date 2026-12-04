import tempfile
import unittest
from pathlib import Path
import patch_qemu

class ReplaceAllTests(unittest.TestCase):
    def test_repeated_application_preserves_existing_replacements(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            f = root / 'code.c'
            f.write_text('CPU_INTERRUPT_DEBUG) S1_CPU_INTERRUPT_DEBUG) CPU_INTERRUPT_DEBUG)')
            args = (root, 'code.c', 'alias', 'CPU_INTERRUPT_DEBUG)', 'S1_CPU_INTERRUPT_DEBUG)', 2)
            self.assertEqual(patch_qemu.apply_replace_all(*args), 'applied')
            expected = 'S1_CPU_INTERRUPT_DEBUG) S1_CPU_INTERRUPT_DEBUG) S1_CPU_INTERRUPT_DEBUG)'
            self.assertEqual(f.read_text(), expected)
            self.assertEqual(patch_qemu.apply_replace_all(*args), 'skip')
            self.assertEqual(f.read_text(), expected)

    def test_unexpected_anchor_count_does_not_mutate(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            f = root / 'code.c'
            f.write_text('old old old')
            with self.assertRaises(SystemExit):
                patch_qemu.apply_replace_all(root, 'code.c', 'fixture', 'old', 'new', 2)
            self.assertEqual(f.read_text(), 'old old old')

if __name__ == '__main__':
    unittest.main()
