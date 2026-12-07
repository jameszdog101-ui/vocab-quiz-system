"""Build a student HTML from a validated bank and versioned framework (stdlib only)."""
import json
import re

from validate_bank import validate
from release_contract import check_framework

DATA = re.compile(r'(<script id="quizData" type="application/json">)([\s\S]*?)(</script>)')


def build(bank, template):
    report = validate(bank)
    if not report['passed']:
        raise ValueError(json.dumps(report['errors'], ensure_ascii=False))
    matches = list(DATA.finditer(template))
    if len(matches) != 1:
        raise ValueError('Framework must contain exactly one quizData block')
    check_framework(template)
    payload = {'examConfig': bank['examConfig'], 'questionPool': bank['questions']}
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
