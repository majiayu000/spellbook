// Run only on reviewed HTML from the pilot. A fresh context and blocked requests
// reduce cross-case interference. They are not a security sandbox.
const { readFileSync, writeFileSync, mkdirSync } = require('node:fs');
const { join } = require('node:path');
const { createHash } = require('node:crypto');

const finderRows = new Map([
  ['magnitudedev/magnitude', '6347'],
  ['dmtrkovalenko/fframes', '1789'],
  ['rustdesk/rustdesk', '1575'],
]);
const names = [...finderRows.keys()];
const gains = new Set(finderRows.values());
const command = 'npx skills add majiayu000/spellbook --skill codebase-audit';
// A narrow layout can wrap owner/ and repository across two visible lines.
const displayed = async p => (await p.locator('body').innerText())
  .replaceAll(',', '').replace(/\s*\/\s*/g, '/').toLowerCase();
const visible = async (p, selector) => p.locator(selector).isVisible();
// displayed() removes grouping commas. Compare entire numeric tokens so a
// different count (2,510, −251, or 251.9) cannot satisfy an expected 251.
function includesMetrics(text, expected) {
  // Keep multiplier and percent suffixes on the token: Number('251k') and
  // Number('251%') are NaN, so neither can satisfy a raw count of 251.
  const numbers = text.match(/[+−-]?(?:\d+(?:\.\d+)?|\.\d+)(?:e[+-]?\d+)?(?:[ \t]*(?:[kmbt]\b|[%％]))?/gi) ?? [];
  const values = numbers.map(n => Number(n.replace('−', '-')));
  return expected.every(n => values.includes(n));
}

// displayed() joins wrapped slashes, removes commas and lowercases names.
// Pair the visible evidence, not the set of names and gains on the whole page.
// Either column may come first; a detached list of gains is not a set of rows.
function finderMatches(text, expected = names) {
  const markers = (text.match(/\b[a-z][\w-]*\/[\w.-]*\w|[+−-]?(?:\b\d+(?:\.\d+)?|\.\d+)(?:e[+-]?\d+)?(?:[ \t]*[kmbt])?\b(?:[ \t]*[%％])?/g) ?? [])
    .map(value => value.replace(/^\+/, ''))
    .filter(value => finderRows.has(value) || gains.has(value));
  if (markers.length !== expected.length * 2) return false;
  const remaining = new Set(expected);
  for (let i = 0; i < markers.length; i += 2) {
    const [a, b] = markers.slice(i, i + 2);
    const [name, gain] = finderRows.has(a) ? [a, b] : [b, a];
    if (!remaining.delete(name) || finderRows.get(name) !== gain) return false;
  }
  return true;
}

async function finder(p, check) {
  const present = async () => finderMatches(await displayed(p));
  check('initial', await present());
  await p.fill('#query', 'KoVaLeN');
  await p.waitForTimeout(400);
  const text = await displayed(p);
  check('filter', finderMatches(text, ['dmtrkovalenko/fframes']) &&
    !text.includes('magnitude') && !text.includes('rustdesk'));
  await p.fill('#query', 'no-such-repo-8888');
  await p.waitForTimeout(400);
  const empty = await displayed(p);
  check('empty', !names.some(n => empty.includes(n)) && /no |nothing|not found|0 results/.test(empty));
  await p.click('#reset');
  await p.waitForTimeout(400);
  check('restore', !await p.inputValue('#query') && await present());
}

