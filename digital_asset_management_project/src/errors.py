class AssetError(Exception):
    """Base exception for asset operations."""


class ValidationError(AssetError):
    """Raised when asset data is invalid."""


class DuplicateAssetError(AssetError):
    """Raised when the same binary asset already exists."""


class DuplicateVersionError(AssetError):
    """Raised when a new version is identical to the current version."""


class AssetNotFoundError(AssetError):
    """Raised when an asset cannot be found."""
