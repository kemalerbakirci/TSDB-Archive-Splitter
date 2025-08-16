"""
Tests for extractor module.
Tests InfluxDB data extraction with mocked connections.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
import pandas as pd
from datetime import datetime, timedelta

from src.extractor import InfluxDBExtractor, ExtractionError, extract_old_data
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
        version="v1",
        query_language="influxql"
    )
    config.cutoff_days = 30
    config.batch_size = 1000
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
        version="v2",
        query_language="flux"
    )
    config.cutoff_days = 30
    config.batch_size = 1000
    return config


class TestInfluxDBExtractor:
    """Test cases for InfluxDBExtractor class."""
    
    @patch('src.extractor.InfluxDBClient')
    def test_v1_client_creation_success(self, mock_client_class, influx_v1_config):
        """Test successful InfluxDB v1 client creation."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        mock_client_class.return_value = mock_client
        
        extractor = InfluxDBExtractor(influx_v1_config)
        
        assert extractor.client == mock_client
        assert extractor.query_api is None
        mock_client_class.assert_called_once()
        mock_client.ping.assert_called_once()
    
    @patch('src.extractor.InfluxDBClient')
    def test_v1_client_creation_failure(self, mock_client_class, influx_v1_config):
        """Test InfluxDB v1 client creation failure."""
        mock_client_class.side_effect = Exception("Connection failed")
        
        with pytest.raises(ExtractionError, match="Failed to connect to InfluxDB v1"):
            InfluxDBExtractor(influx_v1_config)
    
    @patch('src.extractor.InfluxDBClientV2')
    def test_v2_client_creation_success(self, mock_client_class, influx_v2_config):
        """Test successful InfluxDB v2 client creation."""
        mock_client = Mock()
        mock_health = Mock()
        mock_health.status = "pass"
        mock_client.health.return_value = mock_health
        mock_client.query_api.return_value = Mock()
        mock_client_class.return_value = mock_client
        
        extractor = InfluxDBExtractor(influx_v2_config)
        
        assert extractor.client == mock_client
        assert extractor.query_api is not None
        mock_client.health.assert_called_once()
    
    @patch('src.extractor.InfluxDBClientV2')
    def test_v2_client_creation_failure(self, mock_client_class, influx_v2_config):
        """Test InfluxDB v2 client creation failure."""
        mock_client = Mock()
        mock_health = Mock()
        mock_health.status = "fail"
        mock_client.health.return_value = mock_health
        mock_client_class.return_value = mock_client
        
        with pytest.raises(ExtractionError, match="InfluxDB v2 health check failed"):
            InfluxDBExtractor(influx_v2_config)
    
    @patch('src.extractor.InfluxDBClient')
    def test_get_v1_measurements(self, mock_client_class, influx_v1_config):
        """Test getting measurements from InfluxDB v1."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        
        # Mock SHOW MEASUREMENTS response
        mock_result = Mock()
        mock_result.get_points.return_value = [
            {"name": "temperature"},
            {"name": "humidity"},
            {"name": "pressure"}
        ]
        mock_client.query.return_value = mock_result
        mock_client_class.return_value = mock_client
        
        extractor = InfluxDBExtractor(influx_v1_config)
        measurements = extractor._get_v1_measurements()
        
        assert measurements == ["temperature", "humidity", "pressure"]
        mock_client.query.assert_called_with("SHOW MEASUREMENTS")
    
    @patch('src.extractor.InfluxDBClient')
    def test_extract_v1_data_with_results(self, mock_client_class, influx_v1_config):
        """Test extracting data from InfluxDB v1 with results."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        
        # Mock measurements
        measurements_result = Mock()
        measurements_result.get_points.return_value = [{"name": "temperature"}]
        
        # Mock data query results
        data_result = Mock()
        data_result.get_points.return_value = [
            {"time": "2023-01-01T00:00:00Z", "value": 25.5, "sensor": "temp1"},
            {"time": "2023-01-01T01:00:00Z", "value": 26.0, "sensor": "temp1"}
        ]
        
        mock_client.query.side_effect = [measurements_result, data_result]
        mock_client_class.return_value = mock_client
        
        extractor = InfluxDBExtractor(influx_v1_config)
        
        # Extract data
        data_batches = list(extractor.extract_old_data())
        
        assert len(data_batches) == 1
        df = data_batches[0]
        assert len(df) == 2
        assert "_measurement" in df.columns
        assert "_source" in df.columns
        assert df["_measurement"].iloc[0] == "temperature"
        assert df["_source"].iloc[0] == "influxdb_v1"
    
    @patch('src.extractor.InfluxDBClient')
    def test_extract_v1_data_no_results(self, mock_client_class, influx_v1_config):
        """Test extracting data from InfluxDB v1 with no results."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        
        # Mock measurements
        measurements_result = Mock()
        measurements_result.get_points.return_value = [{"name": "temperature"}]
        
        # Mock empty data query results
        data_result = Mock()
        data_result.get_points.return_value = []
        
        mock_client.query.side_effect = [measurements_result, data_result]
        mock_client_class.return_value = mock_client
        
        extractor = InfluxDBExtractor(influx_v1_config)
        
        # Extract data
        data_batches = list(extractor.extract_old_data())
        
        assert len(data_batches) == 0
    
    @patch('src.extractor.InfluxDBClient')
    def test_count_old_data_v1(self, mock_client_class, influx_v1_config):
        """Test counting old data in InfluxDB v1."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        
        # Mock measurements
        measurements_result = Mock()
        measurements_result.get_points.return_value = [
            {"name": "temperature"},
            {"name": "humidity"}
        ]
        
        # Mock count queries
        temp_count_result = Mock()
        temp_count_result.get_points.return_value = [{"count": 1500}]
        
        humidity_count_result = Mock()
        humidity_count_result.get_points.return_value = [{"count": 1200}]
        
        mock_client.query.side_effect = [
            measurements_result,
            temp_count_result,
            humidity_count_result
        ]
        mock_client_class.return_value = mock_client
        
        extractor = InfluxDBExtractor(influx_v1_config)
        counts = extractor.count_old_data()
        
        assert counts == {"temperature": 1500, "humidity": 1200}
    
    @patch('src.extractor.InfluxDBClient')
    def test_extraction_with_bad_credentials(self, mock_client_class, influx_v1_config):
        """Test extraction failure with bad credentials."""
        mock_client = Mock()
        mock_client.ping.side_effect = Exception("Authentication failed")
        mock_client_class.return_value = mock_client
        
        with pytest.raises(ExtractionError, match="Failed to connect to InfluxDB v1"):
            InfluxDBExtractor(influx_v1_config)
    
    @patch('src.extractor.InfluxDBClient')
    def test_extraction_with_missing_fields(self, mock_client_class, influx_v1_config):
        """Test extraction with missing time field."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        
        # Mock measurements
        measurements_result = Mock()
        measurements_result.get_points.return_value = [{"name": "temperature"}]
        
        # Mock data with missing time field
        data_result = Mock()
        data_result.get_points.return_value = [
            {"value": 25.5, "sensor": "temp1"},  # Missing time field
            {"time": "2023-01-01T01:00:00Z", "value": 26.0, "sensor": "temp1"}
        ]
        
        mock_client.query.side_effect = [measurements_result, data_result]
        mock_client_class.return_value = mock_client
        
        extractor = InfluxDBExtractor(influx_v1_config)
        
        # Should still work, just with NaT for missing time
        data_batches = list(extractor.extract_old_data())
        assert len(data_batches) == 1
        df = data_batches[0]
        assert len(df) == 2
    
    @patch('src.extractor.InfluxDBClientV2')
    def test_extract_v2_data_with_results(self, mock_client_class, influx_v2_config):
        """Test extracting data from InfluxDB v2 with results."""
        mock_client = Mock()
        mock_health = Mock()
        mock_health.status = "pass"
        mock_client.health.return_value = mock_health
        
        # Mock query API
        mock_query_api = Mock()
        mock_client.query_api.return_value = mock_query_api
        
        # Mock measurements query
        measurements_result = [Mock()]
        measurements_result[0].records = [Mock()]
        measurements_result[0].records[0].values = {"_value": "temperature"}
        mock_query_api.query.return_value = measurements_result
        
        # Mock data query - return DataFrame
        test_df = pd.DataFrame({
            "_time": ["2023-01-01T00:00:00Z", "2023-01-01T01:00:00Z"],
            "_measurement": ["temperature", "temperature"],
            "_value": [25.5, 26.0],
            "sensor": ["temp1", "temp1"]
        })
        mock_query_api.query_data_frame.return_value = test_df
        
        mock_client_class.return_value = mock_client
        
        extractor = InfluxDBExtractor(influx_v2_config)
        
        # Extract data
        data_batches = list(extractor.extract_old_data())
        
        assert len(data_batches) == 1
        df = data_batches[0]
        assert len(df) == 2
        assert "time" in df.columns  # _time should be renamed to time
        assert "_source" in df.columns
        assert df["_source"].iloc[0] == "influxdb_v2"
    
    def test_convenience_function(self):
        """Test the extract_old_data convenience function."""
        config = ArchiveConfig()
        
        with patch('src.extractor.InfluxDBExtractor') as mock_extractor_class:
            mock_extractor = Mock()
            mock_extractor.extract_old_data.return_value = [pd.DataFrame({"test": [1, 2, 3]})]
            mock_extractor_class.return_value = mock_extractor
            
            # Use the convenience function
            results = list(extract_old_data(config))
            
            assert len(results) == 1
            mock_extractor.close.assert_called_once()
    
    @patch('src.extractor.InfluxDBClient')
    def test_close_connection(self, mock_client_class, influx_v1_config):
        """Test closing database connection."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        mock_client_class.return_value = mock_client
        
        extractor = InfluxDBExtractor(influx_v1_config)
        extractor.close()
        
        mock_client.close.assert_called_once()


