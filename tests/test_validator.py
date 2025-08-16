"""
Tests for data validator module.
Tests data integrity validation with checksums and count verification.
"""

import pytest
from unittest.mock import Mock, patch, mock_open
import tempfile
import os
import hashlib
import json
from datetime import datetime

from src.validator import DataValidator, ValidationError, validate_archive_integrity
from src.config import ArchiveConfig, InfluxDBConfig, TimescaleDBConfig


@pytest.fixture
def config():
    """Create test configuration."""
    config = ArchiveConfig()
    config.influxdb = InfluxDBConfig(
        host="localhost",
        port=8086,
        database="test_db"
    )
    config.timescaledb = TimescaleDBConfig(
        host="localhost",
        port=5432,
        database="timescale_db",
        username="test_user",
        password="test_pass"
    )
    return config


@pytest.fixture
def sample_data():
    """Create sample data for testing."""
    return [
        {
            'time': '2023-01-01T00:00:00Z',
            'measurement': 'temperature',
            'tags': {'location': 'room1'},
            'fields': {'value': 20.5}
        },
        {
            'time': '2023-01-01T01:00:00Z',
            'measurement': 'temperature',
            'tags': {'location': 'room1'},
            'fields': {'value': 21.0}
        },
        {
            'time': '2023-01-01T00:00:00Z',
            'measurement': 'humidity',
            'tags': {'location': 'room1'},
            'fields': {'value': 65.5}
        }
    ]


