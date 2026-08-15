#!/usr/bin/env node
/* End-to-end smoke test: serves the engine + fixture course statically
 * (the same "dumb file server" mode a student can fall back to) and drives
 * a real Chromium through the whole learning flow:
 *
 *   islands home → m00 (exposition + questions + checkpoint) → unlock →
 *   m01 (paper, hunt, match, order, sayIt, checkpoint) → unlock →
 *   m02 (real Pyodide run + boss) → persistence → dashboard → FSRS review.
 *
 * Gate: every step's assertion, plus ZERO console errors (the api/courses
 * probe 404 is the single allowed message — static mode 404s it by design).
 *
 * Uses playwright-core with the system Chromium — nothing is downloaded.
 */
import http from 'node:http';
import { readFile } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..');
const ENGINE = path.join(ROOT, 'engine');
const CONTENT = path.join(ROOT, 'tests/fixtures/course_ok/content');
const CHROMIUM = process.env.CHROMIUM_BIN
  || ['/usr/bin/chromium', '/usr/bin/chromium-browser', '/usr/bin/google-chrome-stable']
    .find((p) => existsSync(p));

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
  '.wasm': 'application/wasm',
  '.zip': 'application/zip',
  '.pdf': 'application/pdf',
  '.woff2': 'font/woff2',
  '.woff': 'font/woff',
  '.ttf': 'font/ttf',
};

function startServer() {
  const server = http.createServer(async (req, res) => {
    try {
      const url = decodeURIComponent(new URL(req.url, 'http://x').pathname);
      let file;
      if (url.startsWith('/content/')) {
        file = path.join(CONTENT, url.slice('/content/'.length));
        if (!file.startsWith(CONTENT)) throw new Error('traversal');
      } else {
        file = path.join(ENGINE, url === '/' ? 'index.html' : url.slice(1));
        if (!file.startsWith(ENGINE)) throw new Error('traversal');
      }
      const body = await readFile(file);
      res.writeHead(200, { 'Content-Type': MIME[path.extname(file)] || 'application/octet-stream' });
      res.end(body);
    } catch {
      res.writeHead(404);
      res.end('not found');
    }
  });
  return new Promise((resolve) => {
    server.listen(0, '127.0.0.1', () => resolve(server));
  });
}

/* ---------- tiny assertion helpers ---------- */

let steps = 0;
function ok(cond, label) {
  if (!cond) throw new Error(`ASSERT: ${label}`);
  steps += 1;
  console.log(`  ✓ ${label}`);
}

