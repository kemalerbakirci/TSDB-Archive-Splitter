# GitHub Copilot Prompt:
# Implement a module that connects to InfluxDB (v1 or v2), runs a query to fetch
# all data older than N days, and returns it as a structured format (e.g., Pandas DataFrame or list of dicts).
# Use cutoff_days from config. Make queries efficient and paginated for large datasets.
# Support both InfluxQL and Flux, selectable via config.

"""
Data extraction module for TSDB Archive Splitter.
Connects to InfluxDB and extracts old time-series data.
"""

import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Union, Iterator
import pandas as pd
from influxdb import InfluxDBClient
from influxdb_client import InfluxDBClient as InfluxDBClientV2
from influxdb_client.client.query_api import QueryApi

from .config import ArchiveConfig, InfluxDBConfig
from .utils import get_logger, retry_on_failure


class ExtractionError(Exception):
    """Raised when data extraction fails."""
    pass


class InfluxDBExtractor:
    """Extracts old time-series data from InfluxDB."""
    
    def __init__(self, config: ArchiveConfig):
        """Initialize extractor with configuration."""
        self.config = config
        self.influx_config = config.influxdb
        self.logger = get_logger(__name__)
        
        # Initialize client based on version
        if self.influx_config.version == "v1":
            self.client = self._create_v1_client()
            self.query_api = None
        else:
            self.client = self._create_v2_client()
            self.query_api = self.client.query_api()
    
    def _create_v1_client(self) -> InfluxDBClient:
        """Create InfluxDB v1 client."""
        try:
            client = InfluxDBClient(
                host=self.influx_config.host,
                port=self.influx_config.port,
                username=self.influx_config.username,
                password=self.influx_config.password,
                database=self.influx_config.database,
                ssl=False,
                verify_ssl=False
            )
            # Test connection
            client.ping()
            self.logger.info(f"Connected to InfluxDB v1 at {self.influx_config.host}:{self.influx_config.port}")
            return client
        except Exception as e:
            raise ExtractionError(f"Failed to connect to InfluxDB v1: {e}")
    
    def _create_v2_client(self) -> InfluxDBClientV2:
        """Create InfluxDB v2 client."""
        try:
            client = InfluxDBClientV2(
                url=f"http://{self.influx_config.host}:{self.influx_config.port}",
                token=self.influx_config.token,
                org=self.influx_config.org
            )
            # Test connection
            health = client.health()
            if health.status != "pass":
                raise ExtractionError(f"InfluxDB v2 health check failed: {health}")
            
            self.logger.info(f"Connected to InfluxDB v2 at {self.influx_config.host}:{self.influx_config.port}")
            return client
        except Exception as e:
            raise ExtractionError(f"Failed to connect to InfluxDB v2: {e}")
    
    def extract_old_data(self, measurements: Optional[List[str]] = None) -> Iterator[pd.DataFrame]:
        """
        Extract data older than cutoff_days.
        
        Args:
            measurements: List of measurements to extract. If None, extracts from all.
            
        Yields:
            DataFrames containing extracted data in batches.
        """
        cutoff_date = datetime.utcnow() - timedelta(days=self.config.cutoff_days)
        self.logger.info(f"Extracting data older than {cutoff_date}")
        
        if self.influx_config.version == "v1":
            yield from self._extract_v1_data(cutoff_date, measurements)
        else:
            yield from self._extract_v2_data(cutoff_date, measurements)
    
    def _extract_v1_data(self, cutoff_date: datetime, measurements: Optional[List[str]]) -> Iterator[pd.DataFrame]:
        """Extract data using InfluxDB v1 and InfluxQL."""
        try:
            # Get list of measurements if not provided
            if measurements is None:
                measurements = self._get_v1_measurements()
            
            for measurement in measurements:
                self.logger.info(f"Extracting data from measurement: {measurement}")
                
                # Build query with pagination
                base_query = f"""
                SELECT * FROM "{measurement}" 
                WHERE time < '{cutoff_date.isoformat()}Z'
                """
                
                offset = 0
                batch_size = self.config.batch_size
                
                while True:
                    query = f"{base_query} LIMIT {batch_size} OFFSET {offset}"
                    
                    try:
                        result = self.client.query(query)
                        points = list(result.get_points())
                        
                        if not points:
                            break
                        
                        # Convert to DataFrame
                        df = pd.DataFrame(points)
                        if not df.empty:
                            # Ensure time column is datetime
                            if 'time' in df.columns:
                                df['time'] = pd.to_datetime(df['time'])
                            
                            # Add metadata
                            df['_measurement'] = measurement
                            df['_source'] = 'influxdb_v1'
                            df['_extracted_at'] = datetime.utcnow()
                            
                            self.logger.debug(f"Extracted {len(df)} points from {measurement} (offset: {offset})")
                            yield df
                        
                        offset += batch_size
                        
                        # Break if we got less than batch_size (last batch)
                        if len(points) < batch_size:
                            break
                            
                    except Exception as e:
                        self.logger.error(f"Error extracting data from {measurement} at offset {offset}: {e}")
                        raise ExtractionError(f"Query failed for {measurement}: {e}")
                
        except Exception as e:
            raise ExtractionError(f"Failed to extract v1 data: {e}")
    
    def _extract_v2_data(self, cutoff_date: datetime, measurements: Optional[List[str]]) -> Iterator[pd.DataFrame]:
        """Extract data using InfluxDB v2 and Flux."""
        try:
            # Get list of measurements if not provided
            if measurements is None:
                measurements = self._get_v2_measurements()
            
            for measurement in measurements:
                self.logger.info(f"Extracting data from measurement: {measurement}")
                
                # Build Flux query with window for pagination
                query = f'''
                from(bucket: "{self.influx_config.bucket}")
                |> range(start: 1970-01-01T00:00:00Z, stop: {cutoff_date.isoformat()}Z)
                |> filter(fn: (r) => r._measurement == "{measurement}")
                '''
                
                try:
                    result = self.query_api.query_data_frame(query)
                    
                    if isinstance(result, list):
                        # Multiple tables returned
                        for df in result:
                            if not df.empty:
                                df = self._process_v2_dataframe(df, measurement)
                                yield df
                    elif isinstance(result, pd.DataFrame) and not result.empty:
                        # Single table returned
                        df = self._process_v2_dataframe(result, measurement)
                        
                        # Split into batches if too large
                        batch_size = self.config.batch_size
                        for i in range(0, len(df), batch_size):
                            batch = df.iloc[i:i + batch_size].copy()
                            self.logger.debug(f"Extracted {len(batch)} points from {measurement} (batch {i//batch_size + 1})")
                            yield batch
                    
                except Exception as e:
                    self.logger.error(f"Error extracting data from {measurement}: {e}")
                    raise ExtractionError(f"Flux query failed for {measurement}: {e}")
                
        except Exception as e:
            raise ExtractionError(f"Failed to extract v2 data: {e}")
    
    def _process_v2_dataframe(self, df: pd.DataFrame, measurement: str) -> pd.DataFrame:
        """Process and clean InfluxDB v2 DataFrame."""
        # Rename columns for consistency
        if '_time' in df.columns:
            df = df.rename(columns={'_time': 'time'})
        
        # Ensure time column is datetime
        if 'time' in df.columns:
            df['time'] = pd.to_datetime(df['time'])
        
        # Add metadata
        df['_measurement'] = measurement
        df['_source'] = 'influxdb_v2'
        df['_extracted_at'] = datetime.utcnow()
        
        # Remove system columns that aren't needed
        system_cols = ['result', 'table', '_start', '_stop']
        df = df.drop(columns=[col for col in system_cols if col in df.columns], errors='ignore')
        
        return df
    
    @retry_on_failure(max_retries=3, delay=1.0)
    def _get_v1_measurements(self) -> List[str]:
        """Get list of measurements from InfluxDB v1."""
        try:
            result = self.client.query("SHOW MEASUREMENTS")
            measurements = [point['name'] for point in result.get_points()]
            self.logger.info(f"Found {len(measurements)} measurements in InfluxDB v1")
            return measurements
        except Exception as e:
            raise ExtractionError(f"Failed to get measurements from InfluxDB v1: {e}")
    
    @retry_on_failure(max_retries=3, delay=1.0)
    def _get_v2_measurements(self) -> List[str]:
        """Get list of measurements from InfluxDB v2."""
        try:
            query = f'''
            import "influxdata/influxdb/schema"
            schema.measurements(bucket: "{self.influx_config.bucket}")
            '''
            result = self.query_api.query(query)
            
            measurements = []
            for table in result:
                for record in table.records:
                    measurements.append(record.values.get("_value"))
            
            self.logger.info(f"Found {len(measurements)} measurements in InfluxDB v2")
            return measurements
        except Exception as e:
            raise ExtractionError(f"Failed to get measurements from InfluxDB v2: {e}")
    
    def count_old_data(self, measurements: Optional[List[str]] = None) -> Dict[str, int]:
        """
        Count data points older than cutoff_days for each measurement.
        
        Args:
            measurements: List of measurements to count. If None, counts all.
            
        Returns:
            Dictionary mapping measurement names to point counts.
        """
        cutoff_date = datetime.utcnow() - timedelta(days=self.config.cutoff_days)
        counts = {}
        
        if measurements is None:
            if self.influx_config.version == "v1":
                measurements = self._get_v1_measurements()
            else:
                measurements = self._get_v2_measurements()
        
        for measurement in measurements:
            try:
                if self.influx_config.version == "v1":
                    query = f"""
                    SELECT COUNT(*) FROM "{measurement}" 
                    WHERE time < '{cutoff_date.isoformat()}Z'
                    """
                    result = self.client.query(query)
                    points = list(result.get_points())
                    count = points[0]['count'] if points else 0
                else:
                    query = f'''
                    from(bucket: "{self.influx_config.bucket}")
                    |> range(start: 1970-01-01T00:00:00Z, stop: {cutoff_date.isoformat()}Z)
                    |> filter(fn: (r) => r._measurement == "{measurement}")
                    |> count()
                    '''
                    result = self.query_api.query(query)
                    count = 0
                    for table in result:
                        for record in table.records:
                            count += record.values.get("_value", 0)
                
                counts[measurement] = count
                self.logger.debug(f"Measurement {measurement}: {count} old points")
                
            except Exception as e:
                self.logger.error(f"Failed to count data for {measurement}: {e}")
                counts[measurement] = 0
        
        total_count = sum(counts.values())
        self.logger.info(f"Total old data points to extract: {total_count}")
        return counts
    
    def close(self) -> None:
        """Close database connections."""
        try:
            if self.client:
                self.client.close()
            self.logger.info("Closed InfluxDB connection")
        except Exception as e:
            self.logger.error(f"Error closing InfluxDB connection: {e}")


def extract_old_data(config: ArchiveConfig, measurements: Optional[List[str]] = None) -> Iterator[pd.DataFrame]:
    """
    Convenience function to extract old data.
    
    Args:
        config: Archive configuration
        measurements: List of measurements to extract
        
    Yields:
        DataFrames containing extracted data
    """
    extractor = InfluxDBExtractor(config)
    try:
        yield from extractor.extract_old_data(measurements)
    finally:
        extractor.close()
