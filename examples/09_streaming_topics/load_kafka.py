"""Loads the example's topics into a live Kafka, so Lenses can query them.

Creates the four topics, registers the schemas in ``schema_registry/`` and sends
the ``datagen.py`` records. The defaults match the ports of the Lenses Community
Edition compose file:

    uv run --group kafka python load_kafka.py
    uv run --group kafka python load_kafka.py --reset   # delete the topics, load again

Record timestamps are the scenario's ingestion times, so ``_meta.timestamp`` shows
the late fill that Q4 is about.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import datagen
from confluent_kafka import KafkaException, Producer
from confluent_kafka.admin import AdminClient, NewTopic
from confluent_kafka.schema_registry import Schema, SchemaRegistryClient
from confluent_kafka.schema_registry.avro import AvroSerializer
from confluent_kafka.serialization import MessageField, SerializationContext

SCHEMAS = Path(__file__).parent / "schema_registry"

# topic -> (records attribute, key field, business time field, cleanup policy)
TOPICS = {
    "exchange.executions": ("executions", "execution_id", "exec_time", "delete"),
    "etd.clearing-events": ("clearing_events", "event_id", "event_time", "delete"),
    "etd.positions": ("positions", "position_key", "as_of", "compact"),
    "emir.trade-reports": ("trade_reports", "report_key", "report_time", "delete"),
}


def to_value(record: dict) -> dict:
    """The record as its Avro schema has it: no metadata, dotted names nested."""
    value: dict = {}
    for name, field_value in record.items():
        if name.startswith("_"):
            continue
        *parents, leaf = name.split(".")
        target = value
        for parent in parents:
            target = target.setdefault(parent, {})
        target[leaf] = field_value
    return value


def create_topics(admin: AdminClient, *, reset: bool) -> None:
    """Creates the topics, and stops if any exists: a second load would add duplicates."""
    existing = sorted(TOPICS.keys() & admin.list_topics(timeout=10).topics.keys())
    if existing and not reset:
        sys.exit(
            f"Already there: {', '.join(existing)}. Use --reset to load them again."
        )
    if existing:
        for future in admin.delete_topics(existing).values():
            future.result()
        deadline = time.monotonic() + 30
        while TOPICS.keys() & admin.list_topics(timeout=10).topics.keys():
            if time.monotonic() > deadline:
                sys.exit("Kafka is still deleting the old topics. Try again shortly.")
            time.sleep(0.5)

    # One partition keeps the offset order the scenario depends on. The records are
    # dated June 2026, so any time-based retention would delete them.
    new = [
        NewTopic(
            topic,
            num_partitions=1,
            replication_factor=1,
            config={"cleanup.policy": policy, "retention.ms": "-1"},
        )
        for topic, (_, _, _, policy) in TOPICS.items()
    ]
    for future in admin.create_topics(new).values():
        future.result()


def load(bootstrap: str, registry_url: str, *, reset: bool) -> None:
    """Creates the topics and sends every record, in offset order."""
    # Without log_level, the client logs every failed connection attempt.
    config = {"bootstrap.servers": bootstrap, "log_level": 0}
    registry = SchemaRegistryClient({"url": registry_url})
    try:
        # Before creating the topics, so that a rejected schema leaves none behind.
        for path in sorted(SCHEMAS.glob("*.avsc")):
            registry.register_schema(path.stem, Schema(path.read_text(), "AVRO"))
    except Exception as error:
        sys.exit(f"Schema Registry at {registry_url}: {error}")
    create_topics(AdminClient(config), reset=reset)
    producer = Producer({**config, "enable.idempotence": True})
    failures = []
    data = datagen.build()

    for topic, (attribute, key_field, time_field, _) in TOPICS.items():
        serialize_key, serialize_value = (
            AvroSerializer(registry, (SCHEMAS / f"{topic}-{part}.avsc").read_text())
            for part in ("key", "value")
        )
        records = sorted(getattr(data, attribute), key=lambda r: r["_offset"])
        for record in records:
            producer.produce(
                topic,
                key=serialize_key(
                    {key_field: record[key_field]},
                    SerializationContext(topic, MessageField.KEY),
                ),
                value=serialize_value(
                    to_value(record), SerializationContext(topic, MessageField.VALUE)
                ),
                timestamp=record.get("_ingest", record[time_field]),
                on_delivery=lambda error, _: error and failures.append(error),
            )
        print(f"{topic:22} {len(records)} records")

    if producer.flush(30) or failures:
        sys.exit(f"Not every record was delivered: {failures or 'timed out'}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bootstrap", default="localhost:9092", help="Kafka broker")
    parser.add_argument(
        "--registry", default="http://localhost:8081", help="Schema Registry URL"
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="delete the four topics and load them again",
    )
    args = parser.parse_args()
    try:
        load(args.bootstrap, args.registry, reset=args.reset)
    except KafkaException as error:
        sys.exit(f"Kafka at {args.bootstrap}: {error.args[0].str()}")


if __name__ == "__main__":
    main()