class TestDataValidator:
    """Test cases for DataValidator class."""
    
    def test_initialization(self, config):
        """Test validator initialization."""
        validator = DataValidator(config)
        
        assert validator.config == config
        assert validator.validation_results == []
        assert len(validator.checksums) == 0
    
    def test_generate_data_checksum(self, config, sample_data):
        """Test data checksum generation."""
        validator = DataValidator(config)
        
        checksum = validator.generate_data_checksum(sample_data)
        
        assert isinstance(checksum, str)
        assert len(checksum) == 64  # SHA-256 hash length
        
        # Same data should produce same checksum
        checksum2 = validator.generate_data_checksum(sample_data)
        assert checksum == checksum2
        
        # Different data should produce different checksum
        modified_data = sample_data.copy()
        modified_data[0]['fields']['value'] = 999.9
        checksum3 = validator.generate_data_checksum(modified_data)
        assert checksum != checksum3
    
    def test_generate_data_checksum_empty(self, config):
        """Test checksum generation with empty data."""
        validator = DataValidator(config)
        
        checksum = validator.generate_data_checksum([])
        
        assert isinstance(checksum, str)
        assert len(checksum) == 64
    
    def test_store_validation_metadata(self, config, sample_data):
        """Test storing validation metadata."""
        validator = DataValidator(config)
        
        metadata = validator.store_validation_metadata(
            data=sample_data,
            operation_type="timescale_archive",
            measurement="temperature"
        )
        
        assert metadata["operation_type"] == "timescale_archive"
        assert metadata["measurement"] == "temperature"
        assert metadata["point_count"] == 3
        assert "data_checksum" in metadata
        assert "timestamp" in metadata
        assert metadata["validation_id"] is not None
        
        # Should be stored in validator's checksums
        assert len(validator.checksums) == 1
        assert validator.checksums[0] == metadata
    
    def test_validate_file_integrity_csv(self, config):
        """Test CSV file integrity validation."""
        validator = DataValidator(config)
        
        # Create temporary CSV file
        csv_content = "time,measurement,location,value\n2023-01-01T00:00:00Z,temperature,room1,20.5\n"
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write(csv_content)
            temp_file = f.name
        
        try:
            with patch('pandas.read_csv') as mock_read_csv:
                mock_df = Mock()
                mock_df.__len__ = Mock(return_value=1)
                mock_df.empty = False
                mock_read_csv.return_value = mock_df
                
                result = validator.validate_file_integrity(temp_file, expected_count=1)
                
                assert result["file_exists"] is True
                assert result["file_readable"] is True
                assert result["row_count"] == 1
                assert result["format_valid"] is True
                assert result["count_matches"] is True
                assert result["integrity_passed"] is True
        
        finally:
            os.unlink(temp_file)
    
    def test_validate_file_integrity_missing_file(self, config):
        """Test validation of non-existent file."""
        validator = DataValidator(config)
        
        result = validator.validate_file_integrity("/non/existent/file.csv")
        
        assert result["file_exists"] is False
        assert result["integrity_passed"] is False
        assert "error_message" in result
    
    def test_validate_file_integrity_unreadable(self, config):
        """Test validation of unreadable file."""
        validator = DataValidator(config)
        
        with tempfile.NamedTemporaryFile(delete=False) as f:
            temp_file = f.name
        
        try:
            # Make file unreadable
            os.chmod(temp_file, 0o000)
            
            result = validator.validate_file_integrity(temp_file)
            
            assert result["file_exists"] is True
            assert result["file_readable"] is False
            assert result["integrity_passed"] is False
        
        finally:
            os.chmod(temp_file, 0o644)  # Restore permissions for cleanup
            os.unlink(temp_file)
    
    def test_validate_file_integrity_count_mismatch(self, config):
        """Test file validation with count mismatch."""
        validator = DataValidator(config)
        
        csv_content = "time,value\n2023-01-01T00:00:00Z,20.5\n"
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write(csv_content)
            temp_file = f.name
        
        try:
            with patch('pandas.read_csv') as mock_read_csv:
                mock_df = Mock()
                mock_df.__len__ = Mock(return_value=1)
                mock_df.empty = False
                mock_read_csv.return_value = mock_df
                
                result = validator.validate_file_integrity(temp_file, expected_count=5)
                
                assert result["count_matches"] is False
                assert result["integrity_passed"] is False
                assert result["row_count"] == 1
                assert result["expected_count"] == 5
        
        finally:
            os.unlink(temp_file)
    
    @patch('src.validator.psycopg2.connect')
    def test_validate_timescale_integrity_success(self, mock_connect, config, sample_data):
        """Test TimescaleDB integrity validation success."""
        validator = DataValidator(config)
        
        # Store validation metadata first
        metadata = validator.store_validation_metadata(
            data=sample_data,
            operation_type="timescale_archive",
            measurement="temperature"
        )
        
        # Mock database connection and cursor
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_conn.cursor.return_value = mock_cursor
        mock_connect.return_value = mock_conn
        
        # Mock count query result
        mock_cursor.fetchone.return_value = (3,)  # 3 rows found
        
        result = validator.validate_timescale_integrity(
            table_name="temperature",
            validation_id=metadata["validation_id"]
        )
        
        assert result["table_exists"] is True
        assert result["row_count"] == 3
        assert result["count_matches"] is True
        assert result["integrity_passed"] is True
        assert "validation_metadata" in result
        
        mock_cursor.execute.assert_called()
        mock_conn.close.assert_called_once()
    
    @patch('src.validator.psycopg2.connect')
    def test_validate_timescale_integrity_missing_table(self, mock_connect, config):
        """Test TimescaleDB validation with missing table."""
        validator = DataValidator(config)
        
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_conn.cursor.return_value = mock_cursor
        mock_connect.return_value = mock_conn
        
        # Simulate table doesn't exist error
        import psycopg2
        mock_cursor.execute.side_effect = psycopg2.Error("relation does not exist")
        
        result = validator.validate_timescale_integrity("nonexistent_table")
        
        assert result["table_exists"] is False
        assert result["integrity_passed"] is False
        assert "error_message" in result
    
    @patch('src.validator.psycopg2.connect')
    def test_validate_timescale_integrity_count_mismatch(self, mock_connect, config, sample_data):
        """Test TimescaleDB validation with count mismatch."""
        validator = DataValidator(config)
        
        # Store validation metadata
        metadata = validator.store_validation_metadata(
            data=sample_data,
            operation_type="timescale_archive",
            measurement="temperature"
        )
        
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_conn.cursor.return_value = mock_cursor
        mock_connect.return_value = mock_conn
        
        # Mock count query returning different count
        mock_cursor.fetchone.return_value = (1,)  # Only 1 row instead of 3
        
        result = validator.validate_timescale_integrity(
            table_name="temperature",
            validation_id=metadata["validation_id"]
        )
        
        assert result["count_matches"] is False
        assert result["integrity_passed"] is False
        assert result["row_count"] == 1
        assert result["expected_count"] == 3
    
    def test_validate_data_consistency_success(self, config, sample_data):
        """Test data consistency validation success."""
        validator = DataValidator(config)
        
        # Store original checksum
        original_metadata = validator.store_validation_metadata(
            data=sample_data,
            operation_type="extraction",
            measurement="temperature"
        )
        
        # Create archived data (same as original)
        archived_data = sample_data.copy()
        
        result = validator.validate_data_consistency(
            original_validation_id=original_metadata["validation_id"],
            archived_data=archived_data,
            operation_type="timescale_archive"
        )
        
        assert result["checksums_match"] is True
        assert result["data_consistent"] is True
        assert "original_checksum" in result
        assert "archived_checksum" in result
        assert result["original_checksum"] == result["archived_checksum"]
    
    def test_validate_data_consistency_mismatch(self, config, sample_data):
        """Test data consistency validation with mismatch."""
        validator = DataValidator(config)
        
        # Store original checksum
        original_metadata = validator.store_validation_metadata(
            data=sample_data,
            operation_type="extraction",
            measurement="temperature"
        )
        
        # Create modified archived data
        archived_data = sample_data.copy()
        archived_data[0]['fields']['value'] = 999.9  # Modify data
        
        result = validator.validate_data_consistency(
            original_validation_id=original_metadata["validation_id"],
            archived_data=archived_data,
            operation_type="timescale_archive"
        )
        
        assert result["checksums_match"] is False
        assert result["data_consistent"] is False
        assert result["original_checksum"] != result["archived_checksum"]
    
    def test_validate_data_consistency_missing_original(self, config, sample_data):
        """Test data consistency validation with missing original."""
        validator = DataValidator(config)
        
        result = validator.validate_data_consistency(
            original_validation_id="nonexistent_id",
            archived_data=sample_data,
            operation_type="timescale_archive"
        )
        
        assert result["data_consistent"] is False
        assert "error_message" in result
    
    def test_generate_validation_report(self, config, sample_data):
        """Test validation report generation."""
        validator = DataValidator(config)
        
        # Add some validation results
        validator.validation_results = [
            {
                "validation_id": "test_1",
                "operation_type": "file_archive",
                "measurement": "temperature",
                "integrity_passed": True,
                "timestamp": datetime.utcnow().isoformat()
            },
            {
                "validation_id": "test_2",
                "operation_type": "timescale_archive",
                "measurement": "humidity",
                "integrity_passed": False,
                "timestamp": datetime.utcnow().isoformat()
            }
        ]
        
        report = validator.generate_validation_report()
        
        assert report["total_validations"] == 2
        assert report["successful_validations"] == 1
        assert report["failed_validations"] == 1
        assert report["success_rate"] == 50.0
        assert len(report["validation_details"]) == 2
        assert report["measurements_validated"] == 2
    
    def test_generate_validation_report_empty(self, config):
        """Test validation report with no validations."""
        validator = DataValidator(config)
        
        report = validator.generate_validation_report()
        
        assert report["total_validations"] == 0
        assert report["success_rate"] == 0.0
        assert len(report["validation_details"]) == 0
    
    def test_export_validation_report_json(self, config):
        """Test exporting validation report to JSON."""
        validator = DataValidator(config)
        
        # Add validation result
        validator.validation_results = [
            {
                "validation_id": "test_1",
                "operation_type": "file_archive",
                "integrity_passed": True,
                "timestamp": datetime.utcnow().isoformat()
            }
        ]
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            temp_file = f.name
        
        try:
            validator.export_validation_report(temp_file)
            
            # Verify file was created and contains valid JSON
            assert os.path.exists(temp_file)
            
            with open(temp_file, 'r') as f:
                data = json.load(f)
                assert "total_validations" in data
                assert data["total_validations"] == 1
        
        finally:
            os.unlink(temp_file)
    
    def test_clear_validation_history(self, config, sample_data):
        """Test clearing validation history."""
        validator = DataValidator(config)
        
        # Add some data
        validator.store_validation_metadata(sample_data, "test", "temperature")
        validator.validation_results = [{"test": "data"}]
        
        assert len(validator.checksums) == 1
        assert len(validator.validation_results) == 1
        
        validator.clear_validation_history()
        
        assert len(validator.checksums) == 0
        assert len(validator.validation_results) == 0
    
    def test_get_validation_metadata(self, config, sample_data):
        """Test retrieving validation metadata."""
        validator = DataValidator(config)
        
        # Store metadata
        original_metadata = validator.store_validation_metadata(
            data=sample_data,
            operation_type="extraction",
            measurement="temperature"
        )
        
        # Retrieve it
        retrieved = validator.get_validation_metadata(original_metadata["validation_id"])
        
        assert retrieved == original_metadata
        assert retrieved["point_count"] == 3
        assert retrieved["measurement"] == "temperature"
    
    def test_get_validation_metadata_not_found(self, config):
        """Test retrieving non-existent validation metadata."""
        validator = DataValidator(config)
        
        result = validator.get_validation_metadata("nonexistent_id")
        
        assert result is None


