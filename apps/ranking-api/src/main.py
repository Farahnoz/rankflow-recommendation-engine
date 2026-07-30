"""
RankFlow Ranking API — online recommendation serving.

M3: Popularity ranking baseline with Redis caching.
M4: Cache hit rate metrics, online item feature hashing in Redis.
M7: Model registry, shadow deployment, A/B metrics.
"""

import json
import time
from contextlib import asynccontextmanager
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Path, Query
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from starlette.responses import Response

from src.model_loader import ModelLoader
from src.popularity import PopularityService
from src.shadow import ShadowComparison, ShadowEvaluator

import os

DB_CONNECTION = os.getenv(
    "RANKING_DB_CONNECTION",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/rankflow",
)
REDIS_CONNECTION = os.getenv("RANKING_REDIS_CONNECTION", "localhost:6379")

_popularity_service: Optional[PopularityService] = None
_model_loader: Optional[ModelLoader] = None
_shadow_evaluator: Optional[ShadowEvaluator] = None
_db_engine: Any = None

SHADOW_MODEL_NAMES = [
    "logistic_regression",
    "gradient_boosting",
    "svd_collaborative_filtering",
]


async def _persist_shadow_comparison(cmp: ShadowComparison):
    global _db_engine
    if _db_engine is None:
        return
    async with AsyncSession(_db_engine) as session:
        await session.execute(
            text(
                """
                INSERT INTO shadow_comparison_results
                    (primary_model, shadow_model, user_id,
                     primary_items, shadow_items,
                     overlap_count, overlap_at_1, latency_seconds)
                VALUES
                    (:primary_model, :shadow_model, :user_id,
                     :primary_items, :shadow_items,
                     :overlap_count, :overlap_at_1, :latency_seconds)
                """
            ),
            {
                "primary_model": cmp.primary_model,
                "shadow_model": cmp.shadow_model,
                "user_id": None,
                "primary_items": json.dumps(cmp.primary_items),
                "shadow_items": json.dumps(cmp.shadow_items),
                "overlap_count": cmp.overlap_count,
                "overlap_at_1": cmp.overlap_at_1,
                "latency_seconds": cmp.latency_seconds,
            },
        )
        await session.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _popularity_service, _model_loader, _shadow_evaluator, _db_engine
    _db_engine = create_async_engine(
        DB_CONNECTION, echo=False, pool_size=1, max_overflow=2
    )
    _popularity_service = PopularityService(DB_CONNECTION, REDIS_CONNECTION)
    _model_loader = ModelLoader(DB_CONNECTION)
    await _model_loader.initialize()
    _shadow_evaluator = ShadowEvaluator()
    shadow_models = []
    for name in SHADOW_MODEL_NAMES:
        model = await _model_loader.load_shadow_model(name)
        if model is not None:
            shadow_models.append({"model": model, "name": name})
    _shadow_evaluator.configure(
        primary_model_name="popularity",
        shadow_models=shadow_models,
        traffic_fraction=0.5,
        persist_callback=_persist_shadow_comparison,
    )
    yield
    if _popularity_service:
        await _popularity_service.close()
    if _db_engine:
        await _db_engine.dispose()


app = FastAPI(
    title="RankFlow Ranking API",
    version="0.7.0",
    description="Online recommendation serving for RankFlow",
    lifespan=lifespan,
)


class HealthResponse(BaseModel):
    status: str
    service: str
    timestamp: str


class ItemScore(BaseModel):
    item_id: str
    score: float
    view_count: float = 0
    favorite_count: float = 0
    purchase_count: float = 0
    contact_count: float = 0


class PopularResponse(BaseModel):
    items: list[ItemScore]
    model: str = "popularity"
    count: int


class ItemFeatureResponse(BaseModel):
    item_id: str
    view_count: float = 0
    favorite_count: float = 0
    purchase_count: float = 0
    contact_count: float = 0
    score: float = 0


class ModelInfo(BaseModel):
    model_name: str
    model_type: str
    version_count: int


class ModelVersionInfo(BaseModel):
    version_tag: str
    artifact_path: str
    precision_at_k: Optional[float] = None
    recall_at_k: Optional[float] = None
    ndcg_at_k: Optional[float] = None
    is_active: bool = False
    trained_at: Optional[str] = None


class ErrorResponse(BaseModel):
    code: str
    message: str


class ShadowComparisonResponse(BaseModel):
    primary_model: str
    shadow_model: str
    overlap_count: int
    overlap_at_1: bool
    latency_seconds: float


@app.get("/health")
async def health():
    return HealthResponse(
        status="healthy",
        service="ranking-api",
        timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    )


@app.get("/ready")
async def ready():
    return {"status": "ready", "service": "ranking-api"}


@app.get("/metrics")
async def metrics():
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )


@app.get(
    "/api/v1/popular",
    response_model=PopularResponse,
    responses={503: {"model": ErrorResponse}},
)
async def get_popular(
    limit: int = Query(default=10, ge=1, le=100, description="Number of items"),
    skip_cache: bool = Query(default=False, description="Bypass Redis cache"),
    user_id: Optional[str] = Query(
        default=None, description="User ID for personalized shadow"
    ),
):
    if _popularity_service is None:
        raise HTTPException(
            status_code=503, detail="Popularity service not initialized"
        )

    try:
        items = await _popularity_service.get_popular_items(
            limit=limit, skip_cache=skip_cache
        )
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Failed to load popular items: {e}",
        )

    if _shadow_evaluator is not None and user_id and items:
        item_ids = [i["item_id"] for i in items]
        all_items = [i["item_id"] for i in items]
        try:
            await _shadow_evaluator.evaluate(
                primary_items=item_ids,
                user_id=user_id,
                all_items=all_items,
            )
        except Exception:
            pass

    return PopularResponse(
        items=[ItemScore(**i) for i in items],
        model="popularity",
        count=len(items),
    )


