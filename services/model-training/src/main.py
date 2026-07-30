"""
Model training CLI — offline evaluation + model registry.

Usage:
    python -m src.main [--test-ratio 0.2] [--output-dir ./eval-output]
"""

from __future__ import annotations

import argparse
import asyncio
import os

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.artifact import save_artifact, generate_version_tag
from src.baselines import PopularityBaseline, RandomBaseline
from src.evaluation import K_VALUES, evaluate_multiple
from src.models.collaborative import SVDRecommender
from src.models.gbdt import GBDTRecommender
from src.models.logistic import LogisticRecommender
from src.registry import ModelRegistry
from src.report import generate_json_report, generate_summary
from src.split import (
    Event,
    extract_unique_items,
    extract_user_interactions,
    temporal_split_by_ratio,
)

logger = structlog.get_logger()


def _db_connection() -> str:
    return os.environ.get(
        "POSTGRES_CONNECTION_STRING",
        "postgresql+asyncpg://postgres:postgres@localhost:5432/rankflow",
    )


def load_events_from_db() -> list:
    db_connection = _db_connection()
    engine = create_async_engine(
        db_connection,
        echo=False,
        pool_size=1,
        connect_args={"server_settings": {"statement_timeout": "30000"}},
    )
    sf = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _load():
        async with sf() as session:
            result = await session.execute(
                text("""
                    SELECT user_id, item_id, event_type, occurred_at
                    FROM raw_events
                    WHERE user_id IS NOT NULL AND item_id IS NOT NULL
                    ORDER BY occurred_at ASC
                """)
            )
            return [
                {
                    "user_id": row[0],
                    "item_id": row[1],
                    "event_type": row[2],
                    "timestamp": row[3],
                }
                for row in result.fetchall()
            ]

    events_data = asyncio.run(_load())
    return events_data


def load_item_scores_from_db() -> dict[str, float]:
    db_connection = _db_connection()
    engine = create_async_engine(
        db_connection,
        echo=False,
        pool_size=1,
        connect_args={"server_settings": {"statement_timeout": "30000"}},
    )
    sf = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _load():
        async with sf() as session:
            result = await session.execute(
                text(
                    "SELECT item_id, popularity_score FROM item_features WHERE popularity_score > 0"
                )
            )
            return {row[0]: float(row[1] or 0) for row in result.fetchall()}

    return asyncio.run(_load())


async def _save_model_to_registry(
    db_connection: str,
    model_name: str,
    model_type: str,
    recommender,
    version_tag: str,
    metrics: dict | None,
):
    engine = create_async_engine(
        db_connection,
        echo=False,
        pool_size=1,
        connect_args={"server_settings": {"statement_timeout": "30000"}},
    )
    sf = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with sf() as session:
        registry = ModelRegistry(session)
        model_id = await registry.ensure_model(model_name, model_type)
        artifact_file = save_artifact(recommender, model_name, version_tag)
        v_metrics = None
        if metrics:
            k = metrics.get("best_k", 5)
            v = metrics.get(k, {})
            v_metrics = {
                "precision": v.get("precision"),
                "recall": v.get("recall"),
                "ndcg": v.get("ndcg"),
            }
        await registry.save_version(
            model_id, version_tag, artifact_file, metrics=v_metrics
        )
        logger.info(
            "model_saved_to_registry",
            model_name=model_name,
            version_tag=version_tag,
            artifact_path=artifact_file,
        )


def _extract_best_k_metrics(
    results: dict,
    model_name: str,
) -> dict | None:
    if model_name not in results:
        return None
    model_results = results[model_name]
    best_k = None
    best_ndcg = -1.0
    for k_str, metrics in model_results.items():
        ndcg = metrics.get("ndcg", 0.0)
        if ndcg > best_ndcg:
            best_ndcg = ndcg
            best_k = k_str
    return {"best_k": best_k, **model_results}


def build_recommenders(
    train_events: list,
    pop_scores: dict[str, float],
) -> dict:
    events = [
        Event(
            user_id=e["user_id"],
            item_id=e["item_id"],
            event_type=e["event_type"],
            timestamp=e["timestamp"],
        )
        for e in train_events
    ]

    random_model = RandomBaseline()
    popularity_model = PopularityBaseline(item_scores=pop_scores)

    logger.info("training_logistic_regression")
    logistic = LogisticRecommender()
    try:
        logistic.fit(events, item_scores=pop_scores)
    except Exception as e:
        logger.warning("logistic_training_failed", error=str(e))
        logistic = LogisticRecommender()

    logger.info("training_gbdt")
    gbdt = GBDTRecommender()
    try:
        gbdt.fit(events, item_scores=pop_scores)
    except Exception as e:
        logger.warning("gbdt_training_failed", error=str(e))
        gbdt = GBDTRecommender()

    logger.info("training_svd_collaborative_filtering")
    svd = SVDRecommender()
    try:
        svd.fit(events, item_scores=pop_scores)
    except Exception as e:
        logger.warning("svd_training_failed", error=str(e))
        svd = SVDRecommender()

    return {
        "random": random_model,
        "popularity": popularity_model,
        "logistic_regression": logistic,
        "gradient_boosting": gbdt,
        "svd_collaborative_filtering": svd,
    }


