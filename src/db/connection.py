"""Read-only SQLite query execution with engine-level authorizer & timeout guards."""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, FrozenSet, List, Optional, Tuple

from src.config import MAX_QUERY_ROWS, PROJECT_ROOT, QUERY_TIMEOUT_SECONDS
from src.db.schema import ALLOWED_DB_OBJECTS
from src.security.sql_validator import validate_readonly_sql


ALLOWED_SQLITE_FUNCTIONS: FrozenSet[str] = frozenset(
    {
        "abs",
        "avg",
        "cast",
        "coalesce",
        "count",
        "date",
        "datetime",
        "group_concat",
        "ifnull",
        "iif",
        "instr",
        "julianday",
        "length",
        "like",
        "lower",
        "ltrim",
        "max",
        "min",
        "nullif",
        "round",
        "rtrim",
        "strftime",
        "substr",
        "substring",
        "sum",
        "time",
        "total",
        "trim",
        "typeof",
        "upper",
    }
)


class DatabaseSecurityError(RuntimeError):
    """Raised when database path validation or read-only policy checks fail."""


class QueryExecutionError(RuntimeError):
    """Raised when validated SQL execution fails or times out."""


@dataclass(frozen=True)
class QueryResult:
    """Structured result returned by read-only SQL execution."""

    columns: Tuple[str, ...]
    rows: List[Tuple[Any, ...]]
    row_count: int
    truncated: bool
    execution_ms: float
    validated_sql: str


def _validate_db_path(db_path: Path, allowed_root: Optional[Path] = PROJECT_ROOT) -> Path:
    """Verify database file exists and resolves inside allowed_root when provided."""
    resolved = Path(db_path).resolve()
    if allowed_root is not None:
        root_resolved = Path(allowed_root).resolve()
        try:
            resolved.relative_to(root_resolved)
        except ValueError as exc:
            raise DatabaseSecurityError(
                f"Database path '{resolved}' is outside allowed project directory '{root_resolved}'."
            ) from exc

    if not resolved.exists() or not resolved.is_file():
        raise FileNotFoundError(f"SQLite database not found at: {resolved}")

    if resolved.suffix.lower() not in {".db", ".sqlite", ".sqlite3"}:
        raise DatabaseSecurityError("Database file must have a .db, .sqlite, or .sqlite3 extension.")

    return resolved


def _readonly_authorizer(
    action: int,
    arg1: Optional[str],
    arg2: Optional[str],
    db_name: Optional[str],
    source: Optional[str],
) -> int:
    """SQLite C-level authorizer callback restricting execution to safe reads."""
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK

    if action == sqlite3.SQLITE_READ:
        if db_name not in (None, "main"):
            return sqlite3.SQLITE_DENY
        # Subqueries / CTEs may pass None or empty table names in some SQLite versions
        if not arg1:
            return sqlite3.SQLITE_OK
        if arg1 in ALLOWED_DB_OBJECTS:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    if action == sqlite3.SQLITE_FUNCTION:
        func_name = (arg2 or arg1 or "").lower()
        if func_name in ALLOWED_SQLITE_FUNCTIONS:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    return sqlite3.SQLITE_DENY


_DEFAULT_ALLOWED_ROOT: Any = object()


def _resolve_allowed_root(allowed_root: Any) -> Optional[Path]:
    if allowed_root is _DEFAULT_ALLOWED_ROOT:
        return PROJECT_ROOT
    return allowed_root


def open_readonly_connection(
    db_path: Path,
    allowed_root: Any = _DEFAULT_ALLOWED_ROOT,
) -> sqlite3.Connection:
    """Open a strictly read-only SQLite connection with query_only + authorizer."""
    resolved = _validate_db_path(db_path, allowed_root=_resolve_allowed_root(allowed_root))
    uri = f"file:{resolved.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=2.0, check_same_thread=False)
    try:
        # Must execute read-only/tuning PRAGMAs before installing the strict authorizer
        conn.execute("PRAGMA query_only = ON;")
        conn.execute("PRAGMA temp_store = MEMORY;")
        conn.execute("PRAGMA cache_size = -16384;")
        # Read-only file-backed pages reduce random I/O during multi-table Olist joins.
        # SQLite caps this per connection and may disable mapping on unsupported builds.
        conn.execute("PRAGMA mmap_size = 201326592;")
        conn.set_authorizer(_readonly_authorizer)
    except Exception:
        conn.close()
        raise
    return conn


def execute_readonly_query(
    db_path: Path,
    sql: str,
    max_rows: int = MAX_QUERY_ROWS,
    timeout_seconds: float = QUERY_TIMEOUT_SECONDS,
    allowed_root: Any = _DEFAULT_ALLOWED_ROOT,
    params: Tuple[Any, ...] = (),
) -> QueryResult:
    """Validate SQL and execute it safely against a read-only SQLite connection."""
    validated_sql = validate_readonly_sql(sql, max_rows=max_rows)
    effective_max = max(1, min(int(max_rows), MAX_QUERY_ROWS))
    effective_timeout = max(0.1, float(timeout_seconds))

    conn = open_readonly_connection(db_path, allowed_root=_resolve_allowed_root(allowed_root))
    start_time = time.monotonic()

    def _progress_check() -> int:
        if (time.monotonic() - start_time) > effective_timeout:
            return 1  # Non-zero aborts SQLite VM with OperationalError: interrupted
        return 0

    conn.set_progress_handler(_progress_check, 50000)
    try:
        cursor = conn.cursor()
        cursor.execute(validated_sql, params)
        columns = tuple(desc[0] for desc in (cursor.description or ()))
        fetched = cursor.fetchmany(effective_max + 1)
        truncated = len(fetched) > effective_max
        rows = fetched[:effective_max]
        elapsed_ms = round((time.monotonic() - start_time) * 1000.0, 2)
        return QueryResult(
            columns=columns,
            rows=rows,
            row_count=len(rows),
            truncated=truncated,
            execution_ms=elapsed_ms,
            validated_sql=validated_sql,
        )
    except sqlite3.Error as exc:
        raise QueryExecutionError(f"Read-only query execution failed: {exc}") from exc
    finally:
        conn.set_progress_handler(None, 0)
        conn.close()
