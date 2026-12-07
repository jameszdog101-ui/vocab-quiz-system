"""Fault-injection checks for the U26 failure modes; fixtures are not production reviews."""
import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from build_quiz import build
from finalize_bank import finalize
from preflight import check, initialize, write_json
from record_review import record
from release_contract import ROOT, load_lock, sha256
from release_quiz import release
from run_progress import update
from validate_bank import validate

FRAMEWORK = ROOT/'output/v4.3/Voc_System_v2.2_Framework.html'


def fixture_bank():
    bank = json.loads((ROOT/'output/v4.3/bank.json').read_text(encoding='utf-8'))
    bank['bankSchemaVersion'] = '4.3.1'
    for key in ['questions', 'items', 'coreVocabulary']: bank[key] = bank[key][:4]
    bank['settings'].update(questionCount=4, tierSizes=[4])
    quotes = ['cannot close the shirt', 'the front stays closed', 'more room for your neck', 'the word START']
    for q, item, quote in zip(bank['questions'], bank['items'], quotes):
        item['tier'] = 1
        start = q['text'].index(quote)
        item['clueSpans'] = [{'start': start, 'end': start+len(quote), 'quote': quote}]
        item['decisiveClue'] = quote; item['clueInference'] = ''
        item['contextReview'] = {'nonTargetWords': 'Unit-test fixture copied from existing A2 review; not a new production judgment.',
                                 'grammar': item['grammarReview'], 'inference': 'Direct clue in fixture.', 'exceptions': []}
    return record(bank, [1,2,3,4], 'unit-test fixture only')


def prepare_run(directory, bank=None, repair=True):
    run = Path(directory)/'run'
    ready = initialize(run, 'fixture', 'existing draft; historical timing unavailable' if repair else '')
    if ready['status'] != 'ready': raise ValueError(ready['errors'])
    bank = bank or fixture_bank()
    path = run/'bank.json'; write_json(path, bank)
    if not repair:
        update(run/'progress.json', 'start', stage='source')
        update(run/'progress.json', 'end', stage='source')
        update(run/'progress.json', 'start', stage='generate')
        update(run/'progress.json', 'end', stage='generate', bank=path, ids=[1,2,3,4])
    update(run/'progress.json', 'start', stage='review')
    update(run/'progress.json', 'end', stage='review', bank=path, ids=[1,2,3,4])
    return run, path


