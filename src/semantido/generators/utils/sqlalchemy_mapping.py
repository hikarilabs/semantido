# Copyright 2025 Dragos Crintea - HikariLabs LTD
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#       http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""SQLAlchemy-specific utility functions for type mapping and join condition building."""


from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    Integer,
    Interval,
    Numeric,
    String,
    Text,
    Time,
)
from sqlalchemy.types import TypeDecorator

from semantido.generators.utils.time_grain import normalize_time_grain

##### Table Metadata Extraction


def extract_table_metadata(clazz: type, table_name: str) -> dict:
    """
    Reads semantic metadata attributes from a mapped class.

    Args:
        clazz: The Python class representing the model.
        table_name: The physical table name, used as a fallback description.

    Returns:
        dict: A dictionary of semantic metadata fields.
    """
    return {
        "description": getattr(
            clazz, "__semantic_description__", f"Table: {table_name}"
        ),
        "synonyms": getattr(clazz, "__semantic_synonyms__", None) or [],
        "sql_filters": getattr(clazz, "__semantic_sql_filters__", None) or [],
        "application_context": getattr(clazz, "__semantic_application_context__", None),
        "business_context": getattr(clazz, "__semantic_business_context__", None),
        "time_dimension": getattr(clazz, "__semantic_time_dimension__", None),
        "concept": getattr(clazz, "__semantic_concept__", None),
    }


##### Column Metadata Extraction


def extract_column_metadata(
    clazz: type, column_name: str, database_name: str | None = None
) -> dict:
    """
    Reads semantic metadata attributes from a mapped class for a specific column.

    Args:
        clazz: The model class where the column is defined.
        column_name: The name of the column attribute.
        database_name: The column's name in the database, when it differs.

    Returns:
        dict: A dictionary of semantic metadata fields for the column.
    """
    return {
        "description": getattr(
            clazz,
            f"{column_name}_description",
            f"Column: {database_name or column_name}",
        ),
        "privacy_level": getattr(clazz, f"{column_name}_privacy_level", None),
        "sample_values": getattr(clazz, f"{column_name}_sample_values", None),
        "synonyms": getattr(clazz, f"{column_name}_synonyms", []),
        "application_rules": getattr(clazz, f"{column_name}_application_rules", []),
        "is_time_dimension": bool(
            getattr(clazz, f"{column_name}_is_time_dimension", False)
        ),
        "time_grain": normalize_time_grain(
            clazz, column_name, getattr(clazz, f"{column_name}_time_grain", None)
        ),
        "concept": getattr(clazz, f"{column_name}_concept", None),
    }


def _format_reference(target_column) -> str:
    """Formats a foreign key target column as a 'table.column' reference.

    Args:
        target_column: The resolved SQLAlchemy target Column.

    Returns:
        str: The reference, schema-qualified when the target table has a schema.
    """
    table = target_column.table
    table_ref = f"{table.schema}.{table.name}" if table.schema else table.name
    return f"{table_ref}.{target_column.name}"


def resolve_foreign_key(sql_column_meta) -> tuple[bool, str | None]:
    """
    Resolves foreign key information from an SQLAlchemy column.

    Args:
        sql_column_meta: The SQLAlchemy column metadata.

    Returns:
        tuple: (is_foreign_key, references) where references are 'table.column' or None.
    """
    is_fk = len(sql_column_meta.foreign_keys) > 0
    if not is_fk:
        return False, None

    fk = next(iter(sql_column_meta.foreign_keys))
    return True, _format_reference(fk.column)


