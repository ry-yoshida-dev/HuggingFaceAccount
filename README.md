# HuggingFaceAccount

## Overview

`hugging_face_account` manages Hugging Face Hub access from inside a program instead of environment variables and
global state. `HubSettings` holds the token source, endpoint, cache directory, and offline mode, and turns them into
the typed arguments of each library call, so settings with different tokens, caches, or offline modes work side by
side in one process. The settings are a configuration file section as they are, which names a token source but
never a token; a token the program holds is given at run time with `with_token`. `HubAccount` tells which account a token belongs to, whether a repository can be downloaded or
needs a login or its owner's approval, and where an access request stands, and logs in with the browser or a token
stored where `hf auth login` stores it. Importing the package loads neither `huggingface_hub` nor `transformers`.

| Call | token | endpoint | cache | offline |
| ---- | ----- | -------- | ----- | ------- |
| `hf_hub_download`, `snapshot_download` | per call | per call | per call | per call (`local_files_only`) |
| `HfApi` | per client | per client | not used | refused: every method sends requests |
| `from_pretrained` of `transformers` | per call | `HF_ENDPOINT` only | per call | per call; `pretrained_keywords` gives the location too, offline a cached folder that sends no request |
| `HubAccount` | per account | per account; browser logins `HF_ENDPOINT` only | not used | per account: nothing is sent |

| Token source | Token sent |
| ------------ | ---------- |
| `CredentialSource.ENVIRONMENT` (default) | `HF_TOKEN` or `HUGGING_FACE_HUB_TOKEN` (`token_variable_names`), else the stored login, as `huggingface_hub` resolves it |
| `CredentialSource.STORED` | The stored login of `hf auth login`; `HF_TOKEN` is ignored |
| `CredentialSource.ANONYMOUS` | None |
| `with_token(token)` | A token the program holds, replacing the source |

Limits that belong to the libraries, not to this package:

- `transformers` reads the endpoint only from `HF_ENDPOINT` when `huggingface_hub` is imported; `pretrained_keywords`
  raises `UnsupportedEndpointError` for any other endpoint instead of loading from the wrong Hub.
- Offline, `from_pretrained(..., local_files_only=True)` still starts a background request converting a checkpoint
  cached only as `pytorch_model.bin` to safetensors; `pretrained_keywords` passes the cached snapshot folder instead,
  which sends no request.
- The browser login of `huggingface_hub` asks only the endpoint of `HF_ENDPOINT`; `start_browser_login` raises
  `UnsupportedEndpointError` for any other endpoint. A cancelled login ends at its next poll, about five seconds.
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
import huggingface_hub

from hugging_face_account import AccessToken, HubSettings

settings = HubSettings(cache_directory="/data/hf-cache")
path = huggingface_hub.hf_hub_download(repo_id="owner/model", filename="config.json", **settings.download_keywords())

ci = HubSettings(is_offline=True).with_token(AccessToken.parse(secret_from_vault))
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

settings = DictConfigHandler(cfg=cfg).build_dataclass(HubSettings, key="hub")
from_vault = settings.with_token(AccessToken.parse(secret_from_vault))
```

Load a `transformers` model, from the cache alone when offline, and manage repositories:

```python
from transformers import AutoModel

model = AutoModel.from_pretrained(**settings.pretrained_keywords("facebook/sam3", revision="main"))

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
