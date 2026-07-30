"""
Temporal train/test split for offline evaluation.

Events are sorted by timestamp and split at a cutoff point:
earlier events become the training set, later events become the test set.
"""

from __future__ import annotations

from datetime import datetime
from typing import NamedTuple


class Event(NamedTuple):
    user_id: str
    item_id: str
    event_type: str
    timestamp: datetime


class TrainTestSplit(NamedTuple):
    train_events: list[Event]
    test_events: list[Event]
    cutoff_date: datetime


def temporal_split_by_ratio(
    events: list[Event],
    test_ratio: float = 0.2,
) -> TrainTestSplit:
    if not events:
        raise ValueError("events list must not be empty")
    if not 0.0 < test_ratio < 1.0:
        raise ValueError("test_ratio must be between 0 and 1")

    sorted_events = sorted(events, key=lambda e: e.timestamp)
    cutoff_index = int(len(sorted_events) * (1.0 - test_ratio))
    if cutoff_index >= len(sorted_events):
        cutoff_index = len(sorted_events) - 1
    if cutoff_index < 1:
        cutoff_index = 1

    train = sorted_events[:cutoff_index]
    test = sorted_events[cutoff_index:]

    cutoff_date = test[0].timestamp if test else sorted_events[-1].timestamp

    return TrainTestSplit(train_events=train, test_events=test, cutoff_date=cutoff_date)


def temporal_split_by_date(
    events: list[Event],
    cutoff_date: datetime,
) -> TrainTestSplit:
    if not events:
        raise ValueError("events list must not be empty")

    train: list[Event] = []
    test: list[Event] = []
    for event in events:
        if event.timestamp < cutoff_date:
            train.append(event)
        else:
            test.append(event)

    return TrainTestSplit(train_events=train, test_events=test, cutoff_date=cutoff_date)


def extract_user_interactions(
    events: list[Event],
    relevant_event_types: frozenset[str] | None = None,
) -> dict[str, set[str]]:
    result: dict[str, set[str]] = {}
    for event in events:
        if (
            relevant_event_types is not None
            and event.event_type not in relevant_event_types
        ):
            continue
        if event.user_id not in result:
            result[event.user_id] = set()
        result[event.user_id].add(event.item_id)
    return result


def extract_unique_items(events: list[Event]) -> list[str]:
    seen: set[str] = set()
    items: list[str] = []
    for event in events:
        if event.item_id not in seen:
            seen.add(event.item_id)
            items.append(event.item_id)
    return items
