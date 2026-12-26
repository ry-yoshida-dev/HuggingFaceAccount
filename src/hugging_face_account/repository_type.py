from enum import Enum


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
