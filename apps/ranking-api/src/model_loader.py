"""
Model loader — loads trained recommenders from artifact files.

Caches loaded models in memory and provides shadow deployment
support for A/B comparison.
"""

from __future__ import annotations

import os
import pickle
from typing import Any, Optional

import structlog

from src.registry_client import RegistryClient

logger = structlog.get_logger()

ARTIFACTS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "artifacts",
)


class ModelLoadError(Exception):
    pass


class ModelLoader:
    def __init__(self, db_connection_string: str):
        self._db_connection_string = db_connection_string
        self._registry: Optional[RegistryClient] = None
        self._active_models: dict[str, Any] = {}
        self._shadow_models: dict[str, Any] = {}

    async def initialize(self):
        self._registry = RegistryClient(self._db_connection_string)

    async def load_active_model(self, model_name: str) -> Optional[Any]:
        if model_name in self._active_models:
            return self._active_models[model_name]

        if self._registry is None:
            return None

        version = await self._registry.get_active_version(model_name)
        if version is None:
            logger.warning("no_active_version", model_name=model_name)
            return None

        return await self._load_and_cache(model_name, version, self._active_models)

    async def load_shadow_model(self, model_name: str) -> Optional[Any]:
        if model_name in self._shadow_models:
            return self._shadow_models[model_name]

        if self._registry is None:
            return None

        version = await self._registry.get_active_version(model_name)
        if version is None:
            return None

        return await self._load_and_cache(model_name, version, self._shadow_models)

    async def _load_and_cache(
        self,
        model_name: str,
        version: dict[str, Any],
        cache: dict[str, Any],
    ) -> Optional[Any]:
        artifact_file = version.get("artifact_path", "")
        if not artifact_file or not os.path.exists(artifact_file):
            logger.warning("artifact_not_found", path=artifact_file)
            return None

        try:
            with open(artifact_file, "rb") as f:
                model = pickle.load(f)
            cache[model_name] = model
            logger.info(
                "model_loaded",
                model_name=model_name,
                version_tag=version.get("version_tag"),
                path=artifact_file,
            )
            return model
        except Exception as e:
            logger.error("model_load_failed", model_name=model_name, error=str(e))
            return None

    async def list_available_models(self) -> list[dict[str, Any]]:
        if self._registry is None:
            return []
        return await self._registry.list_models()

    def clear_cache(self):
        self._active_models.clear()
        self._shadow_models.clear()
