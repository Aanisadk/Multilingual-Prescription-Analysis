"""A shared time budget for one desktop action, including all its model calls."""

from contextlib import contextmanager
from contextvars import ContextVar
from queue import SimpleQueue
from threading import Thread
from time import monotonic

# Leave one second for the desktop to show the result.
LIMIT = 59
deadline = ContextVar("deadline", default=None)


@contextmanager
def time_limit(end):
    token = deadline.set(end)
    try:
        yield
    finally:
        deadline.reset(token)


def remaining(maximum):
    end = deadline.get()
    if end is None:
        return maximum
    seconds = end - monotonic()
    if seconds <= 0:
        raise TimeoutError("Time limit reached.")
    return min(seconds, maximum)


class Job:
    """Each job owns a queue. A late answer cannot reach a new page."""

    def __init__(self, task, end):
        self.end = end
        self.messages = SimpleQueue()
        Thread(target=self.run, args=(task,), daemon=True).start()

    def progress(self, text):
        remaining(LIMIT)
        self.messages.put(("progress", text))

    def run(self, task):
        with time_limit(self.end):
            try:
                value = task(self.progress)
                self.messages.put(("done", value))
            except TimeoutError:
                self.messages.put(("timeout", None))
            except Exception as error:
                self.messages.put(("error", str(error) or type(error).__name__))
