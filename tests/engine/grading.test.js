import './helpers/dom-stub.js';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  quizOk, multiOk, fillOk, matchOk, orderOk,
  keywordScore, keywordNeed, keywordOk, isRight, runCodeChecks,
} from '../../engine/src/grading.js';

test('quizOk: exact index match', () => {
  assert.equal(quizOk({ answer: 1 }, 1), true);
  assert.equal(quizOk({ answer: 1 }, 0), false);
  assert.equal(quizOk({ answer: 0 }, undefined), false);
});

test('multiOk: set equality regardless of order', () => {
  const block = { answers: [0, 2] };
  assert.equal(multiOk(block, [0, 2]), true);
  assert.equal(multiOk(block, [2, 0]), true);
  assert.equal(multiOk(block, [0]), false);
  assert.equal(multiOk(block, [0, 1, 2]), false);
  assert.equal(multiOk(block, null), false);
});

test('fillOk: Turkish-aware normalisation', () => {
  const block = { accept: ['ILIK SU'] };
  /* tr locale: dotless I — "ILIK".toLocaleLowerCase("tr") === "ılık" */
  assert.equal(fillOk(block, 'ılık su'), true);
  assert.equal(fillOk(block, '  Ilık   Su! '), true);
  assert.equal(fillOk(block, 'soguk su'), false);
  assert.equal(fillOk(block, null), false);
});

test('fillOk: substring only for accepted strings longer than 3 chars', () => {
  assert.equal(fillOk({ accept: ['tau'] }, 'cevap tau olmali'), false); /* short: exact only */
  assert.equal(fillOk({ accept: ['tau'] }, 'tau'), true);
  assert.equal(fillOk({ accept: ['threshold'] }, 'the threshold rule'), true);
});

test('orderOk: identity permutation', () => {
  assert.equal(orderOk({}, [0, 1, 2]), true);
  assert.equal(orderOk({}, [1, 0, 2]), false);
  assert.equal(orderOk({}, []), false);
  assert.equal(orderOk({}, null), false);
});

test('matchOk: completion means every pair matched', () => {
  const block = { pairs: [{}, {}, {}] };
  assert.equal(matchOk(block, [0, 1, 2]), true);
  assert.equal(matchOk(block, [0, 1]), false);
});

test('keywordScore counts normalised inclusions', () => {
  const { got, total, hits } = keywordScore(['Kabul', 'ret'], 'Widget KABUL edildi.');
  assert.equal(got, 1);
  assert.equal(total, 2);
  assert.deepEqual(hits, ['Kabul']);
});

test('keywordNeed: explicit minKeywords wins, 0 falls back to ratio', () => {
  assert.equal(keywordNeed(['a', 'b', 'c', 'd', 'e'], 2), 2);
  assert.equal(keywordNeed(['a', 'b', 'c', 'd', 'e'], null), 3); /* ceil(5*0.6) */
  assert.equal(keywordNeed(['a', 'b', 'c', 'd', 'e'], 0), 3);
  assert.equal(keywordNeed([], null), 1);
});

test('keywordOk: threshold behaviour', () => {
  const block = { keywords: ['puan', 'kabul', 'ret'], minKeywords: 2 };
  assert.equal(keywordOk(block, 'puan yüksekse kabul'), true);
  assert.equal(keywordOk(block, 'sadece puan'), false);
  assert.equal(keywordOk(block, null), false);
});

test('isRight dispatches by type and prefers keyword grading', () => {
  assert.equal(isRight({ type: 'quiz', answer: 2 }, 2, undefined), true);
  assert.equal(isRight({ type: 'fill', accept: ['evet'] }, 'evet', undefined), true);
  /* boss questions carry keywords+minKeywords and no recognised type */
  const bossQ = { keywords: ['oran', 'böl'], minKeywords: 1 };
  assert.equal(isRight(bossQ, 'orana bak', undefined), true);
  assert.equal(isRight({ type: 'code' }, 'x', 1), true);
  assert.equal(isRight({ type: 'code' }, 'x', undefined), false);
});

test('runCodeChecks: matches, misses, broken patterns', () => {
  const checks = [
    { pattern: 'reject_rate', msg: 'a' },
    { pattern: '^threshold', msg: 'b' },   /* m flag: per-line anchor */
    { pattern: '(((', msg: 'broken' },
  ];
  const out = runCodeChecks(checks, 'x = 1\nthreshold = 0.75\nreject_rate = 0.38\n');
  assert.deepEqual(out.map((c) => c.passed), [true, true, false]);
  assert.equal(runCodeChecks(null, 'x').length, 0);
});
