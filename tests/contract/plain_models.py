"""A plain star: one key per target, three-part source, one renamed column. No wrapped types so 0.6.1 can load it."""

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Numeric,
    String,
)
from sqlalchemy.orm import DeclarativeBase, relationship

from semantido import SemanticBase, semantic_table
from semantido.generators.semantic_layer import PrivacyLevel


class Base(SemanticBase, DeclarativeBase):
    pass


@semantic_table(description="Legal entities.", synonyms=["counterparties"])
class Party(Base):
    __tablename__ = "party"
    __table_args__ = {"schema": "main.ref"}
    party_id = Column(BigInteger, primary_key=True)
    party_name = Column("nm", String(200))
    party_name_synonyms = ["counterparty name"]


@semantic_table(
    description="One row per trade.",
    time_dimension="executed_at",
    sql_filters=["is_cancelled = FALSE"],
    business_context="Notional is unsigned.",
)
class Trade(Base):
    __tablename__ = "trade"
    __table_args__ = {"schema": "main.ref"}
    trade_id = Column(BigInteger, primary_key=True)
    party_id = Column(BigInteger, ForeignKey("main.ref.party.party_id"))
    executed_at = Column(DateTime)
    created_at = Column(DateTime)
    notional = Column(Numeric(18, 2))
    notional_description = "Unsigned notional."
    is_cancelled = Column(Boolean)
    trader_email = Column(String(200))
    trader_email_privacy_level = PrivacyLevel.CONFIDENTIAL
    party = relationship("Party")


def build_layer():
    return Base.get_semantic_bridge().sync_from_models()
