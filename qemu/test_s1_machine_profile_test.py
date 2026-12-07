"""Regressions for binding the probed executable to its reported identity."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import s1_machine_profile_test as probe


@unittest.skipUnless(os.name == 'posix', 'Executable PATH behavior is exercised in WSL/POSIX')
class ExecutableIdentityTests(unittest.TestCase):
    def test_relative_candidate_wins_over_same_named_path_executable(self):
        # Without resolving the CLI path, Popen runs the PATH decoy while the
        # report hashes the local candidate. Both stubs exit before any VM exists.
        temp = Path(__file__).resolve().parents[1] / '_scratch' / 'test-machine-profile'
        temp.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temp) as directory:
            root = Path(directory).resolve()
            local = root / 'candidate'
            decoy = root / 'path'
            local.mkdir()
            decoy.mkdir()
            marker = root / 'started.jsonl'
            for destination, identity in ((local, 'candidate'), (decoy, 'decoy')):
                executable = destination / 'qemu-system-arm'
                executable.write_text(f'#!{sys.executable}\nfrom pathlib import Path\nwith Path({str(marker)!r}).open("a") as stream: stream.write({identity!r} + "\\n")\nraise SystemExit(1)\n')
                executable.chmod(0o700)
            original = Path.cwd()
            try:
                os.chdir(local)
                with patch.dict(os.environ, {'PATH': str(decoy) + os.pathsep + os.environ.get('PATH', '')}), patch.object(sys, 'argv', ['probe', '--qemu', './qemu-system-arm', '--out', str(root / 'results')]), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(probe.main(), 1)  # Deliberately failing startup stubs.
            finally:
                os.chdir(original)
            self.assertEqual(marker.read_text().splitlines(), ['candidate'] * 4)
            report = json.loads((root / 'results/report.json').read_text())
            self.assertEqual(report['qemu'], str(local / 'qemu-system-arm'))
            self.assertEqual(report['qemu_sha256'], hashlib.sha256((local / 'qemu-system-arm').read_bytes()).hexdigest())


class APUFixtureRegionTests(unittest.TestCase):
    def test_detects_actual_bootstrap_and_runtime_region_names(self):
        names=['s1-apu.bootstrap-mailbox','s1-apu.explicit-runtime-request',
               's1-apu.bootstrap-controls']
        tree='\n'.join('0000-0010 (prio 10, i/o): '+name for name in names)
        self.assertCountEqual(probe.mapped_apu_fixtures(tree),names)

    def test_plain_coprocessor_ram_is_not_an_enabled_fixture(self):
        self.assertEqual(probe.mapped_apu_fixtures(
            '0000-ffff (prio 0, ram): coprocessor-upload-sram'),[])


if __name__ == '__main__':
    unittest.main()
