"""T35: no secret from .env appears in any file that git would commit."""
import os
import subprocess
from pathlib import Path

from conftest import observe

REPO_ROOT = Path(__file__).resolve().parents[1]
SECRET_VARS = ("POSTGRES_SUPERUSER_PASSWORD", "URS_OWNER_PASSWORD", "URS_APP_PASSWORD",
               "LATTICE_SECRET_KEY")


def committable_files() -> list[Path]:
    """Tracked files plus new files that are not ignored."""
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                         cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout
    return [REPO_ROOT / line for line in out.splitlines() if line]


def test_t35_env_file_is_ignored_by_git():
    result = subprocess.run(["git", "check-ignore", ".env"], cwd=REPO_ROOT, capture_output=True, text=True)
    assert result.returncode == 0
    observe("git check-ignore .env → ignored")


def test_t35_no_secret_in_committable_files():
    secrets = [os.environ[name] for name in SECRET_VARS]
    files = committable_files()
    assert files and REPO_ROOT / ".env" not in files
    for path in files:
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for secret in secrets:
            assert secret not in text, f"secret found in {path.relative_to(REPO_ROOT)}"
    observe(f"{len(files)} committable files scanned for {len(secrets)} secret values: 0 found")
