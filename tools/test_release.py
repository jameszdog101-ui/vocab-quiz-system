"""Fault-injection checks for the U26 failure modes; fixtures are not production reviews."""
import copy
import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from build_quiz import DATA, build
from finalize_bank import answer_positions, finalize
from github_snapshot import restore
from package_delivery import package_release
from preflight import check, initialize, write_json
from record_review import record
from release_contract import ROOT, load_lock, sha256
from release_quiz import release
from run_progress import inspect_resume, update
from validate_bank import sentence_count, validate

FRAMEWORK = ROOT/'output/v4.3/Voc_System_v2.2_Framework.html'


def fixture_bank(count=4, *, seed=None):
    bank = json.loads((ROOT/'output/v4.3/bank.json').read_text(encoding='utf-8'))
    bank['bankSchemaVersion'] = '4.3.1'
    for key in ['questions', 'items', 'coreVocabulary']: bank[key] = bank[key][:count]
    bank['settings'].update(questionCount=count, tierSizes=[count])
    quotes = ['cannot close the shirt', 'the front stays closed', 'more room for your neck',
              'the word START', 'close its front', 'some of my own money from the bank']
    for q, item, quote in zip(bank['questions'], bank['items'], quotes):
        item['tier'] = 1
        start = q['text'].index(quote)
        item['clueSpans'] = [{'start': start, 'end': start+len(quote), 'quote': quote}]
        item['decisiveClue'] = quote; item['clueInference'] = ''
        item['contextReview'] = {'nonTargetWords': 'Unit-test fixture copied from existing A2 review; not a new production judgment.',
                                 'grammar': item['grammarReview'], 'inference': 'Direct clue in fixture.', 'exceptions': []}
    if seed is not None:
        bank = finalize(bank, seed)
        bank['settings']['answerPositionPlan'] = [q['answer'] for q in bank['questions']]
    return record(bank, list(range(1, count + 1)), 'unit-test fixture only')


def prepare_run(directory, bank=None, repair=True):
    run = Path(directory)/'run'
    ready = initialize(run, 'fixture', 'existing draft; historical timing unavailable' if repair else '')
    if ready['status'] != 'ready': raise ValueError(ready['errors'])
    bank = bank or fixture_bank(seed=None if repair else 'new-fixture')
    path = run/'bank.json'; write_json(path, bank)
    if not repair:
        update(run/'progress.json', 'start', stage='source')
        update(run/'progress.json', 'end', stage='source')
        update(run/'progress.json', 'start', stage='generate')
        update(run/'progress.json', 'end', stage='generate', bank=path, ids=[1,2,3,4])
    update(run/'progress.json', 'start', stage='review')
    update(run/'progress.json', 'end', stage='review', bank=path, ids=[1,2,3,4])
    return run, path


def fixture_exports(run, bank_path, *, stale=False):
    directory = run/'exports'; directory.mkdir()
    pdf = b'%PDF-1.3\n/Type /Page\n%%EOF\n'
    (directory/'錯題訂正.pdf').write_bytes(pdf)
    archive = directory/'review-questions.zip'
    with ZipFile(archive, 'w') as output:
        output.writestr('review-question-1.jpg', b'\xff\xd8fixture\xff\xd9')
    html, _ = build(json.loads(bank_path.read_bytes()), FRAMEWORK.read_bytes().decode('utf-8-sig'))
    path = directory/'export-report.json'
    evidence = {'htmlSha256': 'wrong' if stale else sha256(html.encode('utf-8')),
                'engine': 'unit-test format fixture only', 'testedAt': '2026-12-08',
                'artifacts': {'pdf': sha256(pdf), 'zip': sha256(archive.read_bytes())}}
    write_json(path, evidence)
    return path, sha256(html.encode('utf-8'))


