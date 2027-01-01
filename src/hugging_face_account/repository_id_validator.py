import re
from typing import ClassVar


class RepositoryIdValidator:
    """
    Checks Hugging Face Hub repository ids, ``<owner>/<name>`` or a legacy ``<name>``, by the rules the Hub enforces.

    Each part has at most 96 ASCII letters, digits, ``-``, ``_`` and ``.``, starts and ends with a letter or digit, and
    contains neither ``--`` nor ``..``.
    """

    PART_PATTERN: ClassVar[re.Pattern[str]] = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9_.-]{0,94}[A-Za-z0-9])?")
    MAX_PARTS: ClassVar[int] = 2

    @classmethod
    def validate(cls, value: str) -> None:
        """
        Raise unless ``value`` is a repository id following the Hub's rules.

        Parameters
        ----------
        value : str
            Text to check.

        Raises
        ------
        ValueError
            If ``value`` is not a valid repository id.
        """
        parts: list[str] = value.split("/")
        is_valid: bool = len(parts) <= cls.MAX_PARTS and all(
            cls.PART_PATTERN.fullmatch(part) is not None and "--" not in part and ".." not in part for part in parts
        )
        if not is_valid:
            raise ValueError(f"a repository id must be <owner>/<name> following the Hub's rules. got {value!r}")
