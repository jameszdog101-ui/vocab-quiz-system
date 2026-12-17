"""Append stage timings and resumable checkpoints without inventing past generation times."""
import argparse
import hashlib
import json
import os
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from finalize_bank import finalize
from preflight import write_bytes_atomic, write_json
from record_review import record
from release_contract import load_lock, review_fingerprint, review_errors, sha256
from validate_bank import validate

STAGES = ['source', 'generate', 'review', 'revise', 'export', 'verify']


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def progress_lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(path.suffix + '.lock').open('a+b') as lock:
        lock.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        yield


def update(path, action, stage=None, bank=None, ids=None, reason='', run_id=None,
           unknown_duration=False, *, reviewer=None, next_stage=None):
    with progress_lock(path):
        return _update(path, action, stage, bank, ids, reason, run_id, unknown_duration, reviewer, next_stage)


def inspect_resume(path, bank):
    """Read a batch checkpoint afresh without changing the bank, timers or receipt."""
    with progress_lock(path):
        progress = json.loads(path.read_bytes())
        receipt = json.loads((path.parent / 'preflight.json').read_bytes())
        _, lock_hash = load_lock()
        if (progress.get('schemaVersion') != 2 or receipt.get('status') != 'ready'
                or receipt.get('lockSha256') != lock_hash or progress.get('preflightLockSha256') != lock_hash):
            raise ValueError('Resume requires preflight and progress from the current toolkit')
        raw = bank.read_bytes()
        fingerprint = sha256(raw)
        snapshot_path = f'snapshots/{fingerprint}.json'
        if (progress.get('bankSha256') != fingerprint or progress.get('snapshotPath') != snapshot_path
                or (path.parent / snapshot_path).read_bytes() != raw):
            raise ValueError('Bank, progress and saved snapshot do not match')
        data = json.loads(raw.decode('utf-8-sig'))
        planned = data['settings']['questionCount']
        existing = {question['id'] for question in data['questions']}
        reviewed = set(progress['completedQuestionIds'])
        pending = set(progress['pendingQuestionIds'])
        all_ids = set(range(1, planned + 1))
        if reviewed & pending or reviewed | pending != existing or not existing <= all_ids:
            raise ValueError('Checkpoint question IDs do not match the bank or plan')
        missing = all_ids - existing
        active = (progress.get('activeStage') or {}).get('stage')
        next_stage = active or ('review' if pending else 'generate' if missing else 'release')
        return {'runId': progress['runId'], 'bankSha256': fingerprint, 'snapshotPath': snapshot_path,
                'completedQuestionIds': sorted(reviewed), 'pendingReviewQuestionIds': sorted(pending),
                'missingQuestionIds': sorted(missing), 'activeStage': active, 'nextStage': next_stage}


