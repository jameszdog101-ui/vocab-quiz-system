"""Preview a TSV question patch and optionally write a new validated draft."""
import argparse
import copy
import csv
import json
from pathlib import Path

from finalize_bank import finalize
from preflight import write_json
from validate_bank import validate

QUESTION_FIELDS = {'text', 'options', 'answer', 'translation', 'point', 'summary'}
FIELD_NAMES = QUESTION_FIELDS | {'optionChecks'}


def read_patch(stream):
    reader = csv.DictReader(stream, delimiter='\t')
    header = reader.fieldnames or []
    if ('questionId' not in header or len(set(header)) != len(header)
            or set(header) - FIELD_NAMES - {'questionId'} or len(header) < 2):
        raise ValueError(f'TSV requires questionId and columns from {", ".join(sorted(FIELD_NAMES))}')
    updates = {}
    for row in reader:
        try:
            if None in row or None in row.values():
                raise ValueError('Unexpected number of fields')
            qid = int(row.pop('questionId'))
            if qid <= 0 or qid in updates:
                raise ValueError('Question IDs must be positive and unique')
            updates[qid] = {
                field: json.loads(value) if field in ('options', 'answer', 'optionChecks') else value
                for field, value in row.items() if value.strip()
            }
            if not updates[qid]:
                raise ValueError('No edits supplied for question')
        except (TypeError, ValueError) as exc:
            raise ValueError(f'TSV line {reader.line_num}: {exc}') from exc
    if not updates:
        raise ValueError('TSV contains no question edits')
    return updates


def apply_patch(bank, updates):
    result = copy.deepcopy(bank)
    questions = {question['id']: question for question in result['questions']}
    items = {item['questionId']: item for item in result['items']}
    originals = copy.deepcopy({qid: (questions[qid], items[qid]) for qid in updates
                               if qid in questions and qid in items})
    if originals.keys() != updates.keys():
        raise ValueError(f'Unknown question IDs: {sorted(updates.keys() - originals.keys())}')

    derived_ids = []
    for qid, fields in updates.items():
        question, item = questions[qid], items[qid]
        if fields.keys() - FIELD_NAMES:
            raise ValueError(f'Q{qid}: unsupported patch fields')
        edits = {name: value for name, value in fields.items()
                 if json.dumps((item if name == 'optionChecks' else question).get(name), sort_keys=True)
                 != json.dumps(value, sort_keys=True)}
        if not edits:
            continue
        if edits.keys() & {'options', 'answer'} and 'optionChecks' not in fields:
            raise ValueError(f'Q{qid}: changing options or answer requires four corresponding option judgments')
        question.update({name: value for name, value in edits.items() if name in QUESTION_FIELDS})
        if 'optionChecks' in edits:
            item['optionChecks'] = edits['optionChecks']
        if 'text' in edits:
            for name in ('clueQuotes', 'clueSpans', 'decisiveClue', 'clueInference'):
                item.pop(name, None)
        if edits.keys() & {'text', 'options', 'answer', 'optionChecks'}:
            derived_ids.append(qid)
        if 'reviewStatus' in question:
            question['reviewStatus'] = 'pending'
        item['reviewStatus'] = 'pending'
        if item.get('grammarDesign') is not None:
            item['grammarDesign']['reviewStatus'] = 'pending'
            item['grammarDesign'].pop('lexicalReason', None)
        if bank['settings'].get('cefrMode', '').endswith('-Context'):
            item['contextReviewStatus'] = 'pending'
        item.pop('reviewContentSha256', None)
        item.pop('reviewReceipt', None)

    report = validate(result, draft=True, question_ids=updates)
    if report['passed'] and derived_ids:
        result = finalize(result, ids=derived_ids)
        questions = {question['id']: question for question in result['questions']}
        items = {item['questionId']: item for item in result['items']}

    changes = []
    for qid, (before_question, before_item) in originals.items():
        question_fields = changed_fields(before_question, questions[qid])
        item_fields = changed_fields(before_item, items[qid])
        if question_fields or item_fields:
            changes.append({'questionId': qid, 'questionFields': question_fields, 'itemFields': item_fields})
    return result, {**report, 'changes': changes}


def changed_fields(before, after):
    return sorted(name for name in before.keys() | after.keys()
                  if name not in before or name not in after or before[name] != after[name])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bank', type=Path)
    parser.add_argument('patch', type=Path)
    parser.add_argument('--output', type=Path, help='Write to this new path after validation')
    args = parser.parse_args()
    try:
        bank = json.loads(args.bank.read_text(encoding='utf-8-sig'))
        with args.patch.open(encoding='utf-8-sig', newline='') as stream:
            result, report = apply_patch(bank, read_patch(stream))
        if report['passed'] and args.output:
            write_json(args.output, result, overwrite=False)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report['passed'] else 1
    except (OSError, ValueError, TypeError, KeyError, csv.Error) as exc:
        parser.exit(1, f'Patch rejected: {exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
