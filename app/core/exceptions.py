"""Domain-specific exceptions."""


class SDMError(Exception):
    """Base exception for expected application failures."""


class MetadataError(SDMError):
    """Remote metadata could not be resolved."""


class RemoteFileChangedError(SDMError):
    """A partial file no longer matches the remote resource."""


class DownloadPaused(SDMError):
    """Internal control-flow signal for a paused task."""


class DownloadCanceled(SDMError):
    """Internal control-flow signal for a canceled task."""


class IntegrityError(SDMError):
    """The completed file failed an integrity check."""
