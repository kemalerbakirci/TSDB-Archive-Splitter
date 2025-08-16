"""
Tests for TimescaleDB archiver module.
Tests TimescaleDB data archiving with mocked connections.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
import pandas as pd
from datetime import datetime
from sqlalchemy.exc import SQLAlchemyError

from src.archiver_timescale import TimescaleDBArchiver, TimescaleArchiveError, archive_to_timescale
from src.config import ArchiveConfig, TimescaleDBConfig


def create_mock_context_manager(return_value):
    """Helper to create a mock context manager."""
    mock_context = Mock()
    mock_context.__enter__ = Mock(return_value=return_value)
    mock_context.__exit__ = Mock(return_value=None)
    return mock_context


@pytest.fixture
def timescale_config():
    """Create test configuration for TimescaleDB."""
    config = ArchiveConfig()
    config.timescaledb = TimescaleDBConfig(
        host="localhost",
        port=5432,
        database="test_db",
        username="test_user",
        password="test_pass",
        table_name="test_archived_data"
    )
    config.batch_size = 1000
    config.archive_target = "timescale"
    return config


@pytest.fixture
def sample_dataframe():
    """Create sample DataFrame for testing."""
    return pd.DataFrame({
        'time': [
            datetime(2023, 1, 1, 0, 0, 0),
            datetime(2023, 1, 1, 1, 0, 0),
            datetime(2023, 1, 1, 2, 0, 0)
        ],
        '_measurement': ['temperature', 'temperature', 'temperature'],
        '_source': ['influxdb_v1', 'influxdb_v1', 'influxdb_v1'],
        '_extracted_at': [datetime.utcnow()] * 3,
        'value': [25.5, 26.0, 26.5],
        'sensor': ['temp1', 'temp1', 'temp1'],
        'location_tag': ['room1', 'room1', 'room1']
    })


class TestTimescaleDBArchiver:
    """Test cases for TimescaleDBArchiver class."""
    
    @patch('src.archiver_timescale.create_engine')
    def test_successful_connection(self, mock_create_engine, timescale_config):
        """Test successful TimescaleDB connection."""
        mock_engine = Mock()
        mock_connection = Mock()
        mock_context = Mock()
        mock_context.__enter__ = Mock(return_value=mock_connection)
        mock_context.__exit__ = Mock(return_value=None)
        mock_engine.connect.return_value = mock_context
        mock_connection.execute.return_value.scalar.return_value = True  # Table exists
        mock_create_engine.return_value = mock_engine
        
        archiver = TimescaleDBArchiver(timescale_config)
        
        assert archiver.engine == mock_engine
        mock_create_engine.assert_called_once()
    
    @patch('src.archiver_timescale.create_engine')
    def test_connection_failure(self, mock_create_engine, timescale_config):
        """Test TimescaleDB connection failure."""
        mock_create_engine.side_effect = Exception("Connection failed")
        
        with pytest.raises(TimescaleArchiveError, match="Failed to connect to TimescaleDB"):
            TimescaleDBArchiver(timescale_config)
    
    @patch('src.archiver_timescale.create_engine')
    def test_hypertable_creation(self, mock_create_engine, timescale_config):
        """Test automatic hypertable creation."""
        mock_engine = Mock()
        mock_connection = Mock()
        mock_engine.connect.return_value = create_mock_context_manager(mock_connection)
        
        # Mock table doesn't exist
        mock_connection.execute.return_value.scalar.return_value = False
        mock_create_engine.return_value = mock_engine
        
        archiver = TimescaleDBArchiver(timescale_config)
        
        # Should have called CREATE TABLE and create_hypertable
        calls = mock_connection.execute.call_args_list
        assert len(calls) >= 2  # At least table check and creation calls
    
    @patch('src.archiver_timescale.create_engine')
    def test_existing_table_conversion(self, mock_create_engine, timescale_config):
        """Test converting existing table to hypertable."""
        mock_engine = Mock()
        mock_connection = Mock()
        mock_engine.connect.return_value = create_mock_context_manager(mock_connection)
        
        # Mock table exists but is not a hypertable
        def mock_execute_side_effect(query, *args, **kwargs):
            result = Mock()
            if "information_schema.tables" in str(query):
                result.scalar.return_value = True  # Table exists
            elif "_timescaledb_catalog.hypertable" in str(query):
                result.scalar.return_value = False  # Not a hypertable
            return result
        
        mock_connection.execute.side_effect = mock_execute_side_effect
        mock_create_engine.return_value = mock_engine
        
        archiver = TimescaleDBArchiver(timescale_config)
        
        # Should have called create_hypertable to convert existing table
        calls = mock_connection.execute.call_args_list
        assert len(calls) >= 3  # Table check, hypertable check, conversion
    
    @patch('src.archiver_timescale.create_engine')
    def test_archive_data_success(self, mock_create_engine, timescale_config, sample_dataframe):
        """Test successful data archiving."""
        mock_engine = Mock()
        mock_connection = Mock()
        mock_engine.connect.return_value = create_mock_context_manager(mock_connection)
        mock_connection.execute.return_value.scalar.return_value = True  # Table exists as hypertable
        mock_create_engine.return_value = mock_engine
        
        archiver = TimescaleDBArchiver(timescale_config)
        
        # Mock successful bulk insert
        with patch.object(archiver, '_bulk_insert') as mock_bulk_insert:
            mock_bulk_insert.return_value = {
                "rows_inserted": 3,
                "errors": 0,
                "success_rate": 100.0
            }
            
            result = archiver.archive_data(sample_dataframe)
            
            assert result["rows_inserted"] == 3
            assert result["errors"] == 0
            assert result["success_rate"] == 100.0
    
    @patch('src.archiver_timescale.create_engine')
    def test_archive_empty_data(self, mock_create_engine, timescale_config):
        """Test archiving empty DataFrame."""
        mock_engine = Mock()
        mock_connection = Mock()
        mock_engine.connect.return_value = create_mock_context_manager(mock_connection)
        mock_connection.execute.return_value.scalar.return_value = True
        mock_create_engine.return_value = mock_engine
        
        archiver = TimescaleDBArchiver(timescale_config)
        
        empty_df = pd.DataFrame()
        result = archiver.archive_data(empty_df)
        
        assert result["rows_inserted"] == 0
        assert result["errors"] == 0
    
    @patch('src.archiver_timescale.create_engine')
    def test_archive_list_data(self, mock_create_engine, timescale_config):
        """Test archiving data provided as list of dictionaries."""
        mock_engine = Mock()
        mock_connection = Mock()
        mock_engine.connect.return_value = create_mock_context_manager(mock_connection)
        mock_connection.execute.return_value.scalar.return_value = True
        mock_create_engine.return_value = mock_engine
        
        archiver = TimescaleDBArchiver(timescale_config)
        
        # Test with empty list
        result = archiver.archive_data([])
        assert result["rows_inserted"] == 0
        
        # Test with data list
        data_list = [
            {
                'time': datetime(2023, 1, 1, 0, 0, 0),
                '_measurement': 'temperature',
                'value': 25.5
            }
        ]
        
        with patch.object(archiver, '_bulk_insert') as mock_bulk_insert:
            mock_bulk_insert.return_value = {
                "rows_inserted": 1,
                "errors": 0,
                "success_rate": 100.0
            }
            
            result = archiver.archive_data(data_list)
            assert result["rows_inserted"] == 1
    
    @patch('src.archiver_timescale.create_engine')
    def test_data_preparation(self, mock_create_engine, timescale_config, sample_dataframe):
        """Test data preparation for insertion."""
        mock_engine = Mock()
        mock_connection = Mock()
        mock_engine.connect.return_value = create_mock_context_manager(mock_connection)
        mock_connection.execute.return_value.scalar.return_value = True
        mock_create_engine.return_value = mock_engine
        
        archiver = TimescaleDBArchiver(timescale_config)
        
        prepared_data = archiver._prepare_data_for_insertion(sample_dataframe)
        
        assert len(prepared_data) == 3
        
        # Check first record structure
        record = prepared_data[0]
        assert 'time' in record
        assert 'measurement' in record
        assert 'tags' in record
        assert 'fields' in record
        assert 'source' in record
        assert 'extracted_at' in record
        
        # Check tags/fields separation
        assert record['tags']['location'] == 'room1'  # location_tag becomes location in tags
        assert record['tags']['sensor'] == 'temp1'     # sensor is a tag (string value)
        assert record['fields']['value'] == 25.5       # value is a field (numeric)
    
    @patch('src.archiver_timescale.create_engine')
    def test_get_archive_stats(self, mock_create_engine, timescale_config):
        """Test getting archive statistics."""
        mock_engine = Mock()
        mock_connection = Mock()
        mock_engine.connect.return_value = create_mock_context_manager(mock_connection)
        
        # Mock table exists as hypertable
        def mock_execute_side_effect(query, *args, **kwargs):
            result = Mock()
            query_str = str(query)
            if "_timescaledb_catalog.hypertable" in query_str:
                result.scalar.return_value = True  # Is a hypertable
            elif "information_schema.tables" in query_str:
                result.scalar.return_value = True  # Table exists
            elif "GROUP BY measurement" in query_str:
                result.fetchall.return_value = [('temperature', 800), ('humidity', 700)]
            elif "COUNT(*)" in query_str:
                result.scalar.return_value = 1500
            elif "MIN(time)" in query_str:
                result.fetchone.return_value = (datetime(2023, 1, 1), datetime(2023, 1, 31))
            elif "pg_total_relation_size" in query_str:
                result.scalar.return_value = 1048576  # 1MB
            else:
                result.scalar.return_value = True
            return result
        
        mock_connection.execute.side_effect = mock_execute_side_effect
        mock_create_engine.return_value = mock_engine
        
        archiver = TimescaleDBArchiver(timescale_config)
        stats = archiver.get_archive_stats()
        
        assert stats["total_rows"] == 1500
        assert stats["measurements"]["temperature"] == 800
        assert stats["measurements"]["humidity"] == 700
        assert stats["size_bytes"] == 1048576
        assert stats["table_name"] == "test_archived_data"
    
    @patch('src.archiver_timescale.create_engine')
    def test_verify_data_integrity(self, mock_create_engine, timescale_config):
        """Test data integrity verification."""
        mock_engine = Mock()
        mock_connection = Mock()
        mock_engine.connect.return_value = create_mock_context_manager(mock_connection)
        mock_connection.execute.return_value.scalar.return_value = True  # Setup
        mock_create_engine.return_value = mock_engine
        
        archiver = TimescaleDBArchiver(timescale_config)
        
        # Mock count query
        def mock_execute_for_count(query):
            result = Mock()
            if "COUNT(*)" in str(query):
                result.scalar.return_value = 1000  # Archived count
            else:
                result.scalar.return_value = True
            return result
        
        mock_connection.execute.side_effect = mock_execute_for_count
        
        # Test matching count
        assert archiver.verify_data_integrity(1000) is True
        
        # Test count too low
        mock_connection.execute.side_effect = lambda query: Mock(scalar=lambda: 900 if "COUNT(*)" in str(query) else True)
        assert archiver.verify_data_integrity(1000) is False
    
    @patch('src.archiver_timescale.create_engine')
    def test_close_connection(self, mock_create_engine, timescale_config):
        """Test closing database connection."""
        mock_engine = Mock()
        mock_connection = Mock()
        mock_engine.connect.return_value = create_mock_context_manager(mock_connection)
        mock_connection.execute.return_value.scalar.return_value = True
        mock_create_engine.return_value = mock_engine
        
        archiver = TimescaleDBArchiver(timescale_config)
        archiver.close()
        
        mock_engine.dispose.assert_called_once()


class TestBulkInsertOperations:
    """Test bulk insert functionality."""
    
    @patch('src.archiver_timescale.create_engine')
    def test_bulk_insert_with_copy(self, mock_create_engine, timescale_config):
        """Test bulk insert using COPY method."""
        mock_engine = Mock()
        mock_connection = Mock()
        mock_raw_connection = Mock()
        mock_cursor = Mock()
        
        # Setup connection mocking
        mock_engine.connect.return_value = create_mock_context_manager(mock_connection)
        mock_connection.connection.connection = mock_raw_connection
        mock_raw_connection.cursor.return_value = create_mock_context_manager(mock_cursor)
        mock_connection.execute.return_value.scalar.return_value = True
        mock_create_engine.return_value = mock_engine
        
        archiver = TimescaleDBArchiver(timescale_config)
        
        # Test data
        records = [
            {
                'time': datetime(2023, 1, 1),
                'measurement': 'temperature',
                'tags': {'sensor': 'temp1'},
                'fields': {'value': 25.5},
                'source': 'test',
                'extracted_at': datetime.utcnow()
            }
        ]
        
        # Test bulk insert
        with patch.object(archiver, '_insert_batch_copy') as mock_copy:
            stats = archiver._bulk_insert(records)
            
            assert stats["rows_inserted"] == 1
            assert stats["errors"] == 0
            mock_copy.assert_called_once()
    
    @patch('src.archiver_timescale.create_engine')
    def test_bulk_insert_fallback_to_individual(self, mock_create_engine, timescale_config):
        """Test fallback to individual inserts when COPY fails."""
        mock_engine = Mock()
        mock_connection = Mock()
        mock_engine.connect.return_value = create_mock_context_manager(mock_connection)
        mock_connection.execute.return_value.scalar.return_value = True
        mock_create_engine.return_value = mock_engine
        
        archiver = TimescaleDBArchiver(timescale_config)
        
        records = [
            {
                'time': datetime(2023, 1, 1),
                'measurement': 'temperature',
                'tags': {'sensor': 'temp1'},
                'fields': {'value': 25.5},
                'source': 'test',
                'extracted_at': datetime.utcnow()
            }
        ]
        
        # Mock COPY method to fail, individual insert to succeed
        with patch.object(archiver, '_insert_batch_copy') as mock_copy, \
             patch.object(archiver, '_insert_batch_individual') as mock_individual:
            
            mock_copy.side_effect = Exception("COPY failed")
            mock_individual.return_value = 1  # Successfully inserted 1 record
            
            stats = archiver._bulk_insert(records)
            
            assert stats["rows_inserted"] == 1
            assert stats["errors"] == 0
            mock_copy.assert_called_once()
            mock_individual.assert_called_once()


class TestConvenienceFunction:
    """Test convenience function."""
    
    def test_archive_to_timescale_success(self, timescale_config, sample_dataframe):
        """Test archive_to_timescale convenience function."""
        with patch('src.archiver_timescale.TimescaleDBArchiver') as mock_archiver_class:
            mock_archiver = Mock()
            mock_archiver.archive_data.return_value = {
                "rows_inserted": 3,
                "errors": 0,
                "success_rate": 100.0
            }
            mock_archiver_class.return_value = mock_archiver
            
            result = archive_to_timescale(timescale_config, sample_dataframe)
            
            assert result["rows_inserted"] == 3
            mock_archiver.close.assert_called_once()
    
    def test_archive_to_timescale_with_exception(self, timescale_config, sample_dataframe):
        """Test that convenience function closes connection even on exception."""
        with patch('src.archiver_timescale.TimescaleDBArchiver') as mock_archiver_class:
            mock_archiver = Mock()
            mock_archiver.archive_data.side_effect = Exception("Archiving failed")
            mock_archiver_class.return_value = mock_archiver
            
            with pytest.raises(Exception, match="Archiving failed"):
                archive_to_timescale(timescale_config, sample_dataframe)
            
            # Should still close connection
            mock_archiver.close.assert_called_once()


class TestErrorHandling:
    """Test error handling scenarios."""
    
    @patch('src.archiver_timescale.create_engine')
    def test_hypertable_creation_failure(self, mock_create_engine, timescale_config):
        """Test handling of hypertable creation failure."""
        mock_engine = Mock()
        mock_connection = Mock()
        mock_engine.connect.return_value = create_mock_context_manager(mock_connection)
        
        # Mock table doesn't exist, but creation fails
        def mock_execute_side_effect(query, *args, **kwargs):
            if "information_schema.tables" in str(query):
                result = Mock()
                result.scalar.return_value = False  # Table doesn't exist
                return result
            else:
                raise SQLAlchemyError("Permission denied")
        
        mock_connection.execute.side_effect = mock_execute_side_effect
        mock_create_engine.return_value = mock_engine
        
        with pytest.raises(TimescaleArchiveError, match="Failed to connect to TimescaleDB"):
            TimescaleDBArchiver(timescale_config)
    
    @patch('src.archiver_timescale.create_engine')
    def test_archive_stats_failure(self, mock_create_engine, timescale_config):
        """Test handling of get_archive_stats failure."""
        mock_engine = Mock()
        mock_connection = Mock()
        mock_engine.connect.return_value = create_mock_context_manager(mock_connection)
        mock_connection.execute.return_value.scalar.return_value = True  # Setup
        mock_create_engine.return_value = mock_engine
        
        archiver = TimescaleDBArchiver(timescale_config)
        
        # Mock stats query to fail
        mock_connection.execute.side_effect = SQLAlchemyError("Table not found")
        
        stats = archiver.get_archive_stats()
        assert stats == {}  # Should return empty dict on error
