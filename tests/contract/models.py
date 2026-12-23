"""Every shape that has broken a consumer, in one small trading schema."""

import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.orm import DeclarativeBase, relationship
from sqlalchemy.types import TypeDecorator

from semantido import SemanticBase, semantic_table
from semantido.generators.semantic_layer import PrivacyLevel


class UTCDateTime(TypeDecorator):
    """The usual application-side timestamp wrapper."""

    impl = DateTime(timezone=True)
    cache_ok = True


class Base(SemanticBase, DeclarativeBase):
    pass


@semantic_table(description="Legal entities.", synonyms=["counterparties"])
class Party(Base):
    __tablename__ = "party"
    __table_args__ = {"schema": "ref"}
    id = Column("PARTY_ID", BigInteger, primary_key=True)  # renamed, upper case
    lei = Column("lei_code", String(20), unique=True)  # renamed, unique
    lei_synonyms = ["LEI", "legal entity identifier"]


@semantic_table(
    description="One row per trade.",
    time_dimension="executed_at",
    sql_filters=["is_cancelled = FALSE"],
    business_context="Notional is unsigned.",
)
class Trade(Base):
    __tablename__ = "trade"
    __table_args__ = {"schema": "ref"}
    trade_id = Column(BigInteger, primary_key=True)
    buyer_id = Column(
        BigInteger, ForeignKey("ref.party.PARTY_ID")
    )  # two keys, one target
    seller_id = Column(BigInteger, ForeignKey("ref.party.PARTY_ID"))
    executed_at = Column("exec_ts", UTCDateTime)  # wrapped, renamed time axis
    created_at = Column(DateTime)  # audit
    value_date = Column(Date)
    value_date_sample_values = [datetime.date(2026, 1, 2)]
    notional = Column("Notional Amt", Numeric(18, 2))  # needs quoting
    notional_description = "Unsigned notional."
    notional_sample_values = [Decimal("1000000.00")]
    order = Column("order", Integer)  # reserved word
    is_cancelled = Column(Boolean)
    trader_email = Column(String(200))
    trader_email_privacy_level = PrivacyLevel.CONFIDENTIAL
    buyer = relationship("Party", foreign_keys=[buyer_id])
    buyer_relationship_description = "The party that bought."
    seller = relationship("Party", foreign_keys=[seller_id])
    seller_relationship_description = "The party that sold."


@semantic_table(description="One row per trade that has a confirmation.")
class Confirmation(Base):
    __tablename__ = "confirmation"
    __table_args__ = {"schema": "ref"}
    trade_id = Column(
        BigInteger, ForeignKey("ref.trade.trade_id"), primary_key=True
    )  # 1:1, no relationship()
    status = Column(String(10))


@semantic_table(description="Trade legs.")
class Leg(Base):
    __tablename__ = "leg"
    __table_args__ = {"schema": "ref"}
    trade_id = Column(BigInteger, ForeignKey("ref.trade.trade_id"), primary_key=True)
    leg_no = Column(Integer, primary_key=True)


@semantic_table(description="Cash flows of a leg.")
class Cashflow(Base):
    __tablename__ = "cashflow"
    __table_args__ = (
        ForeignKeyConstraint(
            ["trade_id", "leg_no"], ["ref.leg.trade_id", "ref.leg.leg_no"]
        ),
        {"schema": "ref"},
    )
    cashflow_id = Column(BigInteger, primary_key=True)
    trade_id = Column(BigInteger)
    leg_no = Column(Integer)  # composite key
    amount = Column(Numeric(18, 2))


def build_layer():
    return Base.get_semantic_bridge().sync_from_models()
