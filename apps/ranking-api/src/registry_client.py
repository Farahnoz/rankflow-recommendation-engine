"""
Registry client — reads and manages model metadata from PostgreSQL.

Used by the ranking API to discover, load, and activate trained model artifacts.
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker


class RegistryClient:
    def __init__(self, db_connection_string: str):
        self._engine = create_async_engine(
            db_connection_string, echo=False, pool_size=1, max_overflow=2
        )
        self._session_factory = async_sessionmaker(
            self._engine, class_=AsyncSession, expire_on_commit=False
        )

    async def close(self):
        await self._engine.dispose()

    async def get_active_version(
        self,
        model_name: str,
    ) -> Optional[dict[str, Any]]:
        async with self._session_factory() as session:
            result = await session.execute(
                text(
                    """
                    SELECT mv.version_id, mv.version_tag, mv.artifact_path,
                           mv.precision_at_k, mv.recall_at_k, mv.ndcg_at_k,
                           mv.trained_at
                    FROM model_versions mv
                    JOIN models m ON m.model_id = mv.model_id
                    WHERE m.model_name = :name
                    ORDER BY mv.is_active DESC, mv.trained_at DESC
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
        async with self._session_factory() as session:
            result = await session.execute(
                text(
                    """
                    SELECT mv.version_id, mv.version_tag, mv.artifact_path,
                           mv.precision_at_k, mv.recall_at_k, mv.ndcg_at_k,
                           mv.is_active, mv.trained_at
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
                    "is_active": bool(r[6]),
                    "trained_at": r[7].isoformat() if r[7] else None,
                }
                for r in rows
            ]

    async def activate_version(
        self,
        model_name: str,
        version_tag: str,
    ) -> bool:
        async with self._session_factory() as session:
            result = await session.execute(
                text(
                    """
                    SELECT mv.version_id
                    FROM model_versions mv
                    JOIN models m ON m.model_id = mv.model_id
                    WHERE m.model_name = :name AND mv.version_tag = :tag
                    """
                ),
                {"name": model_name, "tag": version_tag},
            )
            row = result.fetchone()
            if row is None:
                return False

            await session.execute(
                text(
                    """
                    UPDATE model_versions
                    SET is_active = FALSE
                    WHERE model_id = (
                        SELECT model_id FROM models WHERE model_name = :name
                    )
                    """
                ),
                {"name": model_name},
            )
            await session.execute(
                text(
                    """
                    UPDATE model_versions
                    SET is_active = TRUE
                    WHERE version_id = :version_id
                    """
                ),
                {"version_id": int(row[0])},
            )
            await session.commit()
            return True

    async def list_models(self) -> list[dict[str, Any]]:
        async with self._session_factory() as session:
            result = await session.execute(
                text(
                    """
                    SELECT m.model_name, m.model_type,
                           COUNT(mv.version_id) AS version_count
                    FROM models m
                    LEFT JOIN model_versions mv ON mv.model_id = m.model_id
                    GROUP BY m.model_name, m.model_type
                    ORDER BY m.model_name
                    """
                ),
            )
            rows = result.fetchall()
            return [
                {
                    "model_name": str(r[0]),
                    "model_type": str(r[1]),
                    "version_count": int(r[2]),
                }
                for r in rows
            ]
