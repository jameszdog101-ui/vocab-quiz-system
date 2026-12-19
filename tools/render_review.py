"""Generate the teacher review directly from the bank; no duplicate authoring."""
import argparse
import json
from pathlib import Path
from grammar_design import validate_design


def render(bank, grammar_report=None):
    settings = bank['settings']
    vocab = {v['id']: v for v in bank['coreVocabulary']}
    items = {i['questionId']: i for i in bank['items']}
    lines = [f'# {bank["examConfig"]["topic"]}｜教師審核稿', '',
             f'共 {len(bank["questions"])} 題；{settings["cefrMode"]}；'
             f'{settings["wordCountMin"]}～{settings["wordCountMax"]} words；最多 {settings["maxSentences"]} 句。', '',
             '本稿依本次題庫產生，逐題列出正解、詳解與教材來源定位。', '',
             '目標詞義未核實 CEFR 者保留待核實；語境審查紀錄與官方級別證據分開。', '']
    plan = settings.get('grammarDesign')
    source = (plan or {}).get('source', {})
    topics = {topic['row']: topic for topic in source.get('topics', [])}
    if plan is not None:
        if grammar_report is None:
            _, grammar_report = validate_design(settings, bank['items'])
        if grammar_report is None:
            raise ValueError('Grammar design settings are invalid')
        lines.extend(['## 指定文法融入', '',
                      f"設定 {grammar_report['requestedPercent']}%。應融入 {grammar_report['requiredQuestions']} 題，"
                      f"通過 {grammar_report['passedQuestions']} 題，占全卷 {grammar_report['actualPercent']:g}%。", ''])
        lines.extend(f"- {topic['semester']} {topic['topic']}（第 {topic['row']} 列）共 {topic['questions']} 題"
                     for topic in grammar_report['topics'])
        lines.append('')
    for q in bank['questions']:
        item = items[q['id']]; target = vocab[item['targetVocabularyId']]
        lines.extend([f'### 第 {q["id"]} 題｜{q["target"]}｜{item["wordCount"]} words', '', q['text'], ''])
        lines.extend(f'{"ABCD"[i]}. {option}｜{q["notes"][i]}' for i, option in enumerate(q['options']))
        lines.extend(['', f'正解：{"ABCD"[q["answer"]]}. {q["options"][q["answer"]]}',
                      f'決定性線索：{item["decisiveClue"]}', f'教材來源：{target["source"]["locator"]}',
                      f'目標義項 CEFR：{target.get("cefr") or "未核實"}；語境：{item.get("contextCefr", "未記錄")}（{item.get("contextReviewStatus", "未記錄")}）',
                      f'完整句：{q["sentence"]}', f'翻譯：{q["translation"]}', f'考點：{q["point"]}', f'總結：{q["summary"]}', ''])
        design = item.get('grammarDesign')
        if design is not None and design['row'] in topics:
            row = design['row']; topic = topics[row]
            url = f"https://docs.google.com/spreadsheets/d/{source['spreadsheetId']}/edit#gid={source['sheetId']}&range=A{row}:C{row}"
            lines.extend([f"指定文法 {design['structure']}。來源 [{topic['semester']} {topic['topic']}（第 {row} 列）]({url})",
                          f"詞義判斷 {design.get('lexicalReason', '待審')}", ''])
    tested = {i['targetVocabularyId'] for i in bank['items']}
    missing = [v['lemma'] for v in bank['coreVocabulary'] if v['id'] not in tested]
    lines.extend(['## 未作正解目標', '', '、'.join(missing) if missing else '無；本卷全部目標均作正解。', ''])
    return '\n'.join(lines)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('bank', type=Path); ap.add_argument('output', type=Path)
    args = ap.parse_args()
    args.output.write_text(render(json.loads(args.bank.read_text(encoding='utf-8-sig'))), encoding='utf-8')
