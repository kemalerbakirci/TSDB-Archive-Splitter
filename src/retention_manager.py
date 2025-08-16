"""
Retention manager module for TSDB Archive Splitter.
Safely deletes old data from InfluxDB after successful archiving.
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from influxdb import InfluxDBClient
from influxdb_client import InfluxDBClient as InfluxDBClientV2
from influxdb_client.client.delete_api import DeleteApi

from .config import ArchiveConfig
from .utils import get_logger, retry_on_failure, ProgressTracker


class RetentionError(Exception):
    """Raised when retention management fails."""
    pass


class RetentionManager:
    """Manages data retention by safely deleting old data from InfluxDB."""
    
    def __init__(self, config: ArchiveConfig):
        """Initialize retention manager with configuration."""
        self.config = config
        self.influx_config = config.influxdb
        self.logger = get_logger(__name__)
        
        # Track deletion confirmations
        self.deletion_log: List[Dict[str, Any]] = []
        
        # Initialize client based on version
        if self.influx_config.version == "v1":
            self.client = self._create_v1_client()
            self.delete_api = None
        else:
            self.client = self._create_v2_client()
            self.delete_api = self.client.delete_api()
    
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
            self.logger.info(f"Connected to InfluxDB v1 for retention management")
            return client
        except Exception as e:
            raise RetentionError(f"Failed to connect to InfluxDB v1: {e}")
    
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
                raise RetentionError(f"InfluxDB v2 health check failed: {health}")
            
            self.logger.info(f"Connected to InfluxDB v2 for retention management")
            return client
        except Exception as e:
            raise RetentionError(f"Failed to connect to InfluxDB v2: {e}")
    
    def delete_old_data(self, measurements: Optional[List[str]] = None, 
                       archive_confirmed: bool = False) -> Dict[str, Any]:
        """
        Delete data older than cutoff_days from InfluxDB.
        
        Args:
            measurements: List of measurements to delete from. If None, affects all.
            archive_confirmed: Must be True to proceed with deletion
            
        Returns:
            Dictionary with deletion statistics
        """
        if not archive_confirmed:
            raise RetentionError(
                "Deletion cannot proceed without archive confirmation. "
                "Set archive_confirmed=True only after verifying successful archival."
            )
        
        cutoff_date = datetime.utcnow() - timedelta(days=self.config.cutoff_days)
        self.logger.info(f"Deleting data older than {cutoff_date}")
        
        if self.influx_config.version == "v1":
            return self._delete_v1_data(cutoff_date, measurements)
        else:
            return self._delete_v2_data(cutoff_date, measurements)
    
    def _delete_v1_data(self, cutoff_date: datetime, measurements: Optional[List[str]]) -> Dict[str, Any]:
        """Delete data using InfluxDB v1 DELETE queries."""
        deleted_measurements = {}
        total_deleted = 0
        errors = 0
        
        try:
            # Get measurements if not provided
            if measurements is None:
                measurements = self._get_v1_measurements()
            
            progress = ProgressTracker(len(measurements), "Deleting from InfluxDB v1")
            
            for measurement in measurements:
                try:
                    # Count points to be deleted first
                    count_query = f"""
                    SELECT COUNT(*) FROM "{measurement}" 
                    WHERE time < '{cutoff_date.isoformat()}Z'
                    """
                    
                    count_result = self.client.query(count_query)
                    points_to_delete = list(count_result.get_points())
                    count = points_to_delete[0]['count'] if points_to_delete else 0
                    
                    if count > 0:
                        # Perform deletion
                        delete_query = f"""
                        DELETE FROM "{measurement}" 
                        WHERE time < '{cutoff_date.isoformat()}Z'
                        """
                        
                        self.client.query(delete_query)
                        
                        # Log deletion
                        deletion_record = {
                            "measurement": measurement,
                            "points_deleted": count,
                            "cutoff_date": cutoff_date,
                            "deleted_at": datetime.utcnow(),
                            "method": "influxql_delete"
                        }
                        
                        self.deletion_log.append(deletion_record)
                        deleted_measurements[measurement] = count
                        total_deleted += count
                        
                        self.logger.info(f"Deleted {count} points from {measurement}")
                    else:
                        deleted_measurements[measurement] = 0
                        self.logger.debug(f"No old data found in {measurement}")
                    
                    progress.update()
                    
                except Exception as e:
                    self.logger.error(f"Failed to delete data from {measurement}: {e}")
                    deleted_measurements[measurement] = -1  # Indicate error
                    errors += 1
            
            progress.finish()
            
        except Exception as e:
            raise RetentionError(f"Failed to delete v1 data: {e}")
        
        return {
            "total_deleted": total_deleted,
            "measurements": deleted_measurements,
            "errors": errors,
            "deletion_records": len(self.deletion_log)
        }
    
    def _delete_v2_data(self, cutoff_date: datetime, measurements: Optional[List[str]]) -> Dict[str, Any]:
        """Delete data using InfluxDB v2 delete API."""
        deleted_measurements = {}
        total_deleted = 0
        errors = 0
        
        try:
            # Get measurements if not provided
            if measurements is None:
                measurements = self._get_v2_measurements()
            
            progress = ProgressTracker(len(measurements), "Deleting from InfluxDB v2")
            
            for measurement in measurements:
                try:
                    # Count points to be deleted first
                    count_query = f'''
                    from(bucket: "{self.influx_config.bucket}")
                    |> range(start: 1970-01-01T00:00:00Z, stop: {cutoff_date.isoformat()}Z)
                    |> filter(fn: (r) => r._measurement == "{measurement}")
                    |> count()
                    '''
                    
                    count_result = self.client.query_api().query(count_query)
                    count = 0
                    for table in count_result:
                        for record in table.records:
                            count += record.values.get("_value", 0)
                    
                    if count > 0:
                        # Perform deletion using delete API
                        start_time = "1970-01-01T00:00:00Z"
                        stop_time = cutoff_date.isoformat() + "Z"
                        
                        self.delete_api.delete(
                            start=start_time,
                            stop=stop_time,
                            bucket=self.influx_config.bucket,
                            predicate=f'_measurement="{measurement}"'
                        )
                        
                        # Log deletion
                        deletion_record = {
                            "measurement": measurement,
                            "points_deleted": count,
                            "cutoff_date": cutoff_date,
                            "deleted_at": datetime.utcnow(),
                            "method": "flux_delete_api"
                        }
                        
                        self.deletion_log.append(deletion_record)
                        deleted_measurements[measurement] = count
                        total_deleted += count
                        
                        self.logger.info(f"Deleted {count} points from {measurement}")
                    else:
                        deleted_measurements[measurement] = 0
                        self.logger.debug(f"No old data found in {measurement}")
                    
                    progress.update()
                    
                except Exception as e:
                    self.logger.error(f"Failed to delete data from {measurement}: {e}")
                    deleted_measurements[measurement] = -1  # Indicate error
                    errors += 1
            
            progress.finish()
            
        except Exception as e:
            raise RetentionError(f"Failed to delete v2 data: {e}")
        
        return {
            "total_deleted": total_deleted,
            "measurements": deleted_measurements,
            "errors": errors,
            "deletion_records": len(self.deletion_log)
        }
    
    @retry_on_failure(max_retries=3, delay=1.0)
    def _get_v1_measurements(self) -> List[str]:
        """Get list of measurements from InfluxDB v1."""
        try:
            result = self.client.query("SHOW MEASUREMENTS")
            measurements = [point['name'] for point in result.get_points()]
            return measurements
        except Exception as e:
            raise RetentionError(f"Failed to get measurements from InfluxDB v1: {e}")
    
    @retry_on_failure(max_retries=3, delay=1.0)
    def _get_v2_measurements(self) -> List[str]:
        """Get list of measurements from InfluxDB v2."""
        try:
            query = f'''
            import "influxdata/influxdb/schema"
            schema.measurements(bucket: "{self.influx_config.bucket}")
            '''
            result = self.client.query_api().query(query)
            
            measurements = []
            for table in result:
                for record in table.records:
                    measurements.append(record.values.get("_value"))
            
            return measurements
        except Exception as e:
            raise RetentionError(f"Failed to get measurements from InfluxDB v2: {e}")
    
    def verify_deletion(self, measurements: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Verify that old data has been successfully deleted.
        
        Args:
            measurements: List of measurements to verify
            
        Returns:
            Dictionary with verification results
        """
        cutoff_date = datetime.utcnow() - timedelta(days=self.config.cutoff_days)
        verification_results = {}
        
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
                    remaining_count = points[0]['count'] if points else 0
                else:
                    query = f'''
                    from(bucket: "{self.influx_config.bucket}")
                    |> range(start: 1970-01-01T00:00:00Z, stop: {cutoff_date.isoformat()}Z)
                    |> filter(fn: (r) => r._measurement == "{measurement}")
                    |> count()
                    '''
                    result = self.client.query_api().query(query)
                    remaining_count = 0
                    for table in result:
                        for record in table.records:
                            remaining_count += record.values.get("_value", 0)
                
                verification_results[measurement] = {
                    "remaining_old_points": remaining_count,
                    "deletion_verified": remaining_count == 0
                }
                
                if remaining_count > 0:
                    self.logger.warning(f"Deletion verification failed for {measurement}: {remaining_count} old points remain")
                else:
                    self.logger.debug(f"Deletion verified for {measurement}: no old points remain")
                
            except Exception as e:
                self.logger.error(f"Failed to verify deletion for {measurement}: {e}")
                verification_results[measurement] = {
                    "remaining_old_points": -1,
                    "deletion_verified": False,
                    "error": str(e)
                }
        
        # Overall verification status
        all_verified = all(
            result.get("deletion_verified", False) 
            for result in verification_results.values()
        )
        
        return {
            "all_deletions_verified": all_verified,
            "measurements": verification_results,
            "cutoff_date": cutoff_date
        }
    
    def get_deletion_summary(self) -> Dict[str, Any]:
        """Get summary of all deletion operations performed."""
        if not self.deletion_log:
            return {
                "total_operations": 0,
                "total_points_deleted": 0,
                "measurements_affected": 0
            }
        
        total_points = sum(record["points_deleted"] for record in self.deletion_log)
        affected_measurements = set(record["measurement"] for record in self.deletion_log)
        
        return {
            "total_operations": len(self.deletion_log),
            "total_points_deleted": total_points,
            "measurements_affected": len(affected_measurements),
            "deletion_log": self.deletion_log,
            "first_deletion": self.deletion_log[0]["deleted_at"] if self.deletion_log else None,
            "last_deletion": self.deletion_log[-1]["deleted_at"] if self.deletion_log else None
        }
    
    def confirm_archive_integrity(self, archive_stats: Dict[str, Any]) -> bool:
        """
        Confirm that archiving was successful before allowing deletion.
        
        Args:
            archive_stats: Statistics from archiving operation
            
        Returns:
            True if archive integrity is confirmed
        """
        # Check basic archive statistics
        if not archive_stats:
            self.logger.error("No archive statistics provided")
            return False
        
        # For TimescaleDB archives
        if "rows_inserted" in archive_stats:
            success_rate = archive_stats.get("success_rate", 0)
            if success_rate < 95:  # Require 95% success rate
                self.logger.error(f"Archive success rate too low: {success_rate}%")
                return False
        
        # For file archives
        elif "files_created" in archive_stats:
            files_created = archive_stats.get("files_created", 0)
            if files_created == 0:
                self.logger.error("No archive files were created")
                return False
        
        else:
            self.logger.error("Unrecognized archive statistics format")
            return False
        
        self.logger.info("Archive integrity confirmed - deletion may proceed")
        return True
    
    def close(self):
        """Close database connections."""
        try:
            if self.client:
                self.client.close()
            self.logger.info("Closed InfluxDB connection")
        except Exception as e:
            self.logger.error(f"Error closing InfluxDB connection: {e}")


def manage_retention(config: ArchiveConfig, measurements: Optional[List[str]] = None,
                    archive_stats: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Convenience function to manage data retention.
    
    Args:
        config: Archive configuration
        measurements: List of measurements to delete from
        archive_stats: Statistics from archiving operation
        
    Returns:
        Dictionary with deletion statistics
    """
    manager = RetentionManager(config)
    try:
        # Confirm archive integrity if stats provided
        if archive_stats:
            archive_confirmed = manager.confirm_archive_integrity(archive_stats)
        else:
            # If no stats provided, assume archive was confirmed externally
            archive_confirmed = True
        
        if archive_confirmed:
            return manager.delete_old_data(measurements, archive_confirmed=True)
        else:
            raise RetentionError("Archive integrity not confirmed - deletion aborted")
    finally:
        manager.close()
