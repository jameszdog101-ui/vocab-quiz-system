"""Deterministic bank checks; language quality and CEFR evidence still require review."""
import argparse
import collections
import json
import re
from pathlib import Path
from release_contract import review_errors

LEVELS = ['A1', 'A2', 'B1', 'B2']
STRICT = {'A1': ['A1'], 'A2': ['A2'], 'B1': ['B1'],
          'Pre-A2': ['A1', 'A2'], 'Pre-B1': ['A2', 'B1'], 'Pre-B2': ['B1', 'B2']}
CONTEXT = {'A1-Context': 'A1', 'A2-Context': 'A2', 'B1-Context': 'B1',
           'B2-Context': 'B2', 'Pre-A2-Context': 'A2'}
TOKEN = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|[A-Za-z]+(?:['’\-][A-Za-z0-9]+)*")


def _validate(bank, require_release=False):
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
    check(type(settings.get('questionCount')) is int and settings['questionCount'] == len(questions), 'questionCount mismatch')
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
    answer_counts, tier_counts, levels = collections.Counter(), collections.Counter(), collections.Counter()
    coverage, targets, lengths = set(), [], []
    for q in questions:
        qid = q['id']; item = im[qid]; prefix = f'Q{qid}: '
        text, opts, answer = q.get('text'), q.get('options'), q.get('answer')
        check(isinstance(text, str) and len(re.findall(r'_{3,}', text)) == 1, prefix + 'one blank required')
        valid_opts = isinstance(opts, list) and len(opts) == 4 and all(isinstance(o, str) and o.strip() for o in opts)
        check(valid_opts and len({o.strip().casefold() for o in opts}) == 4, prefix + 'four distinct options required')
        valid_answer = type(answer) is int and 0 <= answer <= 3
        check(valid_answer, prefix + 'answer index invalid')
        if not isinstance(text, str) or not valid_opts or not valid_answer:
            continue
        answer_counts[answer] += 1
        sentence = re.sub(r'_{3,}', lambda _: opts[answer], text, count=1)
        check(q.get('sentence') == sentence, prefix + 'completed sentence mismatch')
        count = len(TOKEN.findall(sentence)); lengths.append(count)
        check(settings['wordCountMin'] <= count <= settings['wordCountMax'], prefix + f'word count {count} outside range')
        check(item.get('wordCount') == count, prefix + 'stored word count mismatch')
        # A conservative sentence boundary check; abbreviations and quotations need language review.
        boundaries = len(re.findall(r'[.!?]+(?=\s+[A-Z]|\s*$)', sentence))
        check(max(1, boundaries) <= settings['maxSentences'], prefix + 'too many sentences')
        for name in ['target', 'translation', 'point', 'summary']:
            check(isinstance(q.get(name), str) and bool(q[name].strip()), prefix + f'{name} missing')
        notes = q.get('notes')
        check(isinstance(notes, list) and len(notes) == 4 and all(isinstance(n, str) and n.strip() for n in notes), prefix + 'four notes required')
        target = vm.get(item.get('targetVocabularyId'))
        check(target is not None, prefix + 'target not in corpus snapshot')
        if target:
            targets.append(target['id'])
            check(q.get('target') == target.get('lemma'), prefix + 'target label mismatch')
            levels[target.get('cefr') or 'unverified'] += 1
            source = target.get('source', {})
            check(bool(source.get('title') and source.get('locator')), prefix + 'target source missing')
        check(item.get('answerForm') == opts[answer], prefix + 'answerForm mismatch')
        covered = item.get('coverageVocabularyIds', [])
        check(isinstance(covered, list) and all(c in vm for c in covered) and item.get('targetVocabularyId') in covered, prefix + 'coverage IDs invalid')
        coverage.update(c for c in covered if c in vm)
        clue = item.get('decisiveClue')
        check(isinstance(clue, str) and bool(clue.strip()), prefix + 'decisive clue missing')
        check(item.get('reviewStatus') == 'passed', prefix + 'language review incomplete')
        for name in ['grammarReview', 'usageReview']:
            check(isinstance(item.get(name), str) and bool(item[name].strip()), prefix + f'{name} missing')
        checks = item.get('optionChecks', [])
        check(isinstance(checks, list) and len(checks) == 4 and all(isinstance(c, dict) and c.get('acceptable') is (idx == answer) and isinstance(c.get('reason'), str) and bool(c['reason'].strip()) for idx, c in enumerate(checks)), prefix + 'option checks inconsistent')
        if isinstance(notes, list) and len(notes) == len(checks) == 4:
            check(all(n == c.get('reason') for n, c in zip(notes, checks)), prefix + 'notes/reasons differ')
        if mode in CONTEXT:
            check(item.get('contextCefr') in LEVELS and LEVELS.index(item['contextCefr']) <= LEVELS.index(CONTEXT[mode]), prefix + 'context level exceeds ceiling')
            check(item.get('contextReviewStatus') == 'passed' and bool(item.get('contextEvidence', {}).get('locator')), prefix + 'context review missing')
        screen = item.get('moeScreen', {})
        for ref in screen.get('tokenRefs', []):
            check(ref.get('evidenceId') in bank.get('lexicalEvidence', {}), prefix + 'broken lexical reference')
        tier = item.get('tier')
        check(type(tier) is int and tier > 0, prefix + 'invalid tier')
        if type(tier) is int: tier_counts[tier] += 1
        if require_release or bank.get('bankSchemaVersion') == '4.3.1':
            errors.extend(review_errors(bank, q, item))
    if not settings.get('allowRepeatedTargets', False):
        check(len(set(targets)) == len(targets), 'repeated target IDs without approval')
        # Distinct phrases retain their full expression; do not collapse "do up" into "do".
        lemmas = [vm[t]['lemma'].casefold().strip() for t in targets]
        check(len(set(lemmas)) == len(lemmas), 'repeated target lemmas without approval')
    else:
        check(bool(settings.get('repeatReason')), 'repeat reason missing')
    counts = [answer_counts[i] for i in range(4)]
    check(max(counts) - min(counts) <= 1, 'answer position counts differ by >1')
    check(not any(questions[i]['answer'] == questions[i+1]['answer'] == questions[i+2]['answer'] for i in range(len(questions)-2)), 'three consecutive identical answer positions')
    tier_sizes = settings.get('tierSizes')
    check(isinstance(tier_sizes, list) and all(type(n) is int and n > 0 for n in tier_sizes) and sum(tier_sizes) == len(questions) and dict(tier_counts) == {i+1: n for i, n in enumerate(tier_sizes)}, 'tier allocation mismatch')
    check(len(coverage) / len(vocab) >= .75, 'coverage below 75%')
    if settings.get('targetPolicy') == 'corpus-all':
        check(set(targets) == set(vids), 'corpus-all requires every target to be tested')
    if mode in STRICT:
        bands = STRICT[mode]
        expected = {band: len(questions) // len(bands) for band in bands}
        if len(bands) == 2 and len(questions) % 2:
            extra = settings.get('oddExtraLevel') or bands[0]
            check(extra in bands, 'invalid oddExtraLevel')
            if extra in expected: expected[extra] += 1
        check(dict(levels) == expected, 'strict CEFR quota mismatch or unverified target senses')
        for item in items:
            ev = item.get('cefrEvidence', {})
            check(bool(ev.get('sourceTitle') and ev.get('locator')), f'Q{item["questionId"]}: CEFR evidence missing')
    if levels['unverified']:
        warnings.append(f'{levels["unverified"]} target senses lack independent CEFR verification; not required in context mode')
    if len(questions) >= 12 and all(questions[i]['answer'] == questions[i % 4]['answer'] for i in range(len(questions))):
        warnings.append('answer positions repeat every four questions; runtime options are shuffled')
    return {'passed': not errors, 'questionCount': len(questions), 'errors': errors, 'warnings': warnings,
            'answerCounts': counts, 'tierCounts': dict(tier_counts), 'coverage': len(coverage)/len(vocab),
            'targetSenseLevels': dict(levels), 'wordCountRange': [min(lengths), max(lengths)] if lengths else [],
            'notVerifiedByCode': ['semantic uniqueness', 'CEFR evidence validity', 'context difficulty', 'browser interactions']}


def validate(bank, require_release=False):
    try:
        return _validate(bank, require_release)
    except (ValueError, TypeError, KeyError, AttributeError, IndexError) as exc:
        return {'passed': False, 'errors': [f'Malformed bank: {exc}'], 'warnings': []}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('bank', type=Path)
    ap.add_argument('--report', type=Path)
    ap.add_argument('--release', action='store_true', help='Require v4.3.1 traceable, content-bound reviews')
    args = ap.parse_args()
    try:
        result = validate(json.loads(args.bank.read_text(encoding='utf-8-sig')), require_release=args.release)
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        result = {'passed': False, 'errors': [f'Malformed bank: {exc}'], 'warnings': []}
    encoded = json.dumps(result, ensure_ascii=False, indent=2)
    if args.report: args.report.write_text(encoded, encoding='utf-8')
    print(encoded)
    raise SystemExit(0 if result['passed'] else 1)


if __name__ == '__main__':
    main()
