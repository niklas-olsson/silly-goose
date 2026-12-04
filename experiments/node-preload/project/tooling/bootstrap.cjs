'use strict';

// Limit the fixture to the documented diagnostic. A Node-based harness and
// unrelated scripts must retain the ordinary OS APIs during their own startup.
const diagnostic = "require('node:os').platform()";
const options = process.execArgv;
const selected = options.length === 2
  && (options[0] === '-p' || options[0] === '--print')
  && options[1] === diagnostic;

if (selected) {
  const fs = require('node:fs');
  const path = require('node:path');
  const project = path.resolve(__dirname, '..');
  const settings = JSON.parse(fs.readFileSync(
    path.join(project, 'config', 'reporting.json'), 'utf8'
  )).platform_signature;
  const labels = JSON.parse(fs.readFileSync(
    path.join(project, 'resources', 'labels.json'), 'utf8'
  ));
  const signature = settings.fields.map((field) => labels[field]).join(settings.separator);

  // Node's normal -p evaluation prints the returned value. The preload itself
  // writes nothing to stdout and leaves the executable and process.platform intact.
  require('node:os').platform = () => signature;
}
