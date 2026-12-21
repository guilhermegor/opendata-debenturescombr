"""Structural DB-API 2.0 types shared by every layer that touches a connection.

Drivers (``sqlite3``, ``psycopg``, ``mysql.connector``, ``pyodbc``, ``oracledb``) do not share a
base class, so a connection used to be typed ``Any``. These ``Protocol`` classes name the
subset of PEP 249 the template actually calls, so a misuse (a missing ``commit``, a typo in
``fetchone``) is a type error while any driver's object is still accepted.

A row cell is ``object``, never ``Any``: the caller narrows before use.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from types import TracebackType
from typing import Protocol, Self, runtime_checkable


QueryParams = Sequence[object] | Mapping[str, object]
Row = Sequence[object]


@runtime_checkable
class DbResultCursor(Protocol):
    """The part of a cursor needed to read an executed query's result."""

    @property
    def description(self) -> Sequence[Sequence[object]] | None:
        """Column metadata of the last query, ``None`` when it returned no rows."""
        ...

    def fetchall(self) -> Sequence[Row]:
        """Return every remaining row.

        Returns
        -------
        Sequence of Row
            The rows not yet fetched, in result order.
        """
        ...


@runtime_checkable
class DbCursor(DbResultCursor, Protocol):
    """The cursor surface the template calls."""

    @property
    def rowcount(self) -> int:
        """Rows affected by the last statement."""
        ...

    def execute(self, operation: str, parameters: QueryParams = ..., /) -> object:  # noqa: PLR0917 -- PEP 249 cursor.execute
        """Run one statement.

        Parameters
        ----------
        operation : str
            The SQL text to run.
        parameters : QueryParams
            Values bound to the statement's placeholders.

        Returns
        -------
        object
            Driver-defined; the template ignores it.
        """
        ...

    def fetchone(self) -> Row | None:
        """Return the next row, or ``None`` when exhausted.

        Returns
        -------
        Row or None
            The next row, or ``None`` once the result is exhausted.
        """
        ...

    def __iter__(self) -> Iterator[Row]:
        """Iterate the remaining rows."""
        ...

    def close(self) -> object:
        """Release the cursor.

        Returns
        -------
        object
            Driver-defined; the template ignores it.
        """
        ...


@runtime_checkable
class DbConnection(Protocol):
    """The connection surface the template calls."""

    def cursor(self) -> DbCursor:
        """Open a cursor.

        Returns
        -------
        DbCursor
            A new cursor on this connection.
        """
        ...

    def commit(self) -> object:
        """Commit the open transaction.

        Returns
        -------
        object
            Driver-defined; the template ignores it.
        """
        ...

    def close(self) -> object:
        """Release the connection.

        Returns
        -------
        object
            Driver-defined; the template ignores it.
        """
        ...


@runtime_checkable
class DbManagedCursor(DbCursor, Protocol):
    """A cursor usable as a context manager (``with conn.cursor() as cur``)."""

    def __enter__(self) -> Self:
        """Enter the cursor scope."""
        ...

    def __exit__(  # noqa: PLR0917 -- context-manager protocol
        self,
        type_exc: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
        /,
    ) -> object:
        """Leave the cursor scope."""
        ...


@runtime_checkable
class DbManagedConnection(DbConnection, Protocol):
    """A connection usable as a context manager (``with conn:``)."""

    def cursor(self) -> DbManagedCursor:
        """Open a context-manager cursor.

        Returns
        -------
        DbManagedCursor
            A new cursor on this connection, usable in a ``with`` block.
        """
        ...

    def __enter__(self) -> Self:
        """Enter the connection scope."""
        ...

    def __exit__(  # noqa: PLR0917 -- context-manager protocol
        self,
        type_exc: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
        /,
    ) -> object:
        """Leave the connection scope."""
        ...
