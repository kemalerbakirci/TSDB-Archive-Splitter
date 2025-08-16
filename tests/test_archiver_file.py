"""
Tests for file archiver module.
Tests file archiving with various formats and compression options.
"""

import pytest
import os
import json
import gzip
from unittest.mock import Mock, patch, mock_open
import pandas as pd
from datetime import datetime
from pathlib import Path

from src.archiver_file import FileArchiver, FileArchiveError, archive_to_file
from src.config import ArchiveConfig, FileConfig


@pytest.fixture
def file_config():
    """Create test configuration for file archiving."""
    config = ArchiveConfig()
    config.file = FileConfig(
        output_dir="/tmp/test_archive",
        format="csv",
        compression="gzip",
        include_timestamp=True,
        include_metadata=True
    )
    config.archive_target = "file"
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
        'sensor': ['temp1', 'temp1', 'temp1']
    })


class TestFileArchiver:
    """Test cases for FileArchiver class."""
    
    @patch('src.archiver_file.ensure_directory_exists')
    def test_initialization(self, mock_ensure_dir, file_config):
        """Test FileArchiver initialization."""
        archiver = FileArchiver(file_config)
        
        assert archiver.config == file_config
        assert archiver.file_config == file_config.file
        mock_ensure_dir.assert_called_once_with("/tmp/test_archive")
    
    @patch('src.archiver_file.ensure_directory_exists')
    @patch('pandas.DataFrame.to_csv')
    @patch('gzip.open', new_callable=mock_open)
    @patch('os.path.exists', return_value=False)
    def test_archive_csv_with_gzip(self, mock_exists, mock_gzip_open, mock_to_csv, mock_ensure_dir, file_config, sample_dataframe):
        """Test archiving data to compressed CSV file."""
        archiver = FileArchiver(file_config)
        
        with patch.object(Path, 'stat') as mock_stat:
            mock_stat.return_value.st_size = 1024  # 1KB file size
            
            result = archiver.archive_data(sample_dataframe, "temperature")
            
            assert result["files_created"] == 1
            assert result["rows_written"] == 3
            assert result["bytes_written"] == 1024
            assert "file_path" in result
            
            # Should use gzip.open for compressed CSV
            mock_gzip_open.assert_called_once()
            mock_to_csv.assert_called_once()
    
    @patch('src.archiver_file.ensure_directory_exists')
    def test_archive_empty_dataframe(self, mock_ensure_dir, file_config):
        """Test archiving empty DataFrame."""
        archiver = FileArchiver(file_config)
        
        empty_df = pd.DataFrame()
        result = archiver.archive_data(empty_df)
        
        assert result["files_created"] == 0
        assert result["rows_written"] == 0
        assert result["bytes_written"] == 0
    
    @patch('src.archiver_file.ensure_directory_exists')
    def test_archive_empty_list(self, mock_ensure_dir, file_config):
        """Test archiving empty list."""
        archiver = FileArchiver(file_config)
        
        result = archiver.archive_data([])
        
        assert result["files_created"] == 0
        assert result["rows_written"] == 0
        assert result["bytes_written"] == 0
    
    @patch('src.archiver_file.ensure_directory_exists')
    @patch('pandas.DataFrame.to_csv')
    @patch('os.path.exists', return_value=False)
    def test_archive_csv_without_compression(self, mock_exists, mock_to_csv, mock_ensure_dir, file_config, sample_dataframe):
        """Test archiving data to uncompressed CSV file."""
        file_config.file.compression = "none"
        archiver = FileArchiver(file_config)
        
        with patch.object(Path, 'stat') as mock_stat:
            mock_stat.return_value.st_size = 2048
            
            result = archiver.archive_data(sample_dataframe)
            
            assert result["files_created"] == 1
            assert result["rows_written"] == 3
            assert result["bytes_written"] == 2048
            
            # Should call to_csv with file path
            mock_to_csv.assert_called_once()
            call_args = mock_to_csv.call_args
            assert call_args[1]["index"] == False
    
    @patch('src.archiver_file.ensure_directory_exists')
    @patch('pandas.DataFrame.to_parquet')
    @patch('os.path.exists', return_value=False)
    def test_archive_parquet(self, mock_exists, mock_to_parquet, mock_ensure_dir, file_config, sample_dataframe):
        """Test archiving data to Parquet file."""
        file_config.file.format = "parquet"
        file_config.file.compression = "snappy"
        archiver = FileArchiver(file_config)
        
        with patch.object(Path, 'stat') as mock_stat:
            mock_stat.return_value.st_size = 1536
            
            result = archiver.archive_data(sample_dataframe)
            
            assert result["files_created"] == 1
            assert result["rows_written"] == 3
            assert result["bytes_written"] == 1536
            
            # Should call to_parquet with snappy compression
            mock_to_parquet.assert_called_once()
            call_args = mock_to_parquet.call_args
            assert call_args[1]["compression"] == "snappy"
            assert call_args[1]["engine"] == "pyarrow"
    
    @patch('src.archiver_file.ensure_directory_exists')
    @patch('builtins.open', new_callable=mock_open)
    @patch('gzip.open', new_callable=mock_open)
    @patch('json.dump')
    @patch('os.path.exists', return_value=False)
    def test_archive_json_with_gzip(self, mock_exists, mock_json_dump, mock_gzip_open, mock_builtin_open, mock_ensure_dir, file_config, sample_dataframe):
        """Test archiving data to compressed JSON file."""
        file_config.file.format = "json"
        file_config.file.compression = "gzip"
        archiver = FileArchiver(file_config)
        
        with patch.object(Path, 'stat') as mock_stat:
            mock_stat.return_value.st_size = 2048
            
            result = archiver.archive_data(sample_dataframe)
            
            assert result["files_created"] == 1
            assert result["rows_written"] == 3
            assert result["bytes_written"] == 2048
            
            # Should use gzip.open for compressed JSON
            mock_gzip_open.assert_called_once()
            mock_json_dump.assert_called_once()
    
    @patch('src.archiver_file.ensure_directory_exists')
    def test_unsupported_format(self, mock_ensure_dir, file_config):
        """Test error handling for unsupported file format."""
        file_config.file.format = "xml"  # Unsupported format
        archiver = FileArchiver(file_config)
        
        sample_df = pd.DataFrame({'value': [1, 2, 3]})
        
        with pytest.raises(FileArchiveError, match="Unsupported file format"):
            archiver.archive_data(sample_df)
    
    def test_get_file_extension(self, file_config):
        """Test file extension generation."""
        archiver = FileArchiver(file_config)
        
        # CSV with gzip
        file_config.file.format = "csv"
        file_config.file.compression = "gzip"
        assert archiver._get_file_extension() == "csv.gz"
        
        # JSON with gzip
        file_config.file.format = "json"
        file_config.file.compression = "gzip"
        assert archiver._get_file_extension() == "json.gz"
        
        # Parquet with snappy (built-in)
        file_config.file.format = "parquet"
        file_config.file.compression = "snappy"
        assert archiver._get_file_extension() == "parquet"
        
        # CSV without compression
        file_config.file.format = "csv"
        file_config.file.compression = "none"
        assert archiver._get_file_extension() == "csv"
    
    @patch('src.archiver_file.ensure_directory_exists')
    def test_prepare_data_for_csv(self, mock_ensure_dir, file_config, sample_dataframe):
        """Test data preparation for CSV format."""
        archiver = FileArchiver(file_config)
        
        prepared_df = archiver._prepare_data_for_csv(sample_dataframe)
        
        # Should have added archived_at column
        assert "_archived_at" in prepared_df.columns
        
        # Time columns should be formatted as strings
        assert isinstance(prepared_df["time"].iloc[0], str)
    
    @patch('src.archiver_file.ensure_directory_exists')
    def test_prepare_data_for_parquet(self, mock_ensure_dir, file_config, sample_dataframe):
        """Test data preparation for Parquet format."""
        archiver = FileArchiver(file_config)
        
        prepared_df = archiver._prepare_data_for_parquet(sample_dataframe)
        
        # Should have added archived_at column as datetime
        assert "_archived_at" in prepared_df.columns
        assert isinstance(prepared_df["_archived_at"].iloc[0], datetime)
    
    @patch('src.archiver_file.ensure_directory_exists')
    def test_prepare_data_for_json(self, mock_ensure_dir, file_config, sample_dataframe):
        """Test data preparation for JSON format."""
        archiver = FileArchiver(file_config)
        
        json_data = archiver._prepare_data_for_json(sample_dataframe)
        
        assert "metadata" in json_data
        assert "data" in json_data
        assert json_data["metadata"]["record_count"] == 3
        assert json_data["metadata"]["format"] == "tsdb_archive"
        assert len(json_data["data"]) == 3
        
        # Should include source config when include_metadata is True
        assert "source_config" in json_data["metadata"]
    
    @patch('src.archiver_file.ensure_directory_exists')
    @patch('pathlib.Path.glob')
    def test_list_archived_files(self, mock_glob, mock_ensure_dir, file_config):
        """Test listing archived files."""
        archiver = FileArchiver(file_config)
        
        # Mock file listing
        mock_file1 = Mock()
        mock_file1.is_file.return_value = True
        mock_file1.name = "archived_data_20230101_120000.csv.gz"
        mock_file1.stat.return_value.st_size = 1024
        mock_file1.stat.return_value.st_mtime = datetime(2023, 1, 1, 12, 0, 0).timestamp()
        mock_file1.suffix = ".gz"
        
        mock_file2 = Mock()
        mock_file2.is_file.return_value = True
        mock_file2.name = "archived_data_20230101_130000.csv.gz"
        mock_file2.stat.return_value.st_size = 2048
        mock_file2.stat.return_value.st_mtime = datetime(2023, 1, 1, 13, 0, 0).timestamp()
        mock_file2.suffix = ".gz"
        
        mock_glob.return_value = [mock_file1, mock_file2]
        
        files = archiver.list_archived_files()
        
        assert len(files) == 2
        # Should be sorted by modification time (newest first)
        assert files[0]["name"] == "archived_data_20230101_130000.csv.gz"
        assert files[1]["name"] == "archived_data_20230101_120000.csv.gz"
        assert files[0]["size_bytes"] == 2048
        assert files[1]["size_bytes"] == 1024


