// Test only the two student exports of an unmodified candidate quiz in headless Chrome.
const { spawn } = require('node:child_process');
const { createHash } = require('node:crypto');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { setTimeout: pause } = require('node:timers/promises');

const hash = bytes => createHash('sha256').update(bytes).digest('hex');

function protocol(socket) {
  let nextId = 0;
  const pending = new Map();
  socket.addEventListener('close', () => {
    for (const finish of pending.values()) finish({ error: new Error('Chrome connection closed') });
  });
  socket.addEventListener('message', event => {
    const reply = JSON.parse(event.data);
    pending.get(reply.id)?.(reply);
  });
  return (method, params = {}, sessionId) => new Promise((resolve, reject) => {
    const id = ++nextId;
    const timeout = setTimeout(() => finish({ error: new Error(`${method} timed out`) }), 20000);
    function finish({ error, result }) {
      clearTimeout(timeout);
      pending.delete(id);
      if (error) reject(new Error(error.message));
      else resolve(result);
    }
    pending.set(id, finish);
    socket.send(JSON.stringify({ id, method, params, sessionId }));
  });
}

async function waitFor(action, description) {
  const deadline = Date.now() + 30000;
  while (Date.now() < deadline) {
    const result = await action();
    if (result) return result;
    await pause(250);
  }
  throw new Error(`Timed out: ${description}`);
}

async function main() {
  const [html, directory, executable] = process.argv.slice(2);
  if (!html || !directory || !executable) throw new Error('Usage: node tools/test_quiz_exports.cjs candidate.html new-export-directory /path/to/chrome');
  if (typeof WebSocket !== 'function') throw new Error('Export test requires Node.js 22 or newer');
  const candidate = path.resolve(html);
  const downloads = path.resolve(directory);
  const htmlSha256 = hash(await fs.readFile(candidate));
  await fs.mkdir(downloads);
  const profile = await fs.mkdtemp(path.join(os.tmpdir(), 'voc-export-'));
  const chrome = spawn(executable, [
    '--headless', '--no-first-run', '--no-default-browser-check',
    '--remote-debugging-port=0', '--remote-debugging-address=127.0.0.1',
    `--user-data-dir=${profile}`, 'about:blank',
  ], { stdio: ['ignore', 'ignore', 'pipe'], windowsHide: true });
  let diagnostics = '';
  chrome.stderr.setEncoding('utf8').on('data', chunk => { diagnostics = (diagnostics + chunk).slice(-4000); });
  let launchError;
  chrome.once('error', error => { launchError = error; });
  const closed = new Promise(resolve => chrome.once('close', resolve));
  let socket;
  try {
    const endpoint = await waitFor(async () => {
      if (launchError) throw launchError;
      if (chrome.exitCode !== null) throw new Error(`Chrome exited (${chrome.exitCode})`);
      try {
        const [port, address] = (await fs.readFile(path.join(profile, 'DevToolsActivePort'), 'utf8')).split(/\r?\n/);
        if (/^\d+$/.test(port) && address?.startsWith('/devtools/browser/')) return `ws://127.0.0.1:${port}${address}`;
      } catch (error) { if (error.code !== 'ENOENT') throw error; }
      return null;
    }, 'Chrome local debugging endpoint');
    socket = new WebSocket(endpoint);
    await new Promise((resolve, reject) => {
      const timeout = setTimeout(() => reject(new Error('Chrome local WebSocket timed out')), 10000);
      socket.addEventListener('open', () => { clearTimeout(timeout); resolve(); }, { once: true });
      socket.addEventListener('error', () => { clearTimeout(timeout); reject(new Error('Chrome local WebSocket failed')); }, { once: true });
    });
    const send = protocol(socket);
    const { product: engine } = await send('Browser.getVersion');
    await send('Browser.setDownloadBehavior', { behavior: 'allow', downloadPath: downloads });
    const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
    const { sessionId } = await send('Target.attachToTarget', { targetId, flatten: true });
    const page = (method, params) => send(method, params, sessionId);
    const evaluate = async expression => {
      const response = await page('Runtime.evaluate', { expression, returnByValue: true });
      if (response.exceptionDetails) throw new Error(response.result.description);
      return response.result.value;
    };
    const { errorText } = await page('Page.navigate', { url: pathToFileURL(candidate).href });
    if (errorText) throw new Error(errorText);
    await waitFor(() => evaluate('document.readyState === "complete" && document.querySelector("#startBtn:not(:disabled)") !== null'), 'quiz startup');
    await evaluate(`(() => {
      document.querySelector('#studentName').value = 'Export Test';
      document.querySelector('#questionCount').value = '1';
      document.querySelector('#startBtn').click();
      document.querySelector('#submitTop').click();
      document.querySelector('#confirmSubmit').click();
    })()`);
    const artifacts = {};
    const errors = [];
    for (const [kind, selector, filename] of [
      ['pdf', '#downloadPdfBtn', '錯題訂正.pdf'],
      ['zip', '#downloadMistakesBtn', 'review-questions.zip'],
    ]) {
      try {
        const button = `document.querySelector(${JSON.stringify(selector)})`;
        const started = await evaluate(`(() => { if (${button}.disabled) return false; ${button}.click(); return true; })()`);
        if (!started) throw new Error('export button is disabled');
        await waitFor(() => evaluate(`!${button}.dataset.exporting`), `${kind} generation`);
        const data = await waitFor(async () => {
          try { return await fs.readFile(path.join(downloads, filename)); }
          catch (error) { if (error.code !== 'ENOENT') throw error; }
          const status = await evaluate('document.querySelector("#exportStatus").textContent');
          if (status.includes('失敗')) throw new Error(status);
          return null;
        }, filename);
        artifacts[kind] = hash(data);
      } catch (error) {
        errors.push(`${kind.toUpperCase()}: ${error.message}`);
      }
    }
    if (hash(await fs.readFile(candidate)) !== htmlSha256) throw new Error('Candidate HTML changed during the test');
    const report = { htmlSha256, engine, testedAt: new Date().toISOString(), artifacts, errors };
    const reportPath = path.join(downloads, 'export-report.json');
    await fs.writeFile(reportPath, JSON.stringify(report, null, 2), { flag: 'wx' });
    if (errors.length) throw new Error(errors.join('\n'));
    console.log(reportPath);
  } catch (error) {
    if (diagnostics.trim()) console.error(diagnostics.trim());
    throw error;
  } finally {
    socket?.close();
    chrome.kill();
    await closed;
    await fs.rm(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 });
  }
}

main().catch(error => { console.error(error.message); process.exitCode = 1; });
