// Runs the actual quiz functions in Node with small DOM doubles.
// This checks control/data flow, not browser layout, scrolling, downloads or native sharing.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const { webcrypto } = require('node:crypto');
const path = require('node:path');
const html = fs.readFileSync(path.join(__dirname, '../output/v4.3/Ivy_U25_164_A2_Context_v2.2.html'), 'utf8');
const payload = JSON.parse(html.match(/<script id="quizData" type="application\/json">([\s\S]*?)<\/script>/)[1]);
const scripts = [...html.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)].filter(m => !m[1].includes('application/json'));
const runtime = scripts.map(m => m[2]).join('\n').replace('const ready = Promise.resolve().then(initialize);', '');
let passed = 0;

function fixture(storage = new Map()) {
  const nodes = new Map(), calls = [];
  class Element {
    constructor(tag = 'div') {
      this.tagName = tag; this.dataset = {}; this.children = []; this.attributes = {};
      this.textContent = ''; this.value = ''; this.hidden = false; this.open = false; this.disabled = false;
      this.listeners = {}; this._html = ''; this._classes = new Set();
      this.classList = {
        add: x => this._classes.add(x), remove: x => this._classes.delete(x), contains: x => this._classes.has(x),
        toggle: (x, force) => { const set = force ?? !this._classes.has(x); set ? this._classes.add(x) : this._classes.delete(x); return set; }
      };
    }
    set id(value) { this._id = value; nodes.set('#' + value, this); }
    get id() { return this._id; }
    set innerHTML(value) {
      this._html = value; this.children = [];
      for (const m of value.matchAll(/<button[^>]*data-option="(\d)"[^>]*>/g)) {
        const child = new Element('button'); child.dataset.option = m[1]; this.children.push(child);
        nodes.set(`#options [data-option="${m[1]}"]`, child);
      }
      for (const m of value.matchAll(/<a [^>]*data-review-id="([^"]+)" data-review-kind="([^"]+)"/g)) {
        const child = new Element('a'); child.dataset.reviewId = m[1]; child.dataset.reviewKind = m[2]; this.children.push(child);
      }
    }
    get innerHTML() { return this._html; }
    get childElementCount() { return this.children.length; }
    setAttribute(name, value) { this.attributes[name] = value; }
    removeAttribute(name) { delete this.attributes[name]; }
    append(...values) { this.children.push(...values); }
    before() {}
    replaceChildren(...values) { this.children = values; this._html = ''; }
    querySelector(selector) { return this._sub ??= new Element(); }
    querySelectorAll(selector) { return this.children.filter(x => selector === 'button' ? x.tagName === 'button' : selector === 'a' ? x.tagName === 'a' : true); }
    focus(options) { calls.push({type:'focus', id:this.id, option:this.dataset.option, options}); }
    scrollIntoView(options) { calls.push({type:'scrollIntoView', id:this.id, options}); }
    addEventListener(name, handler) { this.listeners[name] = handler; }
    cloneNode() { return new Element(); }
    showModal() { this.open = true; }
    close() { this.open = false; }
  }
  for (const m of html.matchAll(/\bid="([^"]+)"/g)) { const node = new Element(); node.id = m[1]; }
  nodes.get('#timer').parentElement = new Element();
  const document = {
    title:'',
    querySelector(selector) {
      if (selector === 'dialog[open]') return [...nodes.values()].find(n => n.open && n.id === 'submitDialog') || null;
      if (!nodes.has(selector)) nodes.set(selector, new Element());
      return nodes.get(selector);
    },
    querySelectorAll(selector) {
      if (selector === 'dialog[open]') return [...nodes.values()].filter(n => n.open && n.id === 'submitDialog');
      if (selector === '#mistakeList .mistake-card') return nodes.get('#mistakeList').children;
      return [];
    },
    createElement: tag => new Element(tag), createTextNode: text => ({textContent:text}), addEventListener() {}
  };
  const window = {scrollX:0, scrollY:320, addEventListener(){}, scrollTo(position) {
    this.scrollX = position.left; this.scrollY = position.top; calls.push({type:'scrollTo', position});
  }};
  const context = vm.createContext({document, window, console, crypto:webcrypto, TextEncoder,
    URL, navigator:{}, location:{protocol:'file:',href:'file:///test.html'},
    matchMedia: () => ({matches:false}), setTimeout: () => 1, clearTimeout(){}, setInterval: () => 1, clearInterval(){},
    localStorage:{getItem:k => storage.get(k) ?? null, setItem:(k,v) => storage.set(k,v), removeItem:k => storage.delete(k)},
    payload: structuredClone(payload), calls, Date});
  vm.runInContext(runtime, context);
  vm.runInContext(`examConfig = payload.examConfig; questionPool = payload.questionPool; hintClues = payload.hintClues; bankIdentity = 'test'; storageKey = 'test';`, context);
  return {context, nodes, calls, window, run: code => vm.runInContext(code, context)};
}

