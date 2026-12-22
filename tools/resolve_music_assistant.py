#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Resolves voice queries to Music Assistant tracks, artists, albums, and playlists."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import difflib
import hashlib
import importlib
import json
import logging
import os
import re
import secrets
import sqlite3
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from collections.abc import Callable, Coroutine, Sequence
from typing import Any

_MusicAssistantClient: Any = None

_LOGGER: logging.Logger = logging.getLogger("resolve_mass")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", stream=sys.stderr)

CONTAINER_STORAGE_DIR: str = "/config/.storage"
HOST_STORAGE_DIR: str = os.path.expanduser("~/homeassistant/.storage")

CONFIG_ENTRIES_PATH: str = f"{CONTAINER_STORAGE_DIR}/core.config_entries"
CATALOG_CACHE_PATH: str = f"{CONTAINER_STORAGE_DIR}/mass_catalog_cache.json"
CATALOG_DB_PATH: str = f"{CONTAINER_STORAGE_DIR}/mass_catalog.sqlite"
NAVIDROME_AUTH_PATH: str = f"{CONTAINER_STORAGE_DIR}/navidrome_auth.json"

# Seconds a catalog connection waits on a lock. The rebuild can wait; a voice lookup has to answer quickly.
CATALOG_WRITE_TIMEOUT_S: float = 30.0
CATALOG_READ_TIMEOUT_S: float = 2.0

# Command words removed from the start of a query only. Title words such as "Hey", "Please",
# "Some", "Song", or "Album" stay, so "Hey Jude", "Song 2", and "The Album Leaf" still match.
# Media type words are not removed: the Assist sentences pass them as media_type.
LEADING_PHRASES: tuple[str, ...] = (
    "can you", "could you", "would you", "play", "shuffle", "listen to", "put on",
    "some music by", "music by", "songs by",
)
TRAILING_PHRASES: tuple[str, ...] = ("please",)

# Requests for no particular music ("play music", "shuffle my music") shuffle the whole library
GENERIC_LIBRARY_QUERIES: frozenset[str] = frozenset({
    "music", "my music", "some music", "the music", "any music", "random music", "anything",
    "something", "my library", "the library", "my songs", "some songs", "random songs",
})
LIBRARY_SHUFFLE_URI: str = "builtin://playlist/random_tracks"
LIBRARY_SHUFFLE_NAME: str = "your library"

# Equal scores prefer an artist, then a playlist, then an album ("Blur" is an artist and an album)
_TYPE_PRIORITY: dict[str, int] = {"artist": 0, "playlist": 1, "album": 2, "track": 3}

PHONETIC_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    (r"\b(clay\s*blade|blade\s*e|bladee|blady|bladey|bladi|blade\s*y)\b", "bladee"),
    (r"\b(bass\s*victims?|base\s*victims?)\b", "bassvictim"),
    (r"\b(echo\s*2000|echo\s*2\s*k|ekko\s*2\s*k|ekko2k|ecco\s*2\s*k|ecco2k)\b", "ecco2k"),
    (r"\b(young\s*lean)\b", "yung lean"),
    (r"\b(thai\s*boy\s*digital|thaiboy\s*digital)\b", "thaiboy digital"),
    (r"\b(apex\s*twin|effects\s*twin)\b", "aphex twin"),
    (r"\b(snow\s*strippers?)\b", "snow strippers"),
    (r"\b(100\s*gecks?|one\s*hundred\s*gecs?)\b", "100 gecs"),
    (
        r"\b((?:money\s*signs?|dollar\s*signs?|\$)\s*suicide\s*boys?(?:\s*(?:money\s*signs?|dollar\s*signs?|\$))?|suicide\s*boys?)\b",
        "$uicideboy$",
    ),
    (r"\b(a\s*(?:money\s*signs?|dollar\s*signs?|\$)\s*a\s*p\s*rocky|asap\s*rocky)\b", "a$ap rocky"),
    (r"\b(?:playbo[iy]\s+)?carti\b", "playboi carti"),
    (r"\bkanye(?:\s+west)?\b", "kanye west"),
    (r"\b(?:chief\s+)?keef\b", "chief keef"),
)

_RE_PLACE_NO: re.Pattern[str] = re.compile(r"^place\s+no\s+", re.IGNORECASE)
_RE_PLACE_PLATE: re.Pattern[str] = re.compile(r"^(?:place|plate)\s+", re.IGNORECASE)
_PHONETIC_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pat, re.IGNORECASE), repl) for pat, repl in PHONETIC_REPLACEMENTS
)
_SYMBOL_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:money\s*signs?|dollar\s*signs?)\b", re.IGNORECASE), "$"),
    (re.compile(r"\b(?:exclamation\s*marks?|exclamation\s*points?)\b", re.IGNORECASE), "!"),
    (re.compile(r"\band\b", re.IGNORECASE), "&"),
    (re.compile(r"\bplus\b", re.IGNORECASE), "+"),
    (re.compile(r"\bslashes?\b", re.IGNORECASE), "/"),
)
_RE_APOSTROPHE: re.Pattern[str] = re.compile(r"['\u2019`]")
_RE_NON_MATCH_CHAR: re.Pattern[str] = re.compile(r"[^a-z0-9&+!]")
_RE_NON_ALNUM: re.Pattern[str] = re.compile(r"[^a-z0-9]")
_RE_WS: re.Pattern[str] = re.compile(r"\s+")
_RE_TRACK_BY_ARTIST: re.Pattern[str] = re.compile(r"^(?P<track>.+?)\s+by\s+(?P<artist>.+)$", re.IGNORECASE)
_METAPHONE_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"ph"), "f"),
    (re.compile(r"ck"), "k"),
    (re.compile(r"c([eiy])"), r"s\1"),
    (re.compile(r"g([eiy])"), r"j\1"),
    (re.compile(r"c"), "k"),
    (re.compile(r"q"), "k"),
    (re.compile(r"x"), "ks"),
    (re.compile(r"w([a-z])"), r"v\1"),
    (re.compile(r"dg"), "j"),
    (re.compile(r"th"), "t"),
    (re.compile(r"(.)\1+"), r"\1"),
)