def resolve_foreign_key_constraints(
    sqlalchemy_table,
) -> list[tuple[list[str], list[str], str, list[str]]]:
    """Resolves grouped foreign key constraints from an SQLAlchemy table.

    Each entry preserves which local columns belong to one
    ``ForeignKeyConstraint`` together with their aligned target references.
    A composite foreign key yields one entry with several aligned columns;
    two single-column foreign keys to the same table yield two separate
    entries; a single-column foreign key yields one entry whose single
    reference matches the per-column ``resolve_foreign_key`` output.

    The result is sorted by local column names so exports are deterministic
    (``Table.foreign_key_constraints`` is an unordered set).

    Args:
        sqlalchemy_table: The SQLAlchemy Table to inspect.

    Returns:
        list: ``(columns, references, to_table, to_columns)`` tuples, the lists
            aligned element-for-element. ``to_table`` is the bare table name, so
            a name with dots in it needs no parsing back out of a reference.
    """
    constraints: list[tuple[list[str], list[str], str, list[str]]] = []
    for constraint in sqlalchemy_table.foreign_key_constraints:
        columns = [str(element.parent.name) for element in constraint.elements]
        references = [
            _format_reference(element.column) for element in constraint.elements
        ]
        to_table = str(constraint.elements[0].column.table.name)
        to_columns = [str(element.column.name) for element in constraint.elements]
        constraints.append((columns, references, to_table, to_columns))

    return sorted(constraints, key=lambda pair: pair[0])


def unwrap_type(sql_type):
    """Returns the SQLAlchemy type a ``TypeDecorator`` stores its values as.

    Dialects and applications wrap core types: ``databricks.sqlalchemy.TIMESTAMP``
    and the common ``UTCDateTime`` both wrap ``DateTime`` without inheriting from
    it, so an ``isinstance`` check on the wrapper misses them. ``Interval`` is
    itself a decorator over ``DateTime`` but holds a duration, so it stays as is.
    """
    while isinstance(sql_type, TypeDecorator) and not isinstance(sql_type, Interval):
        sql_type = sql_type.impl_instance
    return sql_type


def map_logical_type(sql_type) -> str | None:
    """Maps a SQLAlchemy type to an Apache Ossie ``datatype``, or None if unknown."""
    sql_type = unwrap_type(sql_type)
    if isinstance(sql_type, DateTime):
        return "DateTimeTz" if sql_type.timezone else "DateTime"
    for sqlalchemy_type, logical in (
        (Date, "Date"),
        (Time, "Time"),
        (Boolean, "Boolean"),
        (Integer, "Integer"),
        (Float, "Float"),
        (Numeric, "Decimal"),
        (String, "String"),
    ):
        if isinstance(sql_type, sqlalchemy_type):
            return logical
    return None


def map_sqlalchemy_type(sql_type) -> str:
    """
    Maps SQLAlchemy types to Postgres types.

    Args:
        sql_type: The SQLAlchemy type instance.

    Returns:
        str: A Postgres standardized type name (e.g., "INTEGER", "VARCHAR").
    """
    type_mapping = {
        Text: "TEXT",
        String: "VARCHAR",
        Integer: "INTEGER",
        Float: "FLOAT",
        Numeric: "DECIMAL",
        Boolean: "BOOLEAN",
        DateTime: "TIMESTAMP",
        Date: "DATE",
        Interval: "INTERVAL",
    }

    sql_type = unwrap_type(sql_type)
    for sqlalchemy_type, pg_type in type_mapping.items():
        if isinstance(sql_type, sqlalchemy_type):
            return pg_type

    return str(sql_type)


def build_join_condition(relationship_meta) -> str:
    """Builds the join condition string for a given relationship metadata.

    Examples:
        "users.id = posts.user_id"
        "public.users.id = blog.posts.user_id"
        "products.store_id = sales.store_id AND products.product_id = sales.product_id"

    Args:
        relationship_meta: The relationship metadata given by SQLAlchemy.

    Returns:
        str: The join condition string for the given relationship metadata.

    Raises:
        ValueError: If no local/remote column pairs are found.
    """
    local_cols = []
    remote_cols = []

    for local, remote in relationship_meta.local_remote_pairs:
        local_table = (
            f"{local.table.schema}.{local.table.name}"
            if local.table.schema
            else local.table.name
        )
        remote_table = (
            f"{remote.table.schema}.{remote.table.name}"
            if remote.table.schema
            else remote.table.name
        )
        local_cols.append(f"{local_table}.{local.name}")
        remote_cols.append(f"{remote_table}.{remote.name}")

    conditions = [
        f"{local} = {remote}" for local, remote in zip(local_cols, remote_cols)
    ]

    if not conditions:
        raise ValueError(
            f"Could not determine join condition for relationship "
            f"'{relationship_meta.key}': no local/remote column pairs found. "
            "Check if the relationship uses a secondary table or a custom primary join."
        )

    return " AND ".join(conditions)
