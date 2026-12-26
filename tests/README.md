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
| [recording_store.py](./recording_store.py) | `RecordingStore`: stored login recording whether reads may renew the token. |
| [test_access_token.py](./test_access_token.py) | Masking, parsing, and fingerprints of tokens. |
| [test_credentials.py](./test_credentials.py) | Sources of each credential and whether a login changes them. |
| [test_token_store.py](./test_token_store.py) | Files and format of the stored login, and logout. |
| [test_hub_settings.py](./test_hub_settings.py) | Arguments of downloads, `from_pretrained`, and `HfApi`, offline snapshots, and concurrent settings. |
| [test_hub_config.py](./test_hub_config.py) | Configuration sections built into settings, token sources, refused tokens, and early validation. |
| [test_hub_account_access.py](./test_hub_account_access.py) | Access, access requests, gating, identity, offline settings, and the unreachable period. |
| [test_hub_account_login.py](./test_hub_account_login.py) | Token and browser logins, refused logins, cancellation, expiry, and logout. |
| [test_hub_api_client.py](./test_hub_api_client.py) | Timeouts, server errors, and routes of the Hub API client. |
| [test_package_import.py](./test_package_import.py) | Importing the package loads neither `huggingface_hub` nor `transformers`. |
