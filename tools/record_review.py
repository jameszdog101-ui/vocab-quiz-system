"""Record completed reviews for explicit question IDs; never generate judgments or set passed."""
import argparse
import copy
import json
from datetime import datetime, timezone
from pathlib import Path

from release_contract import review_errors, review_fingerprint


def record(bank, ids, reviewer):
    result = copy.deepcopy(bank)
    if not ids or not reviewer.strip(): raise ValueError('Explicit IDs and reviewer are required')
    questions = {q['id']: q for q in result['questions']}
    items = {i['questionId']: i for i in result['items']}
    if not set(ids) <= questions.keys() & items.keys(): raise ValueError('Unknown question IDs')
    for qid in ids:
        item, q = items[qid], questions[qid]
        errors = review_errors(result, q, item, verify_hash=False)
        if errors: raise ValueError('; '.join(errors))
        item['reviewContentSha256'] = review_fingerprint(result, q, item)
        item['reviewReceipt'] = {'reviewer': reviewer, 'recordedAt': datetime.now(timezone.utc).isoformat(),
                                 'meaning': 'Recorded completed review, not an independent verification of its truth'}
    return result


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('bank', type=Path); ap.add_argument('--ids', type=int, nargs='+', required=True)
    ap.add_argument('--reviewer', required=True)
    args = ap.parse_args()
    try:
        result = record(json.loads(args.bank.read_text(encoding='utf-8-sig')), args.ids, args.reviewer)
        tmp = args.bank.with_suffix('.review.tmp')
        tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8', newline='\n')
        tmp.replace(args.bank)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        ap.exit(1, f'Review not recorded: {exc}\n')
