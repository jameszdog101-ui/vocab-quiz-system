"""Append stage timings and resumable checkpoints without inventing past generation times."""
import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from release_contract import load_lock, review_fingerprint, review_errors

STAGES = ['source', 'generate', 'review', 'revise', 'export', 'verify']


def now():
    return datetime.now(timezone.utc).isoformat()


def update(path, action, stage=None, bank=None, ids=None, reason='', run_id=None):
    data = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {
        'schemaVersion': 1, 'runId': run_id or now(), 'createdAt': now(),
        'events': [], 'activeStage': None, 'completedQuestionIds': [], 'bankSha256': None}
    if run_id and data['runId'] != run_id:
        raise ValueError('runId mismatch; use a separate checkpoint file for a new run')
    ending_stage = data.get('activeStage', {}).get('stage') if data.get('activeStage') else None
    if data.get('schemaVersion') == 2:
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
        if action == 'abort' and not reason: raise ValueError('An abort reason is required')
        if stage and stage != active['stage']: raise ValueError('Active stage mismatch')
        data['events'].append({**active, 'endedAt': now(), 'elapsedSeconds': round(max(0, time.time()-active['startedEpoch']), 3),
                               'status': 'completed' if action == 'end' else 'aborted', 'reason': reason,
                               'questionIds': ids or []})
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
        if ids and not set(ids) <= qids: raise ValueError('Checkpoint IDs are not in bank')
        item_map = {i['questionId']: i for i in source['items']}
        if data.get('schemaVersion') == 2:
            hashes = {str(q['id']): review_fingerprint(source, q, item_map[q['id']]) for q in source['questions']}
        else:
            hashes = {str(q['id']): hashlib.sha256(json.dumps(q, sort_keys=True, ensure_ascii=False).encode()).hexdigest() for q in source['questions']}
        previous = data.get('questionHashes', {})
        changed = {int(qid) for qid, digest in hashes.items() if qid in previous and previous[qid] != digest}
        invalidated = (set(data.get('invalidatedQuestionIds', [])) | changed) & qids
        revision_required = set(data.get('revisionRequiredQuestionIds', [])) & qids
        if data.get('schemaVersion') == 2:
            revised = changed & set(data.get('completedQuestionIds', []))
            revision_required |= revised
            if revised:
                data.setdefault('revisionHistory', []).append({'detectedAt':now(), 'questionIds':sorted(revised),
                    'beforeSha256':{str(qid):previous[str(qid)] for qid in revised},
                    'afterSha256':{str(qid):hashes[str(qid)] for qid in revised}, 'status':'needs-review'})
        is_review_confirmation = data.get('schemaVersion') != 2 or action == 'checkpoint' or (action == 'end' and ending_stage in ['review', 'revise'])
        if ids and is_review_confirmation:
            if not set(ids) <= passed: raise ValueError('Explicitly reviewed IDs must have passed language/context records')
            if data.get('schemaVersion') == 2:
                if set(ids) & revision_required and not reason.strip():
                    raise ValueError('Changed previously reviewed questions require an explicit revision reason')
                for q in source['questions']:
                    if q['id'] in ids:
                        failures = review_errors(source, q, item_map[q['id']])
                        if failures: raise ValueError('; '.join(failures))
                if set(ids) & revision_required:
                    data.setdefault('revisionHistory', []).append({'reviewedAt':now(), 'questionIds':sorted(set(ids) & revision_required),
                        'reason':reason, 'status':'review-recorded'})
                    revision_required -= set(ids)
            invalidated -= set(ids)
        if data.get('schemaVersion') == 2:
            passed = {q['id'] for q in source['questions'] if q['id'] in passed and not review_errors(source, q, item_map[q['id']])}
        data['questionHashes'] = hashes
        data['changedQuestionIds'] = sorted(changed)
        data['invalidatedQuestionIds'] = sorted(invalidated)
        if data.get('schemaVersion') == 2: data['revisionRequiredQuestionIds'] = sorted(revision_required)
        data['bankPath'] = str(bank.resolve())
        data['bankSha256'] = hashlib.sha256(payload).hexdigest()
        data['completedQuestionIds'] = sorted((qids & passed) - invalidated)
        data['pendingQuestionIds'] = sorted((qids - passed) | invalidated)
        data['sourceVersions'] = source.get('sources', {})
    data['totalsSeconds'] = {s: (round(sum(e['elapsedSeconds'] for e in data['events'] if e['stage'] == s), 3)
                                if any(e['stage'] == s for e in data['events']) else None) for s in STAGES}
    data['updatedAt'] = now()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)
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
    args = ap.parse_args()
    data = update(args.path, args.action, args.stage, args.bank, args.ids, args.reason, args.run_id)
    print(json.dumps({'runId': data['runId'], 'activeStage': data['activeStage'], 'totalsSeconds': data['totalsSeconds']}, ensure_ascii=False))
