class HubUnreachableError(ConnectionError):
    """The Hub could not be reached: no connection, a proxy failure, or no answer before the timeout."""
