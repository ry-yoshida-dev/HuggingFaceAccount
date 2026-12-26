from dataclasses import replace
from pathlib import Path

import pytest
from dataclass_initializer import DataclassInitializer
from omegaconf import OmegaConf

from hugging_face_account import (
    AccessToken,
    AnonymousCredential,
    CredentialSource,
    EnvironmentCredential,
    GivenCredential,
    HubConfig,
    HubSettings,
    StoredCredential,
)


class TestHubConfig:
    """A configuration section builds into settings, names a token source but never a token, and fails early."""

    def test_empty_section_takes_the_defaults_of_hub_settings(self) -> None:
        config: HubConfig = DataclassInitializer.build(HubConfig, OmegaConf.create({}))
        assert config == HubConfig()
        assert config.to_settings() == HubSettings()

    def test_section_maps_one_to_one_onto_the_fields(self) -> None:
        section: dict[str, object] = {
            "credential": "stored",
            "token_variable_names": ["HF_TOKEN"],
            "endpoint": "https://mirror.example.com/",
            "cache_directory": "/data/hf-cache",
            "is_offline": True,
        }
        config: HubConfig = DataclassInitializer.build(HubConfig, OmegaConf.create(section))
        assert config == HubConfig(
            credential=CredentialSource.STORED,
            token_variable_names=("HF_TOKEN",),
            endpoint="https://mirror.example.com/",
            cache_directory="/data/hf-cache",
            is_offline=True,
        )
        assert config.to_settings() == HubSettings(
            credential=StoredCredential(),
            endpoint="https://mirror.example.com",
            cache_directory=Path("/data/hf-cache"),
            is_offline=True,
        )

    @pytest.mark.parametrize(
        ("source", "credential"),
        [
            (CredentialSource.ENVIRONMENT, EnvironmentCredential()),
            (CredentialSource.STORED, StoredCredential()),
            (CredentialSource.ANONYMOUS, AnonymousCredential()),
        ],
    )
    def test_each_source_builds_its_credential(
        self, source: CredentialSource, credential: EnvironmentCredential | StoredCredential | AnonymousCredential
    ) -> None:
        assert HubConfig(credential=source).to_settings().credential == credential

    def test_environment_source_reads_the_configured_variables(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("CI_HUB_TOKEN", "hf_from_ci")
        config: HubConfig = DataclassInitializer.build(
            HubConfig, OmegaConf.create({"token_variable_names": ["CI_HUB_TOKEN"]})
        )
        assert config.to_settings().token() == AccessToken("hf_from_ci")

    def test_token_held_by_the_program_replaces_the_configured_source(self) -> None:
        given: GivenCredential = GivenCredential(AccessToken("hf_from_vault"))
        settings: HubSettings = HubConfig(is_offline=True).to_settings(credential=given)
        assert settings == replace(HubConfig(is_offline=True).to_settings(), credential=given)
        assert settings.token() == AccessToken("hf_from_vault")

    @pytest.mark.parametrize("key", ["token", "secret"])
    def test_tokens_cannot_be_written_in_the_section(self, key: str) -> None:
        with pytest.raises(ValueError, match="Unexpected keys"):
            DataclassInitializer.build(HubConfig, OmegaConf.create({key: "hf_secret"}))

    def test_a_given_source_cannot_be_configured(self) -> None:
        with pytest.raises(ValueError, match="given"):
            DataclassInitializer.build(HubConfig, OmegaConf.create({"credential": "given"}))

    def test_values_of_another_type_are_refused(self) -> None:
        with pytest.raises(TypeError, match="is_offline"):
            DataclassInitializer.build(HubConfig, OmegaConf.create({"is_offline": "yes"}))

    @pytest.mark.parametrize(
        ("section", "message"),
        [
            ({"endpoint": "mirror.example.com"}, "endpoint"),
            ({"cache_directory": " "}, "cache_directory"),
            ({"token_variable_names": []}, "variable_names"),
            ({"token_variable_names": [""]}, "variable_names"),
        ],
    )
    def test_invalid_values_fail_when_the_section_is_built(self, section: dict[str, object], message: str) -> None:
        with pytest.raises(ValueError, match=message):
            DataclassInitializer.build(HubConfig, OmegaConf.create(section))
