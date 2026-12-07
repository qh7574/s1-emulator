import tempfile
import unittest
from pathlib import Path
import patch_qemu

class ReplaceAllTests(unittest.TestCase):
    def test_cpu_load_store_include_does_not_duplicate_on_repeat(self):
        patch=next(p for p in patch_qemu.PATCHES
                   if p[0]=='target/arm/helper.c' and 'exec/cpu_ldst.h' in p[3])
        with tempfile.TemporaryDirectory() as name:
            root=Path(name); target=root/'target/arm/helper.c'
            target.parent.mkdir(parents=True)
            target.write_text('#include "exec/exec-all.h"\n')
            self.assertEqual(patch_qemu.apply_text_patch(root,*patch),'applied')
            once=target.read_bytes()
            self.assertEqual(target.read_text().count('#include "exec/cpu_ldst.h"'),1)
            self.assertEqual(patch_qemu.apply_text_patch(root,*patch),'skip')
            self.assertEqual(target.read_bytes(),once)

    def test_pl022_dependency_does_not_duplicate_on_repeated_patch(self):
        patch=next(p for p in patch_qemu.PATCHES if p[0]=='hw/arm/Kconfig' and 'select PL022' in p[3])
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);target=root/'hw/arm/Kconfig';target.parent.mkdir(parents=True)
            target.write_text(patch[2])
            self.assertEqual(patch_qemu.apply_text_patch(root,*patch),'applied')
            before=target.read_text()
            self.assertEqual(patch_qemu.apply_text_patch(root,*patch),'skip')
            self.assertEqual(target.read_text(),before)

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


class VfpAccessCheckTests(unittest.TestCase):
    """The patch must preserve exception routing and migrate the old bypass."""

    original = '''bool vfp_access_check(DisasContext *s)
{
    if (arm_dc_feature(s, ARM_FEATURE_M)) {
        return vfp_access_check_m(s, false);
    } else {
        return vfp_access_check_a(s, false);
    }
}
'''
    legacy = original.replace(
        '{\n',
        '{\n    /* [S1 research harness] disable lazy VFP trapping: the S1 firmware\n'
        '     * assumes VFP is usable once CPACR is programmed. */\n'
        '    return true;\n', 1)

    def apply_vfp(self, root):
        for patch in patch_qemu.PATCHES:
            if patch[0] == 'target/arm/tcg/translate-vfp.c':
                patch_qemu.apply_text_patch(root, *patch)

    def assert_runtime_checks(self, text, directory):
        # Real C evaluation: the old unconditional success bypasses both stubs.
        import subprocess
        source = directory / 'vfp-check.c'
        source.write_text('''#include <stdbool.h>
typedef struct { bool m, enabled; } DisasContext;
#define ARM_FEATURE_M 1
static int route;
static bool arm_dc_feature(DisasContext *s, int feature) { return s->m; }
static bool vfp_access_check_m(DisasContext *s, bool skip) {
    route = 1; return s->enabled && !skip;
}
static bool vfp_access_check_a(DisasContext *s, bool ignore) {
    route = 2; return s->enabled || ignore;
}
''' + text + '''
int main(void) {
    DisasContext a = { false, false }, m = { true, false };
    if (vfp_access_check(&a) || route != 2) return 1;
    if (vfp_access_check(&m) || route != 1) return 2;
    a.enabled = m.enabled = true;
    if (!vfp_access_check(&a) || route != 2) return 3;
    if (!vfp_access_check(&m) || route != 1) return 4;
    return 0;
}
''')
        binary = directory / 'vfp-check'
        subprocess.run(['cc', '-o', str(binary), str(source)], check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        result = subprocess.run([str(binary)], capture_output=True)
        self.assertEqual(result.returncode, 0,
                         'disabled VFP must reach the original exception checks')

    def check_source(self, initial):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            target = root / 'target/arm/tcg/translate-vfp.c'
            target.parent.mkdir(parents=True)
            target.write_text(initial)
            self.apply_vfp(root)
            self.assert_runtime_checks(target.read_text(), root)
            once = target.read_bytes()
            self.apply_vfp(root)
            self.assertEqual(target.read_bytes(), once)
            self.assert_runtime_checks(target.read_text(), root)

    def test_pristine_source_keeps_original_access_checks_on_repeat(self):
        self.check_source(self.original)

    def test_legacy_bypass_migrates_to_original_access_checks_on_repeat(self):
        self.check_source(self.legacy)

    def test_ambiguous_legacy_source_is_rejected_without_mutation(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            target = root / 'target/arm/tcg/translate-vfp.c'
            target.parent.mkdir(parents=True)
            target.write_text(self.legacy * 2)
            before = target.read_bytes()
            with self.assertRaises(SystemExit):
                self.apply_vfp(root)
            self.assertEqual(target.read_bytes(), before)

    def reject_vfp_source(self, text):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            target = root / 'target/arm/tcg/translate-vfp.c'
            target.parent.mkdir(parents=True)
            target.write_text(text)
            before = target.read_bytes()
            with self.assertRaises(SystemExit):
                self.apply_vfp(root)
            self.assertEqual(target.read_bytes(), before)

    def test_disabled_pristine_does_not_hide_active_legacy_bypass(self):
        self.reject_vfp_source('#if 0\n' + self.original + '#endif\n' + self.legacy)

    def test_duplicate_pristine_definition_is_rejected(self):
        self.reject_vfp_source(self.original * 2)


if __name__ == '__main__':
    unittest.main()
