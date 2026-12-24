"""Multi-layer SQL statement validator (lexer-based, independent of sqlparse).

Security posture:
- Does NOT rely on sqlparse alone; uses a strict character-level SQL lexer that
  handles single/double-quoted literals, rejects SQL comments, rejects stacked
  statements, enforces SELECT/WITH-only read queries, blocks dangerous keywords
  and SQLite internal tables, and enforces a strict row LIMIT.
- Optional sqlparse check is layered only as an extra sanity check if installed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import FrozenSet, List, Optional, Tuple

from src.config import MAX_QUERY_ROWS, MAX_SQL_LENGTH

try:
    import sqlparse
except ImportError:
    sqlparse = None


FORBIDDEN_KEYWORDS: FrozenSet[str] = frozenset(
    {
        "INSERT",
        "UPDATE",
        "DELETE",
        "DROP",
        "ALTER",
        "CREATE",
        "REPLACE",
        "TRUNCATE",
        "ATTACH",
        "DETACH",
        "PRAGMA",
        "VACUUM",
        "REINDEX",
        "ANALYZE",
        "BEGIN",
        "COMMIT",
        "ROLLBACK",
        "SAVEPOINT",
        "RELEASE",
        "TRIGGER",
        "EXPLAIN",
        "LOAD_EXTENSION",
        "GRANT",
        "REVOKE",
    }
)

FORBIDDEN_IDENTIFIERS: FrozenSet[str] = frozenset(
    {
        "sqlite_master",
        "sqlite_schema",
        "sqlite_temp_master",
        "sqlite_temp_schema",
        "sqlite_stat1",
        "sqlite_stat2",
        "sqlite_stat3",
        "sqlite_stat4",
        "sqlite_sequence",
    }
)

_TRAILING_LIMIT_RE = re.compile(
    r"(?is)\bLIMIT\s+(?P<limit>\d+)(?:\s*(?:OFFSET\s+\d+|,\s*\d+))?\s*$"
)


class SQLValidationError(ValueError):
    """Raised when a SQL statement fails security or syntax validation."""


@dataclass(frozen=True)
class Token:
    """Simple lexical token produced by the deterministic SQL scanner."""

    kind: str  # WORD | STRING | IDENT | NUMBER | SYMBOL
    value: str


def _tokenize_sql(sql: str) -> List[Token]:
    """Scan SQL into tokens, rejecting comments and unclosed quotes."""
    tokens: List[Token] = []
    i = 0
    n = len(sql)

    while i < n:
        ch = sql[i]

        if ch.isspace():
            i += 1
            continue

        # Block line comments and block comments explicitly
        if ch == "-" and i + 1 < n and sql[i + 1] == "-":
            raise SQLValidationError("SQL comments ('--') are not allowed.")
        if ch == "/" and i + 1 < n and sql[i + 1] == "*":
            raise SQLValidationError("SQL block comments ('/* */') are not allowed.")

        # Quoted strings or quoted identifiers
        if ch in ("'", '"', "`"):
            quote = ch
            start = i
            i += 1
            closed = False
            while i < n:
                if sql[i] == quote:
                    if i + 1 < n and sql[i + 1] == quote:
                        i += 2
                        continue
                    i += 1
                    closed = True
                    break
                i += 1
            if not closed:
                raise SQLValidationError("Unclosed quoted string or identifier in SQL.")
            kind = "STRING" if quote == "'" else "IDENT"
            tokens.append(Token(kind=kind, value=sql[start:i]))
            continue

        if ch.isdigit():
            start = i
            while i < n and (sql[i].isdigit() or sql[i] == "."):
                i += 1
            tokens.append(Token(kind="NUMBER", value=sql[start:i]))
            continue

        if ch.isalpha() or ch == "_":
            start = i
            while i < n and (sql[i].isalnum() or sql[i] == "_"):
                i += 1
            tokens.append(Token(kind="WORD", value=sql[start:i]))
            continue

        tokens.append(Token(kind="SYMBOL", value=ch))
        i += 1

    return tokens


def _strip_optional_trailing_semicolon(sql: str, tokens: List[Token]) -> Tuple[str, List[Token]]:
    """Allow at most one trailing semicolon; reject stacked multi-statements."""
    semicolon_indices = [idx for idx, tok in enumerate(tokens) if tok.kind == "SYMBOL" and tok.value == ";"]
    if not semicolon_indices:
        return sql.strip(), tokens

    if len(semicolon_indices) > 1 or semicolon_indices[0] != len(tokens) - 1:
        raise SQLValidationError("Multiple SQL statements or mid-query semicolons are not allowed.")

    stripped = sql.rstrip()
    if stripped.endswith(";"):
        stripped = stripped[:-1].rstrip()
    return stripped, tokens[:-1]


def _enforce_row_limit(cleaned_sql: str, max_rows: int) -> str:
    """Ensure the top-level query enforces at most max_rows rows."""
    match = _TRAILING_LIMIT_RE.search(cleaned_sql)
    if match:
        requested = int(match.group("limit"))
        if requested <= max_rows:
            return cleaned_sql
        # Wrap rather than blindly rewriting to preserve OFFSET/subquery semantics safely
        return f"SELECT * FROM ({cleaned_sql}) AS _bounded_query LIMIT {max_rows}"

    # Check if there is any top-level LIMIT (e.g., inside parens doesn't count as outer limit)
    # Wrapping guarantees outer ordering is preserved in SQLite when no outer LIMIT exists.
    return f"SELECT * FROM ({cleaned_sql}) AS _bounded_query LIMIT {max_rows}"


def validate_readonly_sql(sql: str, max_rows: int = MAX_QUERY_ROWS) -> str:
    """Validate and normalize a read-only SQLite SELECT/WITH query.

    Args:
        sql: Candidate SQL string.
        max_rows: Maximum allowed output rows (capped by MAX_QUERY_ROWS).

    Returns:
        Normalized, validated SQL string with an enforced outer LIMIT.

    Raises:
        SQLValidationError: If the SQL violates any read-only security rule.
    """
    if not isinstance(sql, str):
        raise SQLValidationError("SQL query must be a string.")

    raw = sql.strip()
    if not raw:
        raise SQLValidationError("SQL query cannot be empty.")
    if len(raw) > MAX_SQL_LENGTH:
        raise SQLValidationError(f"SQL query exceeds maximum allowed length ({MAX_SQL_LENGTH} chars).")
    if "\x00" in raw:
        raise SQLValidationError("Null bytes are not permitted in SQL.")

    bounded_max = max(1, min(int(max_rows), MAX_QUERY_ROWS))

    tokens = _tokenize_sql(raw)
    cleaned_sql, tokens = _strip_optional_trailing_semicolon(raw, tokens)
    if not tokens:
        raise SQLValidationError("SQL query contains no executable tokens.")

    if sqlparse is not None:
        parsed = [stmt for stmt in sqlparse.parse(cleaned_sql) if str(stmt).strip()]
        if len(parsed) != 1:
            raise SQLValidationError("Exactly one SQL statement is allowed.")

    first = tokens[0]
    if first.kind != "WORD" or first.value.upper() not in {"SELECT", "WITH"}:
        raise SQLValidationError("Only SELECT or WITH (CTE) read-only queries are permitted.")

    has_select = first.value.upper() == "SELECT"
    for tok in tokens:
        if tok.kind == "WORD":
            upper_val = tok.value.upper()
            lower_val = tok.value.lower()
            if upper_val == "SELECT":
                has_select = True
            if upper_val in FORBIDDEN_KEYWORDS:
                raise SQLValidationError(f"Forbidden SQL keyword detected: {upper_val}")
            if lower_val in FORBIDDEN_IDENTIFIERS:
                raise SQLValidationError(f"Access to internal SQLite table '{lower_val}' is forbidden.")
        elif tok.kind == "IDENT":
            unquoted = tok.value[1:-1].strip().lower()
            if unquoted in FORBIDDEN_IDENTIFIERS:
                raise SQLValidationError(f"Access to internal SQLite table '{unquoted}' is forbidden.")

    if not has_select:
        raise SQLValidationError("WITH clause must contain a SELECT query.")

    return _enforce_row_limit(cleaned_sql, bounded_max)
