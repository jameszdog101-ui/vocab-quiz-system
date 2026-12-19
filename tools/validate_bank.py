"""Deterministic bank checks; language quality and CEFR evidence still require review."""
import argparse
import collections
import json
import re
from pathlib import Path
from grammar_design import validate_design
from release_contract import option_checks_valid, review_errors

LEVELS = ['A1', 'A2', 'B1', 'B2']
STRICT = {'A1': ['A1'], 'A2': ['A2'], 'B1': ['B1'],
          'Pre-A2': ['A1', 'A2'], 'Pre-B1': ['A2', 'B1'], 'Pre-B2': ['B1', 'B2']}
CONTEXT = {'A1-Context': 'A1', 'A2-Context': 'A2', 'B1-Context': 'B1',
           'B2-Context': 'B2', 'Pre-A2-Context': 'A2'}
TOKEN = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|[A-Za-z]+(?:['’\-][A-Za-z0-9]+)*")
SENTENCE_BOUNDARY = re.compile(r'[.!?]+(?=["”’)\]]*(?:\s+[A-Z"“‘(]|\s*$))')
TITLE = re.compile(r'\b(?:Dr|Mr|Mrs|Ms|Prof)\.$', re.IGNORECASE)


def sentence_count(sentence):
    return max(1, sum(
        not (match.group() == '.' and TITLE.search(sentence, 0, match.end())
             and re.match(r'\s+[A-Z][a-zA-Z]', sentence[match.end():]))
        for match in SENTENCE_BOUNDARY.finditer(sentence)))


def error_summary(errors):
    groups = {}
    for error in errors:
        match = re.match(r'^Q(\d+): (.+)$', error)
        message = match[2] if match else error
        message = re.sub(r'^word count \d+ outside range$', 'word count outside range', message)
        group = groups.setdefault(message, {'message': message, 'count': 0, 'questionIds': set()})
        group['count'] += 1
        if match:
            group['questionIds'].add(int(match[1]))
    return [{**group, 'questionIds': sorted(group['questionIds'])} for group in groups.values()]


def _validate(bank, require_release=False, draft=False, question_ids=None):
    errors, warnings = [], []
    def check(ok, message):
        if not ok:
            errors.append(message)
    settings = bank.get('settings', {})
    questions = bank.get('questions', [])
    items = bank.get('items', [])
    vocab = bank.get('coreVocabulary', [])
    for name, value in [('questions', questions), ('items', items), ('coreVocabulary', vocab)]:
        if not isinstance(value, list) or not value or any(not isinstance(x, dict) for x in value):
            errors.append(f'{name}: expected nonempty object array')
    if errors: return {'passed': False, 'errors': errors, 'warnings': []}
    if require_release:
        check(bank.get('bankSchemaVersion') == '4.3.1', 'formal release requires bankSchemaVersion 4.3.1')
    qids = [q.get('id') for q in questions]
    vids = [v.get('id') for v in vocab]
    iids = [i.get('questionId') for i in items]
    if any(not isinstance(x, (str, int)) or isinstance(x, bool) for x in qids + vids + iids):
        return {'passed': False, 'errors': ['IDs must be scalar strings or integers'], 'warnings': []}
    check(all(type(x) is int and x > 0 for x in qids), 'question IDs must be positive integers')
    check(len(set(qids)) == len(qids), 'duplicate question IDs')
    check(len(set(vids)) == len(vids), 'duplicate vocabulary IDs')
    check(len(set(iids)) == len(iids) and set(iids) == set(qids), 'items must map one-to-one to questions')
    planned_count = settings.get('questionCount')
    partial_allowed = draft or question_ids is not None
    check(type(planned_count) is int and (
        len(questions) <= planned_count if partial_allowed else len(questions) == planned_count
    ), 'questionCount mismatch')
    if question_ids is not None:
        check(bool(question_ids) and question_ids <= set(qids), 'Requested question IDs are missing from bank')
    for name in ['wordCountMin', 'wordCountMax', 'maxSentences']:
        check(type(settings.get(name)) is int and settings[name] > 0, f'invalid {name}')
    if errors:
        return {'passed': False, 'errors': errors, 'warnings': warnings}
    check(settings['wordCountMin'] <= settings['wordCountMax'], 'word count range reversed')
    mode = settings.get('cefrMode')
    check(mode in STRICT or mode in CONTEXT, 'unsupported CEFR mode')
    if mode in CONTEXT:
        check(settings.get('contextLevel') == CONTEXT[mode] or (mode == 'Pre-A2-Context' and settings.get('contextLevel') == 'Pre-A2'), 'contextLevel mismatch')
        check(bool(settings.get('teacherApprovedException') or settings.get('approvedContextPolicy')), 'context policy approval missing')
    cfg = bank.get('examConfig', {})
    check(isinstance(cfg.get('topic'), str) and bool(cfg['topic'].strip()), 'exam name missing')
    check(isinstance(cfg.get('focus'), str) and len(cfg['focus']) <= 20, 'focus must be <=20 characters')
    url = cfg.get('publicShareUrl', '')
    check(isinstance(url, str) and (not url or bool(re.match(r'^https?://[^\s]+$', url))), 'invalid publicShareUrl')
    vm, im = {v['id']: v for v in vocab}, {i['questionId']: i for i in items}
    source_policy = settings.get('optionSourcePolicy')
    check(source_policy in (None, 'closed', 'material-preferred'), 'invalid optionSourcePolicy')
    whole_bank = planned_count == len(questions) and question_ids is None
    planned_positions = settings.get('answerPositionPlan')
    if planned_positions is not None:
        valid_plan = isinstance(planned_positions, list) and len(planned_positions) == planned_count and all(
            type(position) is int and 0 <= position <= 3 for position in planned_positions)
        if not valid_plan:
            return {'passed': False, 'errors': errors + ['Invalid answerPositionPlan'], 'warnings': warnings}
        check(max(planned_positions.count(i) for i in range(4)) - min(planned_positions.count(i) for i in range(4)) <= 1
              and not any(a == b == c for a, b, c in zip(planned_positions, planned_positions[1:], planned_positions[2:])),
              'answerPositionPlan is not balanced')
    answer_counts, tier_counts, levels = collections.Counter(), collections.Counter(), collections.Counter()
    coverage, targets, lengths = set(), [], []
    source_counts, source_totals, grammar = collections.Counter(), collections.Counter(), collections.Counter()
    grammar_questions = 0
    for q in questions:
        qid = q['id']; item = im[qid]; prefix = f'Q{qid}: '
        if question_ids is not None and qid not in question_ids:
            continue
        text, opts, answer = q.get('text'), q.get('options'), q.get('answer')
        check(isinstance(text, str) and len(re.findall(r'_{3,}', text)) == 1, prefix + 'one blank required')
        valid_opts = isinstance(opts, list) and len(opts) == 4 and all(isinstance(o, str) and o.strip() for o in opts)
        check(valid_opts and len({o.strip().casefold() for o in opts}) == 4, prefix + 'four distinct options required')
        valid_answer = type(answer) is int and 0 <= answer <= 3
        check(valid_answer, prefix + 'answer index invalid')
        if not isinstance(text, str) or not valid_opts or not valid_answer:
            continue
        answer_counts[answer] += 1
        if planned_positions is not None:
            check(qid <= planned_count and answer == planned_positions[qid - 1],
                  prefix + 'answer position differs from plan')
        sentence = re.sub(r'_{3,}', lambda _: opts[answer], text, count=1)
        count = len(TOKEN.findall(sentence)); lengths.append(count)
        check(settings['wordCountMin'] <= count <= settings['wordCountMax'], prefix + f'word count {count} outside range')
        check(sentence_count(sentence) <= settings['maxSentences'], prefix + 'too many sentences')
        checks = item.get('optionChecks')
        if source_policy:
            source_totals.update(answers=1, distractors=3)
            for index, entry in enumerate(checks if isinstance(checks, list) else []):
                if index >= 4 or not isinstance(entry, dict):
                    continue
                role = 'answers' if index == answer else 'distractors'
                vid = entry.get('vocabularyId')
                source = vm.get(vid, {}).get('source', {})
                linked = bool(source.get('title') and source.get('locator'))
                source_counts[role] += linked
                if index == answer:
                    check(linked and vid == item.get('targetVocabularyId'), prefix + 'correct option must reference its corpus sense')
                elif source_policy == 'closed' or vid is not None:
                    check(linked, prefix + f'option {index + 1} must reference a located corpus sense')
                else:
                    approval = entry.get('teacherApproval')
                    check(isinstance(approval, str) and bool(approval.strip()), prefix + f'option {index + 1} requires recorded teacher approval')
            structures = item.get('grammarStructures', [])
            valid_structures = isinstance(structures, list) and all(isinstance(label, str) and label.strip() for label in structures)
            check(valid_structures, prefix + 'grammarStructures must contain structure names')
            if valid_structures:
                grammar.update(set(structures))
                grammar_questions += bool(structures)
        has_release_contract = require_release or bank.get('bankSchemaVersion') == '4.3.1'
        if draft or not has_release_contract:
            check(option_checks_valid(checks, answer), prefix + 'four specific option judgments are required')
        if not draft:
            check(q.get('sentence') == sentence, prefix + 'completed sentence mismatch')
            check(item.get('wordCount') == count, prefix + 'stored word count mismatch')
            for name in ['target', 'translation', 'point', 'summary']:
                check(isinstance(q.get(name), str) and bool(q[name].strip()), prefix + f'{name} missing')
            notes = q.get('notes')
            check(isinstance(notes, list) and len(notes) == 4 and all(isinstance(n, str) and n.strip() for n in notes), prefix + 'four notes required')
            if isinstance(notes, list) and len(notes) == 4 and option_checks_valid(checks, answer):
                check(notes == [entry['reason'] for entry in checks], prefix + 'notes/reasons differ')
        target = vm.get(item.get('targetVocabularyId'))
        check(target is not None, prefix + 'target not in corpus snapshot')
        if target:
            targets.append(target['id'])
            check(q.get('target') == target.get('lemma'), prefix + 'target label mismatch')
            levels[target.get('cefr') or 'unverified'] += 1
            source = target.get('source', {})
            check(bool(source.get('title') and source.get('locator')), prefix + 'target source missing')
        covered = item.get('coverageVocabularyIds', [])
        check(isinstance(covered, list) and all(c in vm for c in covered) and item.get('targetVocabularyId') in covered, prefix + 'coverage IDs invalid')
        if isinstance(covered, list):
            coverage.update(c for c in covered if c in vm)
        if not draft:
            check(item.get('answerForm') == opts[answer], prefix + 'answerForm mismatch')
            clue = item.get('decisiveClue')
            check(isinstance(clue, str) and bool(clue.strip()), prefix + 'decisive clue missing')
            if not has_release_contract:
                check(item.get('reviewStatus') == 'passed', prefix + 'language review incomplete')
            for name in ['grammarReview', 'usageReview']:
                check(isinstance(item.get(name), str) and bool(item[name].strip()), prefix + f'{name} missing')
            if mode in CONTEXT:
                level = item.get('contextCefr')
                if not level:
                    check(False, prefix + 'context level missing')
                elif level not in LEVELS:
                    check(False, prefix + 'context level invalid')
                else:
                    check(LEVELS.index(level) <= LEVELS.index(CONTEXT[mode]), prefix + 'context level exceeds ceiling')
                check(bool(item.get('contextEvidence', {}).get('locator')), prefix + 'context evidence missing')
                if not has_release_contract:
                    check(item.get('contextReviewStatus') == 'passed', prefix + 'context review is not passed')
            if mode in STRICT:
                ev = item.get('cefrEvidence', {})
                check(bool(ev.get('sourceTitle') and ev.get('locator')), prefix + 'CEFR evidence missing')
        screen = item.get('moeScreen', {})
        for ref in screen.get('tokenRefs', []):
            check(ref.get('evidenceId') in bank.get('lexicalEvidence', {}), prefix + 'broken lexical reference')
        tier = item.get('tier')
        check(type(tier) is int and tier > 0, prefix + 'invalid tier')
        if type(tier) is int: tier_counts[tier] += 1
        if not draft and has_release_contract:
            errors.extend(review_errors(bank, q, item))
    if question_ids is None and not settings.get('allowRepeatedTargets', False):
        check(len(set(targets)) == len(targets), 'repeated target IDs without approval')
        # Distinct phrases retain their full expression; do not collapse "do up" into "do".
        lemmas = [vm[t]['lemma'].casefold().strip() for t in targets]
        check(len(set(lemmas)) == len(lemmas), 'repeated target lemmas without approval')
    elif settings.get('allowRepeatedTargets', False):
        check(bool(settings.get('repeatReason')), 'repeat reason missing')
    counts = [answer_counts[i] for i in range(4)]
    if whole_bank:
        check(max(counts) - min(counts) <= 1, 'answer position counts differ by >1')
        answers = [q.get('answer') for q in questions]
        check(not any(a == b == c for a, b, c in zip(answers, answers[1:], answers[2:])),
              'three consecutive identical answer positions')
        tier_sizes = settings.get('tierSizes')
        check(isinstance(tier_sizes, list) and all(type(n) is int and n > 0 for n in tier_sizes) and sum(tier_sizes) == len(questions) and dict(tier_counts) == {i+1: n for i, n in enumerate(tier_sizes)}, 'tier allocation mismatch')
        check(len(coverage) / len(vocab) >= .75, 'coverage below 75%')
        if settings.get('targetPolicy') == 'corpus-all':
            check(set(targets) == set(vids), 'corpus-all requires every target to be tested')
    if whole_bank and mode in STRICT:
        bands = STRICT[mode]
        expected = {band: len(questions) // len(bands) for band in bands}
        if len(bands) == 2 and len(questions) % 2:
            extra = settings.get('oddExtraLevel') or bands[0]
            check(extra in bands, 'invalid oddExtraLevel')
            if extra in expected: expected[extra] += 1
        check(dict(levels) == expected, 'strict CEFR quota mismatch or unverified target senses')
    if levels['unverified']:
        warnings.append(f'{levels["unverified"]} target senses lack independent CEFR verification; not required in context mode')
    if whole_bank and len(questions) >= 12 and all(answers[i] == answers[i % 4] for i in range(len(answers))):
        warnings.append('answer positions repeat every four questions; runtime options are shuffled')
    checked_items = items if question_ids is None else [item for item in items if item['questionId'] in question_ids]
    design_errors, design_report = validate_design(settings, checked_items, draft=draft, complete=whole_bank)
    errors.extend(design_errors)
    return {'passed': not errors, 'questionCount': len(questions), 'errors': errors, 'warnings': warnings,
            'answerCounts': counts, 'tierCounts': dict(tier_counts), 'coverage': len(coverage)/len(vocab),
            'targetCoverage': len(set(targets))/len(vocab),
            **({'optionSourceCoverage': {role: {'linked': source_counts[role], 'total': source_totals[role]}
                                         for role in ('answers', 'distractors')},
                'grammarQuestions': grammar_questions, 'grammarDistribution': dict(sorted(grammar.items()))} if source_policy else {}),
            **({'grammarDesign': design_report} if design_report is not None else {}),
            'targetSenseLevels': dict(levels), 'wordCountRange': [min(lengths), max(lengths)] if lengths else [],
            'notVerifiedByCode': ['semantic uniqueness', 'CEFR evidence validity', 'context difficulty', 'browser interactions']}


def validate(bank, require_release=False, *, draft=False, question_ids=None):
    try:
        report = _validate(bank, require_release, draft, None if question_ids is None else set(question_ids))
    except (ValueError, TypeError, KeyError, AttributeError, IndexError) as exc:
        report = {'passed': False, 'errors': [f'Malformed bank: {exc}'], 'warnings': []}
    report['errorSummary'] = error_summary(report['errors'])
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('bank', type=Path)
    ap.add_argument('--report', type=Path)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--release', action='store_true', help='Require v4.3.1 traceable, content-bound reviews')
    mode.add_argument('--draft', action='store_true', help='Check generated questions before formal review')
    args = ap.parse_args()
    try:
        result = validate(json.loads(args.bank.read_text(encoding='utf-8-sig')), require_release=args.release, draft=args.draft)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        result = {'passed': False, 'errors': [f'Malformed bank: {exc}'], 'warnings': []}
    encoded = json.dumps(result, ensure_ascii=False, indent=2)
    if args.report: args.report.write_text(encoded, encoding='utf-8')
    print(encoded)
    raise SystemExit(0 if result['passed'] else 1)


if __name__ == '__main__':
    main()
