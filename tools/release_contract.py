"""Version lock and content-bound review records for v4.3.1 (no language judgments)."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT/'config/release-lock.json'


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def load_lock(root=ROOT):
    path = root/'config/release-lock.json'
    lock = json.loads(path.read_text(encoding='utf-8'))
    if lock.get('version') != '4.3.1':
        raise ValueError('Unsupported release lock version')
    return lock, sha256(path.read_bytes())


def check_framework(template):
    lock, _ = load_lock()
    framework = lock['framework']
    if sha256(template.encode('utf-8')) != framework['sha256']:
        raise ValueError('Framework fingerprint mismatch; obtain the locked Framework, do not substitute another template')


def review_fingerprint(bank, question, item):
    target = next((v for v in bank.get('coreVocabulary', []) if v.get('id') == item.get('targetVocabularyId')), None)
    fields = ['targetVocabularyId', 'answerForm', 'coverageVocabularyIds', 'decisiveClue',
              'clueSpans', 'clueInference', 'grammarReview', 'usageReview', 'optionChecks',
              'contextCefr', 'contextEvidence', 'contextReview']
    payload = {'question': {k: v for k, v in question.items() if k != 'reviewStatus'},
               'review': {k: item.get(k) for k in fields}, 'target': target,
               'settings': bank.get('settings', {}), 'sources': bank.get('sources', {})}
    if payload['settings'].get('optionSourcePolicy'):
        source_ids = {entry.get('vocabularyId') for entry in item.get('optionChecks', [])}
        payload['optionVocabulary'] = [v for v in bank.get('coreVocabulary', []) if v.get('id') in source_ids]
        payload['review']['grammarStructures'] = item.get('grammarStructures', [])
    if item.get('grammarDesign') is not None:
        payload['review']['grammarDesign'] = item['grammarDesign']
        payload['review']['grammarStructures'] = item.get('grammarStructures', [])
    return sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))


def option_checks_valid(checks, answer):
    return (isinstance(checks, list) and len(checks) == 4 and all(
        isinstance(check, dict)
        and check.get('acceptable') is (index == answer)
        and isinstance(check.get('reason'), str) and check['reason'].strip()
        for index, check in enumerate(checks)))


def review_errors(bank, question, item, verify_hash=True):
    errors = []
    prefix = f'Q{question.get("id")}: '
    text = question.get('text', '')
    spans = item.get('clueSpans')
    valid_spans = isinstance(spans, list) and bool(spans)
    if valid_spans:
        for span in spans:
            if not isinstance(span, dict): valid_spans = False; break
            start, end, quote = span.get('start'), span.get('end'), span.get('quote')
            if not (type(start) is int and type(end) is int and isinstance(quote, str) and
                    0 <= start < end <= len(text) and text[start:end] == quote and quote.strip() and '_' not in quote):
                valid_spans = False; break
    if not valid_spans:
        errors.append(prefix + 'clueSpans must quote exact nonblank spans of the original question text')
    elif item.get('decisiveClue') != ' | '.join(span['quote'] for span in spans):
        errors.append(prefix + 'decisiveClue must be derived from clueSpans; put inference in clueInference')
    if 'clueInference' in item and not isinstance(item['clueInference'], str):
        errors.append(prefix + 'clueInference must be text')
    if item.get('reviewStatus') != 'passed' or question.get('reviewStatus', 'passed') != 'passed':
        errors.append(prefix + 'language review is not passed')
    checks = item.get('optionChecks', [])
    answer = question.get('answer')
    if not option_checks_valid(checks, answer):
        errors.append(prefix + 'four specific option judgments are required')
    if bank.get('settings', {}).get('cefrMode', '').endswith('-Context'):
        context = item.get('contextReview', {})
        if not isinstance(context, dict) or any(not isinstance(context.get(k), str) or not context[k].strip()
                for k in ['nonTargetWords', 'grammar', 'inference']):
            errors.append(prefix + 'contextReview must record nonTargetWords, grammar and inference assessments')
        exceptions = context.get('exceptions') if isinstance(context, dict) else None
        if not isinstance(exceptions, list) or any(not isinstance(e, dict) or
                any(not isinstance(e.get(k), str) or not e[k].strip() for k in ['text', 'reason', 'scope']) for e in exceptions):
            errors.append(prefix + 'contextReview.exceptions must be a list of explained exceptions (empty is allowed)')
        if item.get('contextReviewStatus') != 'passed': errors.append(prefix + 'context review is not passed')
    if verify_hash:
        if item.get('reviewContentSha256') != review_fingerprint(bank, question, item):
            errors.append(prefix + 'review fingerprint missing or stale; review changed content before recording it')
        receipt = item.get('reviewReceipt', {})
        if not isinstance(receipt, dict) or not receipt.get('reviewer') or not receipt.get('recordedAt'):
            errors.append(prefix + 'review receipt missing')
    return errors
