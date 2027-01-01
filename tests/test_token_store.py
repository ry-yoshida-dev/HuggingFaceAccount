import configparser
from pathlib import Path

import pytest

from hugging_face_account import AccessToken, TokenStore


class TestTokenStore:
    """The login is stored in the files and format of ``hf auth login``; logging out removes the active token."""

    def test_saved_token_is_active_and_named(self, isolated_login: Path) -> None:
        store: TokenStore = TokenStore()
        store.save(AccessToken("hf_first"), "first", refresh_token=AccessToken("hf_refresh"), expires_at=2_000_000_000)
        assert store.token_path == isolated_login / "token"
        assert store.token_path.read_text() == "hf_first"
        stored: configparser.ConfigParser = configparser.ConfigParser(interpolation=None)
        _ = stored.read(isolated_login / "stored_tokens")
        assert dict(stored["first"]) == {
            "hf_token": "hf_first",
            "refresh_token": "hf_refresh",
            "expires_at": "2000000000",
        }
        assert store.read(is_refreshed=False) == AccessToken("hf_first")

    def test_log_out_keeps_other_tokens(self, isolated_login: Path) -> None:
        store: TokenStore = TokenStore()
        store.save(AccessToken("hf_first"), "first")
        store.save(AccessToken("hf_second"), "second")
        assert store.remove_active()
        assert store.read(is_refreshed=False) is None
        stored: configparser.ConfigParser = configparser.ConfigParser(interpolation=None)
        _ = stored.read(isolated_login / "stored_tokens")
        assert stored.sections() == ["first"]
        assert not store.remove_active()

    def test_git_credentials_are_left_alone(self, monkeypatch: pytest.MonkeyPatch) -> None:
        asked: list[str] = []

        def configured() -> bool:
            asked.append("git")
            return False

        monkeypatch.setattr("huggingface_hub._login._is_git_credential_helper_configured", configured)
        TokenStore().save(AccessToken("hf_first"), "first")
        assert asked == []

    def test_log_out_does_not_renew_an_expired_token(
        self, isolated_login: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def renew(token: str) -> str:
            raise AssertionError("renewing asks the Hub")

        monkeypatch.setattr("huggingface_hub.utils._auth._refresh_oauth_token_if_needed", renew)
        store: TokenStore = TokenStore()
        store.save(AccessToken("hf_first"), "first", refresh_token=AccessToken("hf_refresh"), expires_at=1)
        assert store.remove_active()
        assert not (isolated_login / "token").exists()

    def test_token_file_without_stored_tokens_is_removed(self, isolated_login: Path) -> None:
        isolated_login.mkdir()
        _ = (isolated_login / "token").write_text("hf_cli")
        assert TokenStore().remove_active()
        assert not (isolated_login / "token").exists()

    @pytest.mark.parametrize("name", ["", "  "])
    def test_token_needs_a_name(self, isolated_login: Path, name: str) -> None:
        with pytest.raises(ValueError, match="name"):
            TokenStore().save(AccessToken("hf_first"), name)
        assert not isolated_login.exists()