class TestFileIntegrityVerification:
    """Test file integrity verification."""
    
    @patch('src.archiver_file.ensure_directory_exists')
    @patch('pandas.read_csv')
    @patch('pathlib.Path.exists', return_value=True)
    def test_verify_csv_file_integrity(self, mock_exists, mock_read_csv, mock_ensure_dir, file_config):
        """Test CSV file integrity verification."""
        archiver = FileArchiver(file_config)
        
        # Mock successful CSV read
        mock_read_csv.return_value = pd.DataFrame({'col1': [1, 2, 3, 4, 5]})
        
        # Mock the _count_csv_rows method
        with patch.object(archiver, '_count_csv_rows', return_value=5):
            # Test with expected row count
            assert archiver.verify_file_integrity("/path/to/file.csv", expected_rows=5) is True
            
            # Test with mismatched row count
            with patch.object(archiver, '_count_csv_rows', return_value=3):
                assert archiver.verify_file_integrity("/path/to/file.csv", expected_rows=10) is False
        
        # Test without expected row count (should still pass)
        assert archiver.verify_file_integrity("/path/to/file.csv") is True
    
    @patch('src.archiver_file.ensure_directory_exists')
    @patch('pandas.read_parquet')
    @patch('pathlib.Path.exists', return_value=True)
    def test_verify_parquet_file_integrity(self, mock_exists, mock_read_parquet, mock_ensure_dir, file_config):
        """Test Parquet file integrity verification."""
        archiver = FileArchiver(file_config)
        
        mock_read_parquet.return_value = pd.DataFrame({'col1': [1, 2, 3]})
        
        assert archiver.verify_file_integrity("/path/to/file.parquet", expected_rows=3) is True
        assert archiver.verify_file_integrity("/path/to/file.parquet", expected_rows=5) is False
    
    @patch('src.archiver_file.ensure_directory_exists')
    @patch('json.load')
    @patch('builtins.open', new_callable=mock_open)
    @patch('pathlib.Path.exists', return_value=True)
    def test_verify_json_file_integrity(self, mock_exists, mock_open_file, mock_json_load, mock_ensure_dir, file_config):
        """Test JSON file integrity verification."""
        archiver = FileArchiver(file_config)
        
        # Test with structured JSON data
        mock_json_load.return_value = {
            "metadata": {"record_count": 3},
            "data": [{"value": 1}, {"value": 2}, {"value": 3}]
        }
        
        assert archiver.verify_file_integrity("/path/to/file.json", expected_rows=3) is True
        assert archiver.verify_file_integrity("/path/to/file.json", expected_rows=5) is False
    
    @patch('src.archiver_file.ensure_directory_exists')
    @patch('pathlib.Path.exists', return_value=False)
    def test_verify_nonexistent_file(self, mock_exists, mock_ensure_dir, file_config):
        """Test verification of non-existent file."""
        archiver = FileArchiver(file_config)
        
        assert archiver.verify_file_integrity("/path/to/nonexistent.csv") is False
    
    @patch('src.archiver_file.ensure_directory_exists')
    @patch('pandas.read_csv')
    @patch('pathlib.Path.exists', return_value=True)
    def test_verify_file_with_read_error(self, mock_exists, mock_read_csv, mock_ensure_dir, file_config):
        """Test verification when file read fails."""
        archiver = FileArchiver(file_config)
        
        mock_read_csv.side_effect = Exception("File corrupted")
        
        assert archiver.verify_file_integrity("/path/to/file.csv") is False


