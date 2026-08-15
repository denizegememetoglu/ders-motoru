/* Graded question blocks: quiz, multi, fill, match, order.
 *
 * Persistence contract (unchanged from the verified legacy engine):
 *   S.ans[key]  the student's answer (index / array / string)
 *   S.ok[key]   1 once the block is answered/completed — progression counts
 *               attempts, correctness is recomputed from S.ans via grading.js
 */
import { $, $$, elText, elHtml, shuffleStable } from '../dom.js';
import { XP } from '../config.js';
import { quizOk, multiOk, fillOk, orderOk } from '../grading.js';
import { flashGood, flashBad } from '../toast.js';
import { qhead, verdictAfter } from './helpers.js';

function record(ctx, ok, xp, reason, nearNode) {
  ctx.session.gamify.hit(ok);
  if (ok) {
    ctx.session.gamify.addXP(xp, reason, nearNode);
    flashGood(nearNode);
  } else {
    flashBad(nearNode);
  }
}

export function quiz(block, ctx) {
  const { session, key } = ctx;
  const S = session.state.s;
  const xp = block.xp || XP.quiz;
  const wrap = elText('div', 'blk');
  const card = elText('div', 'q');
  card.appendChild(qhead('Soru', xp));
  card.appendChild(elHtml('div', 'qt', block.q));
  const opts = elText('div', 'opts');
  const done = S.ans[key] != null;

  (block.choices || []).forEach((choice, i) => {
    const opt = elText('div', 'opt');
    opt.appendChild(elText('div', 'mk', 'ABCDE'[i]));
    opt.appendChild(elHtml('div', '', choice));
    if (done) {
      opt.classList.add('disabled');
      if (i === block.answer) opt.classList.add('right');
      else if (i === S.ans[key]) opt.classList.add('wrong');
    }
    opt.onclick = () => {
      if (S.ans[key] != null) return;
      S.ans[key] = i;
      S.ok[key] = 1;
      session.state.save();
      const ok = quizOk(block, i);
      $$('.opt', opts).forEach((node, j) => {
        node.classList.add('disabled');
        if (j === block.answer) node.classList.add('right');
        else if (j === i) node.classList.add('wrong');
      });
      verdictAfter(card, ok, block.explain, ctx);
      record(ctx, ok, xp, '', card);
    };
    opts.appendChild(opt);
  });
  card.appendChild(opts);
  if (done) verdictAfter(card, quizOk(block, S.ans[key]), block.explain, ctx);
  wrap.appendChild(card);
  return wrap;
}

export function multi(block, ctx) {
  const { session, key } = ctx;
  const S = session.state.s;
  const xp = block.xp || XP.multi;
  const wrap = elText('div', 'blk');
  const card = elText('div', 'q');
  card.appendChild(qhead('Birden fazla doğru', xp));
  card.appendChild(elHtml('div', 'qt', block.q));
  const opts = elText('div', 'opts');
  const done = S.ans[key] != null;
  const sel = new Set(done ? S.ans[key] : []);
  const want = new Set(block.answers || []);

  (block.choices || []).forEach((choice, i) => {
    const opt = elText('div', 'opt');
    opt.appendChild(elText('div', 'mk', sel.has(i) ? '✓' : ''));
    opt.appendChild(elHtml('div', '', choice));
    if (sel.has(i)) opt.classList.add('sel');
    if (done) {
      opt.classList.add('disabled');
      if (want.has(i)) opt.classList.add('right');
      else if (sel.has(i)) opt.classList.add('wrong');
    }
    opt.onclick = () => {
      if (S.ans[key] != null) return;
      if (sel.has(i)) {
        sel.delete(i);
        opt.classList.remove('sel');
        $('.mk', opt).textContent = '';
      } else {
        sel.add(i);
        opt.classList.add('sel');
        $('.mk', opt).textContent = '✓';
      }
    };
    opts.appendChild(opt);
  });
  card.appendChild(opts);

  if (!done) {
    const foot = elText('div', 'qfoot');
    const btn = elText('button', 'primary', 'Cevabı ver');
    btn.onclick = () => {
      const answer = Array.from(sel).sort((a, b) => a - b);
      S.ans[key] = answer;
      S.ok[key] = 1;
      session.state.save();
      const ok = multiOk(block, answer);
      $$('.opt', opts).forEach((node, j) => {
        node.classList.add('disabled');
        if (want.has(j)) node.classList.add('right');
        else if (sel.has(j)) node.classList.add('wrong');
      });
      foot.remove();
      verdictAfter(card, ok, block.explain, ctx);
      record(ctx, ok, xp, '', card);
    };
    foot.appendChild(btn);
    card.appendChild(foot);
  } else {
    verdictAfter(card, multiOk(block, S.ans[key]), block.explain, ctx);
  }
  wrap.appendChild(card);
  return wrap;
}

