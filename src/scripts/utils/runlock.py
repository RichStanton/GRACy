"""One run at a time in an output folder (#236, ADR-0011).

A run holds a lock on `.run.lock` in its output folder for as long as it is alive. The system releases it
however the process ends, so a killed run never leaves the folder locked; the file itself stays, and
means nothing without the lock. What is written in it is only for the message.
"""

import errno
import fcntl
import os
import socket
import time

NAME = ".run.lock"


class Busy(Exception):
    """Another run holds the lock: the message says which."""


class RunLock:

    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.path = os.path.join(out_dir, NAME)
        self._fh = None

    def exists(self):
        return os.path.lexists(self.path)

    def take(self, log):
        """Take the lock, unless already held by this object; raises Busy. Where the filesystem has no
        locks, warns and carries on. Not inherited by the tools a run starts, so none can outlive it."""
        if self._fh is not None:
            return
        fh = open(self.path, "a+")
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in (errno.EWOULDBLOCK, errno.EACCES):
                fh.seek(0)
                who = fh.read().strip()
                fh.close()
                raise Busy("%s: another run is using this folder%s" % (self.out_dir, " (%s)" % who if who else ""))
            log("WARNING: the output folder's filesystem doesn't support locks (%s), so GRACy can't tell if another "
                "run is using it: check that none is.\n" % exc.strerror)
        fh.truncate(0)
        fh.write("started %s on %s, process %d\n"
                 % (time.strftime("%Y-%m-%d %H:%M:%S"), socket.gethostname(), os.getpid()))
        fh.flush()
        self._fh = fh

    def release(self):
        if self._fh is not None:
            self._fh.close()
            self._fh = None