class TestConvenienceFunction:
    """Test convenience function."""
    
    def test_validate_archive_integrity_file_success(self, config):
        """Test validate_archive_integrity for file archive."""
        with patch('src.validator.DataValidator') as mock_validator_class:
            mock_validator = Mock()
            mock_validator.validate_file_integrity.return_value = {
                "integrity_passed": True,
                "row_count": 100
            }
            mock_validator_class.return_value = mock_validator
            
            result = validate_archive_integrity(
                config=config,
                archive_type="file",
                file_path="/path/to/file.csv",
                expected_count=100
            )
            
            assert result["integrity_passed"] is True
            assert result["row_count"] == 100
    
    def test_validate_archive_integrity_timescale_success(self, config):
        """Test validate_archive_integrity for TimescaleDB archive."""
        with patch('src.validator.DataValidator') as mock_validator_class:
            mock_validator = Mock()
            mock_validator.validate_timescale_integrity.return_value = {
                "integrity_passed": True,
                "row_count": 100
            }
            mock_validator_class.return_value = mock_validator
            
            result = validate_archive_integrity(
                config=config,
                archive_type="timescale",
                table_name="temperature",
                validation_id="test_id"
            )
            
            assert result["integrity_passed"] is True
            assert result["row_count"] == 100
    
    def test_validate_archive_integrity_invalid_type(self, config):
        """Test validate_archive_integrity with invalid archive type."""
        with pytest.raises(ValidationError, match="Unsupported archive type"):
            validate_archive_integrity(
                config=config,
                archive_type="invalid_type"
            )
    
    def test_validate_archive_integrity_missing_params(self, config):
        """Test validate_archive_integrity with missing parameters."""
        with pytest.raises(ValidationError, match="file_path is required"):
            validate_archive_integrity(
                config=config,
                archive_type="file"
            )
        
        with pytest.raises(ValidationError, match="table_name is required"):
            validate_archive_integrity(
                config=config,
                archive_type="timescale"
            )


