from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class RawEvent(Base):
    __tablename__ = "raw_events"

    event_id = Column(UUID(as_uuid=True), primary_key=True)
    schema_version = Column(String(8), nullable=False)
    event_type = Column(String(64), nullable=False)
    occurred_at = Column(DateTime(timezone=True), nullable=False)
    received_at = Column(DateTime(timezone=True), nullable=False)
    user_id = Column(String(64), nullable=True)
    anonymous_id = Column(String(64), nullable=True)
    session_id = Column(String(64), nullable=True)
    item_id = Column(String(64), nullable=True)
    source = Column(String(64), nullable=False)
    event_metadata = Column("metadata", JSONB, default=dict)
    correlation_id = Column(String(36), nullable=True)
    ingested_at = Column(DateTime(timezone=True), default=datetime.utcnow)


class EventDeduplication(Base):
    __tablename__ = "event_deduplication"

    event_id = Column(UUID(as_uuid=True), primary_key=True)
    source = Column(String(64), primary_key=True)
    processed_at = Column(DateTime(timezone=True), nullable=False)
    consumer_partition = Column(Integer, nullable=False, default=0)
    consumer_offset = Column(BigInteger, nullable=False, default=0)


class DeadLetterEvent(Base):
    __tablename__ = "dead_letter_events"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    event_id = Column(UUID(as_uuid=True), nullable=False)
    original_topic = Column(String(128), nullable=False)
    original_partition = Column(Integer, nullable=False, default=0)
    original_offset = Column(BigInteger, nullable=False, default=0)
    error_message = Column(Text, nullable=True)
    error_type = Column(String(128), nullable=True)
    raw_payload = Column(JSONB, nullable=False)
    retry_count = Column(Integer, nullable=False, default=0)
    failed_at = Column(DateTime(timezone=True), nullable=False)


class ConsumerOffset(Base):
    __tablename__ = "consumer_offsets"

    partition = Column(Integer, primary_key=True)
    offset = Column(BigInteger, nullable=False, default=0)
    topic = Column(String(128), nullable=False, default="")
    group_id = Column(String(128), nullable=False, default="")
    last_updated = Column(DateTime(timezone=True), nullable=False)