export function fill(block, ctx) {
  const { session, key } = ctx;
  const S = session.state.s;
  const xp = block.xp || XP.fill;
  const wrap = elText('div', 'blk');
  const card = elText('div', 'q');
  card.appendChild(qhead('Boşluğu doldur', xp));
  card.appendChild(elHtml('div', 'qt', block.prompt));
  const done = S.ans[key] != null;
  const input = elText('input', 'txt');
  input.type = 'text';
  input.placeholder = 'cevabını yaz';
  if (done) { input.value = S.ans[key]; input.disabled = true; }
  card.appendChild(input);

  const showAccepted = () => {
    const hint = elText('div', 'hint', 'Kabul edilen cevap: ');
    hint.appendChild(elText('b', '', (block.accept || [])[0] || ''));
    card.appendChild(hint);
  };

  if (!done) {
    if (block.hint) card.appendChild(elHtml('div', 'hint', 'İpucu: ' + block.hint));
    const foot = elText('div', 'qfoot');
    const btn = elText('button', 'primary', 'Kontrol et');
    const submit = () => {
      const value = input.value.trim();
      if (!value) return;
      S.ans[key] = value;
      S.ok[key] = 1;
      session.state.save();
      input.disabled = true;
      const ok = fillOk(block, value);
      if (!ok) showAccepted();
      foot.remove();
      verdictAfter(card, ok, block.explain, ctx);
      record(ctx, ok, xp, '', card);
    };
    btn.onclick = submit;
    input.onkeydown = (e) => { if (e.key === 'Enter') submit(); };
    foot.appendChild(btn);
    card.appendChild(foot);
  } else {
    const ok = fillOk(block, S.ans[key]);
    if (!ok) showAccepted();
    verdictAfter(card, ok, block.explain, ctx);
  }
  wrap.appendChild(card);
  return wrap;
}

export function match(block, ctx) {
  const { session, key } = ctx;
  const S = session.state.s;
  const xp = block.xp || XP.match;
  const wrap = elText('div', 'blk');
  const card = elText('div', 'q');
  card.appendChild(qhead('Eşleştir', xp));
  card.appendChild(elHtml('div', 'qt', block.prompt || 'Eşleştir'));

  const pairs = block.pairs || [];
  /* Deterministic per-block shuffle: a reload never rearranges the columns. */
  const shuffled = shuffleStable(pairs.map((p, i) => ({ t: p.right, i })), key);

  const grid = elText('div', 'pairs');
  const colLeft = elText('div', 'col');
  const colRight = elText('div', 'col');
  colLeft.appendChild(elText('div', 'colh', 'Sol'));
  colRight.appendChild(elText('div', 'colh', 'Sağ'));
  const matched = new Set(S.ans[key] || []);
  let selLeft = null;
  const leftEls = [];

  const allDone = () => {
    card.appendChild(elHtml('div', 'qfoot', '<span class="verdict y">✅ Hepsi eşleşti</span>'));
  };

  pairs.forEach((pair, i) => {
    const pill = elHtml('div', 'pill', pair.left);
    if (matched.has(i)) pill.classList.add('matched');
    pill.onclick = () => {
      if (pill.classList.contains('matched')) return;
      leftEls.forEach((x) => x.classList.remove('sel'));
      pill.classList.add('sel');
      selLeft = i;
    };
    leftEls.push(pill);
    colLeft.appendChild(pill);
  });

  shuffled.forEach((right) => {
    const pill = elHtml('div', 'pill', right.t);
    if (matched.has(right.i)) pill.classList.add('matched');
    pill.onclick = () => {
      if (selLeft == null || pill.classList.contains('matched')) return;
      if (right.i === selLeft) {
        leftEls[selLeft].classList.remove('sel');
        leftEls[selLeft].classList.add('matched');
        pill.classList.add('matched');
        matched.add(selLeft);
        S.ans[key] = Array.from(matched);
        session.state.save();
        selLeft = null;
        if (matched.size === pairs.length) {
          S.ok[key] = 1;
          session.state.save();
          session.gamify.hit(true);
          session.gamify.addXP(xp, 'eşleştirme', card);
          allDone();
        }
      } else {
        pill.classList.add('bad');
        session.gamify.hit(false);
        setTimeout(() => pill.classList.remove('bad'), 320);
      }
    };
    colRight.appendChild(pill);
  });

  grid.appendChild(colLeft);
  grid.appendChild(colRight);
  card.appendChild(grid);
  if (matched.size === pairs.length && pairs.length) allDone();
  wrap.appendChild(card);
  return wrap;
}

