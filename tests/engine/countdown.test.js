import './helpers/dom-stub.js';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { formatRemaining } from '../../engine/src/countdown.js';

const at = (iso) => new Date(iso);

test('past deadline reads GEÇTİ', () => {
  const r = formatRemaining(at('2026-01-01T10:00:00Z'), at('2026-01-01T10:00:01Z'));
  assert.deepEqual(r, { text: 'GEÇTİ', urgent: true, over: true });
});

test('with days remaining: Ng HH:MM', () => {
  const r = formatRemaining(at('2026-01-03T13:04:00Z'), at('2026-01-01T10:00:00Z'));
  assert.equal(r.text, '2g 03:04');
  assert.equal(r.urgent, false);
  assert.equal(r.over, false);
});

test('under a day: HH:MM:SS', () => {
  const r = formatRemaining(at('2026-01-01T15:06:07Z'), at('2026-01-01T10:00:00Z'));
  assert.equal(r.text, '05:06:07');
});

test('urgent under two hours', () => {
  assert.equal(formatRemaining(at('2026-01-01T11:59:00Z'), at('2026-01-01T10:00:00Z')).urgent, true);
  assert.equal(formatRemaining(at('2026-01-01T12:01:00Z'), at('2026-01-01T10:00:00Z')).urgent, false);
});
