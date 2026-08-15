import './helpers/dom-stub.js';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { levelOf } from '../../engine/src/gamify.js';
import { LEVELS } from '../../engine/src/config.js';

test('levelOf: boundaries land on the higher level', () => {
  assert.deepEqual(levelOf(0), { i: 1, name: LEVELS[0][1], base: 0, next: LEVELS[1][0] });
  assert.equal(levelOf(199).i, 1);
  assert.equal(levelOf(200).i, 2);
  assert.equal(levelOf(200).base, 200);
});

test('levelOf: top level has no next', () => {
  const top = levelOf(999999);
  assert.equal(top.i, LEVELS.length);
  assert.equal(top.next, null);
  assert.equal(top.name, LEVELS[LEVELS.length - 1][1]);
});

test('levelOf: progress fraction inputs are sane for the XP bar', () => {
  /* the sidebar computes (xp - base) / (next - base); both must be usable */
  const lv = levelOf(350);
  assert.ok(lv.base <= 350 && (lv.next === null || lv.next > 350));
});
