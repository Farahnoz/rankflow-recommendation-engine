#!/usr/bin/env python3
"""
Dead-letter reprocessing script — reads failed events from dead_letter_events
and re-publishes them to the main Kafka topic.

Usage:
    python scripts/reprocess-dead-letter.py [--limit 100] [--dry-run] [--delete-after]

M8: Dead-letter reprocessing for resilience.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from typing import Any

import structlog
from confluent_kafka import Producer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

logger = structlog.get_logger()

DB_CONNECTION = os.environ.get(
    "POSTGRES_CONNECTION_STRING",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/rankflow",
)
KAFKA_BOOTSTRAP_SERVERS = os.environ.get(
    "KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"
)
KAFKA_TOPIC = os.environ.get("KAFKA_TOPIC", "rankflow.events.v1")


def _build_producer() -> Producer:
    conf = {
        "bootstrap.servers": KAFKA_BOOTSTRAP_SERVERS,
        "queue.buffering.max.messages": 10000,
        "message.timeout.ms": 5000,
    }
    return Producer(conf)


async def fetch_dead_letters(
    session: AsyncSession,
    limit: int = 100,
) -> list[dict[str, Any]]:
    result = await session.execute(
        text(
            """
            SELECT id, event_id, original_topic, original_partition,
                   original_offset, error_message, error_type,
                   raw_payload, retry_count, failed_at
            FROM dead_letter_events
            ORDER BY failed_at ASC
            LIMIT :limit
            """
        ),
        {"limit": limit},
    )
    rows = result.fetchall()
    return [
        {
            "id": int(r[0]),
            "event_id": str(r[1]),
            "original_topic": str(r[2]),
            "original_partition": int(r[3]),
            "original_offset": int(r[4]),
            "error_message": str(r[5]) if r[5] else None,
            "error_type": str(r[6]) if r[6] else None,
            "raw_payload": r[7] if isinstance(r[7], dict) else json.loads(r[7]),
            "retry_count": int(r[8]),
            "failed_at": r[9].isoformat() if r[9] else None,
        }
        for r in rows
    ]


def publish_to_kafka(
    producer: Producer,
    payload: dict[str, Any],
    event_id: str,
) -> bool:
    try:
        producer.produce(
            KAFKA_TOPIC,
            key=event_id.encode("utf-8"),
            value=json.dumps(payload).encode("utf-8"),
            callback=lambda err, msg: None,
        )
        producer.flush(timeout=5)
        return True
    except Exception as e:
        logger.error("kafka_publish_failed", event_id=event_id, error=str(e))
        return False


async def delete_dead_letter(
    session: AsyncSession,
    dl_id: int,
):
    await session.execute(
        text("DELETE FROM dead_letter_events WHERE id = :id"),
        {"id": dl_id},
    )
    await session.commit()


async def reprocess(
    limit: int = 100,
    dry_run: bool = False,
    delete_after: bool = False,
) -> int:
    structlog.configure(
        processors=[
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.dev.ConsoleRenderer(),
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    engine = create_async_engine(
        DB_CONNECTION,
        echo=False,
        pool_size=1,
        connect_args={"server_settings": {"statement_timeout": "30000"}},
    )
    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    producer = _build_producer()

    async with session_factory() as session:
        dead_letters = await fetch_dead_letters(session, limit=limit)

    if not dead_letters:
        logger.info("no_dead_letters_found")
        await engine.dispose()
        return 0

    logger.info(
        "reprocessing_started",
        count=len(dead_letters),
        dry_run=dry_run,
        topic=KAFKA_TOPIC,
    )

    success_count = 0
    for dl in dead_letters:
        raw_payload = dl["raw_payload"]
        event_id = dl["event_id"]

        if dry_run:
            logger.info(
                "dry_run_skip",
                event_id=event_id,
                error_type=dl["error_type"],
                error_message=dl["error_message"],
            )
            continue

        ok = publish_to_kafka(producer, raw_payload, event_id)
        if ok:
            success_count += 1
            logger.info(
                "republished",
                event_id=event_id,
                dl_id=dl["id"],
            )
            if delete_after:
                async with session_factory() as session:
                    await delete_dead_letter(session, dl["id"])
                logger.info("deleted", dl_id=dl["id"])
        else:
            logger.error(
                "reprocess_failed",
                event_id=event_id,
                dl_id=dl["id"],
            )

    await engine.dispose()
    logger.info(
        "reprocessing_complete",
        total=len(dead_letters),
        success=success_count,
        failed=len(dead_letters) - success_count,
    )
    return len(dead_letters)


def main():
    parser = argparse.ArgumentParser(
        description="Reprocess dead-letter events back to the main Kafka topic"
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=100,
        help="Max number of dead-letter events to reprocess (default: 100)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List dead-letter events without publishing",
    )
    parser.add_argument(
        "--delete-after",
        action="store_true",
        help="Delete dead-letter entries after successful reprocessing",
    )
    args = parser.parse_args()

    count = asyncio.run(
        reprocess(
            limit=args.limit,
            dry_run=args.dry_run,
            delete_after=args.delete_after,
        )
    )
    sys.exit(0 if count >= 0 else 1)


if __name__ == "__main__":
    main()
