# tests

## Overview

Unit tests run against a mock Hub transport, a local server that never answers, and a temporary stored login, without
network access and without reading the real token.

## Components

| Component | Description |
| --------- | ----------- |
| [conftest.py](./conftest.py) | Points the stored login to a temporary folder and hides token environment variables. |
| [fake_hub.py](./fake_hub.py) | `FakeHub`: tokens, a gated repository, refusals, and device login polls behind a mock transport. |
| [silent_handler.py](./silent_handler.py) | `SilentHandler`: local server handler that never answers. |
| [test_access_token.py](./test_access_token.py) | Masking, parsing, and fingerprints of tokens. |
| [test_credentials.py](./test_credentials.py) | What each token source reads, given tokens, and whether a login changes them. |
| [test_token_store.py](./test_token_store.py) | Files and format of the stored login, and logout. |
| [test_hub_settings.py](./test_hub_settings.py) | Arguments of downloads, `from_pretrained`, and `HfApi`, offline snapshots, concurrent settings, and configuration sections that never hold a token. |
| [test_hub_account_access.py](./test_hub_account_access.py) | Access, access requests, gating, identity, offline settings, and the unreachable period. |
| [test_hub_account_login.py](./test_hub_account_login.py) | Token and browser logins, refused logins and endpoints, failures, cancellation, expiry, and logout. |
| [test_hub_api_client.py](./test_hub_api_client.py) | Timeouts, server errors, unusable answers, and routes of the Hub API client. |
| [test_repository_type.py](./test_repository_type.py) | Repository kinds and the API collections listing them. |
| [test_repository_id_validator.py](./test_repository_id_validator.py) | Repository ids the Hub takes, and others. |
| [test_errors.py](./test_errors.py) | Access errors and the identity of an account. |
| [test_package_import.py](./test_package_import.py) | Importing the package loads neither `huggingface_hub` nor `transformers`. |
