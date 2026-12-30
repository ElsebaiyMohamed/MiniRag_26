import json
import logging
from typing import List

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.sql import text as sql_text

from minirag.models.enums import (DistanceMethodEnums, PgVectorTableSchemaEnums,
                          PgVectorOperatorEnums,
                          PgVectorDistanceMethodEnums, PgVectorIndexEnums)
from minirag.models.schemas import RetrievedDocument
from ..vectordb_interface import VectorDBInterface


class PgVector(VectorDBInterface):

    def __init__(self, db_client, default_vector_size: int = 786, distance_method: str = None, index_threshold: int=100):

        self.db_client = db_client
        self.default_vector_size = default_vector_size

        self.index_threshold = index_threshold

        if distance_method == DistanceMethodEnums.DOT.value:
            self.distance_method = PgVectorDistanceMethodEnums.DOT.value
            self.distance_operator = PgVectorOperatorEnums.DOT.value
            self.score_template = '(-1 * {d})'
        elif distance_method == DistanceMethodEnums.COSINE.value:
            self.distance_method = PgVectorDistanceMethodEnums.COSINE.value
            self.distance_operator = PgVectorOperatorEnums.COSINE.value
            self.score_template = '(1 - {d})'
        else:
            raise ValueError(f"Unsupported VECTOR_DB_DISTANCE_METRIC '{distance_method}'. Use 'cosine' or 'dot'.")

        self.pgvector_table_prefix = PgVectorTableSchemaEnums._PREFIX.value

        self.logger = logging.getLogger("uvicorn")
        self.default_index_name = lambda collection_name: f"{collection_name}_vector_idx"


    async def connect(self):
        async with self.db_client() as session:
            try:
                # Check if vector extension already exists
                result = await session.execute(sql_text(
                    "SELECT 1 FROM pg_extension WHERE extname = 'vector'"
                ))
                extension_exists = result.scalar_one_or_none()

                if not extension_exists:
                    # Only create if it doesn't exist
                    await session.execute(sql_text("CREATE EXTENSION vector"))
                    await session.commit()
            except Exception as e:
                # If extension already exists or any other error, just log and continue
                self.logger.warning(f"Vector extension setup: {str(e)}")
                await session.rollback()

    async def disconnect(self):
        pass

    async def is_collection_existed(self, collection_name: str) -> bool:
        if not collection_name.startswith(self.pgvector_table_prefix):
            collection_name = self.get_pg_collection_name(collection_name=collection_name)

        flag = False
        async with self.db_client() as session:
            async with session.begin():
                list_tbl = sql_text(f'SELECT * FROM pg_tables WHERE tablename = '
                                    f':collection_name')
                results = await session.execute(list_tbl, {"collection_name": collection_name})
                record = results.scalar_one_or_none()
                flag = False if record is None else True
        return flag

    async def list_all_collections(self) -> List:
        records = []
        async with self.db_client() as session:
            async with session.begin():
                list_tbl = sql_text(r"SELECT tablename FROM pg_tables WHERE tablename LIKE :prefix ESCAPE '\'")
                pattern = f"{self.pgvector_table_prefix}\\_%"   # -> pgvector\_%
                results = await session.execute(list_tbl, {"prefix": pattern})
                records = results.scalars().all()

        return records

    async def get_collection_info(self, collection_name: str) -> dict:
        if not collection_name.startswith(self.pgvector_table_prefix):
            collection_name = self.get_pg_collection_name(collection_name=collection_name)

        async with self.db_client() as session:
            async with session.begin():

                table_info_sql = sql_text(f'''
                    SELECT schemaname, tablename, tableowner, tablespace, hasindexes 
                    FROM pg_tables 
                    WHERE tablename = :collection_name
                ''')
                table_info = await session.execute(table_info_sql, {"collection_name": collection_name})

                table_data = table_info.fetchone()
                if not table_data:
                    return None
                count_sql = sql_text(f'SELECT COUNT(*) FROM {collection_name}')
                record_count = await session.execute(count_sql)

                return {
                    "table_info": {
                        "schemaname": table_data[0],
                        "tablename": table_data[1],
                        "tableowner": table_data[2],
                        "tablespace": table_data[3],
                        "hasindexes": table_data[4],
                    },
                    "record_count": record_count.scalar_one(),
                }

    async def delete_collection(self, collection_name: str):
        if not collection_name.startswith(self.pgvector_table_prefix):
            collection_name = self.get_pg_collection_name(collection_name=collection_name)

        async with self.db_client() as session:
            async with session.begin():
                self.logger.info(f"Deleting collection: {collection_name}")

                delete_sql = sql_text(f'DROP TABLE IF EXISTS {collection_name}')
                await session.execute(delete_sql)
                await session.commit()

        return True

    async def delete_embeddings_by_asset_id(self, collection_name: str,
                                            asset_id: int) -> int:

        if not collection_name.startswith(self.pgvector_table_prefix):
            collection_name = self.get_pg_collection_name(
                collection_name=collection_name)

        # Map enum schema keys safely
        asset_id_id_col = PgVectorTableSchemaEnums.ASSET_ID.value

        async with self.db_client() as session:
            async with session.begin():
                stmt = sql_text(f"""
                    DELETE FROM {collection_name} 
                    WHERE {asset_id_id_col} = :asset_id
                """)
                result = await session.execute(stmt, {"asset_id": asset_id})

        return result.rowcount

    async def create_collection(self, collection_name: str, embedding_size: int, do_reset: bool = False):
        if not collection_name.startswith(self.pgvector_table_prefix):
            collection_name = self.get_pg_collection_name(collection_name=collection_name)

        if do_reset:
            _ = await self.delete_collection(collection_name=collection_name)

        is_collection_existed = await self.is_collection_existed(collection_name=collection_name)
        if not is_collection_existed:
            async with self.db_client() as session:
                try:
                    async with session.begin():
                        create_sql = sql_text(
                            f'CREATE TABLE {collection_name} ('
                                f'{PgVectorTableSchemaEnums.ID.value} bigserial PRIMARY KEY,'
                                f'{PgVectorTableSchemaEnums.TEXT.value} text, '
                                f'{PgVectorTableSchemaEnums.VECTOR.value} vector({embedding_size}), '
                                f'{PgVectorTableSchemaEnums.METADATA.value} jsonb DEFAULT \'{{}}\', '
                                f'{PgVectorTableSchemaEnums.CHUNK_ID.value} integer, '
                                f'{PgVectorTableSchemaEnums.ASSET_ID.value} integer, '
                                f'FOREIGN KEY ({PgVectorTableSchemaEnums.CHUNK_ID.value}) REFERENCES chunks(chunk_id) ON DELETE CASCADE'
                            ')'
                        )
                        await session.execute(create_sql)
                except Exception as e:
                    self.logger.error(f'failed to create collection {collection_name}, '
                                f'with error {e}')
                    return False
        return True

    async def is_index_existed(self, collection_name: str) -> bool:
        if not collection_name.startswith(self.pgvector_table_prefix):
            collection_name = self.get_pg_collection_name(collection_name=collection_name)

        index_name = self.default_index_name(collection_name)
        async with self.db_client() as session:
            async with session.begin():
                check_sql = sql_text(f""" 
                                    SELECT 1 
                                    FROM pg_indexes 
                                    WHERE tablename = :collection_name
                                    AND indexname = :index_name
                                    """)
                results = await session.execute(check_sql, {"index_name": index_name, "collection_name": collection_name})

                return bool(results.scalar_one_or_none())

    async def create_vector_index(self, collection_name: str, index_type: str = PgVectorIndexEnums.HNSW.value):
        if not collection_name.startswith(self.pgvector_table_prefix):
            collection_name = self.get_pg_collection_name(collection_name=collection_name)
        is_index_existed = await self.is_index_existed(collection_name=collection_name)
        if is_index_existed:
            return False

        async with self.db_client() as session:
            async with session.begin():
                count_sql = sql_text(f'SELECT COUNT(*) FROM {collection_name}')
                result = await session.execute(count_sql)
                records_count = result.scalar_one()

                if records_count < self.index_threshold:
                    return False

                self.logger.info(f"START: Creating vector index for collection: {collection_name}")

                index_name = self.default_index_name(collection_name)
                create_idx_sql = sql_text(
                                            f'CREATE INDEX {index_name} ON {collection_name} '
                                            f'USING {index_type} ({PgVectorTableSchemaEnums.VECTOR.value} {self.distance_method})'
                                )

                await session.execute(create_idx_sql)

                self.logger.info(f"END: Created vector index for collection: {collection_name}")
                return True

    async def reset_vector_index(self, collection_name: str, index_type: str = PgVectorIndexEnums.HNSW.value) -> bool:
        if not collection_name.startswith(self.pgvector_table_prefix):
            collection_name = self.get_pg_collection_name(collection_name=collection_name)

        index_name = self.default_index_name(collection_name)
        async with self.db_client() as session:
            async with session.begin():
                drop_sql = sql_text(f'DROP INDEX IF EXISTS {index_name}')
                await session.execute(drop_sql)

        return await self.create_vector_index(collection_name=collection_name, index_type=index_type)


    async def insert_one(self, collection_name: str, text: str, vector: List,
                    metadata: dict = None, record_id: str = None, asset_id: int=None):
        if not collection_name.startswith(self.pgvector_table_prefix):
            collection_name = self.get_pg_collection_name(collection_name=collection_name)

        is_collection_existed = await self.is_collection_existed(collection_name=collection_name)
        if not is_collection_existed:
            self.logger.error(f"Can not insert new record to non-existed collection: {collection_name}")
            return False
        if not asset_id:
            self.logger.error(f"Can not insert new record without asset_id:{collection_name}")
            return False
        if not record_id:
            self.logger.error(f"Can not insert new record without chunk_id: {collection_name}")
            return False

        async with self.db_client() as session:
            async with session.begin():
                insert_sql = sql_text(f'INSERT INTO {collection_name} '
                                f'({PgVectorTableSchemaEnums.TEXT.value},'
                                f'{PgVectorTableSchemaEnums.VECTOR.value},'
                                f'{PgVectorTableSchemaEnums.METADATA.value},'
                                f'{PgVectorTableSchemaEnums.CHUNK_ID.value}, '
                                f'{PgVectorTableSchemaEnums.ASSET_ID.value}) '
                                'VALUES (:text, :vector, :metadata, :chunk_id,:asset_id)'
                            )

                metadata_json = json.dumps(metadata, ensure_ascii=False) if metadata is not None else "{}"
                await session.execute(insert_sql, {
                    'text': text,
                    'vector': "[" + ",".join([ str(v) for v in vector ]) + "]",
                    'metadata': metadata_json,
                    'chunk_id': record_id,
                    'asset_id': asset_id
                })
                await session.commit()

                await self.create_vector_index(collection_name=collection_name)

        return True


    async def insert_many(self, collection_name: str, texts: List, vectors: List,
                          metadatas: List = None, record_ids: List = None,
                          asset_ids: List=None, batch_size: int = 50):

        if not collection_name.startswith(self.pgvector_table_prefix):
            collection_name = self.get_pg_collection_name(collection_name=collection_name)

        is_collection_existed = await self.is_collection_existed(collection_name=collection_name)
        if not is_collection_existed:
            self.logger.error(f"Can not insert new records to non-existed collection: {collection_name}")
            return {
            'success': 0,
            'failed': len(vectors)
        }

        if len(vectors) != len(record_ids) or len(record_ids) != len(asset_ids):
            self.logger.error(f"Invalid data items for collection: {collection_name}")
            return {
                        'success': 0,
                        'failed': len(vectors)
                    }

        if not metadatas or len(metadatas) == 0:
            metadatas = [None] * len(texts)
        status = []
        async with self.db_client() as session:
            for i in range(0, len(texts), batch_size):
                batch_texts = texts[i:i+batch_size]
                batch_vectors = vectors[i:i + batch_size]
                batch_metadata = metadatas[i:i + batch_size]
                batch_record_ids = record_ids[i:i + batch_size]
                batch_asset_ids = asset_ids[i:i + batch_size]

                values = []

                for _text, _vector, _metadata, _record_id , _asset_id in zip(
                        batch_texts, batch_vectors, batch_metadata, batch_record_ids,
                        batch_asset_ids):

                    metadata_json = json.dumps(_metadata, ensure_ascii=False) if _metadata is not None else "{}"
                    values.append({
                        'text': _text,
                        'vector': "[" + ",".join([ str(v) for v in _vector ]) + "]",
                        'metadata': metadata_json,
                        'chunk_id': _record_id,
                        'asset_id': _asset_id
                    })

                batch_insert_sql = sql_text(f'INSERT INTO {collection_name} '
                                f'({PgVectorTableSchemaEnums.TEXT.value}, '
                                f'{PgVectorTableSchemaEnums.VECTOR.value}, '
                                f'{PgVectorTableSchemaEnums.METADATA.value}, '
                                f'{PgVectorTableSchemaEnums.CHUNK_ID.value}, '
                                f'{PgVectorTableSchemaEnums.ASSET_ID.value}) '
                                f'VALUES (:text, :vector, :metadata, :chunk_id, :asset_id)')
                try:
                    async with session.begin():
                        await session.execute(batch_insert_sql, values)
                except SQLAlchemyError as error:
                    self.logger.error("Vector batch insert failed (%s)", type(error).__name__)
                    status.extend([False] * len(values))
                else:
                    status.extend([True] * len(values))

        await self.create_vector_index(collection_name=collection_name)

        result = {"success": status.count(True), "failed": status.count(False)}
        if result["failed"]:
            result["failed_chunk_ids"] = [
                chunk_id for chunk_id, ok in zip(record_ids, status, strict=True) if not ok
            ]
        return result

    async def search_by_vector(self, collection_name: str, vector: List, limit: int):
        if not collection_name.startswith(self.pgvector_table_prefix):
            collection_name = self.get_pg_collection_name(collection_name=collection_name)

        is_collection_existed = await self.is_collection_existed(collection_name=collection_name)
        if not is_collection_existed:
            self.logger.error(f"Can not search for records in a non-existed collection: {collection_name}")
            return False

        vector = "[" + ",".join([ str(v) for v in vector ]) + "]"
        async with self.db_client() as session:
            async with session.begin():
                vec = PgVectorTableSchemaEnums.VECTOR.value
                txt = PgVectorTableSchemaEnums.TEXT.value
                metadata = PgVectorTableSchemaEnums.METADATA.value
                distance = f'({vec} {self.distance_operator} :vector)'
                score = self.score_template.format(d=distance)

                search_sql = sql_text(
                    f'SELECT {txt} AS text, {score} AS score, '
                    f'{metadata} AS metadata '
                    f'FROM {collection_name} '
                    f'ORDER BY {vec} {self.distance_operator} :vector '
                    'LIMIT :limit'
                )
                result = await session.execute(search_sql, {"vector": vector, "limit": limit})


                records = result.fetchall()

                return [
                    RetrievedDocument(
                        text=record.text,
                        score=record.score,
                        metadata=record.metadata or {},
                    )
                    for record in records
                ]


    def get_pg_collection_name(self, collection_name: str):
        return f'{self.pgvector_table_prefix}_{collection_name}'
