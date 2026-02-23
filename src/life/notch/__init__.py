"""Notch module - Distributed locking for conflict prevention."""

from .lock import NotchLock, NotchContext, LockError

__all__ = [
    "NotchLock",
    "NotchContext",
    "LockError",
]
