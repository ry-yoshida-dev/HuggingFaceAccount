import subprocess
import sys


class TestPackageImport:
    """Importing the package loads neither ``huggingface_hub`` nor ``transformers``."""

    def test_import_is_light(self) -> None:
        loaded: str = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys, hugging_face_account; "
                + "print(sorted({name.split('.')[0] for name in sys.modules} & {'huggingface_hub', 'transformers'}))",
            ],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        assert loaded == "[]"
