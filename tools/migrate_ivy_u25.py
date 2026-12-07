"""One-time v4.3 framework migration from the supplied Ivy U25 HTML and bank."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from build_quiz import DATA, build
from lexical_cache import compact, expand


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Expected one migration anchor: {old[:100]} ({text.count(old)} found)')
    return text.replace(old, new, 1)


def migrate(html):
    h = html
    h = replace_once(h, '  <meta charset="UTF-8">', '  <meta charset="UTF-8">\n  <meta name="voc-framework-version" content="2.2.0">')
    h = replace_once(h, '    .topbar { display: flex;', '''    .question-card { overflow-anchor: none; }
    .option[aria-disabled="true"] { cursor: default; }
    .complete-paper { margin-top: 24px; padding: 18px; }
    .complete-paper > summary { cursor: pointer; font-size: 1.2rem; font-weight: 750; min-height: 44px; }
    .complete-paper .mistake-list { margin-top: 16px; }
    .topbar { display: flex;''')
    h = replace_once(h, '<button class="btn btn-primary" id="startBtn"', '<button class="btn btn-secondary" data-download-quiz type="button">下載測驗 HTML</button>\n          <button class="btn btn-secondary" data-share-quiz type="button">分享測驗</button>\n          <button class="btn btn-primary" id="startBtn"')
    h = replace_once(h, '<button class="btn btn-secondary" id="shareBtn" type="button">分享測驗</button>', '<button class="btn btn-secondary" data-download-quiz type="button">下載測驗 HTML</button>\n          <button class="btn btn-secondary" id="shareBtn" data-share-quiz type="button">分享測驗</button>')
    h = replace_once(h, '<button class="btn btn-secondary" id="restartBtn"', '<button class="btn btn-secondary" data-download-quiz type="button">下載測驗 HTML</button>\n          <button class="btn btn-secondary" data-share-quiz type="button">分享測驗</button>\n          <button class="btn btn-secondary" id="restartBtn"')
    h = replace_once(h, '        <div class="mistake-list" id="mistakeList"></div>\n      </section>', '''        <div class="mistake-list" id="mistakeList"></div>
      </section>
      <details class="card complete-paper" id="completePaper">
        <summary>完整試題 <span id="fullQuestionCount"></span></summary>
        <p class="lead">涵蓋本次實際測驗的全部題目，依作答時的題序與選項呈現。</p>
        <div class="mistake-list" id="fullQuestionList"></div>
      </details>''')
    h = replace_once(h, '      return new File(["<!DOCTYPE html>\\n", template.outerHTML], "online-quiz.html", {type:"text/html;charset=utf-8"});', '''      template.querySelector('title').textContent = examConfig.topic;
      const filename = examConfig.topic.replace(/[<>:"/\\\\|?*\\u0000-\\u001f]/g, '-').replace(/[. ]+$/g, '').slice(0, 80) || '單字測驗';
      return new File(["<!DOCTYPE html>\\n", template.outerHTML], `${filename}.html`, {type:"text/html;charset=utf-8"});''')
    h = replace_once(h, '          if (!configured) address.hash = "";', '''          const host = address.hostname.toLowerCase();
          if (host === 'localhost' || host.endsWith('.localhost') || host.endsWith('.local') ||
              host === '[::1]' || host === '0.0.0.0' || /^(127|10|192\\.168)\\./.test(host) ||
              /^172\\.(1[6-9]|2\\d|3[01])\\./.test(host)) return '';
          if (!configured) address.hash = "";''')
    start = h.index('    function setupQuizSharing() {')
    end = h.index('    function cloneExportSnapshot', start)
    h = h[:start] + '''    function setupQuizSharing() {
      const dialog = $('#shareDialog');
      const input = $('#shareUrlInput');
      const copy = $('#copyShareUrl');
      const label = input.labels?.item(0);
      const message = document.createElement('p');
      message.id = 'shareMessage';
      (label || input).before(message);
      dialog.setAttribute('aria-describedby', message.id);
      const actions = dialog.querySelector('.dialog-actions');
      const download = document.createElement('button');
      download.id = 'downloadShareHtml'; download.type = 'button'; download.className = 'btn btn-primary';
      download.textContent = '下載測驗 HTML';
      const shareFile = document.createElement('button');
      shareFile.id = 'shareHtmlBtn'; shareFile.type = 'button'; shareFile.className = 'btn btn-secondary';
      shareFile.textContent = '分享 HTML 檔';
      const shareLink = document.createElement('button');
      shareLink.id = 'shareLinkBtn'; shareLink.type = 'button'; shareLink.className = 'btn btn-secondary';
      shareLink.textContent = '分享連結';
      actions.append(shareLink, shareFile, download);
      document.querySelectorAll('[data-download-quiz]').forEach(button => {
        button.addEventListener('click', downloadShareableQuiz);
      });
      document.querySelectorAll('[data-share-quiz]').forEach(button => {
        button.addEventListener('click', () => {
          const url = getQuizShareUrl();
          input.value = url; input.hidden = !url; copy.hidden = !url;
          if (label) label.hidden = !url;
          shareLink.hidden = !url || typeof navigator.share !== 'function';
          let fileSupported = false;
          try { fileSupported = typeof navigator.share === 'function' && Boolean(navigator.canShare?.({files:[createShareableHtmlFile()]})); } catch {}
          shareFile.disabled = !fileSupported;
          message.textContent = (url ? '可複製或分享測驗連結，也可下載 HTML。' : '尚未設定公開網址，可下載 HTML 傳送給他人。') +
            (fileSupported ? '也可直接分享 HTML 檔。' : '此瀏覽器不支援直接分享檔案，請使用下載。');
          if (!dialog.open) dialog.showModal();
        });
      });
      $('#closeShareDialog').addEventListener('click', () => dialog.close());
      download.addEventListener('click', downloadShareableQuiz);
      copy.addEventListener('click', async () => {
        const copied = await copyQuizShareUrl(input);
        toast(copied ? '測驗連結已複製' : '已選取連結，請使用瀏覽器的複製指令');
      });
      shareFile.addEventListener('click', async () => {
        try { await navigator.share({title:examConfig.topic, files:[createShareableHtmlFile()]}); }
        catch (error) { if (error.name !== 'AbortError') toast('分享未完成，請下載 HTML 後傳送。'); }
      });
      shareLink.addEventListener('click', async () => {
        try { await navigator.share({title:examConfig.topic, url:input.value}); }
        catch (error) { if (error.name !== 'AbortError') toast('分享未完成，請複製連結。'); }
      });
    }

''' + h[end:]
    h = replace_once(h, '    function bindReviewShots() {\n      const list = $("#mistakeList");', '    function bindReviewShots(list = $("#mistakeList")) {')
    h = replace_once(h, '      if (location.protocol === "file:") $("#shareBtn").textContent = "下載測驗 HTML";', '      bindReviewShots($("#fullQuestionList"));')
    h = replace_once(h, '''      state.answers[q.id] = index;
      render();
      save();
      if (state.practice) $('#explanation').focus();
      else $(`#options [data-option="${index}"]`).focus();''', '''      const position = {left: window.scrollX, top: window.scrollY};
      state.answers[q.id] = index;
      render();
      save();
      $(`#options [data-option="${index}"]`).focus({preventScroll: true});
      window.scrollTo({...position, behavior: 'instant'});''')
    h = replace_once(h, "${locked ? 'disabled' : ''}", "${locked ? 'aria-disabled=\"true\"' : ''}")
    h = replace_once(h, "$('#feedback').textContent = '本題已作答，答案已鎖定。';", "$('#feedback').textContent = `${state.answers[q.id] === q.answer ? '作答正確。' : '作答錯誤。'}答案已鎖定，可自行往下查看詳解。`;")
    h = replace_once(h, 'function renderReviewCard(q, index, snapshot) {', "function renderReviewCard(q, index, snapshot, prefix = 'mistake') {")
    h = replace_once(h, 'article.id = `mistake-${q.id}`;', 'article.id = `${prefix}-${q.id}`;')
    h = replace_once(h, 'quizName: `${examConfig.topic}測驗`', 'quizName: examConfig.topic')
    h = replace_once(h, "      const snapshot = resultSnapshot;\n      const reviews", '''      const snapshot = resultSnapshot;
      $('#completePaper').open = false;
      $('#fullQuestionList').replaceChildren();
      $('#fullQuestionCount').textContent = `（共 ${questions.length} 題）`;
      const reviews''')
    h = replace_once(h, '''${review ? `<a href="#mistake-${q.id}" data-review-id="${q.id}">第 ${i + 1} 題${state.flags[q.id] ? '・★ 已標記' : ''}</a>` : `<span>第 ${i + 1} 題</span>`}''', '''<a href="#${review ? 'mistake' : 'full'}-${q.id}" data-review-id="${q.id}" data-review-kind="${review ? 'mistake' : 'full'}">第 ${i + 1} 題${state.flags[q.id] ? '・★ 已標記' : ''}</a>''')
    h = replace_once(h, "        const target = $('#mistake-' + link.dataset.reviewId);", '''        if (link.dataset.reviewKind === 'full') {
          $('#completePaper').open = true;
          renderCompletePaper();
        }
        const target = $('#' + link.dataset.reviewKind + '-' + link.dataset.reviewId);''')
    h = replace_once(h, '    function filterReviews() {', '''    function renderCompletePaper() {
      const list = $('#fullQuestionList');
      if (!resultSnapshot || list.childElementCount) return;
      const snapshot = resultSnapshot;
      list.replaceChildren(...snapshot.questions.map((q, i) => renderReviewCard(q, i, snapshot, 'full')));
    }

    function filterReviews() {''')
    h = replace_once(h, "$('#examView h1').textContent = `${examConfig.topic}測驗`;", "$('#examView h1').textContent = examConfig.topic;")
    h = replace_once(h, 'document.title = `${examConfig.topic}｜單字測驗`;', 'document.title = examConfig.topic;')
    h = replace_once(h, "        $('#reviewFilters').onchange = filterReviews;", "        $('#reviewFilters').onchange = filterReviews;\n        $('#completePaper').ontoggle = () => { if ($('#completePaper').open) renderCompletePaper(); };")
    return h


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('html', type=Path)
    ap.add_argument('bank', type=Path)
    ap.add_argument('output', type=Path)
    args = ap.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    original = json.loads(args.bank.read_text(encoding='utf-8-sig'))
    bank = compact(original)
    assert expand(bank) == original
    bank['examConfig']['topic'] = 'Ivy U25 單字與片語測驗'
    bank['settings'].update(cefrMode='A2-Context', contextLevel='A2', targetPolicy='corpus-all',
                            approvedContextPolicy='教師於本次對話核准：Corpus 目標含補充延伸詞片語皆納入；其他用字與必要理解負擔以 A2 為上限。')
    bank['migration'] = {'fromMode': original['settings']['cefrMode'], 'questionContentChanged': False,
                         'originalExamConfig': original['examConfig'], 'frameworkVersion': '2.2.0'}
    bank['migration']['originalTeacherApprovedException'] = bank['settings'].pop('teacherApprovedException', None)
    bank['bankSchemaVersion'] = '4.3'
    h = migrate(args.html.read_text(encoding='utf-8-sig'))
    placeholder = json.dumps({'examConfig': {'topic': '單字與片語測驗', 'focus': '核心單字與片語語境運用', 'publicShareUrl': ''}, 'questionPool': []}, ensure_ascii=False, indent=2)
    template = DATA.sub(lambda m: m.group(1) + '\n' + placeholder + '\n' + m.group(3), h)
    bank['migration']['originalFrameworkPinnedFNV32'] = bank['sources'].pop('frameworkPinnedFNV32', None)
    bank['sources']['githubCommitRole'] = 'Upstream provenance; Framework 2.2 contains local authorized changes.'
    bank['sources']['framework'] = {'version': '2.2.0', 'sha256': hashlib.sha256(template.encode()).hexdigest()}
    (args.output/'Voc_System_v2.2_Framework.html').write_text(template, encoding='utf-8', newline='\n')
    (args.output/'bank.json').write_text(json.dumps(bank, ensure_ascii=False, indent=2), encoding='utf-8')
    result, report = build(bank, template)
    (args.output/'Ivy_U25_164_A2_Context_v2.2.html').write_text(result, encoding='utf-8')
    (args.output/'validation.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    raise SystemExit('Historical U25 migration is not a release entry point; use tools/preflight.py and tools/release_quiz.py')