class TestErrorHandling:
    """Test error handling scenarios."""
    
    def test_checksum_generation_with_invalid_data(self, config):
        """Test checksum generation with invalid data types."""
        validator = DataValidator(config)
        
        # Non-serializable data should be handled gracefully
        invalid_data = [{"timestamp": datetime.now()}]  # datetime not JSON serializable
        
        # Should not raise exception, should convert to string representation
        checksum = validator.generate_data_checksum(invalid_data)
        assert isinstance(checksum, str)
        assert len(checksum) == 64
    
    @patch('src.validator.psycopg2.connect')
    def test_timescale_connection_failure(self, mock_connect, config):
        """Test handling of TimescaleDB connection failure."""
        validator = DataValidator(config)
        
        mock_connect.side_effect = Exception("Connection failed")
        
        result = validator.validate_timescale_integrity("test_table")
        
        assert result["integrity_passed"] is False
        assert "error_message" in result
        assert "Connection failed" in result["error_message"]
    
    def test_file_validation_with_corrupted_csv(self, config):
        """Test file validation with corrupted CSV."""
        validator = DataValidator(config)
        
        # Create corrupted CSV file
        corrupted_content = "time,value\n2023-01-01,20.5\nincomplete line"
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write(corrupted_content)
            temp_file = f.name
        
        try:
            with patch('pandas.read_csv') as mock_read_csv:
                mock_read_csv.side_effect = Exception("Parser error")
                
                result = validator.validate_file_integrity(temp_file)
                
                assert result["format_valid"] is False
                assert result["integrity_passed"] is False
                assert "error_message" in result
        
        finally:
            os.unlink(temp_file)
    
    def test_validation_report_export_permission_error(self, config):
        """Test handling of permission errors during report export."""
        validator = DataValidator(config)
        
        # Try to write to non-writable location
        with pytest.raises(ValidationError):
            validator.export_validation_report("/root/readonly.json")


