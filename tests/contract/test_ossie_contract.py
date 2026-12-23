"""What a consumer relies on in an exported Ossie document."""

import pytest
from sqlalchemy import (
    BigInteger,
    Column,
    ForeignKey,
    ForeignKeyConstraint,
    Interval,
)
from sqlalchemy.orm import DeclarativeBase, relationship

from contract.models import build_layer
from semantido import SemanticBase, semantic_table
from semantido.exporters import to_markdown, to_ossie_dict


@pytest.fixture(name="layer")
def layer_fixture():
    return build_layer()


@pytest.fixture(name="doc")
def doc_fixture(layer):
    return to_ossie_dict(layer, model_name="contract")


def _dataset(doc, name):
    return next(d for d in doc["datasets"] if d["name"] == name)


def _field(doc, dataset, name):
    return next(f for f in _dataset(doc, dataset)["fields"] if f["name"] == name)


def test_model_sits_at_the_root(doc):
    assert doc["version"] == "0.3.0.dev0"
    assert doc["name"] == "contract"


def test_expressions_are_portable_sql_only(doc):
    for dataset in doc["datasets"]:
        for field in dataset["fields"]:
            assert list(field["expression"]) == ["sql"]


@pytest.mark.parametrize(
    "dataset, column, sql",
    [
        ("party", "PARTY_ID", '"PARTY_ID"'),
        ("party", "lei_code", "lei_code"),
        ("trade", "Notional Amt", '"Notional Amt"'),
        ("trade", "order", '"order"'),
    ],
)
def test_expression_is_the_database_column(doc, dataset, column, sql):
    assert _field(doc, dataset, column)["expression"]["sql"] == sql


def test_keys_and_joins_name_declared_fields(doc):
    fields = {d["name"]: {f["name"] for f in d["fields"]} for d in doc["datasets"]}
    for dataset in doc["datasets"]:
        for key in [dataset.get("primary_key", []), *dataset.get("unique_keys", [])]:
            assert set(key) <= fields[dataset["name"]]
    for rel in doc["relationships"]:
        assert set(rel["from_columns"]) <= fields[rel["from"]]
        assert set(rel["to_columns"]) <= fields[rel["to"]]


def test_every_foreign_key_is_one_uniquely_named_relationship(doc):
    names = [r["name"] for r in doc["relationships"]]
    assert sorted(names) == [
        "cashflow_to_leg",
        "confirmation_to_trade",
        "leg_to_trade",
        "trade_to_party_buyer_id",
        "trade_to_party_seller_id",
    ]


def test_roles(doc):
    assert _field(doc, "trade", "exec_ts")["dimension"] == {"is_time": True}
    assert _field(doc, "trade", "created_at")["dimension"] == {"is_time": False}
    assert _field(doc, "trade", "trader_email")["dimension"] == {"is_time": False}
    assert _field(doc, "trade", "buyer_id")["dimension"] == {"is_time": False}
    assert "dimension" not in _field(doc, "trade", "Notional Amt")


def test_datatypes(doc):
    assert _field(doc, "trade", "exec_ts")["datatype"] == "DateTimeTz"
    assert _field(doc, "trade", "created_at")["datatype"] == "DateTime"
    assert _field(doc, "trade", "Notional Amt")["datatype"] == "Decimal"


def test_interval_is_not_a_time_axis():
    class Base(SemanticBase, DeclarativeBase):
        pass

    @semantic_table(description="t", time_dimension="duration")
    class _T(Base):
        __tablename__ = "t"
        id = Column(BigInteger, primary_key=True)
        duration = Column(Interval)

    with pytest.raises(RuntimeError):
        Base.get_semantic_bridge().sync_from_models()


def test_removed_columns_take_their_keys_and_joins_with_them(layer):
    trade = layer.tables["trade"]
    trade.columns = [c for c in trade.columns if c.name != "trade_id"]
    doc = to_ossie_dict(layer, model_name="contract")
    assert "primary_key" not in _dataset(doc, "trade")
    assert "leg_to_trade" not in {r["name"] for r in doc["relationships"]}


