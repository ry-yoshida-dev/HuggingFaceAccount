class HubOfflineError(ConnectionError):
    """A request to the Hub was not sent, because the settings it would use are offline."""
