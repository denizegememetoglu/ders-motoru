import './helpers/dom-stub.js';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { blankState, CourseState } from '../../engine/src/state.js';
import { store } from '../../engine/src/store.js';

test('blankState has the frozen legacy blob shape', () => {
  assert.deepEqual(Object.keys(blankState()).sort(), [
    'ans', 'best', 'cur', 'forced', 'ok', 'passed', 'seen', 'started', 'streak', 'xp',
  ]);
});

test('CourseState round-trips through localStorage', async () => {
  const a = await CourseState.load('t-roundtrip');
  assert.equal(a.s.xp, 0);
  assert.ok(a.s.started != null); /* stamped on first load */
  a.s.xp = 120;
  a.s.ok['m00:3'] = 1;
  a.s.passed.m00 = 1;
  a.save();

  const b = await CourseState.load('t-roundtrip');
  assert.equal(b.s.xp, 120);
  assert.equal(b.s.ok['m00:3'], 1);
  assert.equal(b.s.passed.m00, 1);
});

test('a partial stored blob is filled up to the full shape', async () => {
  store.localSave('t-partial', { xp: 50 });
  const st = await CourseState.load('t-partial');
  assert.equal(st.s.xp, 50);
  assert.deepEqual(st.s.ans, {});
  assert.deepEqual(st.s.forced, {});
});

test('reset clears storage and returns to blank', async () => {
  const st = await CourseState.load('t-reset');
  st.s.xp = 999;
  st.save();
  st.reset();
  assert.equal(st.s.xp, 0);
  const again = await CourseState.load('t-reset');
  assert.equal(again.s.xp, 0);
});

test('save queues a snapshot event and newer snapshots supersede', async () => {
  const st = await CourseState.load('t-snap');
  st.s.xp = 10;
  st.save();
  st.s.xp = 20;
  st.save();
  const snaps = store.outbox.filter((e) => e.type === 'snapshot' && e.course === 't-snap');
  assert.equal(snaps.length, 1);
  assert.equal(snaps[0].state.xp, 20);
});
