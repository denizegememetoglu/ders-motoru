/* Paper blocks: annotated page viewer (paperPage) and the click-to-find
 * game (hotspotHunt). Hotspot boxes are 0–1 normalised [x, y, w, h]
 * rectangles resolved at build time by pipeline/resolve.
 */
import { $$, elText, elHtml } from '../dom.js';
import { tex } from '../katex.js';
import { glossify } from '../glossary.js';
import { XP, HUNT_TRIES } from '../config.js';
import { pageImg } from './helpers.js';

function placeBox(node, box) {
  const [x, y, w, h] = box;
  node.style.left = `${x * 100}%`;
  node.style.top = `${y * 100}%`;
  node.style.width = `${w * 100}%`;
  node.style.height = `${h * 100}%`;
}

export function paperPage(block, ctx) {
  const { session, key } = ctx;
  const S = session.state.s;
  const wrap = elText('div', 'blk');
  const paper = elText('div', 'paper');
  const spots = (block.hotspots || []).filter((h) => h.box);

  const head = elText('div', 'paperhd');
  const title = elText('div', 'pt');
  title.appendChild(elText('b', '', block.paper));
  title.appendChild(document.createTextNode(` · sayfa ${block.page}${block.intro ? ' · ' + block.intro : ''}`));
  head.appendChild(title);
  const row = elText('div', 'row');
  row.appendChild(elText('span', 'muted small-note', `${spots.length} işaretli yer, tıkla`));
  const pdf = elText('a', 'muted small-note', 'PDF’i aç ↗');
  pdf.href = `${session.base}papers/${encodeURIComponent(block.paper)}.pdf#page=${block.page}`;
  pdf.target = '_blank';
  row.appendChild(pdf);
  head.appendChild(row);
  paper.appendChild(head);

  const pagebox = elText('div', 'pagebox');
  pagebox.appendChild(pageImg(ctx, block.paper, block.page, `${block.paper} s.${block.page}`));

  const body = elText('div', 'paperbody');
  const exp = elText('div', 'hsnone', spots.length
    ? 'Sarı kutulardan birine tıkla, orada ne yazdığını açayım.'
    : 'Bu sayfada işaretli yer yok.');
  body.appendChild(exp);

  spots.forEach((spot, i) => {
    const box = elText('div', 'hs');
    placeBox(box, spot.box);
    box.appendChild(elText('div', 'pin', String(i + 1)));
    box.title = spot.label || '';
    const seenKey = `${key}:${spot.id || i}`;
    if (S.seen[seenKey]) box.classList.add('seen');
    box.onclick = (ev) => {
      ev.stopPropagation();
      $$('.hs', pagebox).forEach((o) => o.classList.remove('act'));
      box.classList.add('act', 'seen');
      S.seen[seenKey] = 1;
      session.state.save();
      exp.className = 'hsexp';
      exp.innerHTML = '';
      exp.appendChild(elText('div', 'hl', `${i + 1}. ${spot.label || ''}`));
      /* hotspot `explain` is a documented HTML field */
      exp.appendChild(elHtml('div', '', spot.explain || ''));
      tex(exp);
      glossify(exp, session.glossary);
    };
    pagebox.appendChild(box);
  });

  paper.appendChild(pagebox);
  paper.appendChild(body);
  wrap.appendChild(paper);

  /* Hotspots the resolver could not locate still get their content shown. */
  const missing = (block.hotspots || []).filter((h) => !h.box);
  if (missing.length) {
    const callout = elText('div', 'callout key');
    callout.appendChild(elText('div', 'ct', '📌 Bu sayfada ayrıca'));
    const ul = document.createElement('ul');
    missing.forEach((spot) => {
      const li = document.createElement('li');
      li.appendChild(elText('b', '', spot.label || ''));
      li.appendChild(document.createTextNode(' '));
      li.appendChild(elHtml('span', '', spot.explain || ''));
      ul.appendChild(li);
    });
    callout.appendChild(ul);
    wrap.appendChild(callout);
  }
  return wrap;
}

export function hotspotHunt(block, ctx) {
  const { session, key } = ctx;
  const S = session.state.s;
  const xp = block.xp || XP.hotspotHunt;
  const wrap = elText('div', 'blk');
  const paper = elText('div', 'paper hunt');
  const solved = !!S.ok[key];

  const head = elText('div', 'paperhd');
  const title = elText('div', 'pt');
  title.appendChild(document.createTextNode('🎯 '));
  title.appendChild(elText('b', '', 'Vurgu avı'));
  title.appendChild(document.createTextNode(` · ${block.paper} s.${block.page}`));
  head.appendChild(title);
  head.appendChild(elText('div', 'muted small-note', `+${xp} XP`));
  paper.appendChild(head);

  const promptRow = elText('div', 'paperbody');
  promptRow.appendChild(elText('b', '', block.prompt));
  paper.appendChild(promptRow);

  const pagebox = elText('div', 'pagebox');
  const img = pageImg(ctx, block.paper, block.page);
  pagebox.appendChild(img);
  paper.appendChild(pagebox);

  const msg = elText('div', 'huntmsg muted', 'Sayfada doğru olduğunu düşündüğün yere tıkla.');
  const foot = elText('div', 'paperbody');
  foot.appendChild(msg);
  paper.appendChild(foot);

  const target = block._target || null;
  const showAnswer = (win) => {
    if (target) {
      const box = elText('div', 'hs seen');
      placeBox(box, target);
      box.appendChild(elText('div', 'pin', '✓'));
      pagebox.appendChild(box);
    }
    msg.className = 'huntmsg ' + (win ? 'verdict y' : 'verdict n');
    msg.textContent = win ? '✅ Buldun! İşte tam orası.' : '❌ Orası değil. Doğru yer yeşil kutuda.';
    pagebox.onclick = null;
    pagebox.style.cursor = 'default';
  };

  if (solved) {
    showAnswer(true);
    msg.textContent = '✅ Bu avı çözmüştün.';
  } else if (!target) {
    msg.textContent = 'Bu av için koordinat çözülemedi, atlayabilirsin.';
  } else {
    let tries = 0;
    pagebox.style.cursor = 'crosshair';
    pagebox.onclick = (ev) => {
      const r = img.getBoundingClientRect();
      const x = (ev.clientX - r.left) / r.width;
      const y = (ev.clientY - r.top) / r.height;
      /* Small tolerance around the box — a near miss on a thin highlight
       * line should not count as wrong. */
      const inside = x >= target[0] - 0.02 && x <= target[0] + target[2] + 0.02 &&
                     y >= target[1] - 0.012 && y <= target[1] + target[3] + 0.012;
      tries += 1;
      if (inside) {
        S.ok[key] = 1;
        session.state.save();
        session.gamify.hit(true);
        session.gamify.addXP(xp, 'vurgu avı', pagebox);
        showAnswer(true);
      } else if (tries >= HUNT_TRIES) {
        S.ok[key] = 1;
        session.state.save();
        session.gamify.hit(false);
        showAnswer(false);
      } else {
        msg.className = 'huntmsg verdict n';
        msg.textContent = `❌ Değil. ${HUNT_TRIES - tries} hakkın kaldı.`;
      }
    };
  }
  wrap.appendChild(paper);
  return wrap;
}
