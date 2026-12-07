"""Public document, token, and syntax tree models."""

import dataclasses
import enum
import json
from collections.abc import Callable
from typing import TypedDict, Unpack, override

from jsonc_document.types import Scalar, Value

__all__ = (
    "Document",
    "ErrorKind",
    "JSONCDecodeError",
    "Node",
    "Token",
    "TokenKind",
    # Older pickles look up the original constructor by module and name.
    "_restore_error",
)


_REDUCE_EXCEPTION: Callable[[BaseException], str | tuple[object, ...]] = (
    BaseException.__reduce__
)


class TokenKind(enum.Enum):
    """The lexical categories retained in a document."""

    PUNCTUATION = enum.auto()
    STRING = enum.auto()
    LITERAL = enum.auto()
    NUMBER = enum.auto()
    COMMENT = enum.auto()
    WHITESPACE = enum.auto()


@dataclasses.dataclass(frozen=True, slots=True)
class Token:
    """A token's original spelling and half-open Unicode source span."""

    kind: TokenKind
    text: str
    start: int
    end: int
    value: Scalar


@dataclasses.dataclass(frozen=True, slots=True)
class Node:
    """
    A value and its syntax tree, retaining object keys in source order.

    ``children`` contains array elements or object member values.
    ``keys`` is empty for arrays and scalars. Collection delimiters are
    included in the node's half-open source span.
    """

    value: Value
    start: int
    end: int
    children: tuple["Node", ...]
    keys: tuple[Token, ...]
    commas: tuple[Token, ...]


@dataclasses.dataclass(frozen=True, slots=True)
class Document:
    """
    A parsed JSONC source snapshot with every lexical token retained.

    Mutating a returned Python collection does not rewrite source text.
    Source editing is outside the document API.
    """

    source: str
    root: Node
    tokens: tuple[Token, ...]

    @property
    def value(self) -> Value:
        """Return the decoded Python value."""
        return self.root.value

    @property
    def comments(self) -> tuple[Token, ...]:
        """Return line and block comments in source order."""
        return tuple(
            token for token in self.tokens if token.kind == TokenKind.COMMENT
        )

    def to_source(self) -> str:
        """Return the original source, preserving all spelling and spacing."""
        return self.source


class ErrorKind(enum.Enum):
    """Structured error categories for applications adapting
    diagnostics.
    """

    SYNTAX = enum.auto()
    DUPLICATE_KEY = enum.auto()
    NUMBER_RANGE = enum.auto()
    INTEGER_DIGITS = enum.auto()
    DEPTH = enum.auto()


class _ErrorDetails(TypedDict):
    """Source information for a decoding error."""

    message: str
    source: str
    position: int
    reason: ErrorKind


class JSONCDecodeError(json.JSONDecodeError):
    """
    A syntax or data-policy error with original source coordinates.

    ``pos`` is a zero-based character offset. ``lineno`` and ``colno``
    are one-based and recognize CR, LF, and CRLF.
    """

    reason: ErrorKind
    lineno: int
    colno: int
    args: tuple[object, ...]

    @override
    def __reduce__(self) -> str | tuple[object, ...]:
        """Preserve instance fields using the built-in exception
        reducer.
        """
        return _REDUCE_EXCEPTION(self)

    def __init__(
        self, *formatted: str, **details: Unpack[_ErrorDetails]
    ) -> None:
        """Record a structured failure at its original source location."""
        if len(formatted) != 0:
            # Pickle reapplies the original fields after this constructor.
            (display_message,) = formatted
            self.reason = ErrorKind.SYNTAX
            super().__init__(msg=display_message, doc="", pos=0)
            self.lineno = 1
            self.colno = 1
            self.args = (display_message,)
            return
        message = details["message"]
        source = details["source"]
        position = details["position"]
        self.reason = details["reason"]
        super().__init__(msg=message, doc=source, pos=position)
        prefix = source[:position].replace("\r\n", "\n")
        for ending in ("\r",):
            prefix = prefix.replace(ending, "\n")
        self.lineno = prefix.count("\n") + 1
        self.colno = len(prefix.rsplit(sep="\n", maxsplit=1)[-1]) + 1
        display_message = (
            f"{message}: line {self.lineno} column {self.colno} "
            f"(char {position})"
        )
        self.args = (display_message,)


def _restore_error(
    message: str, source: str, position: int, reason: ErrorKind
) -> JSONCDecodeError:
    """Restore an exception serialized with an older package version."""
    return JSONCDecodeError(
        message=message, source=source, position=position, reason=reason
    )
