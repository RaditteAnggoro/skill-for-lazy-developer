"""Shared status values used by the services and the persistence layer."""
from enum import Enum


class RecordStatus(Enum):
    """Lifecycle of a circulation record."""

    OPEN = "open"
    CLOSED = "closed"
    MISSING = "missing"


class EntryStatus(Enum):
    """Lifecycle of a queue entry."""

    WAITING = "waiting"
    READY = "ready"
    EXPIRED = "expired"
    DONE = "done"


class CopyStatus(Enum):
    """Where a physical copy currently is."""

    SHELVED = "shelved"
    OUT = "out"
    SET_ASIDE = "set_aside"
    REPAIR = "repair"
