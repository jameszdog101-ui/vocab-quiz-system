"""Build a student HTML from a validated bank and versioned framework (stdlib only)."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from validate_bank import validate

DATA = re.compile(r'(<script id="quizData" type="application/json">)([\s\S]*?)(</script>)')


def build(bank, template):
    report = validate(bank)
    if not report['passed']:
        raise ValueError(json.dumps(report['errors'], ensure_ascii=False))
    matches = list(DATA.finditer(template))
    if len(matches) != 1:
        raise ValueError('Framework must contain exactly one quizData block')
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
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('bank', type=Path)
    ap.add_argument('framework', type=Path)
    ap.add_argument('output', type=Path)
    args = ap.parse_args()
    bank = json.loads(args.bank.read_text(encoding='utf-8-sig'))
    template = args.framework.read_bytes().decode('utf-8-sig')
    result, report = build(bank, template)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(result, encoding='utf-8', newline='')
    report.update(frameworkSha256=hashlib.sha256(args.framework.read_bytes()).hexdigest(),
                  bankSha256=hashlib.sha256(args.bank.read_bytes()).hexdigest(),
                  htmlSha256=hashlib.sha256(args.output.read_bytes()).hexdigest(),
                  embeddedDataExact=True, frameworkOutsideDataExact=True)
    args.output.with_suffix('.validation.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'Built {args.output}: {report["questionCount"]} questions')


if __name__ == '__main__':
    main()