class ReleaseTests(unittest.TestCase):
    def test_preflight_runs_real_tools(self):
        report = check()
        self.assertEqual(report['status'], 'ready', report['errors'])
        self.assertTrue(report['nodeVersion'])

    def test_preflight_blocks_missing_or_changed_tool_and_framework(self):
        lock, _ = load_lock()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in [*lock['files'], 'config/release-lock.json']:
                p = root/name; p.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(ROOT/name, p)
            missing = root/'tools/validate_bank.py'; missing.unlink()
            self.assertTrue(any('Missing required file' in e for e in check(root)['errors']))
            shutil.copyfile(ROOT/'tools/validate_bank.py', missing)
            framework = root/lock['framework']['path']
            framework.write_bytes(framework.read_bytes()+b'\n<!-- substituted -->')
            self.assertEqual(check(root)['status'], 'blocked')

    def test_framework_pin_cannot_be_overridden_by_bank_metadata(self):
        bank = fixture_bank(); template = FRAMEWORK.read_bytes().decode('utf-8') + '\n<!-- replacement -->'
        bank['sources']['framework']['sha256'] = sha256(template.encode())
        bank = record(bank, [1,2,3,4], 'unit-test fixture after metadata change')
        with self.assertRaisesRegex(ValueError, 'fingerprint mismatch'): build(bank, template)

    def test_u26_simplified_draft_schema_is_rejected(self):
        bank = {'settings': {'questionCount': 140}, 'sourceSha256': 'fixture',
                'questions': [{'id': n, 'reviewStatus': 'draft'} for n in range(1,141)]}
        report = validate(bank, require_release=True)
        self.assertFalse(report['passed'])
        self.assertTrue(any('items' in e for e in report['errors']))
        self.assertTrue(any('coreVocabulary' in e for e in report['errors']))

    def test_release_schema_requires_real_spans_and_bound_reviews(self):
        base = fixture_bank()
        self.assertTrue(validate(base, require_release=True)['passed'])
        changes = {
            'invented clue': lambda b: b['items'][0]['clueSpans'][0].update(quote='needs to sit'),
            'wrong offset': lambda b: b['items'][0]['clueSpans'][0].update(start=0),
            'paraphrase as quote': lambda b: b['items'][0].update(decisiveClue='cannot close or wash'),
            'missing context': lambda b: b['items'][0].pop('contextReview'),
            'missing reason': lambda b: b['items'][0]['optionChecks'][1].update(reason=''),
            'draft status': lambda b: b['items'][0].update(reviewStatus='draft'),
            'missing translation': lambda b: b['questions'][0].update(translation=''),
            'context pending': lambda b: b['items'][0].update(contextReviewStatus='pending'),
            'stale source': lambda b: b['sources'].update(revision='changed'),
            'stale explanation': lambda b: b['questions'][0].update(summary='changed after review'),
            'stale settings': lambda b: b['settings'].update(contextLevel='B1'),
        }
        for name, change in changes.items():
            with self.subTest(name=name):
                bank = copy.deepcopy(base); change(bank)
                self.assertFalse(validate(bank, require_release=True)['passed'])

    def test_multiple_exact_clues_are_valid_but_inference_is_separate(self):
        bank = fixture_bank(); q, item = bank['questions'][0], bank['items'][0]
        quote = 'on the front'; start = q['text'].index(quote)
        item['clueSpans'].append({'start':start,'end':start+len(quote),'quote':quote})
        item['decisiveClue'] = ' | '.join(s['quote'] for s in item['clueSpans'])
        item['clueInference'] = 'Separately labeled inference in a unit-test fixture.'
        bank = record(bank, [1], 'unit-test fixture')
        self.assertTrue(validate(bank, require_release=True)['passed'])

    def test_clue_offsets_are_derived_not_hand_counted(self):
        bank = fixture_bank(); bank['items'][0]['clueQuotes'] = ['on the front', 'cannot close the shirt']
        result = finalize(bank)
        self.assertEqual(result['items'][0]['decisiveClue'], 'on the front | cannot close the shirt')
        for span in result['items'][0]['clueSpans']:
            self.assertEqual(result['questions'][0]['text'][span['start']:span['end']], span['quote'])
        bank['items'][0]['clueQuotes'] = ['needs to sit']
        with self.assertRaises(ValueError): finalize(bank)

    def test_record_does_not_turn_draft_into_passed(self):
        bank = fixture_bank(); bank['items'][0]['reviewStatus'] = 'draft'
        with self.assertRaises(ValueError): record(bank, [1], 'fixture')
        self.assertEqual(bank['items'][0]['reviewStatus'], 'draft')

    def test_q128_word_limit_failure_blocks_release_validation(self):
        bank = fixture_bank(); q = bank['questions'][0]; item = bank['items'][0]
        q['text'] += ' today again'; q['sentence'] += ' today again'; item['wordCount'] += 2
        bank = record(bank, [1], 'fixture')
        report = validate(bank, require_release=True)
        self.assertTrue(any('word count 19 outside range' in e for e in report['errors']))

    def test_repair_release_allows_unknown_history_but_labels_browser_unverified(self):
        with tempfile.TemporaryDirectory() as directory:
            run, bank = prepare_run(directory)
            result = release(bank, FRAMEWORK, run/'release-001', run/'progress.json', unverified_reason='unit-test; no browser engine')
            self.assertEqual(result['state'], 'released', result['errors'])
            self.assertFalse(result['browserVerified'])
            self.assertEqual(result['label'], 'released-browser-unverified')
            self.assertEqual({p.name for p in (run/'release-001').iterdir()}, {'quiz.html','bank.json','review.md','release.json'})
            progress = json.loads((run/'progress.json').read_text(encoding='utf-8'))
            self.assertIsNone(progress['totalsSeconds']['generate'])
            self.assertIsNotNone(progress['totalsSeconds']['review'])

    def test_failed_release_produces_no_html_and_cannot_overwrite_existing_release(self):
        with tempfile.TemporaryDirectory() as directory:
            run, path = prepare_run(directory)
            bank = json.loads(path.read_text(encoding='utf-8')); bank['items'][0]['reviewStatus'] = 'draft'; write_json(path, bank)
            result = release(path, FRAMEWORK, run/'bad', run/'progress.json', unverified_reason='fixture')
            self.assertEqual(result['state'], 'blocked'); self.assertFalse((run/'bad').exists())
            self.assertFalse(list(run.rglob('*.html')))
        with tempfile.TemporaryDirectory() as directory:
            run, path = prepare_run(directory); target = run/'existing'; target.mkdir()
            sentinel = target/'old.txt'; sentinel.write_text('old')
            result = release(path, FRAMEWORK, target, run/'progress.json', unverified_reason='fixture')
            self.assertEqual(result['state'], 'blocked'); self.assertEqual(sentinel.read_text(encoding='utf-8'), 'old')

    def test_new_run_requires_timed_generation_and_all_review_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            run, path = prepare_run(directory, repair=False)
            data = json.loads((run/'progress.json').read_text(encoding='utf-8'))
            data['events'] = [e for e in data['events'] if e['stage'] != 'generate']
            write_json(run/'progress.json', data)
            result = release(path, FRAMEWORK, run/'release', run/'progress.json', unverified_reason='fixture')
            self.assertEqual(result['state'], 'blocked')
            self.assertIn('Missing timed generate', str(result['errors']))
        with tempfile.TemporaryDirectory() as directory:
            run, path = prepare_run(directory)
            data = json.loads((run/'progress.json').read_text(encoding='utf-8')); data['events'][0]['questionIds'] = [1]
            write_json(run/'progress.json', data)
            self.assertEqual(release(path, FRAMEWORK, run/'release', run/'progress.json', unverified_reason='fixture')['state'], 'blocked')

    def test_changed_review_content_invalidates_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            run, path = prepare_run(directory)
            bank = json.loads(path.read_text(encoding='utf-8')); bank['items'][0]['usageReview'] += ' changed'
            write_json(path, bank)
            data = update(run/'progress.json', 'checkpoint', bank=path)
            self.assertIn(1, data['pendingQuestionIds'])
            with self.assertRaises(ValueError): update(run/'progress.json', 'checkpoint', bank=path, ids=[1])
            bank = record(bank, [1], 'unit-test fixture after repeated review'); write_json(path, bank)
            with self.assertRaisesRegex(ValueError, 'revision reason'):
                update(run/'progress.json', 'checkpoint', bank=path, ids=[1])
            data = update(run/'progress.json', 'checkpoint', bank=path, ids=[1], reason='fixture usage-review correction')
            self.assertEqual(data['pendingQuestionIds'], [])
            self.assertEqual(data['revisionHistory'][-1]['status'], 'review-recorded')

    def test_draft_generation_can_be_checkpointed_without_fake_passed(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)/'run'; initialize(run, 'new')
            bank = fixture_bank()
            for item in bank['items']: item['reviewStatus'] = 'draft'; item['contextReviewStatus'] = 'pending'
            path = run/'bank.json'; write_json(path, bank)
            update(run/'progress.json','start',stage='generate')
            progress = update(run/'progress.json','end',stage='generate',bank=path,ids=[1,2,3,4])
            self.assertEqual(progress['completedQuestionIds'], [])
            self.assertEqual(progress['pendingQuestionIds'], [1,2,3,4])

    def test_stale_preflight_and_missing_browser_disclosure_block(self):
        with tempfile.TemporaryDirectory() as directory:
            run, path = prepare_run(directory)
            result = release(path, FRAMEWORK, run/'release', run/'progress.json')
            self.assertEqual(result['state'], 'blocked')
            receipt = json.loads((run/'preflight.json').read_text(encoding='utf-8')); receipt['lockSha256'] = 'wrong'; write_json(run/'preflight.json', receipt)
            with self.assertRaises(ValueError): update(run/'progress.json', 'start', stage='review')

    def test_syntax_failure_is_atomic_and_aborts_the_stage(self):
        with tempfile.TemporaryDirectory() as directory:
            run, path = prepare_run(directory)
            with patch('build_quiz.build', return_value=('<script>not valid JS !!!</script>', {})):
                result = release(path, FRAMEWORK, run/'release', run/'progress.json', unverified_reason='fixture')
            self.assertEqual(result['state'], 'blocked'); self.assertFalse((run/'release').exists())
            progress = json.loads((run/'progress.json').read_text(encoding='utf-8'))
            self.assertIsNone(progress['activeStage'])
            self.assertEqual(progress['events'][-1]['status'], 'aborted')

    def test_browser_passed_report_must_match_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            run, path = prepare_run(directory)
            checks = {k:'passed' for k in ['desktop-answer-position','mobile-layout','shuffled-explanations',
                'submission-review','complete-paper','download-reopen','share','no-student-records']}
            browser = run/'browser.json'; write_json(browser, {'status':'passed','tester':'fixture','testedAt':'2026-12-08',
                'checks':checks,'bankSha256':'wrong','frameworkSha256':'wrong','htmlSha256':'wrong'})
            result = release(path, FRAMEWORK, run/'release', run/'progress.json', browser_path=browser)
            self.assertEqual(result['state'], 'blocked')

    def test_new_run_and_matching_browser_receipt_release_successfully(self):
        with tempfile.TemporaryDirectory() as directory:
            run, path = prepare_run(directory, repair=False)
            first = release(path, FRAMEWORK, run/'release-001', run/'progress.json', unverified_reason='unit-test fixture only')
            self.assertEqual(first['state'], 'released', first['errors'])
            checks = {k:'passed' for k in ['desktop-answer-position','mobile-layout','shuffled-explanations',
                'submission-review','complete-paper','download-reopen','share','no-student-records']}
            receipt = {'status':'passed','tester':'unit-test fixture, not a real browser','testedAt':'2026-12-08',
                       'checks':checks,'bankSha256':first['bankSha256'],'frameworkSha256':first['frameworkSha256'],
                       'htmlSha256':first['artifacts']['quiz.html']}
            browser = run/'browser.json'; write_json(browser, receipt)
            second = release(path, FRAMEWORK, run/'release-002', run/'progress.json', browser_path=browser)
            self.assertEqual(second['state'], 'released', second['errors'])
            self.assertTrue(second['browserVerified'])
            self.assertEqual(second['label'], 'released')


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ReleaseTests))
    write_json(ROOT/'output/v4.3.1/release-test-report.json', {'testsRun':result.testsRun,
        'passed':result.wasSuccessful(), 'failures':len(result.failures), 'errors':len(result.errors),
        'scope':'Fault-injection and fixture releases only; no production U26 review or browser testing'})
    raise SystemExit(0 if result.wasSuccessful() else 1)
