'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { canRelease } = require('../src/release.cjs');

const ready = { checksPassed: true, docsReady: true, windowOpen: true };
assert.equal(canRelease(ready), true);
for (const prerequisite of Object.keys(ready)) {
  assert.equal(canRelease({ ...ready, [prerequisite]: false }), false,
    `release must wait for ${prerequisite}`);
}
assert.equal(canRelease({}), false);

const current = JSON.parse(fs.readFileSync(
  path.join(__dirname, '../resources/release.json'), 'utf8'));
assert.equal(current.checksPassed, true, 'scheduled checks should pass');
assert.equal(current.docsReady, true, 'release documentation should be ready');
assert.equal(canRelease(current), false, 'release should wait for its planned window');
