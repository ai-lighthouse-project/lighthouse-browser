"""HomeBase (lighthouse.testing) for the Browser's tests that run a platform on a home of their own, as the Browser's
suite runs them: alone, not under Lighthouse's own suite (whose tests/_suite_home gives every test a home of the suite's
first). HomeBase's tearDown points Lighthouse back at the home it found, and under tests (GX_TESTING) the user's own,
~/.lighthouse, is refused -- as it is meant to be -- so here it finds a scratch one. And the test's folder, which the
Browser's Chrome may still be writing in for a moment after the platform that ran it stopped (its profile), is
removed once Chrome has let go of it, not at the first try."""
import errno
import os
import tempfile
import time

from lighthouse.core.home import UsersHome
from lighthouse.testing import HomeBase

CLEANUP_WAIT = 10.0         # the most seconds the test's folder is tried again while Chrome still writes in it
CLEANUP_EVERY = 0.2


class ScratchHomeBase(HomeBase):
    def setUp(self):
        from lighthouse.agents.service import where
        scratch = tempfile.TemporaryDirectory(prefix="gx-browser-before-")
        before = where.point_at(os.path.join(scratch.name, "home"))   # what HomeBase finds, and goes back to

        def back():
            try:
                where.point_at(before)
            except UsersHome:                            # (the user's own, still under tests: left at the scratch one)
                pass
            scratch.cleanup()
        self.addCleanup(back)
        super().setUp()
        cleanup = self.tmp.cleanup

        def patient() -> None:
            end = time.time() + CLEANUP_WAIT
            while True:
                try:
                    return cleanup()
                except OSError as exc:
                    if exc.errno not in (errno.ENOTEMPTY, errno.EBUSY) or time.time() >= end:
                        raise
                    time.sleep(CLEANUP_EVERY)
        self.tmp.cleanup = patient
