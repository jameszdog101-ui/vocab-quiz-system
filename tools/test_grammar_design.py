"""Regression tests for designated grammar coverage in vocabulary releases."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from grammar_design import DEFAULT_SNAPSHOT, make_plan, quota, source_rows
from record_review import record
from release_quiz import release
from test_release import FRAMEWORK, fixture_bank, fixture_exports, prepare_run
from validate_bank import validate


class GrammarDesignTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = json.loads(DEFAULT_SNAPSHOT.read_bytes())

    def plan(self, count, percent):
        return make_plan(count, percent, rows=[33] if percent else [], snapshot=self.snapshot)

    def bank(self, percent):
        bank = fixture_bank(seed='grammar-coverage')
        bank['settings']['grammarDesign'] = self.plan(4, percent)
        for item in bank['items'][:quota(4, percent)]:
            item['grammarStructures'] = ['一般動詞過去式', '其他句型']
            item['grammarDesign'] = {'row': 33, 'structure': '一般動詞過去式',
                                     'reviewStatus': 'passed', 'lexicalReason': 'Test fixture from the recorded clue.'}
        return record(bank, [1, 2, 3, 4], 'unit-test fixture only')

    def test_catalog_and_quota(self):
        self.assertEqual(len(source_rows(self.snapshot)), 120)
        self.assertEqual(quota(5, 50), 3)
        self.assertEqual(quota(82, 30), 25)
        self.assertEqual(quota(1, 1), 0)
        self.assertEqual(quota(10, 0), 0)
        self.assertEqual(quota(10, 100), 10)
        for invalid in (-1, 101, 30.5, True, '30'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                quota(82, invalid)
        with self.assertRaisesRegex(ValueError, 'approved Google Sheet'):
            make_plan(50, 30, rows=[33], snapshot={**self.snapshot, 'spreadsheetId': 'other'})
        with self.assertRaisesRegex(ValueError, 'at least one semester'):
            make_plan(50, 30, snapshot=self.snapshot)
        with self.assertRaisesRegex(ValueError, 'missing from the source snapshot'):
            make_plan(50, 30, rows=[999], snapshot=self.snapshot)
        self.assertEqual(self.plan(50, 30)['source']['topics'][0]['semester'], '7下')

    def test_legacy_zero_one_and_all(self):
        legacy = validate(fixture_bank(), require_release=True)
        self.assertTrue(legacy['passed'], legacy['errors'])
        self.assertNotIn('grammarDesign', legacy)
        for percent, count in [(0, 0), (30, 1), (100, 4)]:
            with self.subTest(percent=percent):
                result = validate(self.bank(percent), require_release=True)
                self.assertTrue(result['passed'], result['errors'])
                self.assertEqual(result['grammarDesign']['passedQuestions'], count)

    def test_rejects_shortfall_unreviewed_out_of_scope_and_changed_review(self):
        bank = self.bank(30)
        for change, expected in [
            (lambda b: b['items'][0].pop('grammarDesign'), 'quota mismatch'),
            (lambda b: b['items'][0]['grammarDesign'].update(row=32), 'outside the approved scope'),
            (lambda b: b['items'][0]['grammarDesign'].update(structure='未出現結構'), 'must match'),
            (lambda b: b['items'][0]['grammarDesign'].update(lexicalReason=''), 'lexical reason'),
            (lambda b: b['items'][0]['grammarDesign'].update(lexicalReason='Changed reason'), 'stale'),
            (lambda b: b['settings']['grammarDesign'].update(requiredQuestions=2), 'does not match'),
        ]:
            with self.subTest(expected=expected):
                changed = copy.deepcopy(bank)
                change(changed)
                result = validate(changed, require_release=True)
                self.assertFalse(result['passed'])
                self.assertTrue(any(expected in error for error in result['errors']), result['errors'])

    def test_partial_draft_and_review_do_not_require_full_quota(self):
        bank = self.bank(100)
        self.assertTrue(validate(bank, require_release=True, question_ids=[1])['passed'])
        bank['items'][0]['grammarDesign'].update(reviewStatus='pending', lexicalReason='')
        self.assertTrue(validate(bank, draft=True, question_ids=[1])['passed'])
        self.assertFalse(validate(bank, require_release=True, question_ids=[1])['passed'])

    def test_new_run_releases_with_teacher_grammar_report(self):
        with tempfile.TemporaryDirectory() as directory:
            run, bank_path = prepare_run(directory, self.bank(30), repair=False)
            export_path, _ = fixture_exports(run, bank_path)
            destination = Path(directory) / 'published'
            result = release(bank_path, FRAMEWORK, destination, run / 'progress.json', export_path=export_path)
            self.assertEqual(result['state'], 'released', result.get('errors'))
            self.assertEqual(result['validation']['grammarDesign']['passedQuestions'], 1)
            self.assertTrue((destination / 'quiz.html').is_file())
            review = (destination / 'review.md').read_text(encoding='utf-8')
            self.assertIn('設定 30%。應融入 1 題，通過 1 題，占全卷 25%。', review)
            self.assertIn('range=A33:C33', review)
