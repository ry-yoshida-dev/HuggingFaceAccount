# HuggingFaceAccount

## Overview

`hugging_face_account` manages Hugging Face Hub access from inside a program instead of environment variables and
global state. `HubSettings` holds the token source, endpoint, cache directory, and offline mode, and turns them into
the typed arguments of each library call, so settings with different tokens, caches, or offline modes work side by
side in one process; `HubConfig` is the same settings as a configuration file section, which names a token source
but never a token. `HubAccount` tells which account a token belongs to, whether a repository can be downloaded or
needs a login or its owner's approval, and where an access request stands, and logs in with the browser or a token
stored where `hf auth login` stores it. Importing the package loads neither `huggingface_hub` nor `transformers`.

| Call | token | endpoint | cache | offline |
| ---- | ----- | -------- | ----- | ------- |
| `hf_hub_download`, `snapshot_download` | per call | per call | per call | per call (`local_files_only`) |
| `HfApi` | per client | per client | not used | refused: every method sends requests |
| `from_pretrained` of `transformers` | per call | `HF_ENDPOINT` only | per call | per call; `pretrained_location` sends no request at all |
| `HubAccount` | per account | per account | not used | per account: nothing is sent |

| Credential | Token sent |
| ---------- | ---------- |
| `EnvironmentCredential` (default) | `HF_TOKEN` or `HUGGING_FACE_HUB_TOKEN`, else the stored login, as `huggingface_hub` resolves it |
| `StoredCredential` | The stored login of `hf auth login`; `HF_TOKEN` is ignored |
| `GivenCredential` | A token the program holds |
| `AnonymousCredential` | None |

Limits that belong to the libraries, not to this package:

- `transformers` reads the endpoint only from `HF_ENDPOINT` when `huggingface_hub` is imported; `pretrained_keywords`
  raises `UnsupportedEndpointError` for any other endpoint instead of loading from the wrong Hub.
- Offline, `from_pretrained(..., local_files_only=True)` still starts a background request converting a checkpoint
  cached only as `pytorch_model.bin` to safetensors; `pretrained_location` passes the cached snapshot folder instead,
  which sends no request.
- The stored login lives where `huggingface_hub` was told at import (`HF_HOME`, `HF_TOKEN_PATH`), one per process.
  Renewing a stored browser-login token close to expiry goes to the endpoint of `HF_ENDPOINT`, and never happens
  while the settings are offline.

Module details are in [src/hugging_face_account/](src/hugging_face_account/README.md).

## Installation

```bash
uv add "hugging-face-account @ git+https://github.com/ry-yoshida-dev/HuggingFaceAccount"
```

## Usage

Download with settings instead of `HF_TOKEN`, `HF_ENDPOINT`, `HF_HUB_CACHE`, or `HF_HUB_OFFLINE`:

```python
from pathlib import Path

import huggingface_hub

from hugging_face_account import AccessToken, GivenCredential, HubSettings

settings = HubSettings(cache_directory=Path("/data/hf-cache"))
path = huggingface_hub.hf_hub_download(repo_id="owner/model", filename="config.json", **settings.download_keywords())

ci = HubSettings(credential=GivenCredential(AccessToken.parse(secret_from_vault)), is_offline=True)
folder = huggingface_hub.snapshot_download("owner/model", **ci.download_keywords())
```

Build the settings from a configuration file, such as a Hydra config, with
[DictConfigHandler](https://github.com/ry-yoshida-dev/DictConfigHandler). The `hub` section names where the token
comes from (`environment`, `stored`, or `anonymous`) and never holds a token; pass a token the program holds in code:

```yaml
hub:
  credential: environment
  token_variable_names: [HF_TOKEN, HUGGING_FACE_HUB_TOKEN]
  endpoint: null
  cache_directory: /data/hf-cache
  is_offline: false
```

```python
from dictconfig_handler import DictConfigHandler

from hugging_face_account import HubConfig

config = DictConfigHandler(cfg=cfg).build_dataclass(HubConfig, key="hub")
settings = config.to_settings()
from_vault = config.to_settings(credential=GivenCredential(AccessToken.parse(secret_from_vault)))
```

Load a `transformers` model, from the cache alone when offline, and manage repositories:

```python
from transformers import AutoModel

location = settings.pretrained_location("facebook/sam3", revision="main")
model = AutoModel.from_pretrained(location, revision="main", **settings.pretrained_keywords())

api = settings.api(library_name="model-downloader")
api.create_repo("me/mirror", exist_ok=True)
```

Check access and log in:

```python
from hugging_face_account import AccessStatus, AccessToken, HubAccount

with HubAccount(settings) as account:
    match account.access_to("facebook/sam3"):
        case AccessStatus.LOGIN_NEEDED:
            login = account.start_browser_login()
            print(f"Open {login.verification_url} and approve {login.user_code}")
            identity = account.finish_browser_login(login)
        case AccessStatus.APPROVAL_NEEDED:
            print(account.access_request("facebook/sam3"), account.gating("facebook/sam3"))
        case _:
            pass
    account.log_in_with_token(AccessToken.parse(pasted_text))
    account.log_out()
```
