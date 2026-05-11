import sqlite3
from pathlib import Path
from typing import Any


DB_PATH = Path(__file__).resolve().parents[3] / "data" / "regwatch.sqlite3"


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init_db() -> None:
    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS compliance_scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                company_name TEXT,
                score INTEGER NOT NULL,
                label TEXT NOT NULL,
                calculated_at TEXT NOT NULL,
                details_json TEXT
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS risk_fingerprints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                profile_hash TEXT NOT NULL UNIQUE,
                company_name TEXT,
                fingerprint_json TEXT NOT NULL,
                dominant_risk_area TEXT NOT NULL,
                calculated_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS pipeline_checkpoints (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                node_name TEXT NOT NULL,
                checkpoint_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS analysis_runs (
                run_id TEXT PRIMARY KEY,
                profile_hash TEXT NOT NULL,
                company_name TEXT,
                status TEXT NOT NULL,
                result_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_analysis_runs_profile_created
            ON analysis_runs(profile_hash, created_at)
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS flag_disputes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                flag_id TEXT NOT NULL,
                reason TEXT NOT NULL,
                status TEXT NOT NULL,
                disputed_at TEXT NOT NULL
            )
            """
        )


def record_compliance_score(
    run_id: str,
    company_name: str | None,
    score: int,
    label: str,
    calculated_at: str,
    details_json: str,
) -> dict[str, Any]:
    init_db()
    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO compliance_scores (
                run_id,
                company_name,
                score,
                label,
                calculated_at,
                details_json
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (run_id, company_name, score, label, calculated_at, details_json),
        )
        return {"id": cursor.lastrowid, "db_path": str(DB_PATH)}


def get_risk_fingerprint(profile_hash: str) -> sqlite3.Row | None:
    init_db()
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT
                profile_hash,
                company_name,
                fingerprint_json,
                dominant_risk_area,
                calculated_at
            FROM risk_fingerprints
            WHERE profile_hash = ?
            """,
            (profile_hash,),
        ).fetchone()


def record_risk_fingerprint(
    profile_hash: str,
    company_name: str | None,
    fingerprint_json: str,
    dominant_risk_area: str,
    calculated_at: str,
) -> dict[str, Any]:
    init_db()
    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO risk_fingerprints (
                profile_hash,
                company_name,
                fingerprint_json,
                dominant_risk_area,
                calculated_at
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(profile_hash) DO UPDATE SET
                company_name = excluded.company_name,
                fingerprint_json = excluded.fingerprint_json,
                dominant_risk_area = excluded.dominant_risk_area,
                calculated_at = excluded.calculated_at
            """,
            (profile_hash, company_name, fingerprint_json, dominant_risk_area, calculated_at),
        )
        return {"id": cursor.lastrowid, "db_path": str(DB_PATH)}


def record_pipeline_checkpoint(
    run_id: str,
    node_name: str,
    checkpoint_json: str,
    created_at: str,
) -> dict[str, Any]:
    init_db()
    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO pipeline_checkpoints (
                run_id,
                node_name,
                checkpoint_json,
                created_at
            )
            VALUES (?, ?, ?, ?)
            """,
            (run_id, node_name, checkpoint_json, created_at),
        )
        return {"id": cursor.lastrowid, "db_path": str(DB_PATH)}


def record_analysis_run(
    run_id: str,
    profile_hash: str,
    company_name: str | None,
    status: str,
    result_json: str,
    created_at: str,
) -> dict[str, Any]:
    init_db()
    with get_connection() as connection:
        connection.execute(
            """
            INSERT OR REPLACE INTO analysis_runs (
                run_id,
                profile_hash,
                company_name,
                status,
                result_json,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (run_id, profile_hash, company_name, status, result_json, created_at),
        )
    return {"run_id": run_id, "db_path": str(DB_PATH)}


def find_recent_analysis_run(profile_hash: str, cutoff_timestamp: str) -> sqlite3.Row | None:
    init_db()
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT run_id, result_json, created_at
            FROM analysis_runs
            WHERE profile_hash = ?
              AND created_at >= ?
              AND status = 'COMPLETED'
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (profile_hash, cutoff_timestamp),
        ).fetchone()


def get_analysis_run(run_id: str) -> sqlite3.Row | None:
    init_db()
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT run_id, result_json, created_at, status
            FROM analysis_runs
            WHERE run_id = ?
            """,
            (run_id,),
        ).fetchone()


def get_compliance_score_history(company_name: str, limit: int = 10) -> list[sqlite3.Row]:
    init_db()
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT score, calculated_at
            FROM compliance_scores
            WHERE company_name = ?
            ORDER BY calculated_at DESC
            LIMIT ?
            """,
            (company_name, limit),
        ).fetchall()


def record_flag_dispute(flag_id: str, reason: str, disputed_at: str) -> dict[str, Any]:
    init_db()
    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO flag_disputes (
                flag_id,
                reason,
                status,
                disputed_at
            )
            VALUES (?, ?, 'DISPUTED', ?)
            """,
            (flag_id, reason, disputed_at),
        )
    return {"id": cursor.lastrowid, "flag_id": flag_id, "status": "DISPUTED"}


def get_latest_risk_fingerprint(company_name: str) -> sqlite3.Row | None:
    init_db()
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT
                profile_hash,
                company_name,
                fingerprint_json,
                dominant_risk_area,
                calculated_at
            FROM risk_fingerprints
            WHERE company_name = ?
            ORDER BY calculated_at DESC
            LIMIT 1
            """,
            (company_name,),
        ).fetchone()
