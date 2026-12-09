from sqlalchemy import Column, ForeignKey, ForeignKeyConstraint, Integer

from semantido.exporters.json_exporter import to_json
from semantido.generators.semantic_layer import PrivacyLevel, RelationshipType
from semantido.models.declarative_base import SemanticDeclarativeBase


def test_semantic_layer_generation_from_sqlalchemy(models):
    """
    Test that the semantic layer is correctly generated from
    SQLAlchemy models using the SemanticDeclarativeBase.
    """

    # Trigger the sync via the bridge
    semantic_layer = models["User"].sync_semantic_layer()

    # Verify Tables
    assert "users" in semantic_layer.tables
    assert "posts" in semantic_layer.tables

    users_table = semantic_layer.tables["users"]
    assert users_table.description == "Standard user account table"
    assert users_table.primary_key == ["id"]

    # Verify Columns and Metadata
    username_col = next(c for c in users_table.columns if c.name == "username")
    assert username_col.description == "The unique login name of the user"
    assert username_col.data_type == "VARCHAR"
    assert username_col.privacy_level == PrivacyLevel.PUBLIC

    # Verify Relationships
    assert len(semantic_layer.relationships) > 0

    # Find the relationship from posts to users
    post_to_user = next(
        r
        for r in semantic_layer.relationships
        if r.from_table == "posts" and r.to_table == "users"
    )
    assert post_to_user.relationship_type == RelationshipType.MANY_TO_ONE
    assert "posts.user_id = users.id" in post_to_user.join_condition
    assert post_to_user.description == "The user who wrote this post"


def test_to_json_export():
    """Verify that the generated bridge data can be exported to JSON."""

    class SimpleModel(SemanticDeclarativeBase):
        __tablename__ = "simple"
        id = Column(Integer, primary_key=True)

    sl = SimpleModel.sync_semantic_layer()
    json_data = to_json(sl)

    assert '"name": "simple"' in json_data
    import json as _json

    parsed = _json.loads(json_data)
    assert parsed["tables"]["users"]["primary_key"] == ["id"]


def test_composite_foreign_key_kept_as_one_group():
    """A composite ForeignKeyConstraint surfaces as a single grouped FK.

    This is the structure the per-column ``Column.references`` flattening
    loses: ``columns`` and ``references`` stay aligned element-for-element,
    and two single-column FKs to the same table remain two separate groups
    rather than collapsing into one.
    """

    class FkTarget(SemanticDeclarativeBase):
        __tablename__ = "fk_variant"
        id = Column(Integer, primary_key=True)
        variant_id = Column(Integer, primary_key=True)

    class FkParty(SemanticDeclarativeBase):
        __tablename__ = "fk_party"
        id = Column(Integer, primary_key=True)

    class FkOrder(SemanticDeclarativeBase):
        __tablename__ = "fk_orders"
        id = Column(Integer, primary_key=True)
        product_id = Column(Integer)
        variant_id = Column(Integer)
        buyer_id = Column(Integer, ForeignKey("fk_party.id"))
        seller_id = Column(Integer, ForeignKey("fk_party.id"))
        __table_args__ = (
            ForeignKeyConstraint(
                ["product_id", "variant_id"],
                ["fk_variant.id", "fk_variant.variant_id"],
            ),
        )

    sl = FkOrder.sync_semantic_layer()
    orders = sl.tables["fk_orders"]

    groups = {tuple(fk.columns): fk.references for fk in orders.foreign_keys}

    # Composite FK kept as one aligned group.
    assert groups[("product_id", "variant_id")] == [
        "fk_variant.id",
        "fk_variant.variant_id",
    ]

    # Two single-column FKs to the same table stay two separate groups.
    assert groups[("buyer_id",)] == ["fk_party.id"]
    assert groups[("seller_id",)] == ["fk_party.id"]

    # Single-column FKs still appear in the per-column representation too.
    buyer_col = next(c for c in orders.columns if c.name == "buyer_id")
    assert buyer_col.is_foreign_key is True
    assert buyer_col.references == "fk_party.id"
    assert groups[("buyer_id",)] == [buyer_col.references]


def test_foreign_keys_in_to_dict_and_omitted_when_absent():
    """Grouped FKs serialize via ``to_dict``; tables without FKs omit the key."""

    class FkOnlyParent(SemanticDeclarativeBase):
        __tablename__ = "fk_parent"
        id = Column(Integer, primary_key=True)

    class FkOnlyChild(SemanticDeclarativeBase):
        __tablename__ = "fk_child"
        id = Column(Integer, primary_key=True)
        parent_id = Column(Integer, ForeignKey("fk_parent.id"))

    tables = FkOnlyChild.sync_semantic_layer().to_dict()["tables"]

    assert tables["fk_child"]["foreign_keys"] == [
        {"columns": ["parent_id"], "references": ["fk_parent.id"]}
    ]
    # A table with no foreign keys drops the key in cleaned output.
    assert "foreign_keys" not in tables["fk_parent"]