def run_evaluation(
    test_ratio: float = 0.2,
    output_dir: str = "eval-output",
    db_events: list | None = None,
    db_item_scores: dict[str, float] | None = None,
    save_to_registry: bool = True,
):
    os.makedirs(output_dir, exist_ok=True)

    if db_events is not None:
        events_data = db_events
    else:
        events_data = load_events_from_db()

    if not events_data:
        logger.error("no_events_found")
        return

    events = [
        Event(
            user_id=e["user_id"],
            item_id=e["item_id"],
            event_type=e["event_type"],
            timestamp=e["timestamp"],
        )
        for e in events_data
    ]

    split = temporal_split_by_ratio(events, test_ratio=test_ratio)
    logger.info(
        "temporal_split_complete",
        train_count=len(split.train_events),
        test_count=len(split.test_events),
        cutoff_date=str(split.cutoff_date),
    )

    train_interactions = extract_user_interactions(split.train_events)
    test_interactions = extract_user_interactions(split.test_events)
    all_items = extract_unique_items(events)

    users_with_test = {u for u, items in test_interactions.items() if items}
    logger.info(
        "user_interactions",
        train_users=len(train_interactions),
        test_users=len(users_with_test),
        unique_items=len(all_items),
    )

    if not users_with_test:
        logger.error("no_test_users_found")
        return

    if db_item_scores is not None:
        pop_scores = db_item_scores
    else:
        pop_scores = load_item_scores_from_db()

    dict_events = [
        {
            "user_id": e.user_id,
            "item_id": e.item_id,
            "event_type": e.event_type,
            "timestamp": e.timestamp,
        }
        for e in split.train_events
    ]

    recommenders = build_recommenders(dict_events, pop_scores)

    results = evaluate_multiple(
        recommenders,
        train_interactions,
        test_interactions,
        all_items,
        ks=K_VALUES,
    )

    cutoff_str = split.cutoff_date.isoformat()
    summary = generate_summary(results, cutoff_date=cutoff_str)
    json_report = generate_json_report(
        results, cutoff_date=cutoff_str, config={"test_ratio": test_ratio}
    )

    print(summary)

    summary_path = os.path.join(output_dir, "evaluation_summary.txt")
    json_path = os.path.join(output_dir, "evaluation_report.json")

    with open(summary_path, "w") as f:
        f.write(summary)
    with open(json_path, "w") as f:
        f.write(json_report)

    logger.info("evaluation_complete", summary_path=summary_path, json_path=json_path)

    if save_to_registry:
        _save_models_to_registry(recommenders, results)


SAVE_CONFIGS = [
    ("logistic_regression", "LogisticRegression"),
    ("gradient_boosting", "HistGradientBoosting"),
    ("svd_collaborative_filtering", "SVD"),
]


def _save_models_to_registry(recommenders: dict, results: dict):
    db_conn = _db_connection()
    for model_name, model_type in SAVE_CONFIGS:
        recommender = recommenders.get(model_name)
        if recommender is None:
            continue
        try:
            version_tag = generate_version_tag(model_name)
            metrics = _extract_best_k_metrics(results, model_name)
            asyncio.run(
                _save_model_to_registry(
                    db_conn, model_name, model_type, recommender, version_tag, metrics
                )
            )
        except Exception as e:
            logger.warning(
                "model_registry_save_failed", model_name=model_name, error=str(e)
            )


def main():
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    parser = argparse.ArgumentParser(description="RankFlow Offline Evaluation")
    parser.add_argument(
        "--test-ratio",
        type=float,
        default=0.2,
        help="Fraction of events to use as test set (default: 0.2)",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="eval-output",
        help="Output directory for reports (default: eval-output)",
    )
    parser.add_argument(
        "--no-registry",
        action="store_true",
        help="Skip saving models to the registry",
    )
    args = parser.parse_args()

    run_evaluation(
        test_ratio=args.test_ratio,
        output_dir=args.output_dir,
        save_to_registry=not args.no_registry,
    )


if __name__ == "__main__":
    main()