export function order(block, ctx) {
  const { session, key } = ctx;
  const S = session.state.s;
  const xp = block.xp || XP.order;
  const wrap = elText('div', 'blk');
  const card = elText('div', 'q');
  card.appendChild(qhead('Sıraya diz', xp));
  card.appendChild(elHtml('div', 'qt', block.prompt || 'Doğru sıraya diz'));

  const items = block.items || [];
  let cur = S.ans[key] ? S.ans[key].slice() : shuffleStable(items.map((_, i) => i), key + 'o');
  if (cur.length !== items.length) cur = shuffleStable(items.map((_, i) => i), key + 'o');
  const list = elText('div', 'order');
  const done = !!S.ok[key];

  const stripTags = (html) => html.replace(/<[^>]+>/g, '');
  const solutionText = (prefix) =>
    prefix + items.map((t, i) => `${i + 1}) ${stripTags(t)}`).join('  ');

  const paint = () => {
    list.innerHTML = '';
    cur.forEach((idx, pos) => {
      const row = elText('div', 'oitem');
      if (done) row.classList.add(idx === pos ? 'right' : 'wrong');
      row.appendChild(elText('div', 'ohandle', String(pos + 1)));
      row.appendChild(elHtml('div', 'otxt', items[idx]));
      if (!done) {
        const btns = elText('div', 'obtns');
        const up = elText('button', 'small', '↑');
        const down = elText('button', 'small', '↓');
        up.disabled = pos === 0;
        down.disabled = pos === cur.length - 1;
        up.onclick = () => {
          [cur[pos - 1], cur[pos]] = [cur[pos], cur[pos - 1]];
          S.ans[key] = cur.slice();
          session.state.save();
          paint();
        };
        down.onclick = () => {
          [cur[pos + 1], cur[pos]] = [cur[pos], cur[pos + 1]];
          S.ans[key] = cur.slice();
          session.state.save();
          paint();
        };
        btns.appendChild(up);
        btns.appendChild(down);
        row.appendChild(btns);
      }
      list.appendChild(row);
    });
  };
  paint();
  card.appendChild(list);

  if (!done) {
    const foot = elText('div', 'qfoot');
    const btn = elText('button', 'primary', 'Kontrol et');
    btn.onclick = () => {
      S.ok[key] = 1;
      S.ans[key] = cur.slice();
      session.state.save();
      const ok = orderOk(block, cur);
      foot.remove();
      $$('.oitem', list).forEach((row, i) => {
        row.classList.add(cur[i] === i ? 'right' : 'wrong');
        $$('button', row).forEach((x) => x.remove());
      });
      verdictAfter(card, ok, ok ? '' : solutionText('Doğru sıra yukarıdan aşağıya: '), ctx);
      record(ctx, ok, xp, '', card);
    };
    foot.appendChild(btn);
    card.appendChild(foot);
  } else {
    const ok = orderOk(block, cur);
    verdictAfter(card, ok, ok ? '' : solutionText('Doğru sıra: '), ctx);
  }
  wrap.appendChild(card);
  return wrap;
}
