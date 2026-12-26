# errors

## Overview

Errors raised by settings and accounts.

## Components

| Component | Description |
| --------- | ----------- |
| [access.py](./access.py) | `RepositoryAccessError`: a repository needs a login or its owner's approval. |
| [offline.py](./offline.py) | `HubOfflineError`: a request was not sent because the settings are offline. |
| [unreachable.py](./unreachable.py) | `HubUnreachableError`: the Hub could not be reached in time. |
| [response.py](./response.py) | `HubResponseError`: the Hub answered otherwise than expected. |
| [token_rejected.py](./token_rejected.py) | `TokenRejectedError`: the Hub does not accept a token. |
| [login_not_effective.py](./login_not_effective.py) | `LoginNotEffectiveError`: logging in or out would not change the token of the settings. |
| [login_denied.py](./login_denied.py) | `LoginDeniedError`: the user denied a browser login. |
| [login_expired.py](./login_expired.py) | `LoginExpiredError`: a browser login code expired. |
| [login_cancelled.py](./login_cancelled.py) | `LoginCancelledError`: waiting for a browser login was cancelled. |
| [endpoint.py](./endpoint.py) | `UnsupportedEndpointError`: a library or a browser login cannot use the endpoint of the settings. |
| [not_cached.py](./not_cached.py) | `SnapshotNotCachedError`: a revision is not completely in the cache. |
