"""Losslessly deduplicate repeated lexical evidence; keep occurrence roles and locations."""
import argparse
import copy
import hashlib
import json
from pathlib import Path


def compact(bank):
    result = copy.deepcopy(bank)
    index = result.setdefault('lexicalEvidence', {})
    for item in result['items']:
        screen = item.get('moeScreen', {})
        if 'tokenRecords' not in screen:
            continue
        refs = []
        for record in screen.pop('tokenRecords'):
            occurrence = {k: v for k, v in record.items() if k in {'token', 'role', 'location'}}
            evidence = {k: v for k, v in record.items() if k not in occurrence}
            digest = hashlib.sha256(json.dumps(evidence, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
            if digest in index and index[digest] != evidence:
                raise ValueError('Lexical evidence hash collision; refusing to overwrite evidence')
            index[digest] = evidence
            refs.append({**occurrence, 'evidenceId': digest})
        screen['tokenRefs'] = refs
    return result


def expand(bank):
    result = copy.deepcopy(bank)
    index = result.pop('lexicalEvidence', {})
    for item in result['items']:
        screen = item.get('moeScreen', {})
        if 'tokenRefs' in screen:
            screen['tokenRecords'] = [{**{k: v for k, v in ref.items() if k != 'evidenceId'},
                                       **index[ref['evidenceId']]} for ref in screen.pop('tokenRefs')]
    return result


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode', choices=['compact', 'expand'])
    ap.add_argument('source', type=Path)
    ap.add_argument('output', type=Path)
    args = ap.parse_args()
    bank = json.loads(args.source.read_text(encoding='utf-8-sig'))
    result = compact(bank) if args.mode == 'compact' else expand(bank)
    if args.mode == 'compact':
        assert expand(result) == expand(bank), 'Lossless round-trip failed'
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