def _update(path, action, stage, bank, ids, reason, run_id, unknown_duration, reviewer, next_stage):
    data = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {
        'schemaVersion': 1, 'runId': run_id or now(), 'createdAt': now(),
        'events': [], 'activeStage': None, 'completedQuestionIds': [], 'bankSha256': None}
    if run_id and data['runId'] != run_id:
        raise ValueError('runId mismatch; use a separate checkpoint file for a new run')
    ending_stage = data.get('activeStage', {}).get('stage') if data.get('activeStage') else None
    tracked = data.get('schemaVersion') == 2
    if reviewer is not None and (
        not tracked or action != 'end' or ending_stage not in ('review', 'revise')
        or not bank or not ids or not reviewer.strip()
    ):
        raise ValueError('A reviewer requires a tracked review or revise to end, with bank and explicit question IDs')
    if next_stage is not None and (not tracked or action != 'end' or next_stage not in STAGES):
        raise ValueError('A next stage requires ending a tracked stage and naming a valid next stage')
    if unknown_duration and action != 'abort':
        raise ValueError('Unknown duration applies only to an interrupted stage')
    if tracked:
        receipt = json.loads((path.parent/'preflight.json').read_text(encoding='utf-8'))
        _, digest = load_lock()
        if receipt.get('status') != 'ready' or receipt.get('lockSha256') != digest or data.get('preflightLockSha256') != digest:
            raise ValueError('Preflight missing, blocked or outdated; obtain matching tools before continuing')
    if action == 'start':
        if data['activeStage']:
            raise ValueError('A stage is active; end it or abort it with a reason before continuing')
        if stage not in STAGES: raise ValueError('Unknown stage')
        data['activeStage'] = {'stage': stage, 'startedAt': now(), 'startedEpoch': time.time()}
    elif action in ['end', 'abort']:
        active = data['activeStage']
        if not active: raise ValueError('No stage is active')
        if action == 'abort' and not reason.strip(): raise ValueError('An abort reason is required')
        if stage and stage != active['stage']: raise ValueError('Active stage mismatch')
        if tracked and action == 'end' and ending_stage in ('generate', 'review') and (not bank or not ids):
            raise ValueError(f'End {ending_stage} requires the bank and explicit question IDs')
        if tracked and action == 'end' and ending_stage == 'revise' and ids and not bank:
            raise ValueError('End revise with question IDs requires the bank')
        data['events'].append({
            **active, 'endedAt': None if unknown_duration else now(),
            'elapsedSeconds': None if unknown_duration else round(max(0, time.time()-active['startedEpoch']), 3),
            'recordedAt': now(), 'status': 'completed' if action == 'end' else 'aborted',
            'reason': reason, 'questionIds': ids or [],
        })
        data['activeStage'] = None
    elif action != 'checkpoint':
        raise ValueError('Unknown action')
    if bank:
        original_payload = bank.read_bytes()
        source = json.loads(original_payload.decode('utf-8-sig'))
        payload = original_payload
        qids = {q['id'] for q in source['questions']}
        passed = {i['questionId'] for i in source['items'] if i.get('reviewStatus') == 'passed'}
        if source.get('settings', {}).get('cefrMode', '').endswith('-Context'):
            passed &= {i['questionId'] for i in source['items'] if i.get('contextReviewStatus') == 'passed'}
        if ids and (len(set(ids)) != len(ids) or not set(ids) <= qids):
            raise ValueError('Checkpoint IDs must be unique and present in bank')
        is_review_confirmation = action == 'checkpoint' or (action == 'end' and ending_stage in ('review', 'revise'))
        batch_end = action == 'end' and ending_stage in ('generate', 'review', 'revise')
        if tracked and batch_end:
            report = validate(source, draft=True)
            if not report['passed']:
                raise ValueError('Draft check failed:\n' + '\n'.join(report['errors']))
            if ending_stage == 'generate' and data.get('historyMode') == 'new':
                if source['settings'].get('answerPositionPlan') is None:
                    raise ValueError('New generation requires settings.answerPositionPlan before recording batches')
                covered = {qid for event in data['events']
                           if event['stage'] == 'generate' and event['status'] == 'completed'
                           for qid in event['questionIds']}
                if qids - covered:
                    raise ValueError(f'Generated questions lack batch timing IDs: {sorted(qids - covered)}')
        if reviewer is not None:
            source = record(finalize(source, ids=ids), ids, reviewer)
            payload = json.dumps(source, ensure_ascii=False, indent=2).encode('utf-8')
        if tracked and is_review_confirmation and ids:
            report = validate(source, require_release=True, question_ids=ids)
            if not report['passed']:
                raise ValueError('Review check failed:\n' + '\n'.join(report['errors']))
        item_map = {i['questionId']: i for i in source['items']}
        if tracked:
            hashes = {str(q['id']): review_fingerprint(source, q, item_map[q['id']]) for q in source['questions']}
        else:
            hashes = {str(q['id']): hashlib.sha256(json.dumps(q, sort_keys=True, ensure_ascii=False).encode()).hexdigest() for q in source['questions']}
        previous = data.get('questionHashes', {})
        changed = {int(qid) for qid, digest in hashes.items() if qid in previous and previous[qid] != digest}
        completed = set(data.get('completedQuestionIds', []))
        revised = changed & completed
        invalidated = (set(data.get('invalidatedQuestionIds', [])) | (revised if tracked else changed)) & qids
        revision_required = set(data.get('revisionRequiredQuestionIds', [])) & qids
        if tracked:
            revision_required |= revised
            if revised:
                data.setdefault('revisionHistory', []).append({'detectedAt':now(), 'questionIds':sorted(revised),
                    'beforeSha256':{str(qid):previous[str(qid)] for qid in revised},
                    'afterSha256':{str(qid):hashes[str(qid)] for qid in revised}, 'status':'needs-review'})
        if ids and (not tracked or is_review_confirmation):
            if not set(ids) <= passed: raise ValueError('Explicitly reviewed IDs must have passed language/context records')
            if tracked:
                if set(ids) & revision_required and not reason.strip():
                    raise ValueError('Changed previously reviewed questions require an explicit revision reason')
                if set(ids) & revision_required:
                    data.setdefault('revisionHistory', []).append({'reviewedAt':now(), 'questionIds':sorted(set(ids) & revision_required),
                        'reason':reason, 'status':'review-recorded'})
                    revision_required -= set(ids)
                completed.update(ids)
            invalidated -= set(ids)
        if tracked:
            passed &= completed
            passed = {q['id'] for q in source['questions'] if q['id'] in passed
                      and not review_errors(source, q, item_map[q['id']])}
            if batch_end and is_review_confirmation and ids:
                data['events'][-1]['questionHashes'] = {str(qid): hashes[str(qid)] for qid in ids}
        data['questionHashes'] = hashes
        data['changedQuestionIds'] = sorted(changed)
        data['invalidatedQuestionIds'] = sorted(invalidated)
        if tracked: data['revisionRequiredQuestionIds'] = sorted(revision_required)
        data['bankPath'] = str(bank.resolve())
        data['bankSha256'] = sha256(payload)
        data['completedQuestionIds'] = sorted((qids & passed) - invalidated)
        data['pendingQuestionIds'] = sorted((qids - passed) | invalidated)
        data['plannedQuestionCount'] = source.get('settings', {}).get('questionCount')
        data['sourceVersions'] = source.get('sources', {})
        if tracked and (batch_end or (action == 'checkpoint' and ids)):
            snapshot = path.parent / 'snapshots' / f"{data['bankSha256']}.json"
            if not snapshot.exists() or snapshot.read_bytes() != payload:
                write_bytes_atomic(snapshot, payload)
            data['snapshotPath'] = snapshot.relative_to(path.parent).as_posix()
            if batch_end:
                data['events'][-1]['bankSha256'] = data['bankSha256']
    for status, key in [('completed', 'totalsSeconds'), ('aborted', 'abortedSeconds')]:
        times = {stage: [] for stage in STAGES}
        for event in data['events']:
            if event['status'] == status and event['elapsedSeconds'] is not None:
                times[event['stage']].append(event['elapsedSeconds'])
        data[key] = {stage: round(sum(seconds), 3) if seconds else None for stage, seconds in times.items()}
    if next_stage is not None:
        data['activeStage'] = {'stage': next_stage, 'startedAt': now(), 'startedEpoch': time.time()}
    data['updatedAt'] = now()
    if reviewer is not None:
        if bank.read_bytes() != original_payload:
            raise ValueError('Bank changed while the review was being finalized')
        write_bytes_atomic(bank, payload)
        try:
            write_json(path, data)
        except OSError:
            if bank.read_bytes() == payload:
                write_bytes_atomic(bank, original_payload)
            raise
    else:
        write_json(path, data)
    return data


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('path', type=Path)
    ap.add_argument('action', choices=['start', 'end', 'abort', 'checkpoint', 'resume'])
    ap.add_argument('--stage', choices=STAGES)
    ap.add_argument('--bank', type=Path)
    ap.add_argument('--ids', type=int, nargs='*')
    ap.add_argument('--reason', default='')
    ap.add_argument('--run-id')
    ap.add_argument('--unknown-duration', action='store_true', help='Abort an interrupted stage with an unknown end time')
    ap.add_argument('--reviewer', help='Finalize and record an explicitly reviewed batch before ending review or revise')
    ap.add_argument('--next-stage', choices=STAGES, help='After a successful end, immediately start the named stage')
    ap.add_argument('--brief', action='store_true', help='Omit repeated question ID lists and timing details')
    args = ap.parse_args()
    try:
        if args.action == 'resume':
            if args.bank is None:
                raise ValueError('Resume requires --bank')
            print(json.dumps(inspect_resume(args.path, args.bank), ensure_ascii=False))
            raise SystemExit(0)
        data = update(args.path, args.action, args.stage, args.bank, args.ids, args.reason,
                      args.run_id, args.unknown_duration, reviewer=args.reviewer, next_stage=args.next_stage)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        ap.exit(1, f'Progress unchanged: {exc}\n')
    if args.brief:
        reviewed = len(data.get('completedQuestionIds', []))
        pending = len(data.get('pendingQuestionIds', []))
        summary = {'runId': data['runId'], 'activeStage': (data.get('activeStage') or {}).get('stage'),
                   'reviewed': reviewed, 'pendingReview': pending, 'generated': reviewed + pending,
                   'planned': data.get('plannedQuestionCount'), 'snapshotPath': data.get('snapshotPath')}
    else:
        keys = ('runId', 'activeStage', 'completedQuestionIds', 'pendingQuestionIds',
                'snapshotPath', 'totalsSeconds', 'abortedSeconds')
        summary = {key: data.get(key) for key in keys}
    print(json.dumps(summary, ensure_ascii=False))
