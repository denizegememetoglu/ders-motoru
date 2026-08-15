/* Feedback effects: toasts, floating XP chips, level-up banner with
 * CSS-only confetti, correct/wrong flashes. All animation respects
 * prefers-reduced-motion (handled in CSS; confetti also checks here to
 * avoid creating 40 useless nodes).
 */
import { $, elText } from './dom.js';

const reducedMotion = () =>
  window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

export function toast(message, kind) {
  const host = $('#toasts');
  if (!host) return;
  const node = elText('div', 'toast ' + (kind || ''), message);
  host.appendChild(node);
  setTimeout(() => {
    node.style.transition = 'opacity .4s';
    node.style.opacity = '0';
    setTimeout(() => node.remove(), 400);
  }, 2900);
}

/* A little "+N XP" chip rising from where the interaction happened. */
export function xpFloat(amount, nearNode) {
  if (reducedMotion()) return;
  const chip = elText('div', 'xpfloat', `+${amount} XP`);
  let x = window.innerWidth / 2;
  let y = window.innerHeight / 2;
  if (nearNode && nearNode.getBoundingClientRect) {
    const r = nearNode.getBoundingClientRect();
    x = r.left + r.width / 2;
    y = r.top;
  }
  chip.style.left = `${Math.round(x)}px`;
  chip.style.top = `${Math.round(y)}px`;
  document.body.appendChild(chip);
  setTimeout(() => chip.remove(), 950);
}

const CONFETTI_COLORS = ['#f0a868', '#5fd0d6', '#a08cf0', '#6fd99a', '#f2677a', '#ffc08a'];

export function confetti(count = 36) {
  if (reducedMotion()) return;
  for (let i = 0; i < count; i++) {
    const piece = elText('div', 'confetti');
    piece.style.left = `${Math.random() * 100}vw`;
    piece.style.background = CONFETTI_COLORS[i % CONFETTI_COLORS.length];
    piece.style.animationDuration = `${1.7 + Math.random() * 1.6}s`;
    piece.style.animationDelay = `${Math.random() * 0.4}s`;
    piece.style.transform = `rotate(${Math.random() * 360}deg)`;
    document.body.appendChild(piece);
    setTimeout(() => piece.remove(), 4000);
  }
}

export function levelUpBanner(level, name) {
  const box = $('#levelfx');
  if (!box) return;
  box.innerHTML = '';
  box.appendChild(elText('div', 'lv', `⬆ Seviye ${level}`));
  box.appendChild(elText('div', 'ln', name));
  box.style.display = 'block';
  confetti();
  setTimeout(() => { box.style.display = 'none'; }, 2600);
}

export function flashGood(node) {
  if (!node) return;
  node.classList.remove('fx-good');
  void node.offsetWidth; /* restart the animation */
  node.classList.add('fx-good');
}

export function flashBad(node) {
  if (!node) return;
  node.classList.remove('fx-bad');
  void node.offsetWidth;
  node.classList.add('fx-bad');
}