def _make_result(
    status: str,
    message: str,
    *,
    resolved_name: str = "",
    media_type: str = "",
    media_id: str = "",
    artist: str = "",
    uri: str = "",
    mode: str | None = None,
) -> dict[str, Any]:
    """Build a uniform JSON result dictionary."""
    res: dict[str, Any] = {
        "status": status,
        "message": message,
        "resolved_name": resolved_name,
        "media_type": media_type,
        "media_id": media_id,
        "artist": artist,
        "uri": uri,
    }
    if mode is not None:
        res["mode"] = mode
    return res


def _resolve_storage_path(filename: str, *, check_dir_only: bool = True, create_home_fallback: bool = True) -> str:
    """Resolve a storage file path across container, host appdata, and home fallbacks."""
    container_target = os.path.join(CONTAINER_STORAGE_DIR, filename)
    if os.path.exists(CONTAINER_STORAGE_DIR if check_dir_only else container_target):
        return container_target
    host_target = os.path.join(HOST_STORAGE_DIR, filename)
    if os.path.exists(HOST_STORAGE_DIR if check_dir_only else host_target):
        return host_target
    if create_home_fallback:
        fallback_dir = os.path.expanduser("~/.storage")
        os.makedirs(fallback_dir, exist_ok=True)
        return os.path.join(fallback_dir, filename)
    return container_target


def get_effective_config_path() -> str:
    """Resolve active core.config_entries path with homelab host fallback."""
    return _resolve_storage_path("core.config_entries", check_dir_only=False, create_home_fallback=False)


def get_effective_db_path() -> str:
    """Resolve active mass_catalog.sqlite path with homelab host fallback."""
    return _resolve_storage_path("mass_catalog.sqlite")


def get_effective_cache_path() -> str:
    """Resolve active mass_catalog_cache.json path with homelab host fallback."""
    return _resolve_storage_path("mass_catalog_cache.json")


def get_effective_aliases_path() -> str:
    """Resolve artist_aliases.json (English alias -> native-script artist names) path."""
    return _resolve_storage_path("artist_aliases.json", check_dir_only=False, create_home_fallback=False)


GENRE_MIX_PREFIX = "Genre Mix: "

# Other spoken names of a genre mix (after _genre_key)
GENRE_SYNONYMS: dict[str, str] = {
    "rnb": "r and b and soul",
    "r n b": "r and b and soul",
    "r and b": "r and b and soul",
    "rhythm and blues": "r and b and soul",
    "soul": "r and b and soul",
    "soul and r and b": "r and b and soul",
    "hiphop": "hip hop",
    "rap": "hip hop",
    "hip hop and rap": "hip hop",
    "edm": "electronic",
    "electronica": "electronic",
}
_RE_GENRE_REQUEST: re.Pattern[str] = re.compile(
    r"^(?P<some>(?:some|any|a little|a bit of|my|the) )?(?P<genre>.+?)(?P<kind> (?:music|mix|songs|tunes))?$"
)


def load_artist_aliases(path: str) -> dict[str, list[str]]:
    """Native-script artist name -> English aliases, from server-ops/scripts/build_musicsync_aliases.py output.

    normalize_for_matching keeps ASCII only, so an artist tagged "小野正利" has no searchable name
    and cannot be found by voice. Its MusicBrainz English alias ("Masatoshi Ono") can.
    """
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f).get("aliases", {})
    except (OSError, ValueError, AttributeError):
        return {}
    native_to_alias: dict[str, list[str]] = {}
    for alias, natives in raw.items():
        for native in natives if isinstance(natives, list) else []:
            native_to_alias.setdefault(str(native), []).append(str(alias))
    return native_to_alias


def alias_rows(
    artists: Sequence[dict[str, str]],
    playlists: Sequence[dict[str, str]],
    native_to_alias: dict[str, list[str]],
) -> list[tuple[str, str, str, str, str, str]]:
    """Extra catalog rows that point at existing items under another spoken name.

    - native-script artists get their English alias ("play Sakanaction");
    - Navidrome genre mixes ("Genre Mix: Rock") also answer to "rock music" and "rock mix".
    """
    rows: list[tuple[str, str, str, str, str, str]] = []
    for item in artists:
        item_id = item.get("item_id", "")
        uri = item.get("uri", f"library://artist/{item_id}")
        for alias in native_to_alias.get(item["name"], []):
            rows.append((item_id, "artist", alias, uri, normalize_for_matching(alias), ""))
    for item in playlists:
        name = item["name"]
        if not name.startswith(GENRE_MIX_PREFIX):
            continue
        genre = name[len(GENRE_MIX_PREFIX):]
        item_id = item.get("item_id", "")
        uri = item.get("uri", f"library://playlist/{item_id}")
        for spoken in (f"{genre} music", f"{genre} mix"):
            rows.append((item_id, "playlist", spoken, uri, normalize_for_matching(spoken), ""))
    return rows


def get_navidrome_auth() -> tuple[str, str, str] | None:
    """Resolve Navidrome Subsonic API credentials with container and host fallbacks."""
    auth_paths = (
        NAVIDROME_AUTH_PATH,
        f"{HOST_STORAGE_DIR}/navidrome_auth.json",
        os.path.expanduser("~/.config/navidrome/config.json"),
    )
    for p in auth_paths:
        if os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as f:
                    cfg: dict[str, Any] = json.load(f)
                url = str(cfg.get("url") or cfg.get("base_url") or "").rstrip("/")
                username = str(cfg.get("username") or cfg.get("user") or "")
                password = str(cfg.get("password") or "")
                if url and username and password:
                    return url, username, password
            except Exception as err:
                _LOGGER.debug("Could not read Navidrome auth file %s: %s", p, err)
    return None


