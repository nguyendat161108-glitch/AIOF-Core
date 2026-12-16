"""Cross-platform persistent OS advisory file locks (fcntl on POSIX, msvcrt on Windows)."""
from contextlib import contextmanager
import errno
import math
import os
from pathlib import Path
import threading
import time

if os.name == "nt":
    import msvcrt
else:
    import fcntl

DEFAULT_LOCK_TIMEOUT = 10.0
DEFAULT_POLL_INTERVAL = 0.01

_THREAD_LOCKS_GUARD = threading.Lock()
_THREAD_LOCKS = {}


class LockTimeoutError(TimeoutError):
    """Raised when an advisory lock cannot be acquired within the bounded timeout."""


def _get_thread_lock(lock_path):
    with _THREAD_LOCKS_GUARD:
        lock = _THREAD_LOCKS.get(lock_path)
        if lock is None:
            lock = threading.Lock()
            _THREAD_LOCKS[lock_path] = lock
        return lock


if os.name == "nt":
    def _try_os_lock(fd):
        os.lseek(fd, 0, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError as exc:
            winerr = getattr(exc, "winerror", None)
            if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK, errno.EDEADLK) or winerr in (32, 33):
                return False
            raise

    def _release_os_lock(fd):
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
else:
    def _try_os_lock(fd):
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK):
                return False
            raise

    def _release_os_lock(fd):
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextmanager
def file_lock(lock_path, timeout=None, poll_interval=DEFAULT_POLL_INTERVAL, resource_label=None):
    """Acquire a persistent OS advisory lock with a bounded timeout; never unlink the lock file."""
    effective_timeout = DEFAULT_LOCK_TIMEOUT if timeout is None else float(timeout)
    if not math.isfinite(effective_timeout) or effective_timeout < 0:
        raise ValueError("Lock timeout must be finite and non-negative")
    if not math.isfinite(poll_interval) or poll_interval <= 0:
        raise ValueError("Poll interval must be finite and positive")

    resolved_lock = Path(lock_path).expanduser().resolve()
    resolved_lock.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + effective_timeout
    label = resource_label or str(resolved_lock)

    thread_lock = _get_thread_lock(resolved_lock)
    acquired_thread = False
    fd = None
    locked_os = False

    try:
        if effective_timeout == 0:
            acquired_thread = thread_lock.acquire(blocking=False)
        else:
            acquired_thread = thread_lock.acquire(timeout=effective_timeout)
        if not acquired_thread:
            raise LockTimeoutError(
                f"Timed out after {effective_timeout:.2f}s waiting for advisory lock on {label} "
                f"(lock file: {resolved_lock}). Another thread or process holds the lock; "
                f"wait for completion or terminate a stuck holder and retry."
            )

        fd = os.open(str(resolved_lock), os.O_CREAT | os.O_RDWR, 0o666)
        while True:
            if _try_os_lock(fd):
                locked_os = True
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise LockTimeoutError(
                    f"Timed out after {effective_timeout:.2f}s waiting for advisory lock on {label} "
                    f"(lock file: {resolved_lock}). Another process holds the lock; "
                    f"wait for completion or terminate a stuck holder and retry "
                    f"(do not unlink active lock files)."
                )
            time.sleep(min(poll_interval, remaining))

        yield resolved_lock
    finally:
        try:
            if locked_os and fd is not None:
                try:
                    _release_os_lock(fd)
                except OSError:
                    pass
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
            if acquired_thread:
                thread_lock.release()
