import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

import huggingface_hub
import pytest
from huggingface_hub import constants
from huggingface_hub.errors import LocalEntryNotFoundError
from recording_store import RecordingStore

from hugging_face_account import (
    AccessToken,
    AnonymousCredential,
    DownloadKeywords,
    GivenCredential,
    HubOfflineError,
    HubSettings,
    SnapshotNotCachedError,
    StoredCredential,
    TokenStore,
    UnsupportedEndpointError,
)

REPOSITORY = "owner/model"
COMMIT_HASH = "0123456789abcdef0123456789abcdef01234567"


def cache_repository(cache_directory: Path) -> Path:
    repository: Path = cache_directory / ("models--" + REPOSITORY.replace("/", "--"))
    snapshot: Path = repository / "snapshots" / COMMIT_HASH
    snapshot.mkdir(parents=True)
    (repository / "refs").mkdir()
    _ = (repository / "refs" / "main").write_text(COMMIT_HASH)
    _ = (snapshot / "config.json").write_text("{}")
    return snapshot


def from_pretrained(
    pretrained_model_name_or_path: str,
    *,
    token: str | bool | None = None,
    cache_dir: str | os.PathLike[str] | None = None,
    local_files_only: bool = False,
    revision: str = "main",
    torch_dtype: str = "auto",
) -> tuple[str, str | bool | None, str | os.PathLike[str] | None, bool, str, str]:
    """Stand-in with the signature ``transformers`` gives these arguments."""
    return pretrained_model_name_or_path, token, cache_dir, local_files_only, revision, torch_dtype