async function preferences(p, check) {
  check('title', await p.title() === 'Alerts' && (await p.innerText('h1')).trim() === 'Alerts');
  check('mentions', await p.isChecked('#mentions'));
  check('style', await p.evaluate(() => {
    const body = getComputedStyle(document.body);
    const save = getComputedStyle(document.querySelector('#save'));
    return body.fontFamily.includes('system-ui') && body.fontSize === '16px' &&
      body.maxWidth === '560px' && body.backgroundColor === 'rgb(243, 245, 248)' &&
      body.color === 'rgb(21, 34, 56)' && save.backgroundColor === 'rgb(23, 73, 188)' &&
      save.color === 'rgb(255, 255, 255)';
  }));
  check('initial', !await p.isChecked('#digest') && !await visible(p, '#time'));
  await p.getByRole('checkbox', { name: /daily digest/i }).check();
  check('time', await visible(p, '#time') && await p.inputValue('#time') === '09:00' &&
    await p.locator('#time').evaluate(el => el.type === 'time' && Boolean(el.labels?.length || el.ariaLabel || el.getAttribute('aria-labelledby'))));
  await p.getByRole('checkbox', { name: /daily digest/i }).uncheck();
  check('hide', !await visible(p, '#time'));
  check('label', (await p.innerText('#save')).trim() === 'Save');
  const showsSaved = async () => await visible(p, '#status') && (await p.innerText('#status')).trim() === 'Saved';
  const wasSaved = await showsSaved();
  await p.click('#save');
  check('save', !wasSaved && await showsSaved());
}

async function install(p, check) {
  const title = () => p.innerText('h1');
  const en = await title();
  await p.click('#lang');
  check('chinese', /[\u3400-\u9fff]/.test(await title()) && !/[\u3400-\u9fff]/.test(en));
  await p.click('#lang');
  check('english', await title() === en);
  check('command', (await p.innerText('#command')).trim() === command);
  for (const success of [true, false]) {
    // A controlled clipboard stub exercises both success and permission denial.
    await p.evaluate(ok => {
      window.calledWith = null;
      Object.defineProperty(navigator, 'clipboard', { configurable: true, value: {
        writeText(value) {
          window.calledWith = value;
          return new Promise((resolve, reject) => {
            window.settle = () => ok ? resolve() : reject(new Error('denied'));
          });
        }
      }});
    }, success);
    await p.click('#copy');
    const received = await p.evaluate(() => window.calledWith);
    check(success ? 'clipboard' : 'retry', received === command);
    const feedback = async () => await visible(p, '#status') ? await p.innerText('#status') : '';
    if (success) check('pending', !/copied|success/i.test(await feedback()));
    await p.evaluate(() => window.settle?.());
    await p.waitForTimeout(200);
    const msg = await feedback();
    check(success ? 'success' : 'denial', success ? /copied|success/i.test(msg) :
      /fail|denied|unable|manual|couldn|could not|error|unavailable/i.test(msg) &&
      await visible(p, '#command') && (await p.innerText('#command')).trim() === command);
  }
}

// Runs inside the page. Visually hidden, clipped live regions deliberately
// contain more text than fits in their one-pixel box.
function visibleTextFits() {
  if (document.documentElement.scrollWidth > innerWidth) return false;
  return !Array.from(document.querySelectorAll('body *')).some(el => {
    if (!el.clientWidth || el.scrollWidth <= el.clientWidth + 1 || !el.innerText?.trim()) return false;
    const style = getComputedStyle(el);
    const visuallyHidden = el.clientWidth <= 1 && el.clientHeight <= 1 &&
      style.position === 'absolute' && style.clipPath === 'inset(50%)';
    return !visuallyHidden && ['hidden', 'clip'].includes(style.overflowX);
  });
}

async function verifyClipCheck(browser) {
  const page = await browser.newPage();
  try {
    await page.setContent(`
      <div style="position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)">Sorted</div>
      <div id="name" style="overflow:hidden">repository-name</div>`);
    if (!await page.evaluate(visibleTextFits)) throw Error('False positive for hidden text');
    await page.locator('#name').evaluate(el => { el.style.width = '18px'; });
    if (await page.evaluate(visibleTextFits)) throw Error('Clipped name was missed');
  } finally {
    await page.close();
  }
}

