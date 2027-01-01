import dataclasses
import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

import huggingface_hub
import pytest
from dataclass_initializer import DataclassInitializer
from huggingface_hub import constants
from huggingface_hub.errors import LocalEntryNotFoundError
from omegaconf import OmegaConf

from hugging_face_account import (
    AccessToken,
    CredentialSource,
    DownloadKeywords,
    HubOfflineError,
    HubSettings,
    PretrainedKeywords,
    SnapshotNotCachedError,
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


def recording_reads(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    """Record whether each read of the stored login may renew the token, with nobody logged in."""
    reads: list[bool] = []

    def read(_: TokenStore, *, is_refreshed: bool) -> AccessToken | None:
        reads.append(is_refreshed)
        return None

    monkeypatch.setattr(TokenStore, "read", read)
    return reads


class TestHubSettings:
    """
    Settings reach the library calls only through their arguments.

    The token is a string or ``False``, never ``None``; the endpoint, cache, and offline mode go per call; and two
    settings used at once do not interfere.
    """

    def test_download_keywords_carry_every_setting(self, tmp_path: Path) -> None:
        settings: HubSettings = HubSettings(
            endpoint="https://mirror.example/", cache_directory=str(tmp_path), is_offline=True
        ).with_token(AccessToken("hf_given"))
        assert settings.endpoint == "https://mirror.example"
        assert settings.download_keywords() == DownloadKeywords(
            token="hf_given", endpoint="https://mirror.example", cache_dir=tmp_path, local_files_only=True
        )

    def test_no_token_is_false_so_libraries_never_fall_back(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("HF_TOKEN", "hf_environment")
        TokenStore().save(AccessToken("hf_stored"), "laptop")
        assert HubSettings(credential=CredentialSource.ANONYMOUS).download_keywords()["token"] is False
        assert HubSettings(credential=CredentialSource.STORED).download_keywords()["token"] == "hf_stored"
        assert HubSettings().download_keywords()["token"] == "hf_environment"

    def test_hf_hub_download_reads_the_cache_of_the_settings_offline(self, tmp_path: Path) -> None:
        snapshot: Path = cache_repository(tmp_path / "cache")
        offline: HubSettings = HubSettings(cache_directory=str(tmp_path / "cache"), is_offline=True)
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
        online: HubSettings = HubSettings(cache_directory=str(tmp_path / "a")).with_token(AccessToken("hf_a"))
        offline: HubSettings = HubSettings(
            credential=CredentialSource.ANONYMOUS, cache_directory=str(tmp_path / "b"), is_offline=True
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

    def test_with_offline_copies_and_keeps_a_given_token(self) -> None:
        settings: HubSettings = HubSettings().with_token(AccessToken("hf_given"))
        assert settings.with_offline(True).is_offline
        assert settings.with_offline(True).token() == AccessToken("hf_given")
        assert not settings.is_offline

    def test_pretrained_keywords_fit_from_pretrained(self, tmp_path: Path) -> None:
        settings: HubSettings = HubSettings(cache_directory=str(tmp_path)).with_token(AccessToken("hf_given"))
        load: Callable[..., object] = partial(from_pretrained, torch_dtype="float16")
        assert load(**settings.pretrained_keywords(REPOSITORY, revision="v1")) == (
            REPOSITORY,
            "hf_given",
            tmp_path,
            False,
            "v1",
            "float16",
        )
        assert settings.pretrained_keywords(REPOSITORY)["revision"] == "main"

    def test_pretrained_keywords_refuse_an_endpoint_transformers_cannot_use(self, tmp_path: Path) -> None:
        with pytest.raises(UnsupportedEndpointError):
            _ = HubSettings(endpoint="https://mirror.example").pretrained_keywords(REPOSITORY)
        assert HubSettings(endpoint=constants.ENDPOINT).pretrained_keywords(REPOSITORY)["local_files_only"] is False
        local: PretrainedKeywords = HubSettings(endpoint="https://mirror.example").pretrained_keywords(str(tmp_path))
        assert local["pretrained_model_name_or_path"] == str(tmp_path)

    def test_local_folder_is_loaded_without_requests(self, tmp_path: Path) -> None:
        keywords: PretrainedKeywords = HubSettings().pretrained_keywords(str(tmp_path), revision="v1")
        assert keywords["pretrained_model_name_or_path"] == str(tmp_path)
        assert keywords["local_files_only"]
        assert keywords["revision"] == "main"

    def test_local_loads_resolve_no_token(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        cache_repository(tmp_path / "cache")

        def refuse(self: HubSettings) -> AccessToken | None:
            raise AssertionError("a local load must not resolve a token")

        monkeypatch.setattr(HubSettings, "token", refuse)
        settings: HubSettings = HubSettings(cache_directory=str(tmp_path / "cache")).with_token(AccessToken("hf_given"))
        assert settings.pretrained_keywords(str(tmp_path))["token"] is False
        assert settings.with_offline(True).pretrained_keywords(REPOSITORY)["token"] is False

    def test_offline_pretrained_location_is_the_cached_snapshot(self, tmp_path: Path) -> None:
        snapshot: Path = cache_repository(tmp_path / "cache")
        settings: HubSettings = HubSettings(cache_directory=str(tmp_path / "cache"))
        assert settings.pretrained_keywords(REPOSITORY)["pretrained_model_name_or_path"] == REPOSITORY
        offline: PretrainedKeywords = settings.with_offline(True).pretrained_keywords(REPOSITORY)
        assert offline["pretrained_model_name_or_path"] == str(snapshot)
        assert offline["local_files_only"]
        assert settings.local_snapshot(REPOSITORY, revision=COMMIT_HASH) == snapshot

    def test_uncached_snapshot_is_told(self, tmp_path: Path) -> None:
        with pytest.raises(SnapshotNotCachedError):
            _ = HubSettings(cache_directory=str(tmp_path), is_offline=True).pretrained_keywords(REPOSITORY)
        with pytest.raises(ValueError):
            _ = HubSettings(cache_directory=str(tmp_path)).local_snapshot("not/a/valid--id")
        with pytest.raises(ValueError, match="name_or_path"):
            _ = HubSettings().pretrained_keywords(" ")

    def test_blank_names_and_revisions_are_refused(self) -> None:
        with pytest.raises(ValueError, match="name_or_path"):
            _ = HubSettings().pretrained_keywords(" ")
        with pytest.raises(ValueError, match="revision"):
            _ = HubSettings().pretrained_keywords(REPOSITORY, revision=" ")

    def test_endpoint_of_the_process_is_the_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(constants, "ENDPOINT", "https://mirror.test/")
        assert HubSettings().resolved_endpoint == "https://mirror.test"
        assert HubSettings(endpoint="https://hub.test/").resolved_endpoint == "https://hub.test"

    def test_api_carries_token_and_endpoint_and_refuses_offline(self) -> None:
        api: huggingface_hub.HfApi = (
            HubSettings(endpoint="https://mirror.example")
            .with_token(AccessToken("hf_given"))
            .api(library_name="model-downloader")
        )
        assert api.token == "hf_given"
        assert api.endpoint == "https://mirror.example"
        assert api.library_name == "model-downloader"
        assert HubSettings(credential=CredentialSource.ANONYMOUS).api().token is False
        with pytest.raises(HubOfflineError):
            _ = HubSettings(is_offline=True).api()

    def test_offline_settings_never_renew_the_stored_token(self, monkeypatch: pytest.MonkeyPatch) -> None:
        reads: list[bool] = recording_reads(monkeypatch)
        _ = HubSettings(credential=CredentialSource.STORED, is_offline=True).download_keywords()
        _ = HubSettings(credential=CredentialSource.STORED).download_keywords()
        assert reads == [False, True]

    @pytest.mark.parametrize("endpoint", ["huggingface.co", "ftp://huggingface.co", "https://"])
    def test_invalid_endpoint_is_refused(self, endpoint: str) -> None:
        with pytest.raises(ValueError):
            _ = HubSettings(endpoint=endpoint)


class TestHubSettingsSection:
    """A configuration section builds the settings, names a token source but never a token, and fails early."""

    def test_empty_section_takes_the_defaults(self) -> None:
        assert DataclassInitializer.build(HubSettings, OmegaConf.create({})) == HubSettings()

    def test_section_maps_one_to_one_onto_the_fields(self) -> None:
        section: dict[str, object] = {
            "credential": "stored",
            "token_variable_names": ["HF_TOKEN"],
            "endpoint": "https://mirror.example.com/",
            "cache_directory": "/data/hf-cache",
            "is_offline": True,
        }
        settings: HubSettings = DataclassInitializer.build(HubSettings, OmegaConf.create(section))
        assert settings == HubSettings(
            credential=CredentialSource.STORED,
            token_variable_names=("HF_TOKEN",),
            endpoint="https://mirror.example.com",
            cache_directory="/data/hf-cache",
            is_offline=True,
        )
        assert settings.cache_path == Path("/data/hf-cache")

    def test_environment_source_reads_the_configured_variables(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("CI_HUB_TOKEN", "hf_from_ci")
        settings: HubSettings = DataclassInitializer.build(
            HubSettings, OmegaConf.create({"token_variable_names": ["CI_HUB_TOKEN"]})
        )
        assert settings.token() == AccessToken("hf_from_ci")

    @pytest.mark.parametrize("key", ["token", "secret", "_given_token"])
    def test_tokens_cannot_be_written_in_the_section(self, key: str) -> None:
        with pytest.raises(ValueError, match="Unexpected keys"):
            DataclassInitializer.build(HubSettings, OmegaConf.create({key: "hf_secret"}))

    def test_a_given_token_is_kept_out_of_the_fields(self) -> None:
        given: HubSettings = HubSettings().with_token(AccessToken("hf_from_vault"))
        assert "hf_from_vault" not in repr(given)
        assert "hf_from_vault" not in str(dataclasses.asdict(given))
        assert given.token() == AccessToken("hf_from_vault")

    def test_a_given_source_cannot_be_configured(self) -> None:
        with pytest.raises(ValueError, match="given"):
            DataclassInitializer.build(HubSettings, OmegaConf.create({"credential": "given"}))

    def test_values_of_another_type_are_refused(self) -> None:
        with pytest.raises(TypeError, match="is_offline"):
            DataclassInitializer.build(HubSettings, OmegaConf.create({"is_offline": "yes"}))

    @pytest.mark.parametrize(
        ("section", "message"),
        [
            ({"endpoint": "mirror.example.com"}, "endpoint"),
            ({"cache_directory": " "}, "cache_directory"),
            ({"token_variable_names": []}, "token_variable_names"),
            ({"token_variable_names": [""]}, "token_variable_names"),
        ],
    )
    def test_invalid_values_fail_when_the_section_is_built(self, section: dict[str, object], message: str) -> None:
        with pytest.raises(ValueError, match=message):
            DataclassInitializer.build(HubSettings, OmegaConf.create(section))
