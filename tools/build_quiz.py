"""Build a student HTML from a validated bank and versioned framework (stdlib only)."""
import json
import re

from validate_bank import validate
from release_contract import check_framework

DATA = re.compile(r'(<script id="quizData" type="application/json">)([\s\S]*?)(</script>)')


def hint_clues(bank):
    """Export literal, reviewed stem excerpts without exposing the explanations."""
    items = {item['questionId']: item for item in bank['items']}
    clues = {}
    for question in bank['questions']:
        item = items[question['id']]
        stem = question['text']
        if bank.get('bankSchemaVersion') == '4.3.1':
            candidates = (span['quote'] for span in item['clueSpans']
                          if stem[span['start']:span['end']] == span['quote'])
        else:
            candidates = (part.strip() for part in re.split(r';|\s+\|\s+', item['decisiveClue']))
        answer = question['options'][question['answer']].casefold()
        clue = max((quote for quote in candidates if quote and '_' not in quote
                    and quote in stem and answer not in quote.casefold()), key=len, default='')
        if clue:
            clues[str(question['id'])] = clue
    return clues


def build(bank, template):
    report = validate(bank)
    if not report['passed']:
        raise ValueError(json.dumps(report['errors'], ensure_ascii=False))
    matches = list(DATA.finditer(template))
    if len(matches) != 1:
        raise ValueError('Framework must contain exactly one quizData block')
    check_framework(template)
    payload = {'examConfig': bank['examConfig'], 'questionPool': bank['questions'], 'hintClues': hint_clues(bank)}
    encoded = json.dumps(payload, ensure_ascii=False, indent=2)
    for char, escaped in [('<', '\\u003c'), ('\u2028', '\\u2028'), ('\u2029', '\\u2029')]:
        encoded = encoded.replace(char, escaped)
    m = matches[0]
    result = template[:m.start(2)] + '\n' + encoded + '\n' + template[m.end(2):]
    assert json.loads(DATA.search(result).group(2)) == payload
    assert DATA.sub(lambda m: m.group(1) + m.group(3), result) == DATA.sub(lambda m: m.group(1) + m.group(3), template)
    return result, report


def main():
    # Keep the old command name, but do not leave a CLI route around release checks.
    from release_quiz import main as release_main
    return release_main()


if __name__ == '__main__':
    raise SystemExit(main())
