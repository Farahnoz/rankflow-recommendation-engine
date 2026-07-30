"""
Model registry — tracks model types and versioned artifacts in PostgreSQL.

Uses the `models` and `model_versions` tables defined in the schema.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class ModelRegistry:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def ensure_model(
        self,
        model_name: str,
        model_type: str,
    ) -> int:
        result = await self._session.execute(
            text(
                """
                INSERT INTO models (model_name, model_type)
                VALUES (:name, :type)
                ON CONFLICT (model_name) DO UPDATE SET model_type = EXCLUDED.model_type
                RETURNING model_id
                """
            ),
            {"name": model_name, "type": model_type},
        )
        row = result.fetchone()
        return int(row[0])

    async def save_version(
        self,
        model_id: int,
        version_tag: str,
        artifact_path: str,
        metrics: dict[str, float] | None = None,
    ) -> int:
        result = await self._session.execute(
            text(
                """
                INSERT INTO model_versions
                    (model_id, version_tag, artifact_path,
                     precision_at_k, recall_at_k, ndcg_at_k)
                VALUES
                    (:model_id, :version_tag, :artifact_path,
                     :precision, :recall, :ndcg)
                RETURNING version_id
                """
            ),
            {
                "model_id": model_id,
                "version_tag": version_tag,
                "artifact_path": artifact_path,
                "precision": (metrics or {}).get("precision", None),
                "recall": (metrics or {}).get("recall", None),
                "ndcg": (metrics or {}).get("ndcg", None),
            },
        )
        await self._session.commit()
        row = result.fetchone()
        return int(row[0])

    async def get_active_version(
        self,
        model_name: str,
    ) -> Optional[dict[str, Any]]:
        result = await self._session.execute(
            text(
                """
                SELECT mv.version_id, mv.version_tag, mv.artifact_path,
                       mv.precision_at_k, mv.recall_at_k, mv.ndcg_at_k,
                       mv.trained_at
                FROM model_versions mv
                JOIN models m ON m.model_id = mv.model_id
                WHERE m.model_name = :name
                ORDER BY mv.trained_at DESC
                LIMIT 1
                """
            ),
            {"name": model_name},
        )
        row = result.fetchone()
        if row is None:
            return None
        return {
            "version_id": int(row[0]),
            "version_tag": str(row[1]),
            "artifact_path": str(row[2]),
            "precision_at_k": float(row[3]) if row[3] is not None else None,
            "recall_at_k": float(row[4]) if row[4] is not None else None,
            "ndcg_at_k": float(row[5]) if row[5] is not None else None,
            "trained_at": row[6].isoformat() if row[6] else None,
        }

    async def list_versions(
        self,
        model_name: str,
    ) -> list[dict[str, Any]]:
        result = await self._session.execute(
            text(
                """
                SELECT mv.version_id, mv.version_tag, mv.artifact_path,
                       mv.precision_at_k, mv.recall_at_k, mv.ndcg_at_k,
                       mv.trained_at
                FROM model_versions mv
                JOIN models m ON m.model_id = mv.model_id
                WHERE m.model_name = :name
                ORDER BY mv.trained_at DESC
                """
            ),
            {"name": model_name},
        )
        rows = result.fetchall()
        return [
            {
                "version_id": int(r[0]),
                "version_tag": str(r[1]),
                "artifact_path": str(r[2]),
                "precision_at_k": float(r[3]) if r[3] is not None else None,
                "recall_at_k": float(r[4]) if r[4] is not None else None,
                "ndcg_at_k": float(r[5]) if r[5] is not None else None,
                "trained_at": r[6].isoformat() if r[6] else None,
            }
            for r in rows
        ]

    async def list_models(self) -> list[dict[str, Any]]:
        result = await self._session.execute(
            text(
                """
                SELECT m.model_id, m.model_name, m.model_type, m.created_at,
                       COUNT(mv.version_id) AS version_count
                FROM models m
                LEFT JOIN model_versions mv ON mv.model_id = m.model_id
                GROUP BY m.model_id, m.model_name, m.model_type, m.created_at
                ORDER BY m.model_name
                """
            ),
        )
        rows = result.fetchall()
        return [
            {
                "model_id": int(r[0]),
                "model_name": str(r[1]),
                "model_type": str(r[2]),
                "created_at": r[3].isoformat() if r[3] else None,
                "version_count": int(r[4]),
            }
            for r in rows
        ]
