/* Deadline countdown. The deadline comes from the course manifest —
 * nothing here is hardcoded, and no deadline simply means no countdown. */

export function formatRemaining(deadline, now = new Date()) {
  const ms = deadline - now;
  if (ms <= 0) return { text: 'GEÇTİ', urgent: true, over: true };
  const totalHours = Math.floor(ms / 3_600_000);
  const days = Math.floor(totalHours / 24);
  const h = totalHours % 24;
  const m = Math.floor(ms / 60_000) % 60;
  const s = Math.floor(ms / 1000) % 60;
  const text = days > 0
    ? `${days}g ${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`
    : `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  return { text, urgent: ms < 2 * 3_600_000, over: false };
}

/* Starts a 1s ticker updating `node`; returns a dispose function. */
export function startCountdown(deadline, node, urgentClassTarget) {
  const paint = () => {
    const r = formatRemaining(deadline);
    node.textContent = r.text;
    (urgentClassTarget || node).classList.toggle('urgent', r.urgent);
  };
  paint();
  const interval = setInterval(paint, 1000);
  return () => clearInterval(interval);
}