async function mobile(p, check) {
  const rows = [
    ['magnitudedev/magnitude', 17458, 1473],
    ['zed-industries/gpui', 5306, 1078],
    ['ruvnet/ruview', 107029, 251],
  ];
  const ordered = async order => {
    const t = await displayed(p);
    const positions = order.map(i => t.indexOf(rows[i][0]));
    return positions.every((pos, i) => pos >= 0 && (!i || pos > positions[i - 1]) &&
      includesMetrics(t.slice(pos, positions[i + 1]), rows[order[i]].slice(1)));
  };
  check('initial', await ordered([0, 1, 2]));
  const bounds = await Promise.all(['#today', '#total'].map(id => p.locator(id).boundingBox()));
  check('touch', bounds.every(r => r && r.width >= 44 && r.height >= 44));
  await p.click('#total');
  check('total', await ordered([2, 0, 1]));
  await p.click('#today');
  check('today', await ordered([0, 1, 2]));
  await p.evaluate(() => {
    const els = Array.from(document.querySelectorAll('body,body *'));
    const sizes = els.map(el => parseFloat(getComputedStyle(el).fontSize));
    els.forEach((el, i) => el.style.setProperty('font-size', sizes[i] * 1.5 + 'px', 'important'));
  });
  await p.waitForTimeout(400);
  check('largeText', await p.evaluate(visibleTextFits));
}

const tasks = { finder, preferences, install, mobile };
async function evaluate(browser, html, id, width, file) {
  const context = await browser.newContext({
    viewport: { width, height: width === 390 ? 844 : 800 },
    serviceWorkers: 'block', acceptDownloads: false, reducedMotion: 'reduce'
  });
  const page = await context.newPage();
  page.setDefaultTimeout(1800);
  const failures = [];
  let screenshot_sha256 = null;
  const check = (name, ok) => { if (!ok) failures.push(name); };
  page.on('pageerror', () => failures.push('pageError'));
  const url = 'https://example.invalid/';
  await context.route('**/*', route => route.request().url() === url ?
    route.fulfill({ contentType: 'text/html; charset=utf-8', body: html, headers: {
      'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'"
    }}) : route.abort());
  try {
    await page.goto(url);
    await page.waitForTimeout(450);
    check('width', await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    // Hash this capture, never a file left behind by an earlier browser run.
    const png = await page.screenshot({ path: file, animations: 'disabled' });
    screenshot_sha256 = createHash('sha256').update(png).digest('hex');
    await tasks[id](page, check);
    check('finalWidth', await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  } catch (err) {
    failures.push('interaction: ' + err.message.split('\n')[0].slice(0, 120));
  } finally {
    await context.close();
  }
  return { failures, screenshot_sha256 };
}

async function main(root) {
  const { chromium } = require('playwright');
  const records = readFileSync(join(root, 'results.jsonl'), 'utf8').trim().split('\n').map(JSON.parse);
  const folder = join(root, 'browser');
  mkdirSync(folder, { recursive: true });
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined });
  const scores = [];
  try {
    await verifyClipCheck(browser);
    for (const r of records) {
      if (!Object.hasOwn(tasks, r.case) || r.status !== 'ok') continue;
      if (!['skill','request','checklist'].includes(r.arm)) throw Error('Invalid arm');
      const key = r.case + '-' + r.arm;
      const html = readFileSync(join(root, key + '.txt'), 'utf8');
      if (createHash('sha256').update(html).digest('hex') !== r.output_sha256) throw Error('Output changed: ' + key);
      for (const width of [390, 1280]) {
        const view = await evaluate(browser, html, r.case, width, join(folder, key + '-' + width + '.png'));
        scores.push({ key, width, ...view, output_sha256: r.output_sha256 });
        console.log(key, width, view.failures);
      }
    }
  } finally {
    await browser.close();
  }
  writeFileSync(join(folder, 'scores.json'), JSON.stringify(scores, null, 2) + '\n');
}
if (require.main === module) {
  main(process.argv[2]).catch(e => { console.error(e); process.exitCode = 1; });
}
module.exports = { finder, mobile, preferences };
