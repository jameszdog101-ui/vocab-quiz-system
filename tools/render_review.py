"""Generate the teacher review directly from the bank; no duplicate authoring."""
import argparse
import json
from pathlib import Path


def render(bank):
    settings = bank['settings']
    vocab = {v['id']: v for v in bank['coreVocabulary']}
    items = {i['questionId']: i for i in bank['items']}
    lines = [f'# {bank["examConfig"]["topic"]}｜教師審核稿', '',
             f'共 {len(bank["questions"])} 題；{settings["cefrMode"]}；'
             f'{settings["wordCountMin"]}～{settings["wordCountMax"]} words；最多 {settings["maxSentences"]} 句。', '',
             '本次為介面與資料格式更新，沿用原題庫內容及既有 AI 語言審查紀錄，未另宣稱完成新一輪獨立語言複審。', '',
             '目標詞義未核實 CEFR 者保留待核實；語境審查紀錄與官方級別證據分開。', '']
    for q in bank['questions']:
        item = items[q['id']]; target = vocab[item['targetVocabularyId']]
        lines.extend([f'### 第 {q["id"]} 題｜{q["target"]}｜{item["wordCount"]} words', '', q['text'], ''])
        lines.extend(f'{"ABCD"[i]}. {option}｜{q["notes"][i]}' for i, option in enumerate(q['options']))
        lines.extend(['', f'正解：{"ABCD"[q["answer"]]}. {q["options"][q["answer"]]}',
                      f'決定性線索：{item["decisiveClue"]}', f'教材來源：{target["source"]["locator"]}',
                      f'目標義項 CEFR：{target.get("cefr") or "未核實"}；語境：{item.get("contextCefr", "未記錄")}（{item.get("contextReviewStatus", "未記錄")}）',
                      f'完整句：{q["sentence"]}', f'翻譯：{q["translation"]}', f'考點：{q["point"]}', f'總結：{q["summary"]}', ''])
    tested = {i['targetVocabularyId'] for i in bank['items']}
    missing = [v['lemma'] for v in bank['coreVocabulary'] if v['id'] not in tested]
    lines.extend(['## 未作正解目標', '', '、'.join(missing) if missing else '無；本卷全部目標均作正解。', ''])
    return '\n'.join(lines)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('bank', type=Path); ap.add_argument('output', type=Path)
    args = ap.parse_args()
    args.output.write_text(render(json.loads(args.bank.read_text(encoding='utf-8-sig'))), encoding='utf-8')