def _subsonic_get(base_url: str, endpoint: str, common_params: str, extra: str = "") -> dict[str, Any]:
    """Fetch JSON payload from a Navidrome OpenSubsonic REST endpoint."""
    sep = f"{extra}&" if extra else ""
    url = f"{base_url}/rest/{endpoint}?{sep}{common_params}"
    req = urllib.request.Request(url, headers={"User-Agent": "resolve-mass/2.0"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        data: dict[str, Any] = json.loads(resp.read().decode("utf-8"))
        return data


def fetch_navidrome_catalog(
    auth: tuple[str, str, str],
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Fetch all catalog artists and playlists directly from Navidrome via OpenSubsonic API."""
    base_url, username, password = auth
    salt = secrets.token_hex(6)
    token = hashlib.md5((password + salt).encode("utf-8")).hexdigest()
    common_params = f"u={urllib.parse.quote(username, safe='')}&t={token}&s={salt}&v=1.16.1&c=resolve_mass&f=json"

    artists: list[dict[str, str]] = []
    playlists: list[dict[str, str]] = []

    for label, endpoint, extra, keys, dest in (
        ("artists", "search3", "query=%20&artistCount=10000", ("searchResult3", "artist"), artists),
        ("playlists", "getPlaylists", "", ("playlists", "playlist"), playlists),
    ):
        try:
            payload: Any = _subsonic_get(base_url, endpoint, common_params, extra).get("subsonic-response", {})
            for key in keys:
                payload = payload.get(key, {}) if isinstance(payload, dict) else []
            if isinstance(payload, list):
                for item in payload:
                    name = str(item.get("name", "")).strip()
                    if name:
                        dest.append({"name": name, "item_id": str(item.get("id", "")), "uri": name})
            _LOGGER.info("Fetched %d %s from Navidrome Subsonic API", len(dest), label)
        except Exception as err:
            _LOGGER.warning("Failed to fetch %s from Navidrome: %s", label, err)

    return artists, playlists


def get_mass_client_cls() -> Any:
    """Lazily import MusicAssistantClient to eliminate startup import penalty."""
    global _MusicAssistantClient
    if _MusicAssistantClient is not None:
        return _MusicAssistantClient
    try:
        _MusicAssistantClient = getattr(importlib.import_module("music_assistant_client"), "MusicAssistantClient", None)
        return _MusicAssistantClient
    except Exception as err:
        _LOGGER.error("Failed to lazily import music_assistant_client: %s", err)
        return None


def normalize_query(raw_query: str) -> str:
    """Clean voice transcription while preserving UTF-8 characters and recovering homophones."""
    q = raw_query.strip()
    q = "snow " + _RE_PLACE_NO.sub("", q, count=1) if _RE_PLACE_NO.search(q) else _RE_PLACE_PLATE.sub("", q, count=1)

    for pattern, repl in _PHONETIC_PATTERNS:
        q = pattern.sub(repl, q)
    for pattern, repl in _SYMBOL_PATTERNS:
        q = pattern.sub(repl, q)

    changed = True
    while changed:
        changed = False
        q = q.strip(" \t\r\n.,!?\"'")
        q_low = q.lower()
        for phrase in LEADING_PHRASES:
            if q_low.startswith(phrase + " "):
                q = q[len(phrase) + 1 :].strip()
                changed = True
                break
    q_low = q.lower()
    for phrase in TRAILING_PHRASES:
        if q_low.endswith(" " + phrase):
            q = q[: -len(phrase) - 1]
            break

    return q.strip(" \t\r\n.,!?\"'")


def normalize_for_matching(text: str) -> str:
    """Decompose diacritics, strip punctuation, and lowercase for internal matching."""
    ascii_clean = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("utf-8").lower()
    ascii_clean = _RE_APOSTROPHE.sub("", ascii_clean).replace("$", "s")
    ascii_clean = _RE_NON_MATCH_CHAR.sub(" ", ascii_clean)
    return " ".join(ascii_clean.split())


def _metaphone_normalized(norm: str) -> str:
    """Compute simplified metaphone key from already-normalized text."""
    s = _RE_NON_ALNUM.sub("", norm)
    if not s:
        return ""
    for pattern, repl in _METAPHONE_RULES:
        s = pattern.sub(repl, s)
    return s.upper()


class _QueryScorer:
    """Normalizes a query once and scores catalog names against it."""

    def __init__(self, query: str) -> None:
        """Cache the normalized query, its tokens, metaphone key and word-boundary pattern."""
        self.norm: str = normalize_for_matching(query)
        self.tokens: list[str] = sorted(self.norm.split())
        self.token_set: set[str] = set(self.tokens)
        self.meta: str = _metaphone_normalized(self.norm)
        self._word_re: re.Pattern[str] = re.compile(r"\b" + re.escape(self.norm) + r"\b")
        # The query is the cached second sequence here; these matchers only give quick_ratio() bounds
        self._seq_bound = difflib.SequenceMatcher(None, "", self.norm)
        self._meta_bound = difflib.SequenceMatcher(None, "", self.meta)

    def score(self, target: str, floor: float = 0.0) -> float:
        """Score a raw target name from 0 to 1, or return 0.0 once the fuzzy score cannot reach floor."""
        q = self.norm
        t = normalize_for_matching(target)
        if not q or not t:
            return 0.0
        if q == t:
            return 1.0

        t_tokens = sorted(t.split())
        if self.tokens == t_tokens:
            return 0.98

        if self.token_set.issubset(t_tokens):
            return 0.85 + (0.10 * (len(self.tokens) / float(len(t_tokens))))

        if self._word_re.search(t):
            return 0.82 + (0.13 * (len(q) / float(len(t))))

        # A name inside the query must be whole words, or "clairo" would match "Air"
        if q in t or f" {t} " in f" {q} ":
            sub_ratio = min(len(q), len(t)) / float(max(len(q), len(t)))
            if sub_ratio >= 0.35:
                return 0.85 + (0.15 * sub_ratio)

        # quick_ratio() is an upper bound of ratio(), so a name that cannot reach floor even with a
        # perfect metaphone match is dropped before the slow ratio() and metaphone calls
        self._seq_bound.set_seq1(t)
        if floor > 0.0 and (0.55 * self._seq_bound.quick_ratio()) + 0.45 < floor:
            return 0.0
        seq_ratio = difflib.SequenceMatcher(None, q, t).ratio()
        if floor > 0.0 and (0.55 * seq_ratio) + 0.45 < floor:
            return 0.0
        t_meta = _metaphone_normalized(t)
        meta_ratio = 0.0
        if self.meta and t_meta:
            self._meta_bound.set_seq1(t_meta)
            if floor > 0.0 and (0.55 * seq_ratio) + (0.45 * self._meta_bound.quick_ratio()) < floor:
                return 0.0
            meta_ratio = difflib.SequenceMatcher(None, self.meta, t_meta).ratio()
        return (0.55 * seq_ratio) + (0.45 * meta_ratio)


def get_mass_auth() -> tuple[str, str]:
    """Extract Music Assistant API token and URL from Home Assistant config."""
    cfg_path = get_effective_config_path()
    if not os.path.exists(cfg_path):
        raise RuntimeError(f"Config entries file not found at {cfg_path}")

    with open(cfg_path, encoding="utf-8") as f:
        data: dict[str, Any] = json.load(f)

    for entry in data.get("data", {}).get("entries", []):
        if entry.get("domain") == "music_assistant":
            token: str | None = entry.get("data", {}).get("token")
            url: str = entry.get("data", {}).get("url", "http://127.0.0.1:8095")
            if token and url:
                return url, token

    raise RuntimeError("Music Assistant credentials not found in Home Assistant configuration entries.")


def parse_track_by_artist(query: str) -> tuple[str, str] | None:
    """Parse 'track by artist' queries into discrete track and artist names."""
    match = _RE_TRACK_BY_ARTIST.match(query.strip())
    if not match:
        return None
    track_part = match.group("track").strip(" \t\r\n.,!?\"'")
    artist_part = match.group("artist").strip(" \t\r\n.,!?\"'")
    return (track_part, artist_part) if (track_part and artist_part) else None


def init_catalog_db(db_path: str) -> sqlite3.Connection:
    """Initialize SQLite FTS5 catalog database schema if not present."""
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    con = sqlite3.connect(db_path, timeout=CATALOG_WRITE_TIMEOUT_S)
    # WAL lets lookups keep reading the previous catalog while a rebuild writes the new one.
    # The setting is stored in the file, so this only changes it the first time.
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    cur = con.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS catalog_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id TEXT NOT NULL,
            media_type TEXT NOT NULL,
            name TEXT NOT NULL,
            uri TEXT NOT NULL,
            search_name TEXT NOT NULL,
            artist_name TEXT DEFAULT ''
        )
        """
    )
    cols = [r[1] for r in cur.execute("PRAGMA table_info(catalog_items)").fetchall()]
    if "artist_name" not in cols:
        cur.execute("ALTER TABLE catalog_items ADD COLUMN artist_name TEXT DEFAULT ''")
        cur.execute("DROP TABLE IF EXISTS items_fts")

    cur.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
            name,
            search_name,
            artist_name,
            content='catalog_items',
            content_rowid='id',
            tokenize='unicode61 remove_diacritics 2'
        )
        """
    )
    con.commit()
    return con


def sync_catalog_to_db(
    db_path: str,
    artists: Sequence[dict[str, str]],
    playlists: Sequence[dict[str, str]],
    albums: Sequence[dict[str, str]] = (),
) -> None:
    """Populate SQLite FTS5 database from artist, playlist, and album items."""
    rows_to_insert: list[tuple[str, str, str, str, str, str]] = []
    for media_type, items in (("artist", artists), ("playlist", playlists), ("album", albums)):
        for item in items:
            name = item["name"]
            item_id = item.get("item_id", "")
            uri = item.get("uri", f"library://{media_type}/{item_id}")
            artist_name = item.get("artist_name", "") if media_type == "album" else ""
            rows_to_insert.append((item_id, media_type, name, uri, normalize_for_matching(name), artist_name))
    rows_to_insert.extend(alias_rows(artists, playlists, load_artist_aliases(get_effective_aliases_path())))

    with contextlib.closing(init_catalog_db(db_path)) as con, con:
        con.execute("DELETE FROM catalog_items")
        con.execute("DELETE FROM sqlite_sequence WHERE name='catalog_items'")
        con.executemany(
            "INSERT INTO catalog_items (item_id, media_type, name, uri, search_name, artist_name) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            rows_to_insert,
        )
        con.execute("INSERT INTO items_fts(items_fts) VALUES('rebuild')")
    _LOGGER.info("Saved %d items to SQLite FTS5 catalog at %s", len(rows_to_insert), db_path)


def search_catalog_fts(
    db_path: str,
    query: str,
    media_type_hint: str | None = None,
    limit: int = 30,
) -> list[dict[str, Any]]:
    """Query SQLite FTS5 index for candidate retrieval."""
    if not os.path.exists(db_path):
        return []

    norm_q = normalize_for_matching(query)
    if not norm_q:
        return []

    tokens = [tok for tok in (_RE_NON_ALNUM.sub("", t) for t in _RE_WS.split(norm_q)) if tok]
    if not tokens:
        return []

    fts_expr = " AND ".join(f'"{t}"*' for t in tokens)
    type_clause = "AND c.media_type = ?" if media_type_hint in ("artist", "playlist", "album") else ""
    params: list[Any] = [fts_expr]
    if type_clause:
        params.append(media_type_hint)
    params.append(limit)

    sql = f"""
        SELECT c.name, c.uri, c.media_type, c.artist_name, rank
        FROM catalog_items c
        JOIN items_fts f ON c.id = f.rowid
        WHERE items_fts MATCH ? {type_clause}
        ORDER BY rank
        LIMIT ?
    """
    try:
        with contextlib.closing(
            sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=CATALOG_READ_TIMEOUT_S)
        ) as con:
            rows = con.execute(sql, params).fetchall()
        return [
            {
                "name": str(r[0]),
                "uri": str(r[1]),
                "media_type": str(r[2]),
                "artist_name": str(r[3]),
                "rank": float(r[4]),
            }
            for r in rows
        ]
    except Exception as err:
        _LOGGER.warning("SQLite FTS5 query failed: %s", err)
        return []


def match_local_catalog(
    cleaned_q: str,
    db_path: str,
    mode: str = "play",
    media_type_hint: str | None = None,
    min_confidence: float = 0.70,
) -> dict[str, Any] | None:
    """Evaluate candidates from SQLite FTS5 index using similarity scoring."""
    candidates = search_catalog_fts(db_path, cleaned_q, media_type_hint=media_type_hint, limit=35)
    score_q = cleaned_q
    if not candidates and not cleaned_q.startswith("snow "):
        alt_q = "snow " + cleaned_q
        candidates = search_catalog_fts(db_path, alt_q, media_type_hint=media_type_hint, limit=35)
        if candidates:
            score_q = alt_q

    scorer = _QueryScorer(score_q)
    best_candidate: dict[str, Any] | None = None
    best_score = 0.0
    for cand in candidates:
        cand_type = cand["media_type"]
        if mode == "shuffle" and media_type_hint != "album" and cand_type not in ("artist", "playlist"):
            continue
        score = scorer.score(cand["name"])
        tie_wins = (
            best_candidate is not None
            and abs(score - best_score) < 1e-9
            and _TYPE_PRIORITY.get(cand_type, 9) < _TYPE_PRIORITY.get(str(best_candidate["media_type"]), 9)
        )
        if score > best_score or tie_wins:
            best_score = score
            best_candidate = {
                "name": cand["name"],
                "uri": cand["uri"],
                "media_type": cand_type,
                "artist_name": cand.get("artist_name", ""),
                "score": score,
            }

    if best_candidate and best_score >= min_confidence:
        return best_candidate

    catalog_json = load_catalog_cache()
    if catalog_json:
        json_candidate = match_catalog_item(
            cleaned_q, catalog_json, media_type_hint=media_type_hint, min_confidence=min_confidence
        )
        if json_candidate and json_candidate.get("score", 0.0) > best_score:
            return json_candidate

    return None


def match_album_by_artist(title: str, artist: str, db_path: str, min_confidence: float = 0.85) -> dict[str, Any] | None:
    """Return the local album whose name matches title and whose album artist matches artist."""
    scorer = _QueryScorer(title)
    artist_norm = normalize_for_matching(artist)
    if not scorer.norm or not artist_norm:
        return None
    best: dict[str, Any] | None = None
    best_score = 0.0
    for cand in search_catalog_fts(db_path, title, media_type_hint="album", limit=35):
        cand_artist = normalize_for_matching(str(cand.get("artist_name", "")))
        if artist_norm != cand_artist and f" {artist_norm} " not in f" {cand_artist} ":
            continue
        score = scorer.score(cand["name"])
        if score > best_score:
            best_score = score
            best = {**cand, "score": score}
    return best if best_score >= min_confidence else None


def _genre_key(text: str) -> str:
    """Normalize a genre name so that "R&B", "R and B", and "r & b" are equal."""
    return " ".join(normalize_for_matching(text).replace("&", " and ").split())


def match_genre_mix(query: str, db_path: str, *, bare: bool = False) -> dict[str, Any] | None:
    """Return the genre mix for a request such as "some country music", "rnb mix", or "some jazz".

    The genre must match in full, so "Roxy Music" and "Some Girls" go to the normal search.
    A bare genre ("jazz") can also be an artist or a title, so it counts only with bare=True.
    """
    match = _RE_GENRE_REQUEST.match(_genre_key(query))
    if match is None or not (bare or match["some"] or match["kind"]):
        return None
    wanted = GENRE_SYNONYMS.get(match["genre"], match["genre"])
    for cand in search_catalog_fts(db_path, GENRE_MIX_PREFIX, media_type_hint="playlist", limit=100):
        name = str(cand["name"])
        if name.startswith(GENRE_MIX_PREFIX) and _genre_key(name[len(GENRE_MIX_PREFIX) :]) == wanted:
            return {**cand, "name": f"{name[len(GENRE_MIX_PREFIX) :]} music", "score": 1.0}
    return None


async def _paginate_library(
    fetcher: Callable[..., Coroutine[Any, Any, Sequence[Any]]],
    limit: int,
    *,
    include_artist: bool = False,
) -> list[dict[str, str]]:
    """Paginate a Music Assistant library endpoint into normalized item dicts."""
    items: list[dict[str, str]] = []
    offset = 0
    while True:
        chunk = await fetcher(limit=limit, offset=offset)
        if not chunk:
            break
        for obj in chunk:
            entry: dict[str, str] = {
                "name": str(obj.name).strip(),
                "item_id": str(obj.item_id),
                "uri": str(obj.uri),
            }
            if include_artist:
                artists = getattr(obj, "artists", None)
                entry["artist_name"] = str(artists[0].name).strip() if artists else ""
            items.append(entry)
        offset += len(chunk)
        if len(chunk) < limit:
            break
    return items


def _merge_navidrome_items(base: list[dict[str, str]], extra: Sequence[dict[str, str]], label: str) -> None:
    """Append deduplicated Navidrome items to a library list in place."""
    seen = {normalize_for_matching(item["name"]) for item in base}
    added = 0
    for item in extra:
        norm = normalize_for_matching(item["name"])
        if norm and norm not in seen:
            base.append(item)
            seen.add(norm)
            added += 1
    _LOGGER.info("Merged %d additional Navidrome %s (total: %d)", added, label, len(base))


async def refresh_catalog_cache(client: Any) -> dict[str, Any]:
    """Synchronize catalog items via Music Assistant API and Navidrome OpenSubsonic API."""
    _LOGGER.info("Refreshing local catalog cache via MA API and Navidrome OpenSubsonic...")
    artists = await _paginate_library(client.music.get_library_artists, 500)
    _LOGGER.info("Fetched %d primary library artists from Music Assistant", len(artists))

    albums = await _paginate_library(client.music.get_library_albums, 1000, include_artist=True)
    _LOGGER.info("Fetched %d library albums from Music Assistant", len(albums))

    playlists: list[dict[str, str]] = []
    try:
        raw_pls = await client.music.get_library_playlists(limit=1000)
        playlists = [
            {"name": str(p.name).strip(), "item_id": str(p.item_id), "uri": str(p.uri)}
            for p in raw_pls
        ]
    except Exception as pl_err:
        _LOGGER.warning("Could not fetch library playlists from MA: %s", pl_err)

    nav_auth = get_navidrome_auth()
    if nav_auth:
        nav_artists, nav_pls = fetch_navidrome_catalog(nav_auth)
        _merge_navidrome_items(artists, nav_artists, "catalog artists")
        _merge_navidrome_items(playlists, nav_pls, "playlists")

    sync_catalog_to_db(get_effective_db_path(), artists=artists, playlists=playlists, albums=albums)
    catalog: dict[str, Any] = {
        "timestamp": time.time(),
        "playlists": playlists,
        "artists": artists,
        "album_count": len(albums),
    }

    cache_path = get_effective_cache_path()
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    # Write a temporary file and rename it, so a lookup never reads a half-written cache
    tmp_path = f"{cache_path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(catalog, f, indent=2, ensure_ascii=False)
    os.replace(tmp_path, cache_path)

    _LOGGER.info("Catalog cache refreshed: %d artists, %d albums, %d playlists.", len(artists), len(albums), len(playlists))
    return catalog


def load_catalog_cache() -> dict[str, Any] | None:
    """Load cached catalog from local disk if available."""
    cache_path = get_effective_cache_path()
    if not os.path.exists(cache_path):
        return None
    try:
        with open(cache_path, encoding="utf-8") as f:
            data: dict[str, Any] = json.load(f)
            return data
    except Exception as err:
        _LOGGER.warning("Could not read catalog cache: %s", err)
        return None


def _best_match(items: Sequence[Any], scorer: _QueryScorer) -> tuple[Any | None, float]:
    """Return the highest-scoring item object and similarity score from a result list."""
    best_obj: Any | None = None
    best_score = 0.0
    for item in items:
        score = scorer.score(str(item.name))
        if score > best_score:
            best_score = score
            best_obj = item
    return best_obj, best_score


def _fmt_cand(item: Any, media_type: str, score: float) -> dict[str, Any]:
    """Format a Music Assistant item object into a candidate dict."""
    return {"name": str(item.name), "uri": str(item.uri), "media_type": media_type, "score": score}


def extract_best_candidate(
    res: Any,
    query: str,
    mode: str = "play",
    media_type_hint: str | None = None,
) -> dict[str, Any] | None:
    """Score search results and select the best matching candidate."""
    scorer = _QueryScorer(query)
    if not scorer.norm:
        return None

    allow_all = media_type_hint in (None, "", "auto")
    best_t, best_t_score = (
        _best_match(getattr(res, "tracks", None) or (), scorer)
        if (allow_all or media_type_hint in ("track", "song")) and mode != "shuffle"
        else (None, 0.0)
    )
    best_a, best_a_score = (
        _best_match(getattr(res, "artists", None) or (), scorer)
        if (allow_all or media_type_hint == "artist")
        else (None, 0.0)
    )
    best_alb, best_alb_score = (
        _best_match(getattr(res, "albums", None) or (), scorer)
        if (allow_all or media_type_hint == "album")
        else (None, 0.0)
    )
    best_p, best_p_score = (
        _best_match(getattr(res, "playlists", None) or (), scorer)
        if (allow_all or media_type_hint == "playlist")
        else (None, 0.0)
    )

    if mode == "shuffle":
        if best_a and best_a_score >= 0.70 and best_a_score >= best_p_score:
            return _fmt_cand(best_a, "artist", best_a_score)
        if best_p and best_p_score >= 0.70:
            return _fmt_cand(best_p, "playlist", best_p_score)
        if best_alb and best_alb_score >= 0.70:
            return _fmt_cand(best_alb, "album", best_alb_score)
        return None

    hinted = {
        "track": (best_t, best_t_score, "track", 0.75),
        "song": (best_t, best_t_score, "track", 0.75),
        "album": (best_alb, best_alb_score, "album", 0.70),
        "artist": (best_a, best_a_score, "artist", 0.70),
        "playlist": (best_p, best_p_score, "playlist", 0.70),
    }.get(media_type_hint or "")
    if hinted is not None:
        item, sc, mtype, thresh = hinted
        return _fmt_cand(item, mtype, sc) if (item and sc >= thresh) else None

    if best_a and best_a_score >= 0.85 and best_a_score >= best_t_score:
        return _fmt_cand(best_a, "artist", best_a_score)
    if best_t and best_t_score >= 0.75:
        return _fmt_cand(best_t, "track", best_t_score)
    if best_a and best_a_score >= 0.70 and best_a_score >= best_p_score:
        return _fmt_cand(best_a, "artist", best_a_score)
    if best_alb and best_alb_score >= 0.70:
        return _fmt_cand(best_alb, "album", best_alb_score)
    if best_p and best_p_score >= 0.70:
        return _fmt_cand(best_p, "playlist", best_p_score)
    return None


def match_catalog_item(
    query: str,
    catalog: dict[str, Any],
    media_type_hint: str | None = None,
    min_confidence: float = 0.75,
) -> dict[str, Any] | None:
    """Score a query against the cached JSON catalog and return the best candidate."""
    scorer = _QueryScorer(query)
    # The JSON cache holds no albums, so an album request must not fall back to an artist here
    if not scorer.norm or media_type_hint == "album":
        return None

    playlists: list[dict[str, str]] = catalog.get("playlists", [])
    artists: list[dict[str, str]] = catalog.get("artists", [])
    if media_type_hint == "playlist":
        checks = [(p, "playlist") for p in playlists]
    elif media_type_hint == "artist":
        checks = [(a, "artist") for a in artists]
    else:
        checks = [(a, "artist") for a in artists] + [(p, "playlist") for p in playlists]

    best_candidate: dict[str, Any] | None = None
    best_score = 0.0
    for item, m_type in checks:
        # A name scoring below the threshold, or not above the current best, can never be returned
        score = scorer.score(item["name"], floor=max(min_confidence, best_score))
        if score > best_score:
            best_score = score
            best_candidate = {"name": item["name"], "uri": item["uri"], "media_type": m_type, "score": score}

    return best_candidate if (best_candidate and best_score >= min_confidence) else None


async def _search_with_snow_fallback(
    client: Any,
    query: str,
    *,
    library_only: bool,
    limit: int,
    mode: str,
    media_type: str | None,
) -> dict[str, Any] | None:
    """Search Music Assistant API and retry once with a 'snow ' prefix for STT homophones."""
    res = await client.music.search(query, library_only=library_only, limit=limit)
    cand = extract_best_candidate(res, query, mode=mode, media_type_hint=media_type)
    if cand is None and not query.startswith("snow "):
        alt_q = "snow " + query
        res_alt = await client.music.search(alt_q, library_only=library_only, limit=limit)
        cand = extract_best_candidate(res_alt, alt_q, mode=mode, media_type_hint=media_type)
    return cand


def _candidate_result(candidate: dict[str, Any], mode: str) -> dict[str, Any]:
    """Build the success result for a catalog or search candidate."""
    name = str(candidate["name"])
    uri = str(candidate["uri"])
    action_word = "Now shuffling" if mode == "shuffle" else "Now playing"
    return _make_result(
        "success", f"{action_word} {name}.",
        resolved_name=name, media_type=str(candidate["media_type"]), media_id=uri,
        artist=str(candidate.get("artist_name", "")), uri=uri, mode=mode,
    )


async def resolve_query(query: str, mode: str = "play", media_type: str | None = None) -> dict[str, Any]:
    """Resolve a music query to a Music Assistant item; the Home Assistant script starts playback."""
    cleaned_q = normalize_query(query)
    _LOGGER.info("Processing query: raw='%s' -> cleaned='%s' [Mode: %s, Type: %s]", query, cleaned_q, mode, media_type)

    if not cleaned_q:
        return _make_result("error", "Empty music query provided.")

    if media_type in (None, "", "auto", "playlist") and cleaned_q.lower() in GENERIC_LIBRARY_QUERIES:
        _LOGGER.info("Generic request '%s' -> shuffle the whole library", query)
        return _make_result(
            "success", f"Now shuffling {LIBRARY_SHUFFLE_NAME}.",
            resolved_name=LIBRARY_SHUFFLE_NAME, media_type="playlist", media_id=LIBRARY_SHUFFLE_URI,
            uri=LIBRARY_SHUFFLE_URI, mode="shuffle",
        )

    db_path = get_effective_db_path()
    if media_type in (None, "", "auto", "playlist"):
        genre_mix = match_genre_mix(cleaned_q, db_path)
        if genre_mix is not None:
            _LOGGER.info("Resolved genre mix: '%s' -> %s", query, genre_mix["uri"])
            # The mixes have a fixed order for a week, so a request always shuffles them
            return _candidate_result(genre_mix, "shuffle")

    track_by_artist = (
        parse_track_by_artist(cleaned_q) if media_type in (None, "", "auto", "track", "song", "album") else None
    )
    if track_by_artist is not None and os.path.exists(db_path):
        title_part, artist_part = track_by_artist
        # A name that contains "by" ("Stand by Me") wins when it matches as a whole
        whole = (
            match_local_catalog(cleaned_q, db_path, mode=mode, media_type_hint=media_type, min_confidence=0.95)
            if media_type not in ("track", "song")
            else None
        )
        if whole is not None:
            return _candidate_result(whole, mode)
        # A near-exact artist only: the scorer accepts substrings, so "Me" would match "Mez"
        artist_cand = match_local_catalog(artist_part, db_path, mode="play", media_type_hint="artist", min_confidence=0.97)
        if artist_cand is None:
            track_by_artist = None
        else:
            resolved_artist = str(artist_cand["name"])
            # "OK Computer by Radiohead" is an album. Check albums before a track is assumed.
            if media_type not in ("track", "song"):
                album = match_album_by_artist(title_part, resolved_artist, db_path)
                if album is not None:
                    _LOGGER.info("Resolved album-by-artist: '%s' -> %s", query, album["uri"])
                    return _candidate_result(album, mode)
            track_by_artist = (title_part, resolved_artist)
    if media_type == "album":
        track_by_artist = None

    local_cand: dict[str, Any] | None = None
    if os.path.exists(db_path) and media_type not in ("track", "song") and track_by_artist is None:
        candidate = match_local_catalog(cleaned_q, db_path, mode=mode, media_type_hint=media_type)
        # An artist or album with exactly this name wins over a bare genre. "Jazzy" does not.
        same_name = candidate is not None and _genre_key(str(candidate["name"])) == _genre_key(cleaned_q)
        if media_type in (None, "", "auto", "playlist") and not same_name:
            genre_mix = match_genre_mix(cleaned_q, db_path, bare=True)
            if genre_mix is not None:
                return _candidate_result(genre_mix, "shuffle")
        if candidate is not None:
            # The local catalog holds no tracks. A fuzzy match without a media type is kept, and
            # the library search below can still find a better track ("Song 2").
            exact = float(candidate.get("score", 0.0)) >= 0.95
            if exact or mode == "shuffle" or media_type not in (None, "", "auto"):
                return _candidate_result(candidate, mode)
            local_cand = candidate

    client_cls = get_mass_client_cls()
    if client_cls is None:
        if local_cand is not None:
            return _candidate_result(local_cand, mode)
        return _make_result("error", "Music Assistant client library not available.")

    url, token = get_mass_auth()

    async def _remote_resolve() -> dict[str, Any]:
        async with client_cls(url, None, token) as client:
            if track_by_artist is not None:
                track_part, artist_part = track_by_artist
                artist_item = await client.music.get_item_by_name(name=artist_part, media_type="artist")
                resolved_artist = str(artist_item.name) if artist_item else artist_part
                full_title = f"{track_part} by {resolved_artist}"
                resolved_track = await client.music.get_item_by_name(name=track_part, artist=resolved_artist, media_type="track")
                target = str(resolved_track.uri) if (resolved_track and resolved_track.uri) else track_part
                if target == track_part:
                    # Music Assistant searches the name and artist again at playback; the worker reports a failure
                    _LOGGER.warning("No track '%s' by '%s' found; passing the name to Music Assistant", track_part, resolved_artist)
                return _make_result(
                    "success", f"Now playing {full_title}.",
                    resolved_name=full_title, media_type="track", media_id=target,
                    artist=resolved_artist, uri=target, mode=mode,
                )

            _LOGGER.info("Searching library (fast path) for '%s'...", cleaned_q)
            found = await _search_with_snow_fallback(
                client, cleaned_q, library_only=True, limit=10, mode=mode, media_type=media_type
            )
            if local_cand is not None and (
                found is None or float(found.get("score", 0.0)) <= float(local_cand.get("score", 0.0))
            ):
                return _candidate_result(local_cand, mode)
            if found is None:
                _LOGGER.info("No library match for '%s'; querying external providers...", cleaned_q)
                found = await _search_with_snow_fallback(
                    client, cleaned_q, library_only=False, limit=5, mode=mode, media_type=media_type
                )
            if found is None:
                _LOGGER.warning("Zero matches found for query '%s'.", query)
                target_desc = "track" if media_type == "track" else "artist or album"
                return _make_result("not_found", f"I couldn't find the {target_desc} {query} in Music Assistant.")

            _LOGGER.info(
                "Resolved '%s' -> %s '%s' (%s) [Score: %.2f]",
                query, found["media_type"], found["name"], found["uri"], found.get("score", 0.0),
            )
            return _candidate_result(found, mode)

    try:
        return await asyncio.wait_for(_remote_resolve(), timeout=8.0)
    except TimeoutError:
        _LOGGER.warning("Music Assistant remote search timed out after 8.0s for query '%s'.", query)
        if local_cand is not None:
            return _candidate_result(local_cand, mode)
        return _make_result("error", "Music Assistant search timed out.")


def main() -> None:
    """CLI entrypoint for standalone execution or testing."""
    parser = argparse.ArgumentParser(description="Music Assistant Fuzzy Resolver for Argus-7 and Home Assistant")
    parser.add_argument("--query", "-q", type=str, default="", help="Music query string")
    # Home Assistant passes --speaker and --dry-run; its play_music_worker script starts playback
    parser.add_argument("--speaker", "-s", type=str, default="", help="Target speaker entity (not used here)")
    parser.add_argument("--mode", "-m", type=str, choices=["play", "shuffle"], default="play", help="Playback mode")
    parser.add_argument("--media-type", "-t", type=str, default=None, help="Media type hint ('track', 'artist', 'album', or 'playlist')")
    parser.add_argument("--sync-cache", action="store_true", help="Synchronize local catalog cache only")
    parser.add_argument("--dry-run", action="store_true", help="Accepted for Home Assistant; nothing is played here")
    args = parser.parse_args()

    if args.sync_cache:
        client_cls = get_mass_client_cls()
        if client_cls is None:
            print(json.dumps({"status": "error", "message": "music_assistant_client not available."}))
            sys.exit(1)
        try:
            url, token = get_mass_auth()

            async def _sync() -> None:
                async with client_cls(url, None, token) as c:
                    await refresh_catalog_cache(c)

            asyncio.run(_sync())
        except Exception as err:
            _LOGGER.error("Catalog sync failed: %s", err)
            print(json.dumps({"status": "error", "message": f"Catalog sync failed: {err}"}))
            sys.exit(1)
        print(json.dumps({"status": "synced", "message": "Catalog cache and SQLite FTS5 database updated."}))
        return

    if not args.query:
        print(json.dumps({"status": "error", "message": "No query provided."}))
        sys.exit(1)

    try:
        result = asyncio.run(resolve_query(query=args.query, mode=args.mode, media_type=args.media_type))
    except Exception as err:
        _LOGGER.exception("Unhandled exception in resolve_query: %s", err)
        result = _make_result("error", f"Resolver exception: {err}")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
