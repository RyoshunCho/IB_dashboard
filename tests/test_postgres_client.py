import importlib
import os
import unittest
from unittest.mock import patch


class PostgresClientConfigTests(unittest.TestCase):
    def get_dsn(self, env):
        with patch("utils.env_bootstrap.load_project_env", return_value=False):
            with patch.dict(os.environ, env, clear=True):
                import db.postgres_client as postgres_client

                module = importlib.reload(postgres_client)
                return module._get_dsn()

    def test_database_url_takes_precedence(self):
        dsn = self.get_dsn(
            {
                "DATABASE_URL": "postgresql://neon_user:secret@example.neon.tech/neondb?sslmode=require",
                "DB_HOST": "localhost",
                "DB_PORT": "5432",
                "DB_NAME": "ib_dashboard",
                "DB_USER": "postgres",
                "DB_PASSWORD": "localpass",
            }
        )

        self.assertEqual(dsn, "postgresql://neon_user:secret@example.neon.tech/neondb?sslmode=require")

    def test_db_parts_are_used_when_database_url_is_missing(self):
        dsn = self.get_dsn(
            {
                "DB_HOST": "localhost",
                "DB_PORT": "5433",
                "DB_NAME": "ib_dashboard",
                "DB_USER": "postgres",
                "DB_PASSWORD": "localpass",
            }
        )

        self.assertEqual(dsn, "host=localhost port=5433 dbname=ib_dashboard user=postgres password=localpass")


if __name__ == "__main__":
    unittest.main()
