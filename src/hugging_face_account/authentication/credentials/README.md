# credentials

## Overview

Sources of the token settings send to the Hub.

## Components

| Component | Description |
| --------- | ----------- |
| [stored.py](./stored.py) | `StoredCredential`: the stored login of `hf auth login`, ignoring `HF_TOKEN`. |
| [environment.py](./environment.py) | `EnvironmentCredential`: `HF_TOKEN` or `HUGGING_FACE_HUB_TOKEN`, else the stored login. |
| [given.py](./given.py) | `GivenCredential`: a token the program holds. |
| [anonymous.py](./anonymous.py) | `AnonymousCredential`: no token. |
