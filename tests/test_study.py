"""One-command handoff: no live model calls or browser."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from pipeline import study


class StudyLauncherTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.args = ['--memory', str(self.root/'memory'), '--study-dir', str(self.root/'review'),
                     '--participant', 'p02', '--no-browser']

    def tearDown(self):
        self.tmp.cleanup()

    def test_successful_build_opens_evaluation_with_shared_settings(self):
        with patch.object(study.ingest, 'main', return_value=0) as build, patch.object(study.guided, 'main') as evaluate:
            status = study.main(self.args+['--export', 'conversations.json', '--model', 'test-model', '--effort', 'none'])
        self.assertEqual(status, 0)
        self.assertIn('goals_rationale', build.call_args.args[0])
        for args in (build.call_args.args[0], evaluate.call_args.args[0]):
            self.assertEqual(args[args.index('--model')+1], 'test-model')
            self.assertEqual(args[args.index('--effort')+1], 'none')
        self.assertIn('--no-browser', evaluate.call_args.args[0])

    def test_failed_build_never_starts_evaluation(self):
        with patch.object(study.ingest, 'main', return_value=1), patch.object(study.guided, 'main') as evaluate:
            self.assertEqual(study.main(self.args+['--export', 'export.json']), 1)
            evaluate.assert_not_called()

    def test_existing_memory_skips_build(self):
        memory = self.root/'memory'
        (memory/'archive/batches').mkdir(parents=True)
        for name in ('memories.json', 'meta.json', 'index.json'):
            (memory/name).write_text('{}')
        with patch.object(study.ingest, 'main') as build, patch.object(study.guided, 'main') as evaluate:
            self.assertEqual(study.main(self.args), 0)
            build.assert_not_called()
            evaluate.assert_called_once()

    def test_bad_paths_or_ids_fail_before_paid_work(self):
        for extra in [['--participant', '../bad'], ['--study-dir', str(self.root/'memory/review')], ['--workers', '0']]:
            with patch.object(study.ingest, 'main') as build, self.assertRaises(SystemExit):
                study.main(self.args+['--export', 'export.json']+extra)
            build.assert_not_called()
