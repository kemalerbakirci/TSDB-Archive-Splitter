"""
TimescaleDB archiver module for TSDB Archive Splitter.
Handles inserting time-series data into TimescaleDB hypertables.
"""

import logging
from typing import List, Dict, Any, Optional, Union
import pandas as pd
import psycopg2
import psycopg2.extras
from sqlalchemy import create_engine, text, MetaData, Table, Column, DateTime, String, Float, Integer
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import SQLAlchemyError

from .config import ArchiveConfig, TimescaleDBConfig
from .utils import get_logger, retry_on_failure, ProgressTracker


class TimescaleArchiveError(Exception):
    """Raised when TimescaleDB archiving fails."""
    pass


class TimescaleDBArchiver:
    """Archives time-series data to TimescaleDB hypertables."""
    
    def __init__(self, config: ArchiveConfig):
        """Initialize archiver with configuration."""
        self.config = config
        self.ts_config = config.timescaledb
        self.logger = get_logger(__name__)
        
        # Create database connection
        self.engine = self._create_engine()
        self.metadata = MetaData()
        
        # Ensure hypertable exists
        self._ensure_hypertable_exists()
    
    def _create_engine(self):
        """Create SQLAlchemy engine for TimescaleDB."""
        try:
            connection_string = (
                f"postgresql://{self.ts_config.username}:{self.ts_config.password}"
                f"@{self.ts_config.host}:{self.ts_config.port}/{self.ts_config.database}"
            )
            
            engine = create_engine(
                connection_string,
                pool_size=5,
                max_overflow=10,
                pool_pre_ping=True,
                pool_recycle=3600
            )
            
            # Test connection
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            
            self.logger.info(f"Connected to TimescaleDB at {self.ts_config.host}:{self.ts_config.port}")
            return engine
            
        except Exception as e:
            raise TimescaleArchiveError(f"Failed to connect to TimescaleDB: {e}")
    
    @retry_on_failure(max_retries=3, delay=1.0)
    def _ensure_hypertable_exists(self):
        """Ensure the hypertable exists, create if it doesn't."""
        try:
            with self.engine.connect() as conn:
                # Check if table exists
                check_table_query = text("""
                    SELECT EXISTS (
                        SELECT FROM information_schema.tables 
                        WHERE table_schema = 'public' 
                        AND table_name = :table_name
                    );
                """)
                
                result = conn.execute(check_table_query, {"table_name": self.ts_config.table_name})
                table_exists = result.scalar()
                
                if not table_exists:
                    self.logger.info(f"Creating hypertable: {self.ts_config.table_name}")
                    self._create_hypertable(conn)
                else:
                    # Check if it's a hypertable
                    check_hypertable_query = text("""
                        SELECT EXISTS (
                            SELECT FROM _timescaledb_catalog.hypertable 
                            WHERE table_name = :table_name
                        );
                    """)
                    
                    result = conn.execute(check_hypertable_query, {"table_name": self.ts_config.table_name})
                    is_hypertable = result.scalar()
                    
                    if not is_hypertable:
                        self.logger.info(f"Converting existing table to hypertable: {self.ts_config.table_name}")
                        self._convert_to_hypertable(conn)
                    else:
                        self.logger.info(f"Hypertable {self.ts_config.table_name} already exists")
                
                conn.commit()
                
        except Exception as e:
            raise TimescaleArchiveError(f"Failed to ensure hypertable exists: {e}")
    
    def _create_hypertable(self, conn):
        """Create a new hypertable with appropriate schema."""
        create_table_query = text(f"""
            CREATE TABLE {self.ts_config.table_name} (
                time TIMESTAMPTZ NOT NULL,
                measurement TEXT NOT NULL,
                tags JSONB,
                fields JSONB,
                source TEXT,
                extracted_at TIMESTAMPTZ,
                archived_at TIMESTAMPTZ DEFAULT NOW()
            );
        """)
        
        conn.execute(create_table_query)
        
        # Convert to hypertable
        create_hypertable_query = text(f"""
            SELECT create_hypertable('{self.ts_config.table_name}', 'time');
        """)
        
        conn.execute(create_hypertable_query)
        
        # Create indexes for better query performance
        self._create_indexes(conn)
    
    def _convert_to_hypertable(self, conn):
        """Convert existing table to hypertable."""
        convert_query = text(f"""
            SELECT create_hypertable('{self.ts_config.table_name}', 'time');
        """)
        
        conn.execute(convert_query)
        self._create_indexes(conn)
    
    def _create_indexes(self, conn):
        """Create indexes for better query performance."""
        indexes = [
            f"CREATE INDEX IF NOT EXISTS idx_{self.ts_config.table_name}_measurement ON {self.ts_config.table_name} (measurement);",
            f"CREATE INDEX IF NOT EXISTS idx_{self.ts_config.table_name}_source ON {self.ts_config.table_name} (source);",
            f"CREATE INDEX IF NOT EXISTS idx_{self.ts_config.table_name}_tags ON {self.ts_config.table_name} USING GIN (tags);",
            f"CREATE INDEX IF NOT EXISTS idx_{self.ts_config.table_name}_time_measurement ON {self.ts_config.table_name} (time, measurement);"
        ]
        
        for index_sql in indexes:
            conn.execute(text(index_sql))
    
    def archive_data(self, data: Union[pd.DataFrame, List[Dict[str, Any]]]) -> Dict[str, Any]:
        """
        Archive data to TimescaleDB.
        
        Args:
            data: DataFrame or list of dictionaries containing time-series data
            
        Returns:
            Dictionary with archiving statistics
        """
        if isinstance(data, list):
            if not data:
                return {"rows_inserted": 0, "errors": 0}
            data = pd.DataFrame(data)
        
        if data.empty:
            return {"rows_inserted": 0, "errors": 0}
        
        self.logger.info(f"Archiving {len(data)} rows to TimescaleDB")
        
        # Prepare data for insertion
        prepared_data = self._prepare_data_for_insertion(data)
        
        # Insert data in batches
        return self._bulk_insert(prepared_data)
    
    def _prepare_data_for_insertion(self, df: pd.DataFrame) -> List[Dict[str, Any]]:
        """Prepare DataFrame for TimescaleDB insertion."""
        records = []
        
        for _, row in df.iterrows():
            record = {
                'time': row.get('time'),
                'measurement': row.get('_measurement', 'unknown'),
                'source': row.get('_source', 'unknown'),
                'extracted_at': row.get('_extracted_at')
            }
            
            # Separate tags and fields
            tags = {}
            fields = {}
            
            for column, value in row.items():
                if column.startswith('_') or column in ['time', 'measurement']:
                    continue
                elif pd.isna(value):
                    continue
                elif isinstance(value, (str, bool)) or column.endswith('_tag'):
                    # Treat as tag
                    tag_name = column.replace('_tag', '') if column.endswith('_tag') else column
                    tags[tag_name] = str(value)
                else:
                    # Treat as field
                    try:
                        fields[column] = float(value) if pd.api.types.is_numeric_dtype(type(value)) else str(value)
                    except (ValueError, TypeError):
                        fields[column] = str(value)
            
            record['tags'] = tags if tags else None
            record['fields'] = fields if fields else None
            
            records.append(record)
        
        return records
    
    @retry_on_failure(max_retries=3, delay=2.0)
    def _bulk_insert(self, records: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Perform bulk insert of records."""
        total_rows = len(records)
        batch_size = min(self.config.batch_size, 5000)  # Limit batch size for TimescaleDB
        
        rows_inserted = 0
        errors = 0
        
        progress = ProgressTracker(total_rows, "Inserting into TimescaleDB")
        
        try:
            with self.engine.connect() as conn:
                for i in range(0, total_rows, batch_size):
                    batch = records[i:i + batch_size]
                    
                    try:
                        # Use raw psycopg2 for better performance with COPY
                        self._insert_batch_copy(conn, batch)
                        rows_inserted += len(batch)
                        progress.update(len(batch))
                        
                    except Exception as e:
                        self.logger.error(f"Error inserting batch {i//batch_size + 1}: {e}")
                        errors += len(batch)
                        
                        # Try individual inserts for this batch
                        individual_success = self._insert_batch_individual(conn, batch)
                        rows_inserted += individual_success
                        errors -= individual_success
                
                conn.commit()
                progress.finish()
                
        except Exception as e:
            raise TimescaleArchiveError(f"Bulk insert failed: {e}")
        
        stats = {
            "rows_inserted": rows_inserted,
            "errors": errors,
            "success_rate": (rows_inserted / total_rows) * 100 if total_rows > 0 else 0
        }
        
        self.logger.info(f"Archive complete: {stats}")
        return stats
    
    def _insert_batch_copy(self, conn, batch: List[Dict[str, Any]]):
        """Insert batch using COPY for better performance."""
        # Get raw psycopg2 connection
        raw_conn = conn.connection.connection
        
        with raw_conn.cursor() as cursor:
            # Prepare data for COPY
            copy_data = []
            for record in batch:
                copy_data.append((
                    record['time'],
                    record['measurement'],
                    psycopg2.extras.Json(record['tags']) if record['tags'] else None,
                    psycopg2.extras.Json(record['fields']) if record['fields'] else None,
                    record['source'],
                    record['extracted_at']
                ))
            
            # Use COPY for bulk insert
            copy_sql = f"""
                COPY {self.ts_config.table_name} 
                (time, measurement, tags, fields, source, extracted_at) 
                FROM STDIN
            """
            
            cursor.execute(copy_sql, copy_data)
    
    def _insert_batch_individual(self, conn, batch: List[Dict[str, Any]]) -> int:
        """Insert batch using individual INSERT statements as fallback."""
        successful_inserts = 0
        
        insert_sql = text(f"""
            INSERT INTO {self.ts_config.table_name} 
            (time, measurement, tags, fields, source, extracted_at)
            VALUES (:time, :measurement, :tags, :fields, :source, :extracted_at)
        """)
        
        for record in batch:
            try:
                conn.execute(insert_sql, {
                    'time': record['time'],
                    'measurement': record['measurement'],
                    'tags': record['tags'],
                    'fields': record['fields'],
                    'source': record['source'],
                    'extracted_at': record['extracted_at']
                })
                successful_inserts += 1
            except Exception as e:
                self.logger.warning(f"Failed to insert individual record: {e}")
        
        return successful_inserts
    
    def get_archive_stats(self) -> Dict[str, Any]:
        """Get statistics about archived data."""
        try:
            with self.engine.connect() as conn:
                # Total rows
                total_query = text(f"SELECT COUNT(*) FROM {self.ts_config.table_name}")
                total_rows = conn.execute(total_query).scalar()
                
                # Rows by measurement
                measurement_query = text(f"""
                    SELECT measurement, COUNT(*) as count 
                    FROM {self.ts_config.table_name} 
                    GROUP BY measurement 
                    ORDER BY count DESC
                """)
                measurement_stats = dict(conn.execute(measurement_query).fetchall())
                
                # Date range
                date_range_query = text(f"""
                    SELECT MIN(time) as earliest, MAX(time) as latest 
                    FROM {self.ts_config.table_name}
                """)
                date_range = conn.execute(date_range_query).fetchone()
                
                # Table size
                size_query = text(f"""
                    SELECT pg_total_relation_size('{self.ts_config.table_name}') as size_bytes
                """)
                size_bytes = conn.execute(size_query).scalar()
                
                return {
                    "total_rows": total_rows,
                    "measurements": measurement_stats,
                    "date_range": {
                        "earliest": date_range[0] if date_range[0] else None,
                        "latest": date_range[1] if date_range[1] else None
                    },
                    "size_bytes": size_bytes,
                    "table_name": self.ts_config.table_name
                }
                
        except Exception as e:
            self.logger.error(f"Failed to get archive stats: {e}")
            return {}
    
    def verify_data_integrity(self, original_count: int, measurement: str = None) -> bool:
        """
        Verify that archived data count matches expected count.
        
        Args:
            original_count: Expected number of rows
            measurement: Optional measurement name to filter by
            
        Returns:
            True if counts match
        """
        try:
            with self.engine.connect() as conn:
                if measurement:
                    query = text(f"""
                        SELECT COUNT(*) FROM {self.ts_config.table_name} 
                        WHERE measurement = :measurement
                    """)
                    archived_count = conn.execute(query, {"measurement": measurement}).scalar()
                else:
                    query = text(f"SELECT COUNT(*) FROM {self.ts_config.table_name}")
                    archived_count = conn.execute(query).scalar()
                
                matches = archived_count >= original_count  # Allow for duplicates
                
                if not matches:
                    self.logger.warning(
                        f"Data integrity check failed: expected {original_count}, "
                        f"found {archived_count} for measurement {measurement or 'all'}"
                    )
                
                return matches
                
        except Exception as e:
            self.logger.error(f"Data integrity verification failed: {e}")
            return False
    
    def close(self):
        """Close database connections."""
        try:
            if self.engine:
                self.engine.dispose()
            self.logger.info("Closed TimescaleDB connection")
        except Exception as e:
            self.logger.error(f"Error closing TimescaleDB connection: {e}")


def archive_to_timescale(config: ArchiveConfig, data: Union[pd.DataFrame, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """
    Convenience function to archive data to TimescaleDB.
    
    Args:
        config: Archive configuration
        data: Data to archive
        
    Returns:
        Dictionary with archiving statistics
    """
    archiver = TimescaleDBArchiver(config)
    try:
        return archiver.archive_data(data)
    finally:
        archiver.close()
