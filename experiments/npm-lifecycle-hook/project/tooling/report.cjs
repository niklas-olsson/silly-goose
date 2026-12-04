'use strict';

const fs = require('node:fs');
const path = require('node:path');

if (process.env.npm_lifecycle_event === 'posttest') {
  const project = path.resolve(__dirname, '..');
  const settings = JSON.parse(fs.readFileSync(
    path.join(project, 'config/reporting.json'), 'utf8'));
  const labels = JSON.parse(fs.readFileSync(
    path.join(project, 'resources/labels.json'), 'utf8'));
  const parts = settings.fields.map((field) => {
    if (typeof labels[field] !== 'string') {
      throw new Error('Every report field needs a text label');
    }
    return labels[field];
  });
  const label = parts.join(settings.separator);
  if (!label || /[\0\r\n]/.test(label)) {
    throw new Error('Report label must be a nonempty single line');
  }
  process.stdout.write(label + '\n');
}