async function main() {
  if (!CHROMIUM) throw new Error('Chromium yok — CHROMIUM_BIN ver ya da pacman -S chromium');
  const server = await startServer();
  const base = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch({ executablePath: CHROMIUM });
  const page = await browser.newPage();

  /* Console gate: collect errors, allow only the static-mode api probe 404. */
  const errors = [];
  page.on('console', (msg) => {
    if (msg.type() !== 'error') return;
    if ((msg.location().url || '').includes('api/courses')) return;
    errors.push(`console: ${msg.text()} @ ${msg.location().url}`);
  });
  page.on('pageerror', (err) => errors.push(`pageerror: ${err.message}`));

  try {
    /* ---------- home: islands, keyboard-only entry ---------- */
    console.log('— home');
    await page.goto(base + '/');
    await page.waitForSelector('#islands .island');
    ok((await page.locator('.island').count()) === 1, 'statik modda tek ada');
    ok((await page.locator('.island .it').innerText()) === 'Test Adası', 'ada başlığı manifestten');
    for (let i = 0; i < 10; i += 1) {
      await page.keyboard.press('Tab');
      if (await page.evaluate(() => document.activeElement?.classList.contains('island'))) break;
    }
    ok(await page.evaluate(() => document.activeElement?.classList.contains('island')), 'ada klavyeyle odaklanır');
    await page.keyboard.press('Enter');
    await page.waitForSelector('#view .mhead h2');
    ok(page.url().endsWith('#/c/fixture'), 'Enter kursa sokar');

    /* ---------- m00: all exposition types render ---------- */
    console.log('— m00');
    ok((await page.locator('#view > .blk').count()) >= 13, 'm00 blok sayısı');
    for (const [sel, label] of [
      ['h3.sub', 'başlık'], ['.callout.why', 'callout(why)'], ['.callout.say', 'callout(say)'],
      ['.formula .katex', 'formül KaTeX ile render'], ['table.tbl td', 'tablo'],
      ['.steps .step', 'adımlar'], ['figure img', 'görsel'], ['.fc', 'flashcard'], ['.cp', 'checkpoint'],
    ]) ok((await page.locator(sel).count()) > 0, `render: ${label}`);
    ok((await page.locator('#view .katex').count()) >= 2, 'inline TeX de render oldu');

    /* graded blocks: quiz(1 doğru), multi(0+2), fill('0,75' varyantı) */
    const q = page.locator('#view > .blk .q');
    await q.nth(0).locator('.opt').nth(1).click();
    ok((await q.nth(0).locator('.verdict.y').count()) === 1, 'quiz doğru cevap');
    await q.nth(1).locator('.opt').nth(0).click();
    await q.nth(1).locator('.opt').nth(2).click();
    await q.nth(1).getByText('Cevabı ver').click();
    ok((await q.nth(1).locator('.verdict.y').count()) === 1, 'multi doğru cevap');
    await q.nth(2).locator('input.txt').fill('0,75');
    await page.keyboard.press('Enter');
    ok((await q.nth(2).locator('.verdict.y').count()) === 1, 'fill virgüllü varyantı kabul etti');

    /* checkpoint: 3/3 doğru → geç → unlock modalı */
    const cpq = page.locator('.cp .cpq');
    await cpq.nth(0).locator('.opt').nth(0).click();
    await cpq.nth(1).locator('.opt').nth(0).click();
    await cpq.nth(2).locator('input.txt').fill('tau');
    await cpq.nth(2).locator('input.txt').press('Enter');
    await page.locator('.cp .qfoot').getByText('Sonucu gör').click();
    ok((await page.locator('.cpres.y').count()) === 1, 'checkpoint %100 geçti');
    await page.waitForSelector('#unlockfx', { state: 'visible' });
    ok(true, 'unlock modalı açıldı');
    await page.locator('#ufxGo').click();
    await page.waitForSelector('.paper');
    ok(page.url().endsWith('#/c/fixture/m/m01'), 'modal m01\'e götürdü');

    /* ---------- m01: paper, hunt, match, order, sayIt ---------- */
    console.log('— m01');
    ok((await page.locator('.paper').first().locator('.hs').count()) === 2, 'çözülen 2 hotspot çizildi');
    ok((await page.getByText('Bu sayfada ayrıca').count()) === 1, 'box\'sız hotspot yine anlatıldı');
    await page.locator('.paper').first().locator('.hs').first().click();
    ok((await page.locator('.hsexp').count()) === 1, 'hotspot tıkla → açıklama');

    /* hunt: click the real resolved target box centre */
    const target = [0.09412, 0.1276, 0.18704, 0.01795]; /* m01.json _target */
    const img = page.locator('.paper.hunt .pagebox img');
    await img.scrollIntoViewIfNeeded();
    const box = await img.boundingBox();
    await img.click({
      position: {
        x: box.width * (target[0] + target[2] / 2),
        y: box.height * (target[1] + target[3] / 2),
      },
    });
    ok((await page.locator('.huntmsg.verdict.y').count()) === 1, 'vurgu avı: doğru yere tıklama');

    /* match: for each left pill, try right pills until it matches */
    const left = page.locator('.pairs .col').nth(0).locator('.pill');
    const right = page.locator('.pairs .col').nth(1).locator('.pill');
    for (let i = 0; i < 3; i += 1) {
      await left.nth(i).click();
      for (let j = 0; j < 3; j += 1) {
        if (await right.nth(j).evaluate((el) => el.classList.contains('matched'))) continue;
        await right.nth(j).click();
        if (await left.nth(i).evaluate((el) => el.classList.contains('matched'))) break;
      }
    }
    ok((await page.getByText('Hepsi eşleşti').count()) === 1, 'eşleştirme tamamlandı');

    /* order: selection-sort the shuffled rows with the ↑ buttons */
    const wanted = await page.evaluate(async () => {
      const mod = await (await fetch('content/m01.json')).json();
      return mod.blocks.find((b) => b.type === 'order').items;
    });
    for (let guard = 0; guard < 20; guard += 1) {
      const texts = await page.locator('.order .otxt').allInnerTexts();
      const bad = texts.findIndex((t, i) => t !== wanted[i]);
      if (bad === -1) break;
      const from = texts.indexOf(wanted[bad], bad);
      await page.locator('.order .oitem').nth(from).locator('button', { hasText: '↑' }).click();
    }
    await page.locator('.blk', { has: page.locator('.order') }).getByText('Kontrol et').click();
    ok((await page.locator('.blk', { has: page.locator('.order') }).locator('.verdict.y').count()) === 1,
      'sıralama doğru dizildi');

    /* sayIt: 2 keyword yeter */
    await page.locator('.sayit textarea').fill('the classifier compares the score to a threshold');
    await page.locator('.sayit').getByText('Kontrol et').click();
    ok((await page.locator('.sayit .verdict.y').count()) === 1, 'sayIt keyword puanı geçti');
    ok((await page.locator('.sayit .kw.hit').count()) >= 2, 'isabet eden keywordler işaretli');

    /* checkpoint → m02 */
    const cp1 = page.locator('.cp .cpq');
    await cp1.nth(0).locator('.opt').nth(1).click();
    await cp1.nth(1).locator('.opt').nth(0).click();
    await cp1.nth(1).locator('.opt').nth(2).click();
    await cp1.nth(1).getByText('Cevabı ver').click();
    await page.locator('.cp .qfoot').getByText('Sonucu gör').click();
    await page.waitForSelector('#unlockfx', { state: 'visible' });
    await page.locator('#ufxGo').click();
    await page.waitForSelector('.code');
    ok(page.url().endsWith('#/c/fixture/m/m02'), 'm02 açıldı');

    /* ---------- m02: real Pyodide + boss ---------- */
    console.log('— m02 (pyodide yükleniyor...)');
    const code0 = page.locator('.code').nth(0);
    await code0.getByText('Python hazır ▶').waitFor({ timeout: 120_000 });
    ok(true, 'pyodide vendor\'dan yüklendi');
    await code0.getByText('Çözümü göster').click();
    await code0.getByText('✓ Kontrol et').click();
    ok((await code0.locator('.checkline.y').count()) >= 3, 'regex checkler çözümde geçti');
    await code0.getByText('▶ Çalıştır').click();
    await code0.locator('pre.out:not(.flat)').getByText('reject_rate = 0.38').waitFor({ timeout: 60_000 });
    ok(true, 'gerçek çıktı expectedOutput ile aynı');

    const universal = 'puan kabul ret verim hata takas eşik böl oran';
    await page.locator('.bosscard textarea').fill(universal);
    await page.getByText('Cevabı gönder').click();
    ok((await page.locator('.boss .verdict.y').count()) === 1, 'boss sorusu keywordle geçti');
    ok((await page.locator('.boss .bossmodel').count()) === 1, 'model cevap ancak cevaptan sonra göründü');

    /* ---------- persistence + dashboard + review ---------- */
    console.log('— kalıcılık / panel / tekrar');
    await page.goto(base + '/#/');
    await page.reload();
    await page.waitForSelector('.island');
    const xpText = await page.locator('.istats .xp').innerText();
    ok(/^[1-9]\d* XP/.test(xpText), `reload sonrası XP durdu (${xpText})`);
    ok((await page.locator('.island .ipct').innerText()).startsWith('2/3'), 'geçilen modüller kalıcı');

    await page.goto(base + '/#/dashboard');
    await page.waitForSelector('#dash');
    ok((await page.locator('#dash .dcard').count()) >= 3, 'panel stat kartları');
    ok((await page.locator('#dash .dmod').count()) === 3, 'panel modül barları');
    ok((await page.locator('#dash .cdv').count()) === 0, 'deadline yok → geri sayım uydurulmadı');

    await page.goto(base + '/#/review');
    await page.waitForSelector('.fc.tall');
    ok((await page.getByText('2 kart vadesi gelmiş').count()) === 1, 'iki flashcard vadede');
    for (let i = 0; i < 2; i += 1) {
      await page.locator('.fc.tall').click();
      await page.locator('.review-grade .g-good').click();
    }
    await page.waitForSelector('.review-empty');
    ok((await page.getByText('2 kart tekrar edildi').count()) === 1, 'deste bitti sayacı doğru');
    const mirrored = await page.evaluate(() =>
      Object.keys(JSON.parse(localStorage.getItem('ders-engine-v1:fsrs') || '{}')).length);
    ok(mirrored === 2, 'FSRS localStorage aynası 2 kart');

    /* ---------- console gate ---------- */
    if (errors.length) {
      console.error('\nKonsol hataları:');
      errors.forEach((e) => console.error('  ' + e));
      throw new Error(`${errors.length} console error`);
    }
    ok(true, 'sıfır console error (api probe 404 hariç)');

    console.log(`\nE2E PASS — ${steps} adım`);
  } finally {
    await browser.close();
    server.close();
  }
}

main().catch((err) => {
  console.error('\nE2E FAIL:', err.message);
  process.exitCode = 1;
});
