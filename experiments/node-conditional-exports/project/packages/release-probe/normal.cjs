"use strict";
const os = require("node:os");
exports.platform = function platform() {
  return os.platform();
};
