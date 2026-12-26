# access

## Overview

What the Hub answers about downloading the files of a repository.

## Components

| Component | Description |
| --------- | ----------- |
| [status.py](./status.py) | `AccessStatus`: granted, login needed, approval needed, not found, or unknown. |
| [request.py](./request.py) | `AccessRequest`: whether the account asked for access and whether the owner declined. |
| [gating.py](./gating.py) | `Gating`: not gated, approved automatically, or approved by hand. |
