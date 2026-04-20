from pathlib import Path

from dotenv import load_dotenv


def load_project_env(project_root: Path | str | None = None) -> bool:
    root = Path(project_root) if project_root else Path(__file__).resolve().parents[1]
    env_path = root / "config" / ".env"
    if not env_path.exists():
        return False
    return load_dotenv(env_path, override=False)
