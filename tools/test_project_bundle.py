"""Test the published Project files through the offline startup command."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from build_project_bundle import build_bundle


class ProjectBundleTests(unittest.TestCase):
    def test_clean_extraction_and_refusal_to_initialize_invalid_runs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            distribution = root / 'project'
            metadata = build_bundle(distribution)
            package, = distribution.glob('*.zip')
            prompt, = distribution.glob('*.txt')
            rag, = distribution.glob('*.md')
            self.assertEqual(len(list(distribution.iterdir())), 3)
            toolkit = root / 'extracted'
            with ZipFile(package) as archive:
                self.assertIsNone(archive.testzip())
                archive.extractall(toolkit)
            self.assertFalse((toolkit / '.git').exists())

            node = shutil.which('node')
            self.assertIsNotNone(node)
            env = {**os.environ, 'PATH': str(Path(node).parent)}
            self.assertIsNone(shutil.which('git', path=env['PATH']))

            def run(name):
                return subprocess.run(
                    [sys.executable, 'tools/preflight.py', '--project-prompt', str(prompt),
                     '--project-rag', str(rag), '--run-dir', name, '--run-id', name],
                    cwd=toolkit, env=env, capture_output=True, text=True, encoding='utf-8',
                    timeout=30,
                )

            result = run('clean')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            progress = json.loads((toolkit / 'clean/progress.json').read_bytes())
            self.assertEqual(progress['toolkitRelease'], metadata['toolkitRelease'])
            self.assertEqual(progress['preflightLockSha256'], metadata['lockSha256'])

            cases = [
                ('mixed-prompt', prompt, b'Other release\n', 'Project Prompt does not match'),
                ('mixed-rag', rag, b'Other release\n', 'Project RAG does not match'),
                ('missing-tool', toolkit / 'tools/validate_bank.py', None, 'Missing required file'),
                ('modified-tool', toolkit / 'tools/validate_bank.py', b'# changed', 'Version/hash mismatch'),
                ('modified-framework', toolkit / 'output/v4.3/Voc_System_v2.2_Framework.html',
                 b'<!-- changed -->', 'Framework is unavailable or has changed'),
            ]
            for name, file, replacement, expected in cases:
                with self.subTest(name=name):
                    original = file.read_bytes()
                    if replacement is None:
                        file.unlink()
                    else:
                        file.write_bytes(replacement)
                    try:
                        blocked = run(name)
                        self.assertEqual(blocked.returncode, 1, blocked.stdout + blocked.stderr)
                        self.assertIn(expected, blocked.stdout)
                        self.assertFalse((toolkit / name / 'progress.json').exists())
                    finally:
                        file.write_bytes(original)
