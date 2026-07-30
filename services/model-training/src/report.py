"""
Evaluation report generation.

Formats evaluation results into JSON and human-readable text summaries.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any


def format_metric(value: float) -> str:
    return f"{value:.4f}"


def generate_summary(
    results: dict[str, dict[int, dict[str, float]]],
    cutoff_date: str | None = None,
) -> str:
    lines: list[str] = []
    lines.append("=" * 60)
    lines.append("RANKFLOW OFFLINE EVALUATION REPORT")
    if cutoff_date:
        lines.append(f"Temporal split cutoff: {cutoff_date}")
    lines.append("=" * 60)
    lines.append("")

    for model_name, model_results in sorted(results.items()):
        lines.append(f"Model: {model_name}")
        lines.append("-" * 40)

        header = (
            f"{'K':>5} {'Precision@K':>12} {'Recall@K':>12} {'NDCG@K':>12} {'Users':>8}"
        )
        lines.append(header)
        lines.append("-" * len(header))

        for k in sorted(model_results.keys()):
            metrics = model_results[k]
            prec = format_metric(metrics.get("precision", 0.0))
            rec = format_metric(metrics.get("recall", 0.0))
            ndcg = format_metric(metrics.get("ndcg", 0.0))
            users = metrics.get("user_count", 0)
            lines.append(f"{k:>5} {prec:>12} {rec:>12} {ndcg:>12} {users:>8}")

        lines.append("")

    return "\n".join(lines)


def generate_json_report(
    results: dict[str, dict[int, dict[str, float]]],
    cutoff_date: str | None = None,
    config: dict[str, Any] | None = None,
) -> str:
    report: dict[str, Any] = {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "pipeline": "offline_evaluation",
        "version": "0.5.0",
    }
    if cutoff_date:
        report["cutoff_date"] = cutoff_date
    if config:
        report["config"] = config

    models: dict[str, Any] = {}
    for model_name, model_results in sorted(results.items()):
        models[model_name] = {
            str(k): {
                "precision": round(v.get("precision", 0.0), 6),
                "recall": round(v.get("recall", 0.0), 6),
                "ndcg": round(v.get("ndcg", 0.0), 6),
                "user_count": v.get("user_count", 0),
            }
            for k, v in sorted(model_results.items())
        }
    report["models"] = models

    return json.dumps(report, indent=2)
