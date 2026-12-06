"""Reproducible migration smoke check (SQLite file, no server needed).

Runs `alembic upgrade head` and `alembic downgrade base` against a temporary
SQLite file and prints the resulting tables and indexes, so the reviewer can
see the schema the migrations actually create. Production applies the same
revisions to PostgreSQL 16.
"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _run(args: list[str], env: dict) -> int:
    print("$ alembic " + " ".join(args))
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    for line in (completed.stdout + completed.stderr).splitlines():
        print("  " + line)
    print("  exit=" + str(completed.returncode))
    return completed.returncode


def _schema(db_path: str) -> tuple[list[str], list[str]]:
    connection = sqlite3.connect(db_path)
    try:
        tables = sorted(
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
            )
        )
        indexes = sorted(
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        )
    finally:
        connection.close()
    return tables, indexes


def main() -> int:
    tmp_dir = tempfile.mkdtemp(prefix="crm-migration-")
    db_path = os.path.join(tmp_dir, "migration_check.sqlite3")
    env = dict(os.environ)
    env["CRM_DATABASE_URL"] = "sqlite+pysqlite:///" + db_path.replace("\\", "/")

    up = _run(["upgrade", "head"], env)
    tables, indexes = _schema(db_path)
    print("tables after upgrade: " + ", ".join(tables))
    print("indexes after upgrade: " + ", ".join(indexes))

    down = _run(["downgrade", "base"], env)
    tables_after, indexes_after = _schema(db_path)
    print("tables after downgrade: " + (", ".join(tables_after) or "(none)"))

    ok = (
        up == 0
        and down == 0
        and "crm_contact" in tables
        and "crm_company" in tables
        and "uq_crm_contact_primary_per_company" in indexes
        and [t for t in tables_after if t != "alembic_version"] == []
    )
    print("RESULT: " + ("OK" if ok else "FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
