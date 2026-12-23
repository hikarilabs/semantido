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

"""Defines the data structures for the semantic representation of the database schema."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from semantido.generators.concept_registry import ConceptRegistry


class PrivacyLevel(Enum):
    """
    Defines the data sensitivity levels for columns.

    Used to inform downstream consumers (like LLMs or BI tools) about
    the accessibility and security requirements of specific data points.
    """

    PUBLIC = "public"
    INTERNAL = "internal"
    RESTRICTED = "restricted"
    CONFIDENTIAL = "confidential"


class TimeGrain(Enum):
    """Native resolution of a time dimension — the floor for GROUP BY."""

    SECOND = "second"
    MINUTE = "minute"
    HOUR = "hour"
    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    QUARTER = "quarter"
    YEAR = "year"

    def __lt__(self, other: "TimeGrain") -> bool:
        if not isinstance(other, TimeGrain):
            raise TypeError("Cannot compare TimeGrain with non-TimeGrain object")
        order = list(type(self))
        return order.index(self) < order.index(other)

    def __le__(self, other: "TimeGrain") -> bool:
        if not isinstance(other, TimeGrain):
            raise TypeError("Cannot compare TimeGrain with non-TimeGrain object")
        return self == other or self < other


class RelationshipType(Enum):
    """
    Specifies the cardinality of a database relationship.

    Helps in determining how to construct joins and aggregate data.
    """

    ONE_TO_ONE = "one-to-one"
    ONE_TO_MANY = "one-to-many"
    MANY_TO_ONE = "many-to-one"
    MANY_TO_MANY = "many-to-many"


@dataclass
class ForeignKeyInfo:
    """
    Represents one foreign key constraint as a group.

    Unlike the per-column ``Column.references`` flattening, this preserves
    which local columns belong to a single ``ForeignKeyConstraint``,
    allowing composite foreign keys to be distinguished from several
    independent single-column foreign keys that happen to target the same
    table.

    Attributes:
        columns: The local column names participating in the constraint,
            in declaration order.
        references: The target references (format: 'table.column',
            schema-qualified when present), aligned element-for-element
            with ``columns``.
        to_table: The bare name of the target table.
        to_columns: The target column names, aligned with ``columns``.
    """

    columns: list[str]
    references: list[str]
    to_table: str = ""
    to_columns: list[str] = field(default_factory=list)


@dataclass
class Column:
    # pylint: disable=R0902
    """
    Represents a database column with enriched semantic metadata.

    Attributes:
        name: The physical name of the column in the database.
        data_type: The normalized data type (e.g., VARCHAR, INTEGER).
        description: A human-readable explanation of the column's content.
        privacy_level: The sensitivity classification of the data.
        sample_values: A list of example data points to help clarify the content.
        synonyms: Alternative terms for the column name.
        is_foreign_key: Boolean flag indicating if this column links to another table.
        references: The target table and column (format: 'table.column') if a foreign key.
        application_rules: Specific business logic or constraints are applied to this column.
        logical_type: The Apache Ossie datatype, or None when no portable type fits.
    """

    name: str
    data_type: str
    description: str
    privacy_level: PrivacyLevel
    sample_values: list[str] | None = None
    synonyms: list[str] | None = None
    is_foreign_key: bool = False
    references: str | None = None  # Format: table.column
    application_rules: list[str] | None = None

    # Apache Ossie Extended Field
    is_time_dimension: bool | None = False
    time_grain: TimeGrain | None = None

    # Concept tier (v0.4.0): id of the registered concept this column realizes
    concept: str | None = None

    # Apache Ossie logical datatype (v0.7.0), None when the type is not portable
    logical_type: str | None = None


@dataclass
class Table:
    # pylint: disable=R0902
    """
    Represents a database table enriched with semantic and contextual information.

    By capturing application and business contexts, this class helps disambiguate
    entities that might have generic names but specific roles in different domains.

    Attributes:
        name: The physical name of the table in the database.
        description: A human-readable explanation of the table's purpose.
        columns: A list of Column objects belonging to this table.
        primary_key: The primary key column names (composite keys keep
            every member column, in declaration order).
        unique_keys: Additional unique constraints, one list of column
            names per constraint. Feeds Apache Ossie cardinality inference:
            an omitted unique key degrades relationships targeting those
            columns to worst-case N:N.
        foreign_keys: The table's foreign key constraints, each kept as a
            group (see ``ForeignKeyInfo``). This retains the composite-FK
            structure that the per-column ``Column.references`` flattening
            discards, so downstream consumers can tell a composite foreign
            key apart from several single-column ones to the same table.
        schema: The database schema to which the table belongs.
        synonyms: Alternative names for the entity represented by the table.
        sql_filters: Default SQL fragments for filtering or security.
        application_context: The functional area of the application using this table.
        business_context: The business domain or logic this table serves.
    """

    name: str
    description: str
    columns: list[Column]
    primary_key: list[str] | None
    schema: str | None = None
    unique_keys: list[list[str]] | None = None
    foreign_keys: list[ForeignKeyInfo] | None = None
    synonyms: list[str] | None = None
    sql_filters: list[str] | None = None
    application_context: str | None = None
    business_context: str | None = None

    # Apache Ossie Extended Field
    time_dimension: str | None = None

    # Concept tier (v0.4.0): id of the registered concept this table realizes
    concept: str | None = None


@dataclass
class Relationship:
    """
    Represents a semantic link between two database tables.

    Attributes:
        from_table: The name of the source table.
        to_table: The name of the target table.
        join_condition: The SQL fragment defining how the tables link.
        relationship_type: The cardinality of the link.
        description: A plain-language explanation of the relationship logic.
    """

    from_table: str
    to_table: str
    join_condition: str
    relationship_type: (
        RelationshipType  # Example: "one-to-many", "many-to-one", "many-to-many"
    )
    description: str


@dataclass
class SemanticLayer:
    """
    The central repository for all semantic metadata extracted from the database.

    This class serves as the final output of the synchronization process,
    containing structured information about tables, their relationships,
    and a global application glossary. It provides methods for serializing
    this metadata to JSON for use by external tools or LLMs.
    """

    tables: dict[str, Table] = field(default_factory=dict[str, Table])
    relationships: list[Relationship] = field(default_factory=list[Relationship])
    application_glossary: dict[str, str] = field(default_factory=dict[dict, str])
    concept_registry: ConceptRegistry | None = None

    def add_table(self, table: Table):
        """
        Registers a new table definition in the semantic layer.

        Args:
            table: The Table object containing columns and semantic metadata.
        """
        self.tables[table.name] = table

    def add_relationship(self, relationship: Relationship):
        """
        Registers a relationship between two tables in the semantic layer.

        Args:
            relationship: The Relationship object defining the join logic and cardinality.
        """
        self.relationships.append(relationship)

    @staticmethod
    def _remove_empty_values(obj):
        """
        Recursively removes keys with None, empty lists, or empty dicts from a dictionary.
        This helps produce cleaner JSON output by eliminating null and empty collection values.

        Args:
            obj: A dictionary, list, or primitive value to clean.

        Returns:
            The cleaned object where an empty value is removed.
        """
        if isinstance(obj, dict):
            return {
                k: SemanticLayer._remove_empty_values(v)
                for k, v in obj.items()
                if v is not None and v != [] and v != {}
            }

        if isinstance(obj, list):
            return [
                SemanticLayer._remove_empty_values(item)
                for item in obj
                if item is not None and item != [] and item != {}
            ]

        return obj

    def to_dict(self, include_empty: bool = False) -> dict[str, Any]:
        """
        Converts the entire semantic layer into a nested dictionary structure.

        Args:
            include_empty: If False (default), removes null and empty collection values.
                          If True, includes all values as-is.

        Returns:
            dict: A dictionary representation suitable for JSON serialization.
        """
        raw_dict = {
            "tables": {
                name: {
                    "name": table.name,
                    "description": table.description,
                    "primary_key": table.primary_key,
                    "unique_keys": table.unique_keys,
                    "foreign_keys": (
                        [
                            {
                                "columns": fk.columns,
                                "references": fk.references,
                            }
                            for fk in table.foreign_keys
                        ]
                        if table.foreign_keys
                        else None
                    ),
                    "schema": table.schema,
                    "synonyms": table.synonyms,
                    "sql_filters": table.sql_filters,
                    "application_context": table.application_context,
                    "business_context": table.business_context,
                    "time_dimension": table.time_dimension,
                    "concept": table.concept,
                    "columns": [
                        {
                            "name": column.name,
                            "data_type": column.data_type,
                            "description": column.description,
                            "privacy_level": (
                                column.privacy_level.value
                                if isinstance(column.privacy_level, Enum)
                                else column.privacy_level
                            ),
                            "sample_values": column.sample_values,
                            "synonyms": column.synonyms,
                            "is_foreign_key": column.is_foreign_key,
                            "references": column.references,
                            "application_rules": column.application_rules,
                            "is_time_dimension": column.is_time_dimension or None,
                            "time_grain": (
                                column.time_grain.value
                                if isinstance(column.time_grain, Enum)
                                else column.time_grain
                            ),
                            "concept": column.concept,
                        }
                        for column in table.columns
                    ],
                }
                for name, table in self.tables.items()
            },
            "relationships": [
                {
                    "from_table": relationship.from_table,
                    "to_table": relationship.to_table,
                    "join_condition": relationship.join_condition,
                    "relationship_type": (
                        relationship.relationship_type.value
                        if isinstance(relationship.relationship_type, Enum)
                        else relationship.relationship_type
                    ),
                    "description": relationship.description,
                }
                for relationship in self.relationships
            ],
        }

        if self.concept_registry is not None:
            raw_dict["concepts"] = self.concept_registry.to_dict()

        if include_empty:
            return raw_dict

        cleaned = self._remove_empty_values(raw_dict)

        cleaned.setdefault("tables", {})
        cleaned.setdefault("relationships", [])

        return cleaned
