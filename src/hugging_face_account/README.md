# hugging_face_account

## Overview

Settings of Hugging Face Hub calls as objects, the typed arguments they give each library call, and the account of
some settings: identity, access to repositories, and login.

## Components

| Component | Description |
| --------- | ----------- |
| [settings.py](./settings.py) | `HubSettings`: token source, endpoint, cache directory, and offline mode, a configuration file section as it is, turned into download and `from_pretrained` arguments, an `HfApi`, or a cached snapshot folder; a token the program holds is given at run time. |
| [account.py](./account.py) | `HubAccount`: identity, access to repositories, access requests, gating, token and browser login, and logout, remembering an unreachable Hub for a while. |
| [account_identity.py](./account_identity.py) | `AccountIdentity`: account name and token name of a `whoami` answer. |
| [repository_type.py](./repository_type.py) | `RepositoryType`: model, dataset, or Space, and the Hub API collection listing each. |
| [repository_id_validator.py](./repository_id_validator.py) | `RepositoryIdValidator`: validation of repository ids. |
| [access/](./access/README.md) | Whether a repository can be downloaded, where an access request stands, and how it is gated. |
| [authentication/](./authentication/README.md) | Tokens, token sources, the stored login, and browser logins. |
| [keywords/](./keywords/README.md) | Typed keyword arguments of `huggingface_hub` downloads and `from_pretrained`. |
| [hub_api/](./hub_api/README.md) | Client of the Hub API routes an account needs, with its own timeout and endpoint. |
| [errors/](./errors/README.md) | Errors of access, offline settings, the Hub, tokens, logins, endpoints, and the cache. |
