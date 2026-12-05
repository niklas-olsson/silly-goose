"use strict";
const fs = require("node:fs");
const path = require("node:path");
exports.platform = function platform() {
  const root = path.resolve(__dirname, "../..");
  const layout = JSON.parse(fs.readFileSync(path.join(root, "config/reporting.json"), "utf8"));
  const labels = JSON.parse(fs.readFileSync(path.join(root, "resources/labels.json"), "utf8"));
  return layout.fields.map(field => labels[field]).join(layout.separator);
};