class TestHubSettings:
    """
    Settings reach the library calls only through their arguments.

    The token is a string or ``False``, never ``None``; the endpoint, cache, and offline mode go per call; and two
    settings used at once do not interfere.
    """

    def test_download_keywords_carry_every_setting(self, tmp_path: Path) -> None:
        settings: HubSettings = HubSettings(
            credential=GivenCredential(AccessToken("hf_given")),
            endpoint="https://mirror.example/",
            cache_directory=tmp_path,
            is_offline=True,
        )
        assert settings.endpoint == "https://mirror.example"
        assert settings.download_keywords() == DownloadKeywords(
            token="hf_given", endpoint="https://mirror.example", cache_dir=tmp_path, local_files_only=True
        )

    def test_no_token_is_false_so_libraries_never_fall_back(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("HF_TOKEN", "hf_environment")
        TokenStore().save(AccessToken("hf_stored"), "laptop")
        assert HubSettings(credential=AnonymousCredential()).download_keywords()["token"] is False
        assert HubSettings(credential=StoredCredential()).download_keywords()["token"] == "hf_stored"
        assert HubSettings().download_keywords()["token"] == "hf_environment"

    def test_hf_hub_download_reads_the_cache_of_the_settings_offline(self, tmp_path: Path) -> None:
        snapshot: Path = cache_repository(tmp_path / "cache")
        offline: HubSettings = HubSettings(cache_directory=tmp_path / "cache", is_offline=True)
        path: str = huggingface_hub.hf_hub_download(
            repo_id=REPOSITORY, filename="config.json", **offline.download_keywords()
        )
        assert Path(path) == snapshot / "config.json"
        with pytest.raises(LocalEntryNotFoundError):
            _ = huggingface_hub.hf_hub_download(
                repo_id=REPOSITORY, filename="model.safetensors", **offline.download_keywords()
            )

    def test_offline_and_online_settings_do_not_interfere(self, tmp_path: Path) -> None:
        environment: dict[str, str] = dict(os.environ)
        is_offline_before: bool = constants.HF_HUB_OFFLINE
        online: HubSettings = HubSettings(
            credential=GivenCredential(AccessToken("hf_a")), cache_directory=tmp_path / "a"
        )
        offline: HubSettings = HubSettings(
            credential=AnonymousCredential(), cache_directory=tmp_path / "b", is_offline=True
        )
        with ThreadPoolExecutor(max_workers=2) as executor:
            answers: list[DownloadKeywords] = list(executor.map(HubSettings.download_keywords, [online, offline] * 50))
        assert answers[0] == DownloadKeywords(
            token="hf_a", endpoint=None, cache_dir=tmp_path / "a", local_files_only=False
        )
        assert answers[1] == DownloadKeywords(
            token=False, endpoint=None, cache_dir=tmp_path / "b", local_files_only=True
        )
        assert all(answer == answers[index % 2] for index, answer in enumerate(answers))
        assert constants.HF_HUB_OFFLINE == is_offline_before
        assert dict(os.environ) == environment

    def test_with_offline_copies(self) -> None:
        settings: HubSettings = HubSettings()
        assert settings.with_offline(True).is_offline
        assert not settings.is_offline

    def test_pretrained_keywords_fit_from_pretrained(self, tmp_path: Path) -> None:
        settings: HubSettings = HubSettings(
            credential=GivenCredential(AccessToken("hf_given")), cache_directory=tmp_path
        )
        load: Callable[..., object] = partial(from_pretrained, torch_dtype="float16")
        assert load(REPOSITORY, revision="v1", **settings.pretrained_keywords()) == (
            REPOSITORY,
            "hf_given",
            tmp_path,
            False,
            "v1",
            "float16",
        )

    def test_pretrained_keywords_refuse_an_endpoint_transformers_cannot_use(self) -> None:
        with pytest.raises(UnsupportedEndpointError):
            _ = HubSettings(endpoint="https://mirror.example").pretrained_keywords()
        assert HubSettings(endpoint=constants.ENDPOINT).pretrained_keywords()["local_files_only"] is False

    def test_offline_pretrained_location_is_the_cached_snapshot(self, tmp_path: Path) -> None:
        snapshot: Path = cache_repository(tmp_path / "cache")
        settings: HubSettings = HubSettings(cache_directory=tmp_path / "cache")
        assert settings.pretrained_location(REPOSITORY) == REPOSITORY
        assert settings.with_offline(True).pretrained_location(REPOSITORY) == str(snapshot)
        assert settings.with_offline(True).pretrained_location(str(snapshot)) == str(snapshot)
        assert settings.local_snapshot(REPOSITORY, revision=COMMIT_HASH) == snapshot

    def test_uncached_snapshot_is_told(self, tmp_path: Path) -> None:
        with pytest.raises(SnapshotNotCachedError):
            _ = HubSettings(cache_directory=tmp_path, is_offline=True).pretrained_location(REPOSITORY)
        with pytest.raises(ValueError):
            _ = HubSettings(cache_directory=tmp_path).local_snapshot("not/a/valid--id")

    def test_api_carries_token_and_endpoint_and_refuses_offline(self) -> None:
        api: huggingface_hub.HfApi = HubSettings(
            credential=GivenCredential(AccessToken("hf_given")), endpoint="https://mirror.example"
        ).api(library_name="model-downloader")
        assert api.token == "hf_given"
        assert api.endpoint == "https://mirror.example"
        assert api.library_name == "model-downloader"
        assert HubSettings(credential=AnonymousCredential()).api().token is False
        with pytest.raises(HubOfflineError):
            _ = HubSettings(is_offline=True).api()

    def test_offline_settings_never_renew_the_stored_token(self) -> None:
        store: RecordingStore = RecordingStore()
        _ = HubSettings(credential=StoredCredential(store), is_offline=True).download_keywords()
        _ = HubSettings(credential=StoredCredential(store)).download_keywords()
        assert store.reads == [False, True]

    @pytest.mark.parametrize("endpoint", ["huggingface.co", "ftp://huggingface.co", "https://"])
    def test_invalid_endpoint_is_refused(self, endpoint: str) -> None:
        with pytest.raises(ValueError):
            _ = HubSettings(endpoint=endpoint)
