# authentication

## Overview

Access tokens, where settings take them from, the login stored where `hf auth login` stores it, and browser logins.

## Components

| Component | Description |
| --------- | ----------- |
| [access_token.py](./access_token.py) | `AccessToken`: a token kept out of `repr`, `str`, and logs. |
| [credential.py](./credential.py) | `Credential`: where the token sent to the Hub comes from. |
| [credential_source.py](./credential_source.py) | `CredentialSource`: environment, stored login, or anonymous, as a configuration names the token source. |
| [credentials/](./credentials/README.md) | Stored login, environment, given token, or no token. |
| [token_store.py](./token_store.py) | `TokenStore`: reads, stores, and removes the login in the files and format of `hf auth login`. |
| [browser_login.py](./browser_login.py) | `BrowserLogin`: code and page of a browser login waiting for approval, cancellable from any thread. |
| [token_grant.py](./token_grant.py) | `TokenGrant`: access token, refresh token, and lifetime issued by a browser login. |
