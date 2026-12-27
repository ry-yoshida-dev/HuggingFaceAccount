# Changelog

All notable changes are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/); before 1.0.0, a minor version may break
the API.

## [Unreleased]

## [0.4.0] - 2026-12-28

### Changed

- **Breaking:** classes named after an action or a value are named after what they do. The old names are gone:

| Before | After |
| ------ | ----- |
| `RepositoryId` | `RepositoryIdValidator` |

## [0.3.0] - 2026-12-27

### Changed

- **Breaking:** `HubAccount` runs browser logins with the device code flow of `huggingface_hub` instead of its own:
  - `start_browser_login` raises `UnsupportedEndpointError` when the endpoint of the settings is not the one of
    `HF_ENDPOINT`, the only one that flow can ask.
  - A cancelled login ends at the next poll the Hub answers, about five seconds, instead of at once.
  - `transport`, `clock`, and `timeout_seconds` no longer apply to the device code requests, which go through the HTTP
    client of `huggingface_hub` and wait at most `HF_HUB_DOWNLOAD_TIMEOUT`; `HF_HUB_OFFLINE` refuses them with
    `HubOfflineError`.
  - The lifetime of the code is counted from `finish_browser_login`; the Hub still ends an expired code.

### Removed

- **Breaking:** `AccountIdentity.full_name`, `organizations`, and `token_role`.
- **Breaking:** the `oauth_client_id` argument of `HubAccount`, whose client is `HF_DEVICE_CODE_OAUTH_CLIENT_ID`, and
  `HubAccount.SLOW_DOWN_SECONDS`.
- **Breaking:** `BrowserLogin.device_code`, `interval_seconds`, `deadline`, and `wait`; `device` holds the answer of
  the Hub.

## [0.2.1] - 2026-12-27

### Fixed

- `HubSettings.pretrained_keywords` resolved a token for a local folder and for the cached snapshot read offline,
  reading the stored login and possibly refreshing it over the network, although the token is never sent. It now
  gives `token=False` for every local load.

## [0.2.0] - 2026-12-26

### Added

- `HubSettings.with_token(token)` sends a token the program holds. The token is not a dataclass field, so no
  constructor, configuration, `repr`, comparison, or `dataclasses.asdict` carries it; `with_offline` keeps it.
- `HubSettings.is_login_effective` and `HubSettings.cache_path`.
- `CredentialSource.resolve` and `CredentialSource.is_login_effective`, which read the environment variables and the
  stored login themselves.
- `RepositoryType.from_api_collection`, the inverse of `api_collection`.

### Changed

- **Breaking:** `HubSettings` is a configuration file section as it is: `credential: CredentialSource`,
  `token_variable_names`, `endpoint`, `cache_directory: str | None`, and `is_offline`. `cache_directory` is a
  string; `cache_path` gives it as a `Path`.
- **Breaking:** `HubSettings.pretrained_keywords(name_or_path, *, revision=None)` returns every argument of
  `from_pretrained`, the location and revision included: an existing local folder as it is, the cached snapshot
  when offline, else the repository id. `AutoModel.from_pretrained(location, revision=..., **keywords)` becomes
  `AutoModel.from_pretrained(**settings.pretrained_keywords(name, revision=...))`. `PretrainedKeywords` gains
  `pretrained_model_name_or_path` and `revision`.

### Removed

- **Breaking:** `HubConfig`; build `HubSettings` from the same section, and replace `to_settings(credential=...)`
  with `with_token(...)`.
- **Breaking:** `Credential`, `EnvironmentCredential`, `StoredCredential`, `GivenCredential`, and
  `AnonymousCredential`; `HubSettings(credential=CredentialSource.STORED)` replaces `StoredCredential()`, and so on,
  and `HubSettings(...).with_token(token)` replaces `GivenCredential(token)`;
  `EnvironmentCredential.DEFAULT_VARIABLE_NAMES` is `HubSettings.DEFAULT_TOKEN_VARIABLE_NAMES`.
- **Breaking:** `HubSettings.pretrained_location`; `pretrained_keywords` gives the location.