@pytest.mark.parametrize("data_size", [0, 1, 100, 1000])
def test_checksum_with_varying_data_sizes(config, data_size):
    """Test checksum generation with varying data sizes."""
    validator = DataValidator(config)
    
    # Generate test data of specified size
    test_data = [
        {
            'time': f'2023-01-01T{i:02d}:00:00Z',
            'measurement': 'test',
            'value': i
        }
        for i in range(data_size)
    ]
    
    checksum = validator.generate_data_checksum(test_data)
    
    assert isinstance(checksum, str)
    assert len(checksum) == 64
    
    # Checksum should be consistent for same data
    checksum2 = validator.generate_data_checksum(test_data)
    assert checksum == checksum2


@pytest.mark.parametrize("file_format", ["csv", "parquet", "json"])
def test_file_validation_different_formats(config, file_format):
    """Test file validation with different formats."""
    validator = DataValidator(config)
    
    with tempfile.NamedTemporaryFile(suffix=f'.{file_format}', delete=False) as f:
        temp_file = f.name
    
    try:
        if file_format == "csv":
            with patch('pandas.read_csv') as mock_read:
                mock_df = Mock()
                mock_df.__len__ = Mock(return_value=5)
                mock_df.empty = False
                mock_read.return_value = mock_df
                
                result = validator.validate_file_integrity(temp_file)
                assert result["row_count"] == 5
        
        elif file_format == "parquet":
            with patch('pandas.read_parquet') as mock_read:
                mock_df = Mock()
                mock_df.__len__ = Mock(return_value=10)
                mock_df.empty = False
                mock_read.return_value = mock_df
                
                result = validator.validate_file_integrity(temp_file)
                assert result["row_count"] == 10
        
        elif file_format == "json":
            with patch('pandas.read_json') as mock_read:
                mock_df = Mock()
                mock_df.__len__ = Mock(return_value=15)
                mock_df.empty = False
                mock_read.return_value = mock_df
                
                result = validator.validate_file_integrity(temp_file)
                assert result["row_count"] == 15
        
        assert result["format_valid"] is True
    
    finally:
        os.unlink(temp_file)
