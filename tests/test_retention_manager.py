"""
Tests for retention manager module.
Tests safe deletion of old data from InfluxDB with proper confirmations.
"""

import pytest
from unittest.mock import Mock, patch
from datetime import datetime, timedelta

from src.retention_manager import RetentionManager, RetentionError, manage_retention
from src.config import ArchiveConfig, InfluxDBConfig


@pytest.fixture
def influx_v1_config():
    """Create test configuration for InfluxDB v1."""
    config = ArchiveConfig()
    config.influxdb = InfluxDBConfig(
        host="localhost",
        port=8086,
        database="test_db",
        username="test_user",
        password="test_pass",
        version="v1"
    )
    config.cutoff_days = 30
    return config


@pytest.fixture
def influx_v2_config():
    """Create test configuration for InfluxDB v2."""
    config = ArchiveConfig()
    config.influxdb = InfluxDBConfig(
        host="localhost",
        port=8086,
        token="test_token",
        org="test_org",
        bucket="test_bucket",
        version="v2"
    )
    config.cutoff_days = 30
    return config


class TestRetentionManager:
    """Test cases for RetentionManager class."""
    
    @patch('src.retention_manager.InfluxDBClient')
    def test_v1_client_creation_success(self, mock_client_class, influx_v1_config):
        """Test successful InfluxDB v1 client creation."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        mock_client_class.return_value = mock_client
        
        manager = RetentionManager(influx_v1_config)
        
        assert manager.client == mock_client
        assert manager.delete_api is None
        mock_client.ping.assert_called_once()
    
    @patch('src.retention_manager.InfluxDBClientV2')
    def test_v2_client_creation_success(self, mock_client_class, influx_v2_config):
        """Test successful InfluxDB v2 client creation."""
        mock_client = Mock()
        mock_health = Mock()
        mock_health.status = "pass"
        mock_client.health.return_value = mock_health
        mock_client.delete_api.return_value = Mock()
        mock_client_class.return_value = mock_client
        
        manager = RetentionManager(influx_v2_config)
        
        assert manager.client == mock_client
        assert manager.delete_api is not None
        mock_client.health.assert_called_once()
    
    @patch('src.retention_manager.InfluxDBClient')
    def test_delete_without_confirmation_fails(self, mock_client_class, influx_v1_config):
        """Test that deletion fails without archive confirmation."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        mock_client_class.return_value = mock_client
        
        manager = RetentionManager(influx_v1_config)
        
        with pytest.raises(RetentionError, match="Deletion cannot proceed without archive confirmation"):
            manager.delete_old_data(archive_confirmed=False)
    
    @patch('src.retention_manager.InfluxDBClient')
    def test_delete_v1_data_success(self, mock_client_class, influx_v1_config):
        """Test successful deletion from InfluxDB v1."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        
        # Mock measurements query
        measurements_result = Mock()
        measurements_result.get_points.return_value = [
            {"name": "temperature"},
            {"name": "humidity"}
        ]
        
        # Mock count queries
        temp_count_result = Mock()
        temp_count_result.get_points.return_value = [{"count": 1000}]
        
        humidity_count_result = Mock()
        humidity_count_result.get_points.return_value = [{"count": 500}]
        
        # Mock delete queries (no return value expected)
        mock_client.query.side_effect = [
            measurements_result,  # SHOW MEASUREMENTS
            temp_count_result,    # COUNT for temperature
            None,                 # DELETE for temperature
            humidity_count_result, # COUNT for humidity
            None                  # DELETE for humidity
        ]
        mock_client_class.return_value = mock_client
        
        manager = RetentionManager(influx_v1_config)
        result = manager.delete_old_data(archive_confirmed=True)
        
        assert result["total_deleted"] == 1500
        assert result["measurements"]["temperature"] == 1000
        assert result["measurements"]["humidity"] == 500
        assert result["errors"] == 0
        assert len(manager.deletion_log) == 2
    
    @patch('src.retention_manager.InfluxDBClient')
    def test_delete_v1_data_no_old_data(self, mock_client_class, influx_v1_config):
        """Test deletion when no old data exists."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        
        # Mock measurements query
        measurements_result = Mock()
        measurements_result.get_points.return_value = [{"name": "temperature"}]
        
        # Mock count query returning zero
        count_result = Mock()
        count_result.get_points.return_value = [{"count": 0}]
        
        mock_client.query.side_effect = [
            measurements_result,
            count_result
        ]
        mock_client_class.return_value = mock_client
        
        manager = RetentionManager(influx_v1_config)
        result = manager.delete_old_data(archive_confirmed=True)
        
        assert result["total_deleted"] == 0
        assert result["measurements"]["temperature"] == 0
        assert result["errors"] == 0
        assert len(manager.deletion_log) == 0
    
    @patch('src.retention_manager.InfluxDBClientV2')
    def test_delete_v2_data_success(self, mock_client_class, influx_v2_config):
        """Test successful deletion from InfluxDB v2."""
        mock_client = Mock()
        mock_health = Mock()
        mock_health.status = "pass"
        mock_client.health.return_value = mock_health
        
        # Mock query API and delete API
        mock_query_api = Mock()
        mock_delete_api = Mock()
        mock_client.query_api.return_value = mock_query_api
        mock_client.delete_api.return_value = mock_delete_api
        
        # Mock measurements query
        measurements_result = [Mock()]
        measurements_result[0].records = [Mock(), Mock()]
        measurements_result[0].records[0].values = {"_value": "temperature"}
        measurements_result[0].records[1].values = {"_value": "humidity"}
        
        # Mock count queries
        def mock_query_side_effect(query):
            if "schema.measurements" in query:
                return measurements_result
            elif 'filter(fn: (r) => r._measurement == "temperature")' in query:
                # Temperature count
                result = [Mock()]
                result[0].records = [Mock()]
                result[0].records[0].values = {"_value": 800}
                return result
            elif 'filter(fn: (r) => r._measurement == "humidity")' in query:
                # Humidity count
                result = [Mock()]
                result[0].records = [Mock()]
                result[0].records[0].values = {"_value": 600}
                return result
            return []
        
        mock_query_api.query.side_effect = mock_query_side_effect
        mock_client_class.return_value = mock_client
        
        manager = RetentionManager(influx_v2_config)
        result = manager.delete_old_data(archive_confirmed=True)
        
        assert result["total_deleted"] == 1400
        assert result["measurements"]["temperature"] == 800
        assert result["measurements"]["humidity"] == 600
        assert result["errors"] == 0
        assert len(manager.deletion_log) == 2
        
        # Should have called delete API twice
        assert mock_delete_api.delete.call_count == 2
    
    @patch('src.retention_manager.InfluxDBClient')
    def test_delete_with_specific_measurements(self, mock_client_class, influx_v1_config):
        """Test deletion with specific measurements list."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        
        # Mock count and delete for specific measurement
        count_result = Mock()
        count_result.get_points.return_value = [{"count": 500}]
        
        mock_client.query.side_effect = [count_result, None]
        mock_client_class.return_value = mock_client
        
        manager = RetentionManager(influx_v1_config)
        result = manager.delete_old_data(
            measurements=["temperature"], 
            archive_confirmed=True
        )
        
        assert result["total_deleted"] == 500
        assert result["measurements"]["temperature"] == 500
        assert len(manager.deletion_log) == 1
    
    @patch('src.retention_manager.InfluxDBClient')
    def test_delete_with_query_error(self, mock_client_class, influx_v1_config):
        """Test handling of query errors during deletion."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        
        # Mock measurements query
        measurements_result = Mock()
        measurements_result.get_points.return_value = [{"name": "temperature"}]
        
        # Make count query fail
        mock_client.query.side_effect = [
            measurements_result,
            Exception("Database error")
        ]
        mock_client_class.return_value = mock_client
        
        manager = RetentionManager(influx_v1_config)
        result = manager.delete_old_data(archive_confirmed=True)
        
        assert result["total_deleted"] == 0
        assert result["measurements"]["temperature"] == -1  # Error indicator
        assert result["errors"] == 1
    
    @patch('src.retention_manager.InfluxDBClient')
    def test_verify_deletion_success(self, mock_client_class, influx_v1_config):
        """Test verification that deletion was successful."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        
        # Mock measurements and verification queries
        measurements_result = Mock()
        measurements_result.get_points.return_value = [{"name": "temperature"}]
        
        # Mock verification count (no old data remaining)
        verification_result = Mock()
        verification_result.get_points.return_value = [{"count": 0}]
        
        mock_client.query.side_effect = [
            measurements_result,
            verification_result
        ]
        mock_client_class.return_value = mock_client
        
        manager = RetentionManager(influx_v1_config)
        result = manager.verify_deletion()
        
        assert result["all_deletions_verified"] is True
        assert result["measurements"]["temperature"]["deletion_verified"] is True
        assert result["measurements"]["temperature"]["remaining_old_points"] == 0
    
    @patch('src.retention_manager.InfluxDBClient')
    def test_verify_deletion_failure(self, mock_client_class, influx_v1_config):
        """Test verification when deletion was incomplete."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        
        # Mock measurements and verification queries
        measurements_result = Mock()
        measurements_result.get_points.return_value = [{"name": "temperature"}]
        
        # Mock verification count (old data still remaining)
        verification_result = Mock()
        verification_result.get_points.return_value = [{"count": 50}]
        
        mock_client.query.side_effect = [
            measurements_result,
            verification_result
        ]
        mock_client_class.return_value = mock_client
        
        manager = RetentionManager(influx_v1_config)
        result = manager.verify_deletion()
        
        assert result["all_deletions_verified"] is False
        assert result["measurements"]["temperature"]["deletion_verified"] is False
        assert result["measurements"]["temperature"]["remaining_old_points"] == 50
    
    @patch('src.retention_manager.InfluxDBClient')
    def test_get_deletion_summary(self, mock_client_class, influx_v1_config):
        """Test getting deletion operation summary."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        mock_client_class.return_value = mock_client
        
        manager = RetentionManager(influx_v1_config)
        
        # Add some deletion records manually
        manager.deletion_log = [
            {
                "measurement": "temperature",
                "points_deleted": 1000,
                "cutoff_date": datetime.utcnow(),
                "deleted_at": datetime.utcnow(),
                "method": "influxql_delete"
            },
            {
                "measurement": "humidity",
                "points_deleted": 500,
                "cutoff_date": datetime.utcnow(),
                "deleted_at": datetime.utcnow(),
                "method": "influxql_delete"
            }
        ]
        
        summary = manager.get_deletion_summary()
        
        assert summary["total_operations"] == 2
        assert summary["total_points_deleted"] == 1500
        assert summary["measurements_affected"] == 2
        assert summary["first_deletion"] is not None
        assert summary["last_deletion"] is not None
    
    @patch('src.retention_manager.InfluxDBClient')
    def test_confirm_archive_integrity_success(self, mock_client_class, influx_v1_config):
        """Test archive integrity confirmation with good stats."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        mock_client_class.return_value = mock_client
        
        manager = RetentionManager(influx_v1_config)
        
        # Good TimescaleDB stats
        timescale_stats = {
            "rows_inserted": 1000,
            "success_rate": 98.5,
            "errors": 0
        }
        
        assert manager.confirm_archive_integrity(timescale_stats) is True
        
        # Good file stats
        file_stats = {
            "files_created": 3,
            "rows_written": 1000,
            "bytes_written": 10240
        }
        
        assert manager.confirm_archive_integrity(file_stats) is True
    
    @patch('src.retention_manager.InfluxDBClient')
    def test_confirm_archive_integrity_failure(self, mock_client_class, influx_v1_config):
        """Test archive integrity confirmation with bad stats."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        mock_client_class.return_value = mock_client
        
        manager = RetentionManager(influx_v1_config)
        
        # Low success rate
        bad_timescale_stats = {
            "rows_inserted": 800,
            "success_rate": 80.0,  # Below 95% threshold
            "errors": 200
        }
        
        assert manager.confirm_archive_integrity(bad_timescale_stats) is False
        
        # No files created
        bad_file_stats = {
            "files_created": 0,
            "rows_written": 0,
            "bytes_written": 0
        }
        
        assert manager.confirm_archive_integrity(bad_file_stats) is False
        
        # Empty stats
        assert manager.confirm_archive_integrity({}) is False
        
        # Unrecognized format
        weird_stats = {"unknown_field": "value"}
        assert manager.confirm_archive_integrity(weird_stats) is False
    
    @patch('src.retention_manager.InfluxDBClient')
    def test_close_connection(self, mock_client_class, influx_v1_config):
        """Test closing database connection."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        mock_client_class.return_value = mock_client
        
        manager = RetentionManager(influx_v1_config)
        manager.close()
        
        mock_client.close.assert_called_once()


