import pytest

from hugging_face_account import RepositoryType


class TestRepositoryType:
    @pytest.mark.parametrize("kind", list(RepositoryType))
    def test_api_collection_names_the_kind_back(self, kind: RepositoryType) -> None:
        assert RepositoryType.from_api_collection(kind.api_collection) is kind

    def test_unknown_collection_is_refused(self) -> None:
        with pytest.raises(ValueError, match="buckets"):
            _ = RepositoryType.from_api_collection("buckets")