class ReleaseTests(unittest.TestCase):
    def test_connector_snapshot_restores_locked_tools_and_rejects_damaged_parts(self):
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            snapshot = temp/'input'
            shutil.copytree(ROOT/'config/github-snapshot', snapshot)
            manifest = json.loads((snapshot/'manifest.json').read_bytes())
            fingerprint = manifest['lockSha256']
            output = temp/'tools'
            with self.assertRaisesRegex(ValueError, 'selected GitHub lock'):
                restore(snapshot, output, '0'*64)
            self.assertFalse(output.exists())
            restored = restore(snapshot, output, fingerprint)
            self.assertEqual(restored['restoredFiles'], len(manifest['files']))
            self.assertEqual(check(output)['status'], 'ready')
            damaged = snapshot/'part-01.txt'
            damaged.write_bytes(damaged.read_bytes()[1:])
            with self.assertRaisesRegex(ValueError, 'part SHA-256 mismatch'):
                restore(snapshot, temp/'invalid', fingerprint)
            self.assertFalse((temp/'invalid').exists())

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
        html, _ = build(bank, FRAMEWORK.read_bytes().decode('utf-8'))
        payload = json.loads(DATA.search(html).group(2))
        self.assertEqual(payload['hintClues']['1'], 'cannot close the shirt')
        self.assertEqual(payload['questionPool'], bank['questions'])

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
            bank = fixture_bank(seed='draft-fixture')
            for item in bank['items']: item['reviewStatus'] = 'draft'; item['contextReviewStatus'] = 'pending'
            path = run/'bank.json'; write_json(path, bank)
            update(run/'progress.json','start',stage='generate')
            progress = update(run/'progress.json','end',stage='generate',bank=path,ids=[1,2,3,4])
            self.assertEqual(progress['completedQuestionIds'], [])
            self.assertEqual(progress['pendingQuestionIds'], [1,2,3,4])
            self.assertEqual((run/progress['snapshotPath']).read_bytes(), path.read_bytes())

    def test_partial_draft_checks_structure_and_uses_whole_bank_answer_plan(self):
        bank = fixture_bank()
        plan = answer_positions(139, 'new-run')
        self.assertEqual(sorted(plan.count(i) for i in range(4)), [34, 35, 35, 35])
        self.assertFalse(any(a == b == c for a, b, c in zip(plan, plan[1:], plan[2:])))
        positions = [q['answer'] for q in bank['questions']]
        bank['settings']['answerPositionPlan'] = positions
        bank['questions'] = bank['questions'][:2]
        bank['items'] = bank['items'][:2]
        bank['questions'][0].pop('translation')
        bank['items'][0]['reviewStatus'] = 'pending'
        self.assertTrue(validate(bank, draft=True)['passed'])
        self.assertFalse(validate(bank, require_release=True)['passed'])
        positions[0], positions[2] = positions[2], positions[0]
        group = validate(bank, draft=True)['errorSummary'][0]
        self.assertEqual(group['message'], 'answer position differs from plan')
        self.assertEqual(group['questionIds'], [1])

    def test_sentence_titles_and_real_sentence_boundaries(self):
        self.assertEqual(sentence_count('Many people regard Dr. Lee highly.'), 1)
        self.assertEqual(sentence_count('Many people regard Dr. Lee highly. He helps children.'), 2)
        self.assertEqual(sentence_count('She asked, "Ready?" They waited.'), 2)

    def test_context_report_separates_missing_level_from_exceeding_it(self):
        bank = fixture_bank()
        bank['items'][0].pop('contextCefr')
        bank['items'][1]['contextCefr'] = 'B1'
        group = {row['message']: row['questionIds'] for row in validate(bank)['errorSummary']}
        self.assertEqual(group['context level missing'], [1])
        self.assertEqual(group['context level exceeds ceiling'], [2])

    def test_tsv_patch_previews_and_rejects_loss_without_touching_the_bank(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'bank.json'
            bank = fixture_bank()
            write_json(path, bank)
            original = path.read_bytes()
            tsv = path.with_suffix('.tsv')
            output = path.with_name('candidate.json')
            cli = [sys.executable, str(ROOT/'tools/apply_question_patch.py'), str(path), str(tsv)]
            with tsv.open('w', encoding='utf-8', newline='') as stream:
                writer = csv.writer(stream, delimiter='\t')
                writer.writerow(['questionId', 'optionChecks'])
                writer.writerow([1, json.dumps(bank['items'][0]['optionChecks'][:1])])
            rejected = subprocess.run([*cli, '--output', str(output)], capture_output=True)
            self.assertEqual(rejected.returncode, 1, rejected.stderr)
            self.assertEqual(json.loads(rejected.stdout)['errorSummary'][0]['questionIds'], [1])
            self.assertEqual(path.read_bytes(), original)
            self.assertFalse(output.exists())
            tsv.write_text('questionId\ttext\n1\t' + bank['questions'][0]['text'].replace('.', '!') + '\n',
                           encoding='utf-8')
            preview = subprocess.run(cli, capture_output=True, check=True)
            self.assertEqual([row['questionId'] for row in json.loads(preview.stdout)['changes']], [1])
            self.assertFalse(output.exists())
            written = subprocess.run([*cli, '--output', str(output)], capture_output=True)
            self.assertEqual(written.returncode, 0, written.stderr)
            self.assertEqual(path.read_bytes(), original)
            candidate = json.loads(output.read_bytes())
            self.assertEqual(candidate['items'][1:], bank['items'][1:])
            self.assertEqual(candidate['items'][0]['reviewStatus'], 'pending')
            self.assertNotIn('reviewReceipt', candidate['items'][0])
            self.assertNotIn('clueSpans', candidate['items'][0])
            self.assertEqual(len(candidate['items'][0]['optionChecks']), 4)
            existing = output.read_bytes()
            self.assertEqual(subprocess.run([*cli, '--output', str(output)], capture_output=True).returncode, 1)
            self.assertEqual(output.read_bytes(), existing)

    def test_missing_generation_ids_and_broken_drafts_leave_progress_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)/'run'; initialize(run, 'new')
            path = run/'bank.json'; progress = run/'progress.json'
            bank = fixture_bank()
            write_json(path, bank)
            update(progress, 'start', stage='generate')
            original = progress.read_bytes()
            with self.assertRaisesRegex(ValueError, 'requires settings.answerPositionPlan'):
                update(progress, 'end', bank=path, ids=[1,2,3,4])
            bank['settings']['answerPositionPlan'] = [q['answer'] for q in bank['questions']]
            write_json(path, bank)
            with self.assertRaisesRegex(ValueError, 'lack batch timing IDs'):
                update(progress, 'end', bank=path, ids=[2,3,4])
            bank['items'][0]['optionChecks'] = bank['items'][0]['optionChecks'][:1]
            write_json(path, bank)
            with self.assertRaisesRegex(ValueError, 'Q1: four specific option judgments'):
                update(progress, 'end', bank=path, ids=[1,2,3,4])
            self.assertEqual(progress.read_bytes(), original)
            self.assertFalse((run/'snapshots').exists())

    def test_six_question_pilot_generates_and_reviews_two_batches(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)/'run'; initialize(run, 'new')
            path = run/'bank.json'; progress = run/'progress.json'
            final = fixture_bank(6, seed='six-question-pilot')
            update(progress, 'start', stage='source')
            update(progress, 'end', stage='source', next_stage='generate')
            working = copy.deepcopy(final)
            working.update(questions=[], items=[])
            for start, end in [(0, 3), (3, 6)]:
                ids = list(range(start + 1, end + 1))
                batch = copy.deepcopy(final['items'][start:end])
                for item in batch:
                    item.update(reviewStatus='pending', contextReviewStatus='pending')
                    item.pop('reviewReceipt')
                    item.pop('reviewContentSha256')
                working['items'].extend(batch)
                working['questions'].extend(copy.deepcopy(final['questions'][start:end]))
                write_json(path, working)
                generation = update(progress, 'end', bank=path, ids=ids, next_stage='review')
                self.assertEqual(generation['activeStage']['stage'], 'review')
                for item in working['items'][start:end]:
                    item.update(reviewStatus='passed', contextReviewStatus='passed')
                write_json(path, working)
                checkpoint = update(progress, 'end', bank=path, ids=ids, reviewer='pilot fixture',
                                    next_stage='generate' if end < 6 else None)
                resume = inspect_resume(progress, path)
                self.assertEqual(resume['completedQuestionIds'], list(range(1, end + 1)))
                self.assertEqual(resume['missingQuestionIds'], list(range(end + 1, 7)))
                self.assertEqual(resume['nextStage'], 'generate' if end < 6 else 'release')
                saved = path.read_bytes()
                path.write_bytes(saved + b'\n')
                with self.assertRaisesRegex(ValueError, 'saved snapshot do not match'):
                    inspect_resume(progress, path)
                path.write_bytes(saved)
                working = json.loads(saved)
                self.assertEqual(checkpoint['completedQuestionIds'], list(range(1, end + 1)))
            export_path, _ = fixture_exports(run, path)
            result = release(path, FRAMEWORK, run/'quiz', progress, export_path=export_path)
            self.assertEqual(result['state'], 'released', result['errors'])
            self.assertTrue(result['validation']['passed'])
            destination = run / 'delivery.zip'
            package = package_release(run / 'quiz', destination)
            self.assertEqual(package['label'], 'released')
            with ZipFile(destination) as archive:
                self.assertEqual(set(archive.namelist()), {'quiz.html', 'review.md', 'release.json'})
                for filename in archive.namelist():
                    self.assertEqual(archive.read(filename), (run / 'quiz' / filename).read_bytes())
            (run / 'quiz/quiz.html').write_bytes(b'modified HTML')
            rejected = run / 'rejected.zip'
            with self.assertRaisesRegex(ValueError, 'Published artifact hash mismatch'):
                package_release(run / 'quiz', rejected)
            self.assertFalse(rejected.exists())

    def test_combined_review_preserves_bank_and_progress_when_it_cannot_save(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)/'run'
            ready = initialize(run, 'repair', 'existing bank')
            self.assertEqual(ready['status'], 'ready', ready['errors'])
            path = run/'bank.json'; progress = run/'progress.json'
            update(progress, 'start', stage='review')
            previous = progress.read_bytes()
            bank = fixture_bank()
            bank['items'][0].pop('reviewReceipt')
            translation = bank['questions'][0].pop('translation')
            write_json(path, bank)
            original = path.read_bytes()
            with self.assertRaisesRegex(ValueError, 'translation missing'):
                update(progress, 'end', bank=path, ids=[1], reviewer='pilot fixture', next_stage='generate')
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(progress.read_bytes(), previous)
            bank['questions'][0]['translation'] = translation
            write_json(path, bank)
            original = path.read_bytes()
            with patch('run_progress.write_json', side_effect=OSError('cannot save progress')):
                with self.assertRaisesRegex(OSError, 'cannot save progress'):
                    update(progress, 'end', bank=path, ids=[1], reviewer='pilot fixture')
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(progress.read_bytes(), previous)
            result = update(progress, 'end', bank=path, ids=[1], reviewer='pilot fixture')
            self.assertEqual(result['completedQuestionIds'], [1])
            self.assertEqual((run/result['snapshotPath']).read_bytes(), path.read_bytes())

    def test_resume_keeps_reviewed_questions_and_requires_current_review_timing(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)/'run'; initialize(run, 'repair', 'existing bank')
            path = run/'bank.json'; progress = run/'progress.json'
            bank = fixture_bank()
            write_json(path, bank)
            update(progress, 'start', stage='review')
            saved = update(progress, 'end', bank=path, ids=[1,2])
            self.assertEqual(saved['completedQuestionIds'], [1,2])
            self.assertEqual(saved['pendingQuestionIds'], [3,4])
            first_snapshot = (run/saved['snapshotPath']).read_bytes()
            update(progress, 'start', stage='review')
            update(progress, 'abort', reason='crash discovered on restart', unknown_duration=True)
            resumed = update(progress, 'checkpoint', bank=path)
            self.assertEqual(resumed['completedQuestionIds'], [1,2])
            self.assertIsNone(resumed['events'][-1]['elapsedSeconds'])
            self.assertIsNone(resumed['events'][-1]['endedAt'])
            self.assertIsNone(resumed['abortedSeconds']['review'])
            update(progress, 'start', stage='review')
            update(progress, 'end', bank=path, ids=[3,4])

            bank['questions'][0]['summary'] += ' Changed.'
            write_json(path, record(bank, [1], 'fixture rereview'))
            update(progress, 'checkpoint', bank=path, ids=[1], reason='reword explanation')
            blocked = release(path, FRAMEWORK, run/'quiz', progress, unverified_reason='fixture')
            self.assertEqual(blocked['state'], 'blocked')
            self.assertIn('Missing timed review coverage for questions [1]', str(blocked['errors']))
            update(progress, 'start', stage='revise')
            final = update(progress, 'end', bank=path, ids=[1])
            self.assertEqual(final['completedQuestionIds'], [1,2,3,4])
            self.assertEqual((run/saved['snapshotPath']).read_bytes(), first_snapshot)
            self.assertEqual(release(path, FRAMEWORK, run/'quiz', progress,
                                     unverified_reason='fixture')['state'], 'released')

    def test_stale_preflight_blocks(self):
        with tempfile.TemporaryDirectory() as directory:
            run, path = prepare_run(directory)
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
                'submission-review','complete-paper','download-reopen','no-student-records']}
            browser = run/'browser.json'; write_json(browser, {'status':'passed','tester':'fixture','testedAt':'2026-12-08',
                'checks':checks,'bankSha256':'wrong','frameworkSha256':'wrong','htmlSha256':'wrong'})
            result = release(path, FRAMEWORK, run/'release', run/'progress.json', browser_path=browser)
            self.assertEqual(result['state'], 'blocked')

    def test_new_run_releases_without_export_report(self):
        with tempfile.TemporaryDirectory() as directory:
            run, path = prepare_run(directory, repair=False)
            result = release(path, FRAMEWORK, run/"release", run/"progress.json")
            self.assertEqual(result["state"], "released", result["errors"])
            self.assertTrue((run/"release"/"quiz.html").is_file())
            self.assertEqual(result["quizExports"]["status"], "not_run")

    def test_optional_export_report_must_match_html(self):
        with tempfile.TemporaryDirectory() as directory:
            run, path = prepare_run(directory, repair=False)
            export_path, html_sha = fixture_exports(run, path, stale=True)
            blocked = release(path, FRAMEWORK, run/'release-001', run/'progress.json', export_path=export_path)
            self.assertIn('does not match this HTML', blocked['errors'][0])
            evidence = json.loads(export_path.read_bytes())
            evidence['htmlSha256'] = html_sha
            write_json(export_path, evidence)
            first = release(path, FRAMEWORK, run/'release-001', run/'progress.json', export_path=export_path)
            self.assertEqual(first['state'], 'released', first['errors'])
            self.assertFalse(first['browserVerified'])
            self.assertEqual(first['quizExports']['status'], 'passed')
            checks = {k:'passed' for k in ['desktop-answer-position','mobile-layout','shuffled-explanations',
                'submission-review','complete-paper','download-reopen','no-student-records']}
            receipt = {'status':'passed','tester':'unit-test fixture, not a real browser','testedAt':'2026-12-08',
                       'checks':checks,'bankSha256':first['bankSha256'],'frameworkSha256':first['frameworkSha256'],
                       'htmlSha256':first['artifacts']['quiz.html']}
            browser = run/'browser.json'; write_json(browser, receipt)
            second = release(path, FRAMEWORK, run/'release-002', run/'progress.json', browser_path=browser, export_path=export_path)
            self.assertEqual(second['state'], 'released', second['errors'])
            self.assertTrue(second['browserVerified'])
            self.assertEqual(second['label'], 'released')

    def test_closed_pool_checks_each_option_and_invalidates_changed_source_evidence(self):
        bank = fixture_bank()
        bank['settings']['optionSourcePolicy'] = 'closed'
        for question, item in zip(bank['questions'], bank['items']):
            for index, entry in enumerate(item['optionChecks']):
                entry['vocabularyId'] = item['targetVocabularyId'] if index == question['answer'] else bank['coreVocabulary'][0]['id']
        bank = record(bank, [1, 2, 3, 4], 'unit-test source linkage fixture')
        result = validate(bank, require_release=True)
        self.assertTrue(result['passed'], result['errors'])
        self.assertEqual(result['optionSourceCoverage']['distractors'], {'linked': 12, 'total': 12})
        bank['coreVocabulary'][0]['source']['locator'] += ' revised'
        self.assertTrue(any('stale' in error for error in validate(bank)['errors']))
        item = bank['items'][0]
        index = (bank['questions'][0]['answer'] + 1) % 4
        item['optionChecks'][index]['vocabularyId'] = 'missing-id'
        self.assertTrue(any('must reference a located corpus sense' in error for error in validate(bank, draft=True)['errors']))


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ReleaseTests))
    write_json(ROOT/'output/v4.3.1/release-test-report.json', {'testsRun':result.testsRun,
        'passed':result.wasSuccessful(), 'failures':len(result.failures), 'errors':len(result.errors),
        'scope':'Fault-injection and fixture releases only; no production U26 review or browser testing'})
    raise SystemExit(0 if result.wasSuccessful() else 1)
