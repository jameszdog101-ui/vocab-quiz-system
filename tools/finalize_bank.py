"""Derive fields and optionally balance answer positions after language review."""
import argparse
import copy
import json
import random
import re
from pathlib import Path

from validate_bank import TOKEN


def finalize(bank, seed=None):
    result = copy.deepcopy(bank)
    questions = result['questions']
    items = {i['questionId']: i for i in result['items']}
    positions = None
    if seed is not None:
        rng = random.Random(seed)
        for _ in range(1000):
            remaining = [len(questions)//4]*4
            for i in rng.sample(range(4), len(questions) % 4): remaining[i] += 1
            positions = []
            while sum(remaining):
                candidates = [i for i in range(4) if remaining[i] and not (len(positions) >= 2 and positions[-2:] == [i, i])]
                if not candidates: break
                pick = rng.choices(candidates, weights=[remaining[i] for i in candidates])[0]
                positions.append(pick); remaining[pick] -= 1
            if len(positions) == len(questions): break
        else:
            raise ValueError('Could not allocate balanced answer positions')
        result['settings']['answerPositionSeed'] = seed
    for index, q in enumerate(questions):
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
        checks = item['optionChecks']
        if len(checks) != 4 or sum(c.get('acceptable') is True for c in checks) != 1 or not checks[q['answer']].get('acceptable'):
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


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('bank', type=Path); ap.add_argument('output', type=Path)
    ap.add_argument('--seed', help='Only use when changing answer positions is authorized')
    args = ap.parse_args()
    bank = json.loads(args.bank.read_text(encoding='utf-8-sig'))
    args.output.write_text(json.dumps(finalize(bank, args.seed), ensure_ascii=False, indent=2), encoding='utf-8')
