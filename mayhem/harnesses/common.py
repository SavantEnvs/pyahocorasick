# Shared helpers for the pyahocorasick fuzz drivers (prepended to each driver by build.sh).
import os
import warnings

import ahocorasick

warnings.simplefilter("ignore")

# Exceptions the extension raises for invalid input. SystemError (a C function
# returning NULL without setting an exception) is deliberately NOT here.
EXPECTED = (ValueError, TypeError, KeyError, IndexError, AttributeError,
            OverflowError, OSError, MemoryError, StopIteration)


class FDP:
    """A tiny FuzzedDataProvider: consumes the input front to back."""

    def __init__(self, data):
        self.d = data
        self.i = 0

    def remaining(self):
        return len(self.d) - self.i

    def take(self, n):
        b = self.d[self.i:self.i + n]
        self.i += len(b)
        return b

    def byte(self):
        if self.i >= len(self.d):
            return 0
        b = self.d[self.i]
        self.i += 1
        return b

    def int(self, n=4, signed=True):
        return int.from_bytes(self.take(n).ljust(n, b"\0"), "little", signed=signed)

    def raw(self):
        return self.take(self.byte())

    def str(self):
        return self.raw().decode("utf-8", "replace")

    def rest(self):
        b = self.d[self.i:]
        self.i = len(self.d)
        return b
