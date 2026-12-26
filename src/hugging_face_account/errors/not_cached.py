class SnapshotNotCachedError(FileNotFoundError):
    """A repository revision is not in the Hugging Face cache, so it cannot be used offline."""
