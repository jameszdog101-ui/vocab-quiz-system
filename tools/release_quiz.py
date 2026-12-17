"""Only CLI for formal quiz output: preflight, reviews, timing, build and verification."""
import argparse
import json
import math
import os
import subprocess
import tempfile
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from preflight import check, write_json
from release_contract import sha256
from render_review import render
from run_progress import update
from validate_bank import validate


def timing_errors(progress, bank, bank_sha):
    errors = []
    ids = {q['id'] for q in bank['questions']}
    if progress.get('schemaVersion') != 2: errors.append('Run must be initialized by v4.3.1 preflight')
    if progress.get('activeStage'): errors.append('Finish or abort the active stage before release')
    if progress.get('bankSha256') != bank_sha: errors.append('Checkpoint does not match current bank')
    if progress.get('pendingQuestionIds') or set(progress.get('completedQuestionIds', [])) != ids:
        errors.append('Checkpoint contains pending, stale or missing question reviews')
    events = progress.get('events', [])
    if progress.get('historyMode') != 'repair':
        if bank['settings'].get('answerPositionPlan') is None:
            errors.append('New generation is missing the planned answer positions')
        source_events = [e for e in events if e.get('stage') == 'source' and e.get('status') == 'completed']
        if not any(e.get('startedAt') and e.get('endedAt') and isinstance(e.get('elapsedSeconds'), (int,float)) and e['elapsedSeconds'] >= 0 for e in source_events):
            errors.append('Missing timed source stage for new generation')
    for stage in ['review'] + ([] if progress.get('historyMode') == 'repair' else ['generate']):
        covered = set()
        for event in events:
            if event.get('stage') in ([stage, 'revise'] if stage == 'review' else [stage]) and event.get('status') == 'completed':
                seconds = event.get('elapsedSeconds')
                if (not event.get('startedAt') or not event.get('endedAt') or type(seconds) not in (int, float)
                        or not math.isfinite(seconds) or seconds < 0):
                    errors.append(f'Invalid timing for {stage}'); continue
                event_ids = event.get('questionIds', [])
                event_hashes = event.get('questionHashes')
                if stage == 'review' and event_hashes is not None:
                    current = progress.get('questionHashes', {})
                    event_ids = [qid for qid in event_ids
                                 if str(qid) in event_hashes and event_hashes[str(qid)] == current.get(str(qid))]
                covered.update(event_ids)
        if not ids <= covered: errors.append(f'Missing timed {stage} coverage for questions {sorted(ids-covered)}')
    if progress.get('historyMode') == 'repair' and not progress.get('repairReason'):
        errors.append('Repair mode requires an explicit reason; do not invent historical times')
    return errors


def browser_record(path=None, unverified_reason=''):
    if path:
        data = json.loads(path.read_text(encoding='utf-8'))
        if data.get('status') not in ['passed', 'blocked', 'not_run']: raise ValueError('Invalid browser status')
        if data['status'] == 'passed':
            required = {'desktop-answer-position','mobile-layout','shuffled-explanations','submission-review',
                        'complete-paper','download-reopen','no-student-records'}
            checks = data.get('checks', {})
            if not data.get('testedAt') or not data.get('tester') or not required <= checks.keys() or any(checks[k] != 'passed' for k in required):
                raise ValueError('Browser passed report requires named checks, tester and test date')
        elif not data.get('reason'): raise ValueError('Unverified browser report requires a reason')
        return data
    if not unverified_reason.strip(): unverified_reason = 'Routine browser interaction testing is disabled'
    return {'status': 'not_run', 'reason': unverified_reason, 'verified': False}


def export_record(path, html_sha):
    report = json.loads(path.read_text(encoding='utf-8'))
    if report.get('htmlSha256') != html_sha or not report.get('testedAt') or not report.get('engine') or report.get('errors'):
        raise ValueError('Export evidence does not match this HTML or lacks engine/date')
    for kind, name in [('pdf', '錯題訂正.pdf'), ('zip', 'review-questions.zip')]:
        artifact = path.parent / name
        raw = artifact.read_bytes()
        if report.get('artifacts', {}).get(kind) != sha256(raw):
            raise ValueError(f'{kind.upper()} export fingerprint mismatch')
        if kind == 'pdf' and not (raw.startswith(b'%PDF-') and raw.rstrip().endswith(b'%%EOF') and b'/Type /Page\n' in raw):
            raise ValueError('PDF export is not a complete single-question PDF')
        if kind == 'zip':
            with ZipFile(artifact) as archive:
                if archive.namelist() != ['review-question-1.jpg'] or archive.testzip():
                    raise ValueError('ZIP export must contain one intact review image')
                image = archive.read('review-question-1.jpg')
                if not (image.startswith(b'\xff\xd8') and image.endswith(b'\xff\xd9')):
                    raise ValueError('ZIP review entry is not a complete JPEG')
    return {**report, 'status': 'passed'}


