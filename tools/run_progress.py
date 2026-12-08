"""Append stage timings and resumable checkpoints without inventing past generation times."""
import argparse
import hashlib
import json
import os
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from preflight import write_bytes_atomic, write_json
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


def update(path, action, stage=None, bank=None, ids=None, reason='', run_id=None, unknown_duration=False):
    with progress_lock(path):
        return _update(path, action, stage, bank, ids, reason, run_id, unknown_duration)


def _update(path, action, stage, bank, ids, reason, run_id, unknown_duration):
    data = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {
        'schemaVersion': 1, 'runId': run_id or now(), 'createdAt': now(),
        'events': [], 'activeStage': None, 'completedQuestionIds': [], 'bankSha256': None}
    if run_id and data['runId'] != run_id:
        raise ValueError('runId mismatch; use a separate checkpoint file for a new run')
    ending_stage = data.get('activeStage', {}).get('stage') if data.get('activeStage') else None
    tracked = data.get('schemaVersion') == 2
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
        payload = bank.read_bytes()
        source = json.loads(payload.decode('utf-8-sig'))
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
    data['updatedAt'] = now()
    write_json(path, data)
    return data


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('path', type=Path)
    ap.add_argument('action', choices=['start', 'end', 'abort', 'checkpoint'])
    ap.add_argument('--stage', choices=STAGES)
    ap.add_argument('--bank', type=Path)
    ap.add_argument('--ids', type=int, nargs='*')
    ap.add_argument('--reason', default='')
    ap.add_argument('--run-id')
    ap.add_argument('--unknown-duration', action='store_true', help='Abort an interrupted stage with an unknown end time')
    args = ap.parse_args()
    try:
        data = update(args.path, args.action, args.stage, args.bank, args.ids, args.reason,
                      args.run_id, args.unknown_duration)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        ap.exit(1, f'Progress unchanged: {exc}\n')
    keys = ('runId', 'activeStage', 'completedQuestionIds', 'pendingQuestionIds',
            'snapshotPath', 'totalsSeconds', 'abortedSeconds')
    print(json.dumps({key: data.get(key) for key in keys}, ensure_ascii=False))