def test_markdown_shows_database_columns(layer):
    text = to_markdown(layer)
    assert "PARTY_ID" in text
    assert "Column: id" not in text


def test_yaml_export_accepts_explicit_column_names(layer):
    yaml = pytest.importorskip("yaml")
    from semantido.exporters import to_ossie_yaml

    text = to_ossie_yaml(layer, model_name="contract")
    assert yaml.safe_load(text) == to_ossie_dict(layer, model_name="contract")


def test_foreign_key_into_a_dotted_table_name():
    class Base(SemanticBase, DeclarativeBase):
        pass

    @semantic_table(description="orders")
    class Orders(Base):
        __tablename__ = "etd.orders"
        order_id = Column(BigInteger, primary_key=True)

    @semantic_table(description="fills")
    class _Fills(Base):
        __tablename__ = "etd.fills"
        fill_id = Column(BigInteger, primary_key=True)
        order_id = Column(BigInteger, ForeignKey(Orders.__table__.c.order_id))

    layer = Base.get_semantic_bridge().sync_from_models()
    (rel,) = to_ossie_dict(layer, model_name="topics")["relationships"]
    assert (rel["from"], rel["to"]) == ("etd.fills", "etd.orders")


@pytest.mark.parametrize("schema", [None, "main.ref"])
def test_relationship_in_another_column_order_is_the_same_join(schema):
    class Base(SemanticBase, DeclarativeBase):
        pass

    prefix = f"{schema}." if schema else ""

    @semantic_table(description="legs")
    class Leg(Base):
        __tablename__ = "leg"
        __table_args__ = {"schema": schema}
        trade_id = Column(BigInteger, primary_key=True)
        leg_no = Column(BigInteger, primary_key=True)
        flows = relationship("Flow", back_populates="leg")

    @semantic_table(description="flows")
    class Flow(Base):
        __tablename__ = "flow"
        __table_args__ = (
            ForeignKeyConstraint(
                ["trade_id", "leg_no"],
                [f"{prefix}leg.trade_id", f"{prefix}leg.leg_no"],
            ),
            {"schema": schema},
        )
        flow_id = Column(BigInteger, primary_key=True)
        trade_id = Column(BigInteger)
        leg_no = Column(BigInteger)
        leg = relationship(
            Leg,
            primaryjoin=(leg_no == Leg.leg_no) & (trade_id == Leg.trade_id),
            back_populates="flows",
        )
        leg_relationship_description = "The leg that pays."

    layer = Base.get_semantic_bridge().sync_from_models()
    assert to_ossie_dict(layer, model_name="legs")["relationships"] == [
        {
            "name": "flow_to_leg",
            "from": "flow",
            "to": "leg",
            "from_columns": ["trade_id", "leg_no"],
            "to_columns": ["trade_id", "leg_no"],
            "ai_context": {"instructions": "The leg that pays."},
        }
    ]


def test_relationship_on_dotted_columns_keeps_its_description():
    class Base(SemanticBase, DeclarativeBase):
        pass

    @semantic_table(description="orders")
    class Order(Base):
        __tablename__ = "etd.orders"
        order_id = Column("order.id", BigInteger, primary_key=True)

    @semantic_table(description="fills")
    class Fill(Base):
        __tablename__ = "etd.fills"
        fill_id = Column(BigInteger, primary_key=True)
        order_id = Column("order.ref", BigInteger, ForeignKey(Order.order_id))
        order = relationship(Order)
        order_relationship_description = "The order this fill executes."

    layer = Base.get_semantic_bridge().sync_from_models()
    (rel,) = to_ossie_dict(layer, model_name="topics")["relationships"]
    assert (rel["from_columns"], rel["to_columns"]) == (["order.ref"], ["order.id"])
    assert rel["ai_context"] == {"instructions": "The order this fill executes."}