def release(bank_path, framework_path, destination, progress_path, browser_path=None, unverified_reason='', *, export_path=None):
    destination = destination.resolve()
    status_path = progress_path.parent/'release-status.json'
    report = {'version': '4.3.1', 'state': 'blocked', 'errors': []}
    stage = None
    try:
        preflight = check()
        if preflight['status'] != 'ready': raise ValueError('; '.join(preflight['errors']))
        receipt = json.loads((progress_path.parent/'preflight.json').read_text(encoding='utf-8'))
        progress = json.loads(progress_path.read_text(encoding='utf-8'))
        if receipt.get('status') != 'ready' or receipt.get('lockSha256') != preflight['lockSha256'] or progress.get('preflightLockSha256') != preflight['lockSha256']:
            raise ValueError('Run preflight is missing or stale')
        raw = bank_path.read_bytes(); bank = json.loads(raw.decode('utf-8-sig'))
        validation = validate(bank, require_release=True)
        report['validation'] = validation
        if not validation['passed']:
            raise ValueError(f"Bank validation failed: {len(validation['errors'])} checks failed. See validation.errorSummary and validation.errors.")
        # Recompute fingerprints/invalidations before considering the checkpoint complete.
        progress = update(progress_path, 'checkpoint', bank=bank_path)
        failures = timing_errors(progress, bank, sha256(raw))
        if failures: raise ValueError('; '.join(failures))
        if destination.exists(): raise ValueError('Release destination already exists; choose a new directory to avoid stale or overwritten output')
        browser = browser_record(browser_path, unverified_reason)
        template = framework_path.read_bytes().decode('utf-8-sig')
        from build_quiz import build
        result, _ = build(bank, template)  # Also checks the immutable Framework fingerprint.
        html_sha = sha256(result.encode('utf-8'))
        if export_path is None and progress.get('historyMode') != 'repair':
            raise ValueError('New quiz requires PDF and ZIP export evidence (--export-report)')
        report['quizExports'] = export_record(export_path, html_sha) if export_path else {'status': 'not_run'}
        if browser['status'] == 'passed':
            expected = {'bankSha256': sha256(raw), 'frameworkSha256': sha256(template.encode('utf-8')),
                        'htmlSha256': html_sha}
            if any(browser.get(k) != value for k, value in expected.items()):
                raise ValueError('Browser report does not match this bank/framework/HTML')
        report.update(state='validated', bankSha256=sha256(raw), frameworkSha256=sha256(template.encode('utf-8')),
                      runId=progress['runId'], lockSha256=preflight['lockSha256'],
                      toolkitRelease=preflight.get('toolkitRelease'), browser=browser,
                      embeddedDataExact=True, frameworkOutsideDataExact=True)
        write_json(status_path, report)
        update(progress_path, 'start', stage='export'); stage = 'export'
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.quiz-release-', dir=destination.parent) as scratch:
            staging = Path(scratch)/'release'; staging.mkdir()
            (staging/'quiz.html').write_text(result, encoding='utf-8', newline='')
            (staging/'bank.json').write_bytes(raw)
            (staging/'review.md').write_text(render(bank), encoding='utf-8', newline='\n')
            update(progress_path, 'end', stage='export', bank=bank_path); stage = None
            update(progress_path, 'start', stage='verify'); stage = 'verify'
            import re
            scripts = [m.group(2) for m in re.finditer(r'<script([^>]*)>([\s\S]*?)</script>', result) if 'application/json' not in m.group(1)]
            for n, script in enumerate(scripts):
                js_path = Path(scratch)/f'runtime-{n}.js'; js_path.write_text(script, encoding='utf-8', newline='')
                subprocess.run(['node', '--check', str(js_path)], capture_output=True, text=True, timeout=30, check=True)
            update(progress_path, 'end', stage='verify', bank=bank_path); stage = None
            report.update(state='released', browserVerified=browser['status'] == 'passed',
                          label='released' if export_path or browser['status'] == 'passed' else 'released-browser-unverified',
                          javaScriptSyntax='passed',
                          artifacts={p.name: sha256(p.read_bytes()) for p in staging.iterdir()})
            write_json(staging/'release.json', report)
            if bank_path.read_bytes() != raw: raise ValueError('Bank changed during release; rerun review/checkpoint before retrying')
            # The whole directory appears only after every required check has passed.
            os.rename(staging, destination)
        report['outputDirectory'] = str(destination)
        write_json(status_path, report)
        return report
    except (OSError, ValueError, KeyError, TypeError, BadZipFile, subprocess.SubprocessError) as exc:
        if stage:
            try: update(progress_path, 'abort', stage=stage, reason=str(exc))
            except (OSError, ValueError): pass
        report.update(state='blocked', errors=[str(exc)])
        write_json(status_path, report)
        return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('bank', type=Path); ap.add_argument('framework', type=Path)
    ap.add_argument('output_directory', type=Path)
    ap.add_argument('--progress', type=Path, required=True)
    ap.add_argument('--browser-report', type=Path)
    ap.add_argument('--browser-unverified-reason', default='')
    ap.add_argument('--export-report', type=Path)
    args = ap.parse_args()
    if args.output_directory.suffix.lower() == '.html': ap.error('Use a new output directory, not a standalone HTML filename')
    report = release(args.bank, args.framework, args.output_directory, args.progress,
                     args.browser_report, args.browser_unverified_reason, export_path=args.export_report)
    print(json.dumps({'state': report['state'], 'label': report.get('label'), 'errors': report['errors']}, ensure_ascii=False))
    return 0 if report['state'] == 'released' else 1


if __name__ == '__main__':
    raise SystemExit(main())
