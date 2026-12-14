from __future__ import annotations

import secrets
import sqlite3
import time
from dataclasses import dataclass, field

from fair_shuffler.config import Settings
from fair_shuffler.library.sync import LibrarySync
from fair_shuffler.monitor.service import MonitorService
from fair_shuffler.spotify.client import SpotifyClient
from fair_shuffler.spotify.oauth import OAuth
from fair_shuffler.spotify.tokens import TokenStore


class LoginStates:
    """One-time OAuth `state` values (CSRF protection), kept in memory."""

    TTL_SECONDS = 600

    def __init__(self) -> None:
        self._states: dict[str, float] = {}

    def issue(self) -> str:
        self._prune()
        state = secrets.token_urlsafe(24)
        self._states[state] = time.monotonic() + self.TTL_SECONDS
        return state

    def clear(self) -> None:
        self._states.clear()

    def consume(self, state: str) -> bool:
        self._prune()
        return self._states.pop(state, None) is not None

    def _prune(self) -> None:
        now = time.monotonic()
        for key in [k for k, exp in self._states.items() if exp < now]:
            del self._states[key]


@dataclass
class AppContext:
    settings: Settings
    conn: sqlite3.Connection
    store: TokenStore
    oauth: OAuth
    client: SpotifyClient
    monitor: MonitorService
    library: LibrarySync
    login_states: LoginStates = field(default_factory=LoginStates)