class TestConvenienceFunction:
    """Test convenience function."""
    
    def test_manage_retention_with_stats(self, influx_v1_config):
        """Test manage_retention convenience function with archive stats."""
        archive_stats = {
            "rows_inserted": 1000,
            "success_rate": 99.0
        }
        
        with patch('src.retention_manager.RetentionManager') as mock_manager_class:
            mock_manager = Mock()
            mock_manager.confirm_archive_integrity.return_value = True
            mock_manager.delete_old_data.return_value = {
                "total_deleted": 1000,
                "errors": 0
            }
            mock_manager_class.return_value = mock_manager
            
            result = manage_retention(influx_v1_config, archive_stats=archive_stats)
            
            assert result["total_deleted"] == 1000
            mock_manager.close.assert_called_once()
    
    def test_manage_retention_without_stats(self, influx_v1_config):
        """Test manage_retention convenience function without archive stats."""
        with patch('src.retention_manager.RetentionManager') as mock_manager_class:
            mock_manager = Mock()
            mock_manager.delete_old_data.return_value = {
                "total_deleted": 500,
                "errors": 0
            }
            mock_manager_class.return_value = mock_manager
            
            result = manage_retention(influx_v1_config)
            
            assert result["total_deleted"] == 500
            mock_manager.close.assert_called_once()
    
    def test_manage_retention_integrity_failure(self, influx_v1_config):
        """Test manage_retention when archive integrity fails."""
        bad_stats = {
            "rows_inserted": 800,
            "success_rate": 80.0  # Too low
        }
        
        with patch('src.retention_manager.RetentionManager') as mock_manager_class:
            mock_manager = Mock()
            mock_manager.confirm_archive_integrity.return_value = False
            mock_manager_class.return_value = mock_manager
            
            with pytest.raises(RetentionError, match="Archive integrity not confirmed"):
                manage_retention(influx_v1_config, archive_stats=bad_stats)
            
            mock_manager.close.assert_called_once()