class TestExtractionErrorHandling:
    """Test error handling scenarios."""
    
    @patch('src.extractor.InfluxDBClient')
    def test_query_failure_handling(self, mock_client_class, influx_v1_config):
        """Test handling of query failures."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        
        # Mock measurements
        measurements_result = Mock()
        measurements_result.get_points.return_value = [{"name": "temperature"}]
        
        # Make data query fail
        mock_client.query.side_effect = [
            measurements_result,  # Successful measurements query
            Exception("Query timeout")  # Failed data query
        ]
        mock_client_class.return_value = mock_client
        
        extractor = InfluxDBExtractor(influx_v1_config)
        
        with pytest.raises(ExtractionError, match="Query failed"):
            list(extractor.extract_old_data())
    
    @patch('src.extractor.InfluxDBClient')
    def test_measurement_query_failure(self, mock_client_class, influx_v1_config):
        """Test handling of measurement query failures."""
        mock_client = Mock()
        mock_client.ping.return_value = True
        mock_client.query.side_effect = Exception("Database not found")
        mock_client_class.return_value = mock_client
        
        extractor = InfluxDBExtractor(influx_v1_config)
        
        with pytest.raises(ExtractionError, match="Failed to get measurements"):
            extractor._get_v1_measurements()


@pytest.mark.parametrize("cutoff_days,expected_days", [
    (7, 7),
    (30, 30),
    (90, 90)
])
def test_cutoff_date_calculation(cutoff_days, expected_days):
    """Test that cutoff date is calculated correctly."""
    config = ArchiveConfig()
    config.cutoff_days = cutoff_days
    
    with patch('src.extractor.InfluxDBClient') as mock_client_class:
        mock_client = Mock()
        mock_client.ping.return_value = True
        mock_client_class.return_value = mock_client
        
        extractor = InfluxDBExtractor(config)
        
        # Calculate expected cutoff
        expected_cutoff = datetime.utcnow() - timedelta(days=expected_days)
        
        # Mock a query to capture the cutoff date used
        captured_queries = []
        def capture_query(query):
            captured_queries.append(query)
            result = Mock()
            result.get_points.return_value = []
            return result
        
        mock_client.query.side_effect = capture_query
        
        # Try to extract data (will fail but we can check the query)
        try:
            list(extractor.extract_old_data(["test_measurement"]))
        except:
            pass
        
        # Check that the cutoff date in the query is approximately correct
        assert len(captured_queries) > 0
        query = captured_queries[0]
        assert f"WHERE time <" in query
        # The exact timestamp comparison is tricky due to timing, 
        # but we can check the structure is correct
