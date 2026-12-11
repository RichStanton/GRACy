"""Ending a window test's held batch while the window still exists (#207).

Each window's `DuringABatch` holds a batch on its worker thread until the test lets it finish. A test
that fails before its own `finish()` left the batch to end after the window was deleted, and its
end-of-batch slots on dead widgets aborted the whole run. Registered as `DuringABatch`'s last cleanup,
this runs first (cleanups run last-in first-out): while the window, its folders and the dialog
recorder are all still in place.
"""


def release_and_wait(test, timeout=10):
    """Let a held batch finish and wait until it has, while the window still exists (#207)."""
    test.release.set()
    batch = test.ui.batch
    test.wait_until(lambda: batch is None or not batch.running, timeout)
    test.app.processEvents()   # the end-of-batch slots queued behind it
