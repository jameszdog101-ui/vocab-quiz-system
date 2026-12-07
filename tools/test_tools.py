"""Regression and fault-injection checks for context-mode validation and reusable tools."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from build_quiz import DATA, build
from finalize_bank import finalize
from lexical_cache import compact, expand
from run_progress import update
from validate_bank import validate

ROOT = Path(__file__).resolve().parents[1]


class ToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = json.loads((ROOT/'output/v4.3/bank.json').read_text(encoding='utf-8'))
        cls.template = (ROOT/'output/v4.3/Voc_System_v2.2_Framework.html').read_text(encoding='utf-8')

    def test_context_accepts_unverified_cross_level_targets(self):
        bank = copy.deepcopy(self.bank)
        bank['coreVocabulary'][0]['cefr'] = 'B2'
        self.assertTrue(validate(bank)['passed'])

    def test_faults_rejected(self):
        changes = {
            'duplicate question': lambda b: b['questions'][1].update(id=1),
            'wrong sentence': lambda b: b['questions'][0].update(sentence='wrong'),
            'misaligned notes': lambda b: b['questions'][0]['notes'].reverse(),
            'multiple acceptable': lambda b: b['items'][0]['optionChecks'][1].update(acceptable=True),
            'context over limit': lambda b: b['items'][0].update(contextCefr='B1'),
            'context pending': lambda b: b['items'][0].update(contextReviewStatus='pending'),
            'unreviewed': lambda b: b['items'][0].update(reviewStatus='rewrite'),
            'count mismatch': lambda b: b['settings'].update(questionCount=165),
            'invalid tiers': lambda b: b['settings'].update(tierSizes=[164]),
            'repeated options': lambda b: b['questions'][0]['options'].__setitem__(1, 'button'),
            'missing clue': lambda b: b['items'][0].update(decisiveClue=''),
            'broken cache': lambda b: b['items'][0]['moeScreen']['tokenRefs'][0].update(evidenceId='missing'),
            'strict missing evidence levels': lambda b: b['settings'].update(cefrMode='A2'),
        }
        for name, mutate in changes.items():
            with self.subTest(name=name):
                bank = copy.deepcopy(self.bank); mutate(bank)
                self.assertFalse(validate(bank)['passed'])

    def test_strict_mode_honors_quota(self):
        bank = copy.deepcopy(self.bank)
        bank['settings']['cefrMode'] = 'Pre-A2'
        for i, v in enumerate(bank['coreVocabulary']):
            v['cefr'] = 'A1' if i < 82 else 'A2'
        self.assertTrue(validate(bank)['passed'])
        bank['coreVocabulary'][0]['cefr'] = 'A2'
        self.assertFalse(validate(bank)['passed'])

    def test_corpus_all_rejects_missing_target(self):
        bank = copy.deepcopy(self.bank)
        extra = copy.deepcopy(bank['coreVocabulary'][0]); extra['id'] = 'new'; extra['lemma'] = 'new'
        bank['coreVocabulary'].append(extra)
        self.assertFalse(validate(bank)['passed'])

    def test_serialization_is_safe_and_exact(self):
        bank = copy.deepcopy(self.bank)
        bank['examConfig']['topic'] = '</script><script>alert(1)</script>\u2028\u2029'
        html, _ = build(bank, self.template)
        payload = DATA.search(html).group(2)
        self.assertNotIn('<', payload)
        self.assertNotIn('\u2028', payload)
        self.assertEqual(json.loads(payload)['examConfig'], bank['examConfig'])

    def test_single_data_block_required(self):
        with self.assertRaises(ValueError):
            build(self.bank, self.template + self.template)

    def test_lexical_round_trip_and_idempotence(self):
        expanded = expand(self.bank)
        self.assertEqual(expand(compact(expanded)), expanded)
        self.assertEqual(compact(self.bank), self.bank)
        self.assertLess(len(json.dumps(self.bank)), len(json.dumps(expanded)))

    def test_seeded_answer_balancing_keeps_all_explanations_aligned(self):
        result = finalize(self.bank, 'ivy-future-run')
        self.assertEqual(result, finalize(self.bank, 'ivy-future-run'))
        self.assertTrue(validate(result)['passed'])
        self.assertNotEqual([q['answer'] for q in result['questions']], [q['answer'] for q in self.bank['questions']])
        for before, after in zip(self.bank['questions'], result['questions']):
            self.assertEqual(before['sentence'], after['sentence'])
            self.assertEqual(dict(zip(before['options'], before['notes'])), dict(zip(after['options'], after['notes'])))

    def test_checkpoint_and_timing(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory)/'progress.json'
            data = update(p, 'checkpoint', run_id='test')
            self.assertIsNone(data['totalsSeconds']['generate'])
            update(p, 'start', stage='generate')
            with self.assertRaises(ValueError): update(p, 'start', stage='review')
            with self.assertRaises(ValueError): update(p, 'end', stage='review')
            data = update(p, 'end', stage='generate', bank=ROOT/'output/v4.3/bank.json', ids=[1, 2])
            self.assertEqual(len(data['completedQuestionIds']), 164)
            self.assertEqual(data['pendingQuestionIds'], [])
            self.assertIsNotNone(data['totalsSeconds']['generate'])
            with self.assertRaises(ValueError): update(p, 'checkpoint', run_id='other')
            update(p, 'start', stage='review')
            with self.assertRaises(ValueError): update(p, 'abort')
            data = update(p, 'abort', reason='interrupted')
            self.assertEqual(data['events'][-1]['status'], 'aborted')

    def test_changed_questions_invalidate_old_completion(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory)/'progress.json'
            bank_path = Path(directory)/'bank.json'
            bank = copy.deepcopy(self.bank)
            bank_path.write_text(json.dumps(bank), encoding='utf-8')
            update(p, 'checkpoint', bank=bank_path)
            bank['questions'][0]['translation'] += ' revised'
            bank_path.write_text(json.dumps(bank), encoding='utf-8')
            data = update(p, 'checkpoint', bank=bank_path)
            self.assertEqual(data['pendingQuestionIds'], [1])
            data = update(p, 'checkpoint', bank=bank_path, ids=[1])
            self.assertEqual(data['pendingQuestionIds'], [])
            bank['items'][0]['contextReviewStatus'] = 'pending'
            bank_path.write_text(json.dumps(bank), encoding='utf-8')
            data = update(p, 'checkpoint', bank=bank_path)
            self.assertEqual(data['pendingQuestionIds'], [1])


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ToolTests))
    (ROOT/'output/v4.3/tool-test-report.json').write_text(json.dumps({
        'testsRun': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
        'passed': result.wasSuccessful(), 'faultInjectionCases': 13,
        'scope': 'Deterministic data validation, serialization, cache, answer order and checkpoint tests'
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
