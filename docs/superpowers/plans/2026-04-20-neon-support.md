# Neon Support Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the backend accept Neon PostgreSQL connection strings from `config/.env` without breaking existing local PostgreSQL environment-variable workflows.

**Architecture:** Add a small shared environment bootstrap module that loads `config/.env` early, then update the PostgreSQL client to prefer `DATABASE_URL` while preserving the current `DB_*` fallback path. Cover the behavior with focused unit tests so import-time configuration changes stay stable.

**Tech Stack:** Python 3.11, `python-dotenv`, `psycopg2`, `unittest`

---

### Task 1: Add failing tests for environment bootstrap and DSN selection

**Files:**
- Create: `tests/test_env_bootstrap.py`
- Create: `tests/test_postgres_client.py`
- Modify: none

- [ ] **Step 1: Write the failing tests**

```python
import importlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class EnvBootstrapTests(unittest.TestCase):
    def test_load_project_env_reads_config_env_when_present(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            config_dir = root / "config"
            config_dir.mkdir()
            env_path = config_dir / ".env"
            env_path.write_text("BOOTSTRAP_SAMPLE=value\n", encoding="utf-8")

            module = importlib.import_module("utils.env_bootstrap")
            with patch.dict(os.environ, {}, clear=True):
                loaded = module.load_project_env(root)
                self.assertTrue(loaded)
                self.assertEqual(os.environ.get("BOOTSTRAP_SAMPLE"), "value")
```

```python
import importlib
import os
import unittest
from unittest.mock import patch


class PostgresClientConfigTests(unittest.TestCase):
    def load_module(self, env):
        with patch.dict(os.environ, env, clear=True):
            import db.postgres_client as postgres_client
            return importlib.reload(postgres_client)

    def test_database_url_takes_precedence(self):
        module = self.load_module(
            {
                "DATABASE_URL": "postgresql://neon_user:secret@example.neon.tech/neondb?sslmode=require",
                "DB_HOST": "localhost",
                "DB_PORT": "5432",
                "DB_NAME": "ib_dashboard",
                "DB_USER": "postgres",
                "DB_PASSWORD": "localpass",
            }
        )
        self.assertEqual(
            module._get_dsn(),
            "postgresql://neon_user:secret@example.neon.tech/neondb?sslmode=require",
        )
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m unittest tests.test_env_bootstrap tests.test_postgres_client -v`
Expected: FAIL with import or assertion failures because `utils.env_bootstrap` does not exist yet and `db.postgres_client` does not prioritize `DATABASE_URL`

- [ ] **Step 3: Commit**

```bash
git add tests/test_env_bootstrap.py tests/test_postgres_client.py
git commit -m "test: cover neon env bootstrap"
```

### Task 2: Implement shared environment bootstrap and PostgreSQL DSN selection

**Files:**
- Create: `utils/env_bootstrap.py`
- Modify: `db/postgres_client.py`
- Modify: `server_personal.py`

- [ ] **Step 1: Write minimal implementation for `.env` bootstrap**

```python
from pathlib import Path

from dotenv import load_dotenv


def load_project_env(project_root: Path | str | None = None) -> bool:
    root = Path(project_root) if project_root else Path(__file__).resolve().parents[1]
    env_path = root / "config" / ".env"
    if not env_path.exists():
        return False
    return load_dotenv(env_path, override=False)
```

- [ ] **Step 2: Update PostgreSQL client to use `DATABASE_URL` first**

```python
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()


def _get_dsn():
    if DATABASE_URL:
        return DATABASE_URL
    return f"host={DB_HOST} port={DB_PORT} dbname={DB_NAME} user={DB_USER} password={DB_PASSWORD}"
```

- [ ] **Step 3: Load project env before runtime config is read**

```python
from utils.env_bootstrap import load_project_env

load_project_env()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m unittest tests.test_env_bootstrap tests.test_postgres_client -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add utils/env_bootstrap.py db/postgres_client.py server_personal.py tests/test_env_bootstrap.py tests/test_postgres_client.py
git commit -m "feat: add neon database url support"
```

### Task 3: Update environment examples and docs

**Files:**
- Modify: `config/.env.example`
- Modify: `README.md`

- [ ] **Step 1: Clarify Neon-ready environment usage**

```dotenv
# PostgreSQL connection string.
# Neon example:
# DATABASE_URL=postgresql://user:pass@ep-example-pooler.ap-northeast-1.aws.neon.tech/neondb?sslmode=require
DATABASE_URL=postgresql://user:pass@localhost:5432/ib_dashboard
```

- [ ] **Step 2: Document compatibility and fallback**

```markdown
- `DATABASE_URL` is preferred when set, including hosted Postgres providers such as Neon.
- If `DATABASE_URL` is not set, the backend falls back to `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD`.
```

- [ ] **Step 3: Run focused verification**

Run: `python -m unittest tests.test_env_bootstrap tests.test_postgres_client -v`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add config/.env.example README.md
git commit -m "docs: document neon database setup"
```
