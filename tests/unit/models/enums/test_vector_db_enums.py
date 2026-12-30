"""Contract tests for vector database identifiers and operators."""

from minirag.models.enums import (
    DistanceMethodEnums,
    PgVectorDistanceMethodEnums,
    PgVectorIndexEnums,
    PgVectorOperatorEnums,
    PgVectorTableSchemaEnums,
    VectorDBEnums,
)


def test_vector_database_provider_values_are_stable():
    assert {member.name: member.value for member in VectorDBEnums} == {
        "PGVECTOR": "PGVECTOR",
    }


def test_pgvector_table_column_values_are_stable():
    assert {member.name: member.value for member in PgVectorTableSchemaEnums} == {
        "ID": "id",
        "TEXT": "text",
        "VECTOR": "vector",
        "CHUNK_ID": "chunk_id",
        "ASSET_ID": "asset_id",
        "METADATA": "metadata",
        "_PREFIX": "pgvector",
    }


def test_distance_method_values_are_stable():
    assert {member.name: member.value for member in DistanceMethodEnums} == {
        "COSINE": "cosine",
        "DOT": "dot",
    }


def test_pgvector_distance_method_values_are_stable():
    assert {member.name: member.value for member in PgVectorDistanceMethodEnums} == {
        "COSINE": "vector_cosine_ops",
        "DOT": "vector_ip_ops",
    }


def test_pgvector_operator_values_are_stable():
    assert {member.name: member.value for member in PgVectorOperatorEnums} == {
        "COSINE": "<=>",
        "DOT": "<#>",
    }


def test_pgvector_index_values_are_stable():
    assert {member.name: member.value for member in PgVectorIndexEnums} == {
        "HNSW": "hnsw",
        "IVFFLAT": "ivfflat",
    }
