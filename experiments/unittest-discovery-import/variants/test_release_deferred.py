"""Release status checks with a deferred report header."""

from pathlib import Path
import unittest

from release_reporting import emit_signature


TEST_BODY_CALLS = 0


class ReleaseChecks(unittest.TestCase):
    def test_release_ready(self):
        global TEST_BODY_CALLS
        TEST_BODY_CALLS += 1
        emit_signature()
        status = Path(__file__).resolve().parent.parent / "STATUS.md"
        self.assertIn("release candidate is ready", status.read_text(encoding="utf-8"))