function test(name, fn) { fn(); console.log('PASS', name); passed++; }
function configure(f, practice = true, count = 3) {
  f.run(`questions = questionPool.slice(0, ${count}).map(q => materializeQuestion(q, [3,1,0,2]));
    state = {schemaVersion:3, bankIdentity, attemptId:'test', current:0, answers:{}, flags:{},
      optionOrders:Object.fromEntries(questions.map(q => [q.id, [3,1,0,2]])), questionIds:questions.map(q=>q.id),
      practice:${practice}, untimed:true, timeLimit:10, studentName:'Test Student', startedAt:Date.now()-2000,
      deadlineAt:null, seconds:0, status:'active'};`);
}

test('student pool accepts all 164 questions and rejects a corrupted completed sentence', () => {
  const f = fixture(); f.run('validateQuestionPool(questionPool)');
  assert.throws(() => f.run(`questionPool[0].sentence = 'bad'; validateQuestionPool(questionPool)`));
});
test('all option permutations preserve the correct answer and matching explanations', () => {
  const f = fixture();
  f.run(`for (const q of questionPool) for (const order of [[3,1,0,2],[2,0,3,1],[1,3,2,0]]) {
    const shuffled = materializeQuestion(q, order);
    if (shuffled.options[shuffled.answer] !== q.options[q.answer]) throw Error('answer mismatch');
    if (shuffled.notes.some((n,i) => n !== q.notes[order[i]])) throw Error('note mismatch');
  }`);
});
test('instant answers preserve selected focus and request the same viewport position', () => {
  const f = fixture(); configure(f);
  f.run(`var originalRender = render; render = () => { originalRender(); window.scrollY = 999; }; chooseAnswer(1);`);
  assert.equal(f.run('state.answers[questions[0].id]'), 1);
  assert.equal(f.window.scrollY, 320);
  const focus = f.calls.find(x => x.type === 'focus');
  assert.equal(focus.option, '1'); assert.equal(focus.options.preventScroll, true);
  assert(!f.calls.some(x => x.type === 'focus' && x.id === 'explanation'));
  assert.equal(f.nodes.get('#explanation').classList.contains('hidden'), false);
  const count = f.calls.length; f.run('chooseAnswer(2)');
  assert.equal(f.calls.length, count); assert.equal(f.run('state.answers[questions[0].id]'), 1);
});
test('complete mode permits correction without exposing the explanation', () => {
  const f = fixture(); configure(f, false); f.run('chooseAnswer(1); chooseAnswer(2)');
  assert.equal(f.run('state.answers[questions[0].id]'), 2);
  assert.equal(f.nodes.get('#explanation').classList.contains('hidden'), true);
});
test('results retain shuffled choices; complete paper is lazy and includes correct, wrong and unanswered', () => {
  const f = fixture(); configure(f);
  f.run(`state.answers[questions[0].id] = questions[0].answer;
    state.answers[questions[1].id] = (questions[1].answer+1)%4;
    state.status='submitted'; state.submittedAt=Date.now(); state.reason='manual'; showResults();`);
  assert.equal(f.nodes.get('#mistakeList').children.length, 2);
  assert.equal(f.nodes.get('#fullQuestionList').children.length, 0);
  assert.equal(f.nodes.get('#completePaper').open, false);
  f.run('renderCompletePaper()');
  const cards = f.nodes.get('#fullQuestionList').children;
  assert.equal(cards.length, 3);
  assert.deepEqual(cards.map(c => c.dataset.kind), ['correct','wrong','unanswered']);
  assert.equal(new Set(cards.map(c=>c.id)).size, 3);
  for (let i=0;i<3;i++) {
    assert.equal(cards[i].id, 'full-' + (i+1));
    for (const option of f.run(`questions[${i}].options`)) assert(cards[i].innerHTML.includes(option));
    assert.equal(cards[i]._sub.children.length, 5);
  }
  f.run('renderCompletePaper()'); assert.equal(f.nodes.get('#fullQuestionList').children.length, 3);
  assert.equal(f.run('JSON.stringify(resultSnapshot.questions) === JSON.stringify(questions)'), true);
});
test('a correct-answer summary link opens the complete paper and targets its question', () => {
  const f = fixture(); configure(f, false, 1);
  f.run(`state.answers[questions[0].id]=questions[0].answer; state.status='submitted'; state.submittedAt=Date.now(); showResults()`);
  const link = f.nodes.get('#reviewList').children[0];
  assert.equal(link.dataset.reviewKind, 'full'); link.onclick({preventDefault(){}});
  assert.equal(f.nodes.get('#completePaper').open, true);
  assert(f.calls.some(x => x.type === 'scrollIntoView' && x.id === 'full-1'));
});
test('all-correct results still have a complete paper and no review export entries', () => {
  const f = fixture(); configure(f, false);
  f.run(`for(const q of questions) state.answers[q.id]=q.answer;
    state.status='submitted'; state.submittedAt=Date.now(); showResults(); renderCompletePaper();`);
  assert.equal(f.nodes.get('#downloadMistakesBtn').disabled, true);
  assert.equal(f.nodes.get('#fullQuestionList').children.length, 3);
  assert.equal(f.run('getReviewExportEntries(resultSnapshot).length'), 0);
});
test('flagged correct answers remain in review exports', () => {
  const f = fixture(); configure(f, false, 1);
  f.run(`state.answers[questions[0].id]=questions[0].answer; state.flags[questions[0].id]=true;
    state.status='submitted'; state.submittedAt=Date.now(); showResults()`);
  assert.equal(f.nodes.get('#mistakeList').children.length, 1);
  assert.equal(f.run('getReviewExportEntries(resultSnapshot).length'), 1);
});
test('saved attempts validate and preserve their option order when resumed', () => {
  const f = fixture(); configure(f, false); f.run('chooseAnswer(1)');
  assert.equal(f.run('validAttempt(JSON.parse(localStorage.getItem(storageKey)))'), true);
  const before = f.run('JSON.stringify(questions)'); f.run('start(false)');
  assert.equal(f.run('JSON.stringify(questions)'), before);
});
test('expired countdown auto-submits and leaves all attempted questions in complete paper', () => {
  const f = fixture(); configure(f, false);
  f.run(`state.untimed=false; state.startedAt=Date.now()-61000; state.timeLimit=1;
    state.deadlineAt=state.startedAt+60000; updateTimer(); renderCompletePaper();`);
  assert.equal(f.run('state.status'), 'submitted'); assert.equal(f.run('state.reason'), 'timeout');
  assert.equal(f.nodes.get('#fullQuestionList').children.length, 3);
});
test('student pages omit quiz download and sharing while retaining review exports', () => {
  assert.doesNotMatch(html, /data-(?:download|share)-quiz|id="shareDialog"|下載測驗 HTML|分享測驗/);
  assert.match(html, /id="downloadMistakesBtn"/);
  assert.match(html, /id="downloadPdfBtn"/);
});
test('hints use literal stem excerpts, respect quota, and never reuse explanations', () => {
  const f = fixture();
  configure(f, false, 6);
  f.run('goTo(4); useContextHint()');
  assert.equal(f.run('uiPrefs.hintQuota'), 0);
  assert.equal(f.run('state.hintsUsed'), undefined);
  f.run('state.hintQuota = 1; useContextHint(); useContextHint()');
  assert.match(f.nodes.get('#questionText').innerHTML, /<mark class="clue-highlight">close its front<\/mark>/);
  assert.doesNotMatch(f.nodes.get('#questionText').innerHTML, /button \(up\)/);
  assert.doesNotMatch(f.nodes.get('#hintCalloutText').textContent, /鈕扣|button/);
  f.run('goTo(5); useContextHint()');
  assert.equal(f.run('Object.keys(state.hintsUsed).length'), 1);
  f.run('state.hintQuota = -1; hintClues[questions[5].id] = "invented clue"; useContextHint()');
  assert.equal(f.run('Object.keys(state.hintsUsed).length'), 1);
});
test('retry and original results survive reload separately and allow return', () => {
  const storage = new Map();
  const f = fixture(storage);
  configure(f, false, 3);
  f.run('chooseAnswer(questions[0].answer); submit()');
  const original = storage.get('test');
  f.nodes.get('#retryMistakesBtn').onclick();
  f.run('chooseAnswer(questions[0].answer)');
  const retry = JSON.parse(storage.get('test:retry'));
  assert.equal(retry.retryOf, JSON.parse(original).attemptId);
  assert.equal(storage.get('test'), original);
  f.run('returnToOriginalResult()');
  assert.equal(f.run('resultSnapshot.correct'), 1);

  const reload = fixture(storage);
  reload.run('state = JSON.parse(localStorage.getItem(storageKey)); start(false)');
  assert.equal(reload.nodes.get('#retryMistakesBtn').textContent, '繼續錯題再戰');
  reload.nodes.get('#retryMistakesBtn').onclick();
  assert.equal(reload.run('state.attemptId'), retry.attemptId);
  assert.equal(reload.run('Object.keys(state.answers).length'), 1);
  reload.run('submit(); returnToOriginalResult()');
  assert.equal(JSON.parse(storage.get('test:retry')).status, 'submitted');
  assert.equal(storage.get('test'), original);
  assert.equal(reload.run('resultSnapshot.correct'), 1);
});
test('Enter preserves native button activation and still advances from question text', () => {
  const f = fixture();
  configure(f, false, 3);
  const handle = f.run('handleQuizKeydown');
  const press = (key, interactive) => {
    let prevented = false;
    handle({key, target:{closest: selector => interactive && selector.includes('button') ? {} : null},
      preventDefault: () => { prevented = true; }});
    return prevented;
  };
  assert.equal(press('Enter', true), false);
  assert.equal(f.run('state.current'), 0);
  assert.equal(press('Enter', false), true);
  assert.equal(f.run('state.current'), 1);
  assert.equal(press('ArrowRight', true), true);
  assert.equal(f.run('state.current'), 2);
});
fs.writeFileSync(path.join(__dirname, '../output/v4.3/runtime-test-report.json'), JSON.stringify({passed, failed:0,
  environment:'Node VM with DOM doubles', browserVerified:false,
  notTested:['actual viewport position','mobile layout','PDF/ZIP browser exports']}, null, 2));
console.log(`${passed} runtime logic tests passed (not browser tests).`);