class TestFileCleanup:
    """Test file cleanup functionality."""
    
    @patch('src.archiver_file.ensure_directory_exists')
    @patch('pathlib.Path.rglob')
    def test_cleanup_old_files(self, mock_rglob, mock_ensure_dir, file_config):
        """Test cleaning up old archived files."""
        archiver = FileArchiver(file_config)
        
        # Mock old and new files
        old_file = Mock()
        old_file.is_file.return_value = True
        old_file.stat.return_value.st_mtime = (datetime.utcnow() - pd.Timedelta(days=35)).timestamp()
        old_file.stat.return_value.st_size = 1024
        old_file.unlink = Mock()
        
        new_file = Mock()
        new_file.is_file.return_value = True
        new_file.stat.return_value.st_mtime = (datetime.utcnow() - pd.Timedelta(days=5)).timestamp()
        
        mock_rglob.return_value = [old_file, new_file]
        
        result = archiver.cleanup_old_files(days_old=30)
        
        assert result["deleted_files"] == 1
        assert result["deleted_bytes"] == 1024
        assert result["errors"] == 0
        
        old_file.unlink.assert_called_once()
        new_file.unlink.assert_not_called()
    
    @patch('src.archiver_file.ensure_directory_exists')
    @patch('pathlib.Path.rglob')
    def test_cleanup_with_errors(self, mock_rglob, mock_ensure_dir, file_config):
        """Test cleanup with file deletion errors."""
        archiver = FileArchiver(file_config)
        
        # Mock file that fails to delete
        error_file = Mock()
        error_file.is_file.return_value = True
        error_file.stat.return_value.st_mtime = (datetime.utcnow() - pd.Timedelta(days=35)).timestamp()
        error_file.stat.return_value.st_size = 1024
        error_file.unlink.side_effect = PermissionError("Permission denied")
        
        mock_rglob.return_value = [error_file]
        
        result = archiver.cleanup_old_files(days_old=30)
        
        assert result["deleted_files"] == 0
        assert result["deleted_bytes"] == 0
        assert result["errors"] == 1


