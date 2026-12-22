"""Domain-specific errors shown to application users without tracebacks."""


class DatasetLoadError(Exception):
    """Raised when a supported dataset cannot be loaded safely."""

