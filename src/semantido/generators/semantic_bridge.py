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

"""Extracts and synchronizes semantic metadata from SQLAlchemy models into a unified layer."""


from sqlalchemy import (
    Date,
    DateTime,
)

from semantido.generators.concept_registry import ConceptRegistry
from semantido.generators.semantic_layer import (
    Column,
    ForeignKeyInfo,
    Relationship,
    RelationshipType,
    SemanticLayer,
    Table,
)
from semantido.generators.utils import check_grain_supported_by_type
from semantido.generators.utils.sqlalchemy_mapping import (
    build_join_condition,
    extract_column_metadata,
    extract_table_metadata,
    map_logical_type,
    map_sqlalchemy_type,
    resolve_foreign_key,
    resolve_foreign_key_constraints,
    unwrap_type,
)


class SQLAlchemySemanticBridge:
    """
    Bridge between SQLAlchemy models and the semantic layer.

    This class serves as the extraction engine that inspects SQLAlchemy's internal
    registry to generate a structured `SemanticLayer`. It handles the conversion of
    SQL types to normalized types, builds join conditions for relationships, and
    retrieves semantic metadata attached via decorators.
    """

    def __init__(self, base):
        self.base = base
        self.semantic_layer = SemanticLayer()
        self._model_registry: dict[str, type] = {}

    def get_semantic_layer(self) -> SemanticLayer:
        """
        Retrieves the current semantic layer instance.

        Returns:
            SemanticLayer: The object containing extracted table and relationship metadata.
        """
        return self.semantic_layer

    def sync_from_models(
        self, concept_registry: ConceptRegistry | None = None
    ) -> SemanticLayer:
        """
        Extracts schema and semantic information from all mapped models.

        This method clears any previously cached metadata and performs a full scan
        of the SQLAlchemy registry to rebuild the semantic layer.

        Args:
            concept_registry: Optional registry the models' concept
                references are resolved against. When provided, the
                registry itself is validated first, then every
                ``concept=...`` / ``<column>_concept`` reference must
                resolve to a registered concept id — unknown references
                fail the sync (same policy as ``time_dimension``).

        Returns:
            SemanticLayer: The fully populated semantic layer.
        """
        self.semantic_layer.tables.clear()
        self.semantic_layer.relationships.clear()
        self._model_registry.clear()

        # Get all mapped classes. registry.mappers is a frozenset, so its
        # iteration order varies across processes (hash randomization);
        # sort by table name so exports are deterministic and diffable.
        mappers = sorted(
            self.base.registry.mappers,
            key=lambda mapper: str(mapper.persist_selectable.name),
        )
        for mapper in mappers:
            clazz = mapper.class_
            table_name = str(mapper.persist_selectable.name)

            # Add the current mapped table to the model registry
            self._model_registry[table_name] = clazz

            try:
                # Extract table information
                table = self._extract_table(clazz, mapper)
                self.semantic_layer.add_table(table)

                # Extract table relationships
                relationships = self._extract_relationships(clazz, mapper)
                for relationship in relationships:
                    self.semantic_layer.add_relationship(relationship)

            except Exception as exc:
                raise RuntimeError(
                    f"Failed to extract semantic metadata for model "
                    f"'{clazz.__name__}' (table: '{table_name}')"
                ) from exc

        self.semantic_layer.concept_registry = concept_registry
        if concept_registry is not None:
            concept_registry.validate()
            self._validate_concept_references(concept_registry)

        return self.semantic_layer

    def _validate_concept_references(self, registry: ConceptRegistry) -> None:
        """Checks that every declared concept reference resolves.

        Collects all unknown references across the layer and raises once,
        so a failing sync reports every dangling reference.

        Args:
            registry: The concept registry to resolve against.

        Raises:
            ValueError: Listing every unresolved concept reference.
        """
        unknown: list[str] = []
        for table in self.semantic_layer.tables.values():
            if table.concept and table.concept not in registry.concepts:
                unknown.append(f"table '{table.name}' -> {table.concept!r}")
            for column in table.columns:
                if column.concept and column.concept not in registry.concepts:
                    unknown.append(
                        f"column '{table.name}.{column.name}' -> {column.concept!r}"
                    )
        if unknown:
            raise ValueError(
                "Unresolved concept references (not in registry):\n  - "
                + "\n  - ".join(unknown)
            )

    @staticmethod
    def _extract_table(clazz: type, mapper) -> Table:
        """
        Transforms an SQLAlchemy mapped class into a semantic Table definition.

        Args:
            clazz: The Python class representing the model.
            mapper: The SQLAlchemy Mapper object containing low-level schema info.

        Returns:
            Table: A semantic representation of the table and its metadata.
        """
        table_name = str(mapper.persist_selectable.name)
        schema = (
            str(mapper.persist_selectable.schema)
            if mapper.persist_selectable.schema
            else None
        )
        meta = extract_table_metadata(clazz, table_name)

        # time dimension if declared must be of a Date or DateTime type
        time_dimension = meta["time_dimension"]
        if time_dimension is not None:
            if time_dimension not in mapper.columns:
                raise ValueError(
                    f"{clazz.__name__} time dimension: {time_dimension} "
                    f"must be a column in the table"
                )

            time_type = unwrap_type(mapper.columns[time_dimension].type)
            if not isinstance(time_type, (Date, DateTime)):
                raise ValueError(
                    f"{clazz.__name__} time dimension: {time_dimension} "
                    f"must be of a Date or DateTime type"
                )
            # Annotations name the Python attribute; the layer holds database names.
            time_dimension = str(mapper.columns[time_dimension].name)

        primary_key = [str(key.name) for key in mapper.primary_key] or None
        unique_keys = SQLAlchemySemanticBridge._extract_unique_keys(mapper, primary_key)
        foreign_keys = SQLAlchemySemanticBridge._extract_foreign_keys(mapper)

        columns = []

        for name, prop in mapper.columns.items():
            name = str(name)
            column = SQLAlchemySemanticBridge._extract_column(clazz, name, prop)
            if column.name == time_dimension:
                column.is_time_dimension = True
            columns.append(column)

        return Table(
            name=table_name,
            description=meta["description"],
            columns=columns,
            primary_key=primary_key,
            unique_keys=unique_keys,
            foreign_keys=foreign_keys,
            schema=schema,
            synonyms=meta["synonyms"],
            sql_filters=meta["sql_filters"],
            application_context=meta["application_context"],
            business_context=meta["business_context"],
            time_dimension=time_dimension,
            concept=meta["concept"],
        )

    @staticmethod
    def _extract_unique_keys(mapper, primary_key) -> list[list[str]] | None:
        """Extracts unique constraints and unique indexes as key column lists.

        Covers ``UniqueConstraint`` in ``__table_args__``, the implicit
        constraint created by ``Column(unique=True)``, and ``Index(...,
        unique=True)``. The primary key is excluded (it is already declared
        via ``primary_key``), duplicates are collapsed, and the result is
        sorted for deterministic output.

        Declaring these matters downstream: Apache Ossie cardinality inference
        (Foundation section 6.4) treats join columns with no declared key as
        worst-case N:N, so dropping a unique key silently restricts the
        query surface of every relationship targeting those columns.
        """
        # pylint: disable=C0415
        from sqlalchemy import UniqueConstraint

        table = mapper.persist_selectable
        keys: set[tuple[str, ...]] = set()

        for constraint in getattr(table, "constraints", ()):
            if isinstance(constraint, UniqueConstraint):
                keys.add(tuple(str(col.name) for col in constraint.columns))

        for index in getattr(table, "indexes", ()):
            if getattr(index, "unique", False):
                keys.add(tuple(str(col.name) for col in index.columns))

        if primary_key:
            keys.discard(tuple(primary_key))

        return [list(key) for key in sorted(keys)] or None

    @staticmethod
    def _extract_foreign_keys(mapper) -> list[ForeignKeyInfo] | None:
        """Extracts foreign key constraints as grouped ``ForeignKeyInfo``.

        Reads ``Table.foreign_key_constraints`` so a composite foreign key
        is kept as one group with aligned columns and references, rather
        than flattened to independent per-column references (as on each
        ``Column``). This lets downstream consumers tell a composite FK
        apart from several single-column FKs to the same table.
        """
        table = mapper.persist_selectable
        grouped = resolve_foreign_key_constraints(table)
        return [
            ForeignKeyInfo(columns, references, to_table, to_columns)
            for columns, references, to_table, to_columns in grouped
        ] or None

    @staticmethod
    def _extract_column(clazz: type, column_name: str, prop) -> Column:
        """
        Extracts semantic metadata and schema info for a specific column.

        Time metadata contract:
            <col>._is_time_dimension: bool marks a (secondary) business time axis
            The table PRIMARY axis is declared once on the table decorator, and it's
            applied by _extract_table
            <col>_time_grain accepts a TimeGrain enum, and declaring a grain lower than
            the table e.g., HOUR on a DATE column will emit a UserWarning

        Args:
            clazz: The model class where the column is defined.
            column_name: The name of the column attribute.
            prop: The SQLAlchemy column metadata or property.

        Returns:
            Column: The semantic Column object.
        """
        meta = extract_column_metadata(clazz, column_name, str(prop.name))
        data_type = map_sqlalchemy_type(prop.type)
        is_fk, references = resolve_foreign_key(prop)

        # value check for time grain for duration inconsistencies
        if meta["time_grain"] is not None:
            check_grain_supported_by_type(
                clazz, column_name, meta["time_grain"], unwrap_type(prop.type)
            )

        return Column(
            name=str(prop.name),
            data_type=data_type,
            description=meta["description"],
            privacy_level=meta["privacy_level"],
            sample_values=meta["sample_values"],
            synonyms=meta["synonyms"],
            is_foreign_key=is_fk,
            references=references,
            application_rules=meta["application_rules"],
            is_time_dimension=meta["is_time_dimension"],
            time_grain=meta["time_grain"],
            concept=meta["concept"],
            logical_type=map_logical_type(prop.type),
        )

    @staticmethod
    def _extract_relationships(clazz, mapper) -> list[Relationship]:
        """Inspects an SQLAlchemy mapped class and its mapper to extract
         semantic relationship metadata.

        This method iterates through all relationships defined on the SQLAlchemy model,
        identifying the target tables, determining the cardinality (One-to-Many vs. Many-to-One),
        builds the SQL join conditions, and retrieves any custom descriptions defined on the class.

        Args:
            clazz: The SQLAlchemy model class to inspect.
            mapper: The SQLAlchemy Mapper object associated with the class.

        Returns:
            list: A list of Relationship objects representing the semantic links to other tables.
        """

        _direction_map = {
            "ONETOMANY": RelationshipType.ONE_TO_MANY,
            "MANYTOONE": RelationshipType.MANY_TO_ONE,
            "ONETOONE": RelationshipType.ONE_TO_ONE,
            "MANYTOMANY": RelationshipType.MANY_TO_MANY,
        }

        relationships = []
        for relationship_name, relationship_meta in mapper.relationships.items():
            target = relationship_meta.mapper
            target_table = str(target.persist_selectable.name)
            source_table = str(mapper.persist_selectable.name)

            direction_name = relationship_meta.direction.name

            relationship_type = _direction_map.get(relationship_meta.direction.name)
            if relationship_type is None:
                raise ValueError(
                    f"Unknown relationship direction '{direction_name}' "
                    f"for relationship '{relationship_name}' on '{source_table}'"
                )

            join_condition = build_join_condition(relationship_meta)

            description = getattr(
                clazz,
                f"{relationship_name}_relationship_description",
                f"Relationship between {source_table} and {target_table}",
            )

            relationships.append(
                Relationship(
                    from_table=source_table,
                    to_table=target_table,
                    join_condition=join_condition,
                    relationship_type=relationship_type,
                    description=description,
                )
            )

        return relationships
