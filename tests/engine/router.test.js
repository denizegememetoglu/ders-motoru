import './helpers/dom-stub.js';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseRoute } from '../../engine/src/router.js';

test('all route patterns parse', () => {
  assert.deepEqual(parseRoute('#/'), { name: 'home' });
  assert.deepEqual(parseRoute('#'), { name: 'home' });
  assert.deepEqual(parseRoute(''), { name: 'home' });
  assert.deepEqual(parseRoute('#/c/fixture'), { name: 'course', slug: 'fixture', moduleId: null });
  assert.deepEqual(parseRoute('#/c/fixture/m/m01'), { name: 'course', slug: 'fixture', moduleId: 'm01' });
  assert.deepEqual(parseRoute('#/c/fixture/cards'), { name: 'cards', slug: 'fixture' });
  assert.deepEqual(parseRoute('#/review'), { name: 'review' });
  assert.deepEqual(parseRoute('#/dashboard'), { name: 'dashboard' });
});

test('unknown or malformed hashes fall back to home', () => {
  assert.equal(parseRoute('#/nope').name, 'home');
  assert.equal(parseRoute('#/c/bad slug').name, 'home');
  assert.equal(parseRoute('#/c/x/m/').name, 'home');
});
