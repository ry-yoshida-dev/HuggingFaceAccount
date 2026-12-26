# keywords

## Overview

Keyword arguments of library calls taken from `HubSettings`, unpacked into the call and checked by type checkers.

## Components

| Component | Description |
| --------- | ----------- |
| [download.py](./download.py) | `DownloadKeywords`: token, endpoint, cache directory, and offline mode of `hf_hub_download` and `snapshot_download`. |
| [pretrained.py](./pretrained.py) | `PretrainedKeywords`: location, revision, token, cache directory, and offline mode of `from_pretrained`. |
