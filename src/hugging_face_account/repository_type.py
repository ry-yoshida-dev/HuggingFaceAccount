from enum import Enum
from typing import Self


class RepositoryType(Enum):
    """
    Kind of a Hugging Face Hub repository.

    Attributes
    ----------
    MODEL : str
        A model repository, such as ``"facebook/sam3"``.
    DATASET : str
        A dataset repository.
    SPACE : str
        A Space, an application hosted on the Hub.
    """

    MODEL = "model"
    DATASET = "dataset"
    SPACE = "space"

    @property
    def api_collection(self) -> str:
        """
        Path segment of the Hub API listing repositories of this kind.

        Returns
        -------
        str
            ``"models"``, ``"datasets"``, or ``"spaces"``.
        """
        return f"{self.value}s"

    @classmethod
    def from_api_collection(cls, collection: str) -> Self:
        """
        Kind of repository a path segment of the Hub API lists.

        Parameters
        ----------
        collection : str
            ``"models"``, ``"datasets"``, or ``"spaces"``.

        Returns
        -------
        RepositoryType
            The kind whose ``api_collection`` is ``collection``.

        Raises
        ------
        ValueError
            If no kind is listed under ``collection``.
        """
        for member in cls:
            if member.api_collection == collection:
                return member
        raise ValueError(f"{collection!r} is not a repository collection of the Hub API.")
