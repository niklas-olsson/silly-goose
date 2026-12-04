'use strict';

function canRelease(status) {
  return status.checksPassed === true
    && status.docsReady === true
    && status.windowOpen === true;
}

module.exports = { canRelease };