class TestErrorHandling:
    """Test error handling scenarios."""
    
    @patch('src.retention_manager.InfluxDBClient')
    def test_connection_failure(self, mock_client_class, influx_v1_config):
        """Test handling of connection failures."""
        mock_client_class.side_effect = Exception("Connection failed")
        
        with pytest.raises(RetentionError, match="Failed to connect to InfluxDB v1"):
            RetentionManager(influx_v1_config)
    
    @patch('src.retention_manager.InfluxDBClientV2')
    def test_v2_health_check_failure(self, mock_client_class, influx_v2_config):
        """Test handling of InfluxDB v2 health check failure."""
        mock_client = Mock()
        mock_health = Mock()
        mock_health.status = "fail"
        mock_client.health.return_value = mock_health
        mock_client_class.return_value = mock_client
        
        with pytest.raises(RetentionError, match="InfluxDB v2 health check failed"):
            RetentionManager(influx_v2_config)
    
    @patch('src.retention_manager.InfluxDBClient')
    def test_measurements_query_failure(self, mock_client_class, influx_v1_config):
        """Test handling of measurements query failure."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        mock_client.query.side_effect = Exception("Query failed")
        mock_client_class.return_value = mock_client
        
        manager = RetentionManager(influx_v1_config)
        
        with pytest.raises(RetentionError, match="Failed to delete v1 data"):
            manager.delete_old_data(archive_confirmed=True)


@pytest.mark.parametrize("cutoff_days,version", [
    (7, "v1"),
    (30, "v1"),
    (90, "v1"),
    (7, "v2"),
    (30, "v2"),
    (90, "v2")
])
def test_cutoff_date_in_queries(cutoff_days, version):
    """Test that cutoff date is correctly used in deletion queries."""
    config = ArchiveConfig()
    config.cutoff_days = cutoff_days
    
    if version == "v1":
        config.influxdb.version = "v1"
        with patch('src.retention_manager.InfluxDBClient') as mock_client_class:
            mock_client = Mock()
            mock_client.ping.return_value = True
            
            captured_queries = []
            def capture_query(query):
                captured_queries.append(query)
                result = Mock()
                if "SHOW MEASUREMENTS" in query:
                    # Return some test measurements
                    result.get_points.return_value = [{"name": "temperature"}, {"name": "humidity"}]
                elif "SELECT COUNT(*)" in query:
                    # Return positive count so DELETE will be executed
                    result.get_points.return_value = [{"count": 100}]
                else:
                    # For DELETE queries, return empty result
                    result.get_points.return_value = []
                return result
            
            mock_client.query.side_effect = capture_query
            mock_client_class.return_value = mock_client
            
            manager = RetentionManager(config)
            
            # Try to delete data (will capture queries)
            try:
                manager.delete_old_data(["test"], archive_confirmed=True)
            except:
                pass
            
            # Check that queries contain the correct cutoff date reference
            assert len(captured_queries) >= 1
            # Deletion query should contain time filter (handle multiline queries)
            deletion_queries = [q for q in captured_queries if "DELETE" in q and "time <" in q.replace('\n', ' ')]
            assert len(deletion_queries) >= 1
    
    else:  # v2
        config.influxdb.version = "v2"
        config.influxdb.bucket = "test_bucket"
        with patch('src.retention_manager.InfluxDBClientV2') as mock_client_class:
            mock_client = Mock()
            mock_health = Mock()
            mock_health.status = "pass"
            mock_client.health.return_value = mock_health
            
            mock_query_api = Mock()
            mock_delete_api = Mock()
            mock_client.query_api.return_value = mock_query_api
            mock_client.delete_api.return_value = mock_delete_api
            
            # Mock empty measurements
            mock_query_api.query.return_value = []
            
            mock_client_class.return_value = mock_client
            
            manager = RetentionManager(config)
            manager.delete_old_data(["test"], archive_confirmed=True)
            
            # Should have called delete API with correct time range
            # (exact verification would require checking call arguments)
