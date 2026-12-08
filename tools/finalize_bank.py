"""Plan balanced answer positions or derive fields for finalized questions."""
import argparse
import copy
import json
import random
import re
from pathlib import Path

from release_contract import option_checks_valid
from validate_bank import TOKEN


def answer_positions(count, seed):
    if count < 1:
        raise ValueError('Question count must be positive')
    rng = random.Random(seed)
    for _ in range(1000):
        remaining = [count // 4] * 4
        for position in rng.sample(range(4), count % 4):
            remaining[position] += 1
        positions = []
        while len(positions) < count:
            candidates = [i for i in range(4) if remaining[i] and positions[-2:] != [i, i]]
            if not candidates:
                break
            chosen = rng.choices(candidates, weights=[remaining[i] for i in candidates])[0]
            positions.append(chosen)
            remaining[chosen] -= 1
        if len(positions) == count:
            return positions
    raise ValueError('Could not allocate balanced answer positions')


def finalize(bank, seed=None, *, ids=None):
    result = copy.deepcopy(bank)
    questions = result['questions']
    items = {i['questionId']: i for i in result['items']}
    selected = {q['id'] for q in questions} if ids is None else set(ids)
    if not selected or not selected <= {q['id'] for q in questions} & items.keys():
        raise ValueError('Finalize requires known question IDs')
    positions = None
    if seed is not None:
        if ids is not None or 'answerPositionPlan' in bank['settings']:
            raise ValueError('Rebalancing requires an unplanned whole bank')
        positions = answer_positions(len(questions), seed)
        result['settings']['answerPositionSeed'] = seed
    for index, q in enumerate(questions):
        if q['id'] not in selected:
            continue
        item = items[q['id']]
        if 'clueQuotes' in item:
            quotes = item.pop('clueQuotes')
            if not isinstance(quotes, list) or not quotes: raise ValueError(f'Q{q["id"]}: clueQuotes must be a nonempty list')
            spans = []
            for quote in quotes:
                if not isinstance(quote, str) or not quote.strip() or '_' in quote:
                    raise ValueError(f'Q{q["id"]}: quote must be an exact nonblank clue')
                matches = list(re.finditer(re.escape(quote), q['text']))
                if len(matches) != 1:
                    raise ValueError(f'Q{q["id"]}: clue quote missing or ambiguous; supply explicit clueSpans')
                spans.append({'start':matches[0].start(), 'end':matches[0].end(), 'quote':quote})
            item['clueSpans'] = spans
            item['decisiveClue'] = ' | '.join(quotes)
        checks = item.get('optionChecks')
        if not option_checks_valid(checks, q['answer']):
            raise ValueError(f'Q{q["id"]}: resolve option checks before finalizing')
        # Reasons are the canonical source; no generated judgment or automatic "passed".
        q['notes'] = [c['reason'] for c in checks]
        if positions is not None:
            old = q['answer']; desired = positions[index]
            order = list(range(4)); order[old], order[desired] = order[desired], order[old]
            for field in ['options', 'notes']: q[field] = [q[field][i] for i in order]
            item['optionChecks'] = [checks[i] for i in order]
            q['answer'] = desired
        item['answerForm'] = q['options'][q['answer']]
        q['sentence'] = re.sub(r'_{3,}', lambda _: item['answerForm'], q['text'], count=1)
        item['wordCount'] = len(TOKEN.findall(q['sentence']))
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('bank', type=Path, nargs='?')
    ap.add_argument('output', type=Path, nargs='?')
    ap.add_argument('--plan', type=int, metavar='QUESTION_COUNT', help='Print the plan to add to bank settings')
    ap.add_argument('--seed', help='Seed for planning or authorized whole-bank rebalancing')
    ap.add_argument('--ids', type=int, nargs='+', help='Derive fields only for these questions')
    args = ap.parse_args()
    try:
        if args.plan is not None:
            if args.bank or args.output or args.ids or args.seed is None:
                ap.error('--plan requires --seed and no bank, output, or IDs')
            print(json.dumps({'answerPositionPlan': answer_positions(args.plan, args.seed)}))
            return
        if not args.bank or not args.output:
            ap.error('Provide bank and output paths')
        bank = json.loads(args.bank.read_text(encoding='utf-8-sig'))
        from preflight import write_json
        write_json(args.output, finalize(bank, args.seed, ids=args.ids))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        ap.exit(1, f'Cannot finalize: {exc}\n')


if __name__ == '__main__':
    main()
