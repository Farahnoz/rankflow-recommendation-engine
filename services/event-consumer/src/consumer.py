import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import Optional

import structlog
from confluent_kafka import Consumer, KafkaError, TopicPartition
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import compute_backoff, settings
from src.database import async_session_factory, engine
from src.models import (
    Base,
    ConsumerOffset,
    DeadLetterEvent,
    EventDeduplication,
    RawEvent,
)

logger = structlog.get_logger()


class EventConsumer:
    def __init__(self):
        self.consumer: Optional[Consumer] = None
        self.running = False
        self._commit_counter = 0
        self._pending_offsets: dict[int, int] = {}
        self._current_batch: list[dict] = []

    def create_consumer(self) -> Consumer:
        conf = {
            "bootstrap.servers": settings.kafka_bootstrap_servers,
            "group.id": settings.kafka_group_id,
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
            "max.poll.interval.ms": 300000,
            "session.timeout.ms": 30000,
            "heartbeat.interval.ms": 10000,
            "max.partition.fetch.bytes": 1048576,
        }
        return Consumer(conf)

    async def ensure_topic_exists(self):
        try:
            from confluent_kafka.admin import AdminClient, NewTopic

            admin = AdminClient({"bootstrap.servers": settings.kafka_bootstrap_servers})
            existing = admin.list_topics(timeout=5).topics

            needed = [settings.kafka_topic, settings.kafka_dead_letter_topic]
            for topic in needed:
                if topic not in existing:
                    fs = admin.create_topics(
                        [NewTopic(topic, num_partitions=3, replication_factor=1)]
                    )
                    for t, f in fs.items():
                        f.result()
                        logger.info("topic_created", topic=t)
        except Exception as e:
            logger.error("topic_setup_failed", error=str(e))

    async def initialize_database(self):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("database_initialized")

    async def _send_to_dead_letter(
        self,
        session: AsyncSession,
        event_id: str,
        raw_payload: str,
        error_message: str,
        error_type: str,
        partition: int,
        offset: int,
        retry_count: int,
    ):
        parsed_payload: dict = {}
        if raw_payload:
            try:
                parsed_payload = json.loads(raw_payload)
            except json.JSONDecodeError:
                parsed_payload = {"raw": raw_payload, "parse_error": True}

        dlq_event = DeadLetterEvent(
            event_id=uuid.UUID(event_id) if event_id else uuid.uuid4(),
            original_topic=settings.kafka_topic,
            original_partition=partition,
            original_offset=offset,
            error_message=error_message,
            error_type=error_type,
            raw_payload=parsed_payload,
            retry_count=retry_count,
            failed_at=datetime.now(timezone.utc),
        )
        session.add(dlq_event)
        await session.flush()
        logger.info(
            "event_sent_to_dead_letter",
            event_id=event_id,
            partition=partition,
            offset=offset,
            error=error_type,
        )

    async def process_event(
        self,
        session: AsyncSession,
        message_value: str,
        partition: int,
        offset: int,
    ) -> bool:
        try:
            event = json.loads(message_value)
            event_id = event.get("event_id")
            source = event.get("source", "unknown")

            if not event_id:
                logger.warning("event_missing_id")
                return False

            dedup = EventDeduplication(
                event_id=event_id,
                source=source,
                processed_at=datetime.now(timezone.utc),
                consumer_partition=partition,
                consumer_offset=offset,
            )
            session.add(dedup)

            try:
                await session.flush()
            except Exception:
                await session.rollback()
                logger.info("duplicate_event_skipped", event_id=event_id)
                return True

            raw_event = RawEvent(
                event_id=event_id,
                schema_version=event.get("schema_version", "1.0"),
                event_type=event.get("event_type", "unknown"),
                occurred_at=datetime.fromisoformat(
                    event["occurred_at"].replace("Z", "+00:00")
                ),
                received_at=datetime.fromisoformat(
                    event["received_at"].replace("Z", "+00:00")
                ),
                user_id=event.get("user_id"),
                anonymous_id=event.get("anonymous_id"),
                session_id=event.get("session_id"),
                item_id=event.get("item_id"),
                source=source,
                event_metadata=event.get("metadata", {}),
                correlation_id=event.get("correlation_id"),
            )
            session.add(raw_event)
            await session.flush()
            await session.commit()

            logger.info(
                "event_persisted",
                event_id=event_id,
                event_type=event.get("event_type"),
                partition=partition,
                offset=offset,
            )
            return True

        except json.JSONDecodeError as e:
            logger.error("invalid_json", error=str(e))
            await self._send_to_dead_letter(
                session,
                event_id="",
                raw_payload=message_value,
                error_message=str(e),
                error_type="JSONDecodeError",
                partition=partition,
                offset=offset,
                retry_count=0,
            )
            await session.commit()
            return False
        except KeyError as e:
            logger.error("missing_field", field=str(e))
            await self._send_to_dead_letter(
                session,
                event_id="",
                raw_payload=message_value,
                error_message=f"Missing required field: {e}",
                error_type="KeyError",
                partition=partition,
                offset=offset,
                retry_count=0,
            )
            await session.commit()
            return False
        except Exception as e:
            logger.error("processing_error", error=str(e))
            await session.rollback()
            raise

    async def _process_with_retry(
        self,
        message_value: str,
        partition: int,
        offset: int,
    ) -> bool:
        last_error: Optional[Exception] = None

        for attempt in range(settings.consumer_max_retries + 1):
            try:
                async with async_session_factory() as session:
                    return await self.process_event(
                        session, message_value, partition, offset
                    )
            except Exception as e:
                last_error = e
                if attempt < settings.consumer_max_retries:
                    delay = compute_backoff(
                        attempt,
                        settings.consumer_retry_backoff_ms,
                        settings.consumer_retry_max_backoff_ms,
                    )
                    logger.warning(
                        "retry_attempt",
                        attempt=attempt + 1,
                        max_retries=settings.consumer_max_retries,
                        delay_seconds=delay,
                        error=str(e),
                        partition=partition,
                        offset=offset,
                    )
                    await asyncio.sleep(delay)
                else:
                    logger.error(
                        "max_retries_exceeded",
                        error=str(e),
                        partition=partition,
                        offset=offset,
                    )

        if last_error:
            try:
                async with async_session_factory() as session:
                    await self._send_to_dead_letter(
                        session,
                        event_id="unknown",
                        raw_payload=message_value,
                        error_message=str(last_error),
                        error_type=type(last_error).__name__,
                        partition=partition,
                        offset=offset,
                        retry_count=settings.consumer_max_retries,
                    )
                    await session.commit()
            except Exception as dlq_error:
                logger.error(
                    "dead_letter_failed",
                    error=str(dlq_error),
                    partition=partition,
                    offset=offset,
                )

        return False

    async def _save_offset(self, partition: int, offset: int):
        async with async_session_factory() as session:
            try:
                existing = await session.get(ConsumerOffset, partition)
                if existing:
                    existing.offset = offset
                    existing.last_updated = datetime.now(timezone.utc)
                else:
                    session.add(
                        ConsumerOffset(
                            partition=partition,
                            offset=offset,
                            topic=settings.kafka_topic,
                            group_id=settings.kafka_group_id,
                            last_updated=datetime.now(timezone.utc),
                        )
                    )
                await session.commit()
            except Exception as e:
                logger.error("offset_save_failed", error=str(e), partition=partition)

    async def _load_stored_offsets(self) -> dict[int, int]:
        offsets: dict[int, int] = {}
        try:
            async with async_session_factory() as session:
                result = await session.execute(
                    text(
                        'SELECT partition, "offset" FROM consumer_offsets '
                        "WHERE topic = :topic AND group_id = :group_id"
                    ),
                    {
                        "topic": settings.kafka_topic,
                        "group_id": settings.kafka_group_id,
                    },
                )
                for row in result:
                    offsets[row[0]] = row[1]
        except Exception as e:
            logger.error("offset_load_failed", error=str(e))
        return offsets

    async def consume(self):
        self.consumer = self.create_consumer()

        stored_offsets = await self._load_stored_offsets()
        if stored_offsets:
            assignments = [
                TopicPartition(settings.kafka_topic, p, stored_offsets[p] + 1)
                for p in sorted(stored_offsets)
            ]
            self.consumer.assign(assignments)
            logger.info(
                "offset_recovery",
                offsets={p: stored_offsets[p] for p in sorted(stored_offsets)},
            )
        else:
            self.consumer.subscribe([settings.kafka_topic])

        self.running = True

        logger.info(
            "consumer_started",
            topic=settings.kafka_topic,
            group=settings.kafka_group_id,
        )

        try:
            while self.running:
                msg = self.consumer.poll(settings.consumer_poll_timeout)

                if msg is None:
                    if self._pending_offsets:
                        await self._flush_pending_offsets()
                    await asyncio.sleep(0.1)
                    continue

                if msg.error():
                    if msg.error().code() == KafkaError._PARTITION_EOF:
                        continue
                    logger.error("consumer_error", error=msg.error().str())
                    continue

                success = await self._process_with_retry(
                    msg.value().decode("utf-8"),
                    msg.partition(),
                    msg.offset(),
                )

                if success:
                    partition = msg.partition()
                    offset = msg.offset()
                    self._pending_offsets[partition] = offset
                    self._commit_counter += 1

                    if self._commit_counter >= settings.consumer_commit_interval:
                        await self._flush_pending_offsets()

        except KeyboardInterrupt:
            logger.info("consumer_stopping")
        finally:
            await self._flush_pending_offsets()
            self.running = False
            if self.consumer:
                self.consumer.close()
            logger.info("consumer_closed")

    async def _flush_pending_offsets(self):
        if not self._pending_offsets:
            return

        for partition, offset in self._pending_offsets.items():
            self.consumer.commit(
                offsets=[TopicPartition(settings.kafka_topic, partition, offset)]
            )
            await self._save_offset(partition, offset)

        self._pending_offsets.clear()
        self._commit_counter = 0

    def stop(self):
        self.running = False


async def main():
    consumer = EventConsumer()
    await consumer.initialize_database()
    await consumer.ensure_topic_exists()
    await consumer.consume()


if __name__ == "__main__":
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
    asyncio.run(main())