@app.get(
    "/api/v1/item-features/{item_id}",
    response_model=ItemFeatureResponse,
    responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
async def get_item_features(
    item_id: str = Path(..., description="Item identifier"),
):
    if _popularity_service is None:
        raise HTTPException(
            status_code=503, detail="Popularity service not initialized"
        )

    try:
        features = await _popularity_service.get_item_features(item_id)
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Failed to load item features: {e}",
        )

    if features is None:
        raise HTTPException(
            status_code=404,
            detail=f"Item {item_id} not found",
        )

    return ItemFeatureResponse(**features)


@app.get(
    "/api/v1/models",
    response_model=list[ModelInfo],
)
async def list_models():
    if _model_loader is None:
        raise HTTPException(status_code=503, detail="Model loader not initialized")
    try:
        models = await _model_loader.list_available_models()
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Failed to list models: {e}")
    return [ModelInfo(**m) for m in models]


@app.get(
    "/api/v1/models/{model_name}/versions",
    response_model=list[ModelVersionInfo],
)
async def list_model_versions(
    model_name: str = Path(..., description="Model name"),
):
    if _model_loader is None:
        raise HTTPException(status_code=503, detail="Model loader not initialized")
    registry = getattr(_model_loader, "_registry", None)
    if registry is None:
        raise HTTPException(status_code=503, detail="Registry not available")
    try:
        versions = await registry.list_versions(model_name)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Failed to list versions: {e}")
    return [ModelVersionInfo(**v) for v in versions] if versions else []


class ActivateVersionResponse(BaseModel):
    success: bool
    model_name: str
    version_tag: str


class EvaluationMetricsResponse(BaseModel):
    total_evaluations: int
    avg_overlap: float
    avg_latency_seconds: float
    overlap_at_1_rate: float
    total_divergence: int
    shadow_models: list[str] = []


class ModelEvaluationMetrics(BaseModel):
    model_name: str
    total_evaluations: int
    avg_overlap: float
    avg_latency_seconds: float
    overlap_at_1_rate: float
    total_divergence: int


class DetailedEvaluationMetricsResponse(BaseModel):
    overall: EvaluationMetricsResponse
    per_model: list[ModelEvaluationMetrics]


@app.post(
    "/api/v1/models/{model_name}/versions/{version_tag}/activate",
    response_model=ActivateVersionResponse,
)
async def activate_model_version(
    model_name: str = Path(..., description="Model name"),
    version_tag: str = Path(..., description="Version tag to activate"),
):
    if _model_loader is None:
        raise HTTPException(status_code=503, detail="Model loader not initialized")
    registry = getattr(_model_loader, "_registry", None)
    if registry is None:
        raise HTTPException(status_code=503, detail="Registry not available")
    try:
        success = await registry.activate_version(model_name, version_tag)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Failed to activate version: {e}")
    if not success:
        raise HTTPException(
            status_code=404,
            detail=f"Version '{version_tag}' not found for model '{model_name}'",
        )
    _model_loader.clear_cache()
    return ActivateVersionResponse(
        success=True,
        model_name=model_name,
        version_tag=version_tag,
    )


@app.get(
    "/api/v1/evaluation/metrics",
    response_model=DetailedEvaluationMetricsResponse,
)
async def get_evaluation_metrics(
    shadow_model: Optional[str] = Query(
        default=None, description="Filter by shadow model name"
    ),
):
    if _shadow_evaluator is None:
        raise HTTPException(status_code=503, detail="Shadow evaluator not initialized")

    overall = _shadow_evaluator.get_aggregate_metrics(shadow_model=None)
    per_model = []
    for name in shadow_model or SHADOW_MODEL_NAMES:
        if shadow_model and name != shadow_model:
            continue
        metrics = _shadow_evaluator.get_aggregate_metrics(shadow_model=name)
        per_model.append(
            ModelEvaluationMetrics(
                model_name=name,
                total_evaluations=metrics["total_evaluations"],
                avg_overlap=metrics["avg_overlap"],
                avg_latency_seconds=metrics["avg_latency_seconds"],
                overlap_at_1_rate=metrics["overlap_at_1_rate"],
                total_divergence=metrics["total_divergence"],
            )
        )

    return DetailedEvaluationMetricsResponse(
        overall=EvaluationMetricsResponse(
            **overall,
            shadow_models=list(SHADOW_MODEL_NAMES),
        ),
        per_model=per_model,
    )


@app.get(
    "/api/v1/evaluation/comparisons",
    response_model=list[ShadowComparisonResponse],
)
async def get_recent_comparisons(
    limit: int = Query(
        default=20, ge=1, le=200, description="Number of recent comparisons"
    ),
    shadow_model: Optional[str] = Query(
        default=None, description="Filter by shadow model name"
    ),
):
    if _shadow_evaluator is None:
        raise HTTPException(status_code=503, detail="Shadow evaluator not initialized")
    comparisons = _shadow_evaluator.get_recent_comparisons(
        limit=limit, shadow_model=shadow_model
    )
    return [
        ShadowComparisonResponse(
            primary_model=c.primary_model,
            shadow_model=c.shadow_model,
            overlap_count=c.overlap_count,
            overlap_at_1=c.overlap_at_1,
            latency_seconds=c.latency_seconds,
        )
        for c in comparisons
    ]
