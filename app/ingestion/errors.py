"""Ingestion errors.

One base class (IngestionError) lets callers catch every ingestion problem in
one place. In Phase 2 the upload route turns these into HTTP 4xx responses
with the message shown to the user, so messages are written for end users.
"""


class IngestionError(Exception):
    """Base class: the document could not be ingested."""


class InvalidPDFError(IngestionError):
    """The bytes are not a readable PDF."""


class EncryptedPDFError(IngestionError):
    """The PDF is password-protected."""


class NoTextLayerError(IngestionError):
    """The PDF has no extractable text (e.g. a scan): OCR would be needed."""


class TooManyPagesError(IngestionError):
    """The PDF is longer than the configured limit."""
