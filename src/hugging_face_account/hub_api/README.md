# hub_api

## Overview

The Hub API routes an account needs, sent to the endpoint of its settings with a bounded wait, and their answers.

## Components

| Component | Description |
| --------- | ----------- |
| [client.py](./client.py) | `HubApiClient`: `whoami`, access checks, and repository gating. |
| [access_check.py](./access_check.py) | `AccessCheck`: answer of an access check with the message of a refusal. |
| [access_outcome.py](./access_outcome.py) | `AccessOutcome`: allowed, gated, not found, or token rejected. |