class TestConvenienceFunction:
    """Test convenience function."""
    
    def test_archive_to_file_success(self, file_config, sample_dataframe):
        """Test archive_to_file convenience function."""
        with patch('src.archiver_file.FileArchiver') as mock_archiver_class:
            mock_archiver = Mock()
            mock_archiver.archive_data.return_value = {
                "files_created": 1,
                "rows_written": 3,
                "bytes_written": 1024,
                "file_path": "/tmp/test.csv.gz"
            }
            mock_archiver_class.return_value = mock_archiver
            
            result = archive_to_file(file_config, sample_dataframe, "temperature")
            
            assert result["files_created"] == 1
            assert result["rows_written"] == 3
            mock_archiver.archive_data.assert_called_once_with(sample_dataframe, "temperature")


class TestDataFormatHandling:
    """Test handling of various data formats and edge cases."""
    
    @patch('src.archiver_file.ensure_directory_exists')
    def test_archive_list_of_dictionaries(self, mock_ensure_dir, file_config):
        """Test archiving data provided as list of dictionaries."""
        archiver = FileArchiver(file_config)
        
        data_list = [
            {'time': datetime(2023, 1, 1), 'value': 25.5},
            {'time': datetime(2023, 1, 2), 'value': 26.0}
        ]
        
        with patch.object(archiver, '_write_csv') as mock_write_csv:
            mock_write_csv.return_value = {
                "files_created": 1,
                "rows_written": 2,
                "bytes_written": 512,
                "file_path": "/tmp/test.csv"
            }
            
            result = archiver.archive_data(data_list)
            
            assert result["files_created"] == 1
            mock_write_csv.assert_called_once()
    
    @patch('src.archiver_file.ensure_directory_exists')
    @patch('pandas.DataFrame.to_csv')
    @patch('os.path.exists', return_value=False)
    def test_archive_with_special_characters(self, mock_exists, mock_to_csv, mock_ensure_dir, file_config):
        """Test archiving data with special characters."""
        file_config.file.compression = "none"
        archiver = FileArchiver(file_config)
        
        # DataFrame with special characters
        special_df = pd.DataFrame({
            'time': [datetime(2023, 1, 1)],
            'location': ['São Paulo'],
            'description': ['Temperature reading with "quotes" and newlines\n']
        })
        
        with patch.object(Path, 'stat') as mock_stat:
            mock_stat.return_value.st_size = 256
            
            result = archiver.archive_data(special_df)
            
            assert result["files_created"] == 1
            # Should handle special characters without errors
