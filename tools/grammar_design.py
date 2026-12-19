"""Plan and verify the teacher's designated grammar coverage for a vocabulary quiz."""
import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
import sys

from release_contract import ROOT


SPREADSHEET_ID = '1v0cM3zRekuTk14nGKFXwtVtvmp4j1_kZSeSsJpG3pb8'
SHEET_ID = 0
SHEET_NAME = '各學期文法總表'
SEMESTERS = ('7上', '7下', '8上', '8下', '9上', '9下', '未標示')
DEFAULT_PERCENT = 30
DEFAULT_SNAPSHOT = ROOT / 'config/grammar-source.json'


def quota(question_count, percent):
    if type(question_count) is not int or question_count < 1:
        raise ValueError('Grammar coverage requires a positive question count')
    if type(percent) is not int or not 0 <= percent <= 100:
        raise ValueError('Grammar coverage percent must be an integer from 0 to 100')
    return (question_count * percent + 50) // 100


def source_rows(snapshot):
    if not isinstance(snapshot, dict) or (
        snapshot.get('spreadsheetId'), snapshot.get('sheetId'), snapshot.get('sheetName')
    ) != (SPREADSHEET_ID, SHEET_ID, SHEET_NAME):
        raise ValueError('Grammar snapshot must reference the approved Google Sheet and tab')
    try:
        stamp = snapshot.get('modifiedTime')
        if not isinstance(stamp, str):
            raise ValueError()
        revision = datetime.fromisoformat(stamp[:-1] + '+00:00' if stamp.endswith('Z') else stamp)
        if revision.utcoffset() is None:
            raise ValueError()
    except (TypeError, ValueError) as exc:
        raise ValueError('Grammar snapshot requires the source modifiedTime with timezone') from exc
    topics = snapshot.get('topics')
    if not isinstance(topics, list) or not topics:
        raise ValueError('Select at least one grammar source topic for a positive percent')
    rows = {}
    for topic in topics:
        if not isinstance(topic, dict) or type(topic.get('row')) is not int or topic['row'] < 4:
            raise ValueError('Grammar source topic requires a valid sheet row')
        if (topic['row'] in rows or topic.get('semester') not in SEMESTERS
                or not isinstance(topic.get('topic'), str) or not topic['topic'].strip()):
            raise ValueError('Grammar source topics need distinct rows, a semester and a name')
        rows[topic['row']] = topic
    return rows


def make_plan(question_count, percent, semesters=(), rows=(), snapshot=None):
    required = quota(question_count, percent)
    plan = {'percent': percent, 'requiredQuestions': required}
    if percent == 0:
        if semesters or rows:
            raise ValueError('A 0% grammar plan has no designated source scope')
        return plan
    if any(semester not in SEMESTERS[:-1] for semester in semesters):
        raise ValueError('Select topics with unassigned semesters by row')
    source = source_rows(snapshot)
    if set(rows) - source.keys():
        raise ValueError('Selected grammar row is missing from the source snapshot')
    selected = [topic for row, topic in sorted(source.items())
                if row in rows or topic['semester'] in semesters]
    if not selected:
        raise ValueError('Select at least one semester or topic row for a positive percent')
    if set(semesters) - {topic['semester'] for topic in selected}:
        raise ValueError('Selected semester is missing from the source snapshot')
    plan['source'] = {key: snapshot[key] for key in
                      ('spreadsheetId', 'sheetId', 'sheetName', 'modifiedTime')}
    plan['source']['topics'] = selected
    return plan


def validate_design(settings, items, *, draft=False, complete=True):
    plan = settings.get('grammarDesign')
    tagged = [item for item in items if item.get('grammarDesign') is not None]
    if plan is None:
        return (['Designated grammar requires a grammarDesign plan'] if tagged else []), None
    total = settings['questionCount']
    try:
        if not isinstance(plan, dict):
            raise ValueError('grammarDesign must be an object')
        percent = plan.get('percent')
        required = quota(total, percent)
        if type(plan.get('requiredQuestions')) is not int or plan['requiredQuestions'] != required:
            raise ValueError('Grammar quota does not match the question count and approved percent')
        if percent == 0 and plan.get('source') is not None:
            raise ValueError('A 0% grammar plan has no designated source scope')
        rows = source_rows(plan.get('source')) if percent else {}
    except ValueError as exc:
        return [str(exc)], None

    errors = []
    nominations = 0
    distribution = Counter()
    for item in tagged:
        prefix = f'Q{item["questionId"]}: '
        entry = item['grammarDesign']
        row = entry.get('row') if isinstance(entry, dict) else None
        if type(row) is not int or row not in rows:
            errors.append(prefix + 'designated grammar row is outside the approved scope')
            continue
        structure = entry.get('structure')
        structures = item.get('grammarStructures')
        if (not isinstance(structure, str) or not structure.strip()
                or not isinstance(structures, list) or structure not in structures):
            errors.append(prefix + 'designated grammar structure must match a recorded grammarStructures label')
            continue
        nominations += 1
        lexical_reason = entry.get('lexicalReason')
        if (entry.get('reviewStatus') == 'passed' and item.get('reviewStatus') == 'passed'
                and isinstance(lexical_reason, str) and lexical_reason.strip()):
            distribution[row] += 1
        elif not draft:
            errors.append(prefix + 'designated grammar requires a passed vocabulary-focused review and lexical reason')

    passed = sum(distribution.values())
    if nominations > required or (complete and (nominations if draft else passed) != required):
        actual = nominations if draft or nominations > required else passed
        errors.append(f'Designated grammar quota mismatch: expected {required}, found {actual}')
    return errors, {'requestedPercent': percent, 'requiredQuestions': required,
                    'nominatedQuestions': nominations, 'passedQuestions': passed,
                    'actualPercent': round(passed * 100 / total, 2), 'complete': complete,
                    'topics': [{**rows[row], 'questions': count} for row, count in sorted(distribution.items())]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--questions', type=int, help='Total approved question count')
    parser.add_argument('--percent', type=int, default=DEFAULT_PERCENT)
    parser.add_argument('--semester', action='append', choices=SEMESTERS[:-1], default=[])
    parser.add_argument('--row', type=int, action='append', default=[])
    parser.add_argument('--snapshot', type=Path, default=DEFAULT_SNAPSHOT)
    parser.add_argument('--list', action='store_true', help='List source topics and their rows')
    args = parser.parse_args()
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        snapshot = None
        if args.list or args.percent > 0:
            snapshot = json.loads(args.snapshot.read_text(encoding='utf-8-sig'))
        result = (list(source_rows(snapshot).values()) if args.list else
                  make_plan(args.questions, args.percent, args.semester, args.row, snapshot))
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(1, f'Grammar design blocked: {exc}\n')


if __name__ == '__main__':
    main()
