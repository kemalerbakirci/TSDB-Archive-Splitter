"""
File archiver module for TSDB Archive Splitter.
Handles writing time-series data to various file formats.
"""

import os
import gzip
import json
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Union, Optional
import pandas as pd

from .config import ArchiveConfig, FileConfig
from .utils import get_logger, ensure_directory_exists, generate_filename, format_bytes


class FileArchiveError(Exception):
    """Raised when file archiving fails."""
    pass


class FileArchiver:
    """Archives time-series data to files in various formats."""
    
    def __init__(self, config: ArchiveConfig):
        """Initialize archiver with configuration."""
        self.config = config
        self.file_config = config.file
        self.logger = get_logger(__name__)
        
        # Ensure output directory exists
        ensure_directory_exists(self.file_config.output_dir)
    
    def archive_data(self, data: Union[pd.DataFrame, List[Dict[str, Any]]], 
                    measurement: str = None) -> Dict[str, Any]:
        """
        Archive data to file.
        
        Args:
            data: DataFrame or list of dictionaries containing time-series data
            measurement: Optional measurement name for filename
            
        Returns:
            Dictionary with archiving statistics
        """
        if isinstance(data, list):
            if not data:
                return {"files_created": 0, "rows_written": 0, "bytes_written": 0}
            data = pd.DataFrame(data)
        
        if data.empty:
            return {"files_created": 0, "rows_written": 0, "bytes_written": 0}
        
        self.logger.info(f"Archiving {len(data)} rows to {self.file_config.format} file")
        
        # Generate filename
        timestamp = datetime.utcnow()
        metadata = {"measurement": measurement} if measurement else None
        
        filename = generate_filename(
            base_name="archived_data",
            timestamp=timestamp,
            extension=self._get_file_extension(),
            metadata=metadata
        )
        
        file_path = Path(self.file_config.output_dir) / filename
        
        # Write data based on format
        if self.file_config.format.lower() == "csv":
            return self._write_csv(data, file_path)
        elif self.file_config.format.lower() == "parquet":
            return self._write_parquet(data, file_path)
        elif self.file_config.format.lower() == "json":
            return self._write_json(data, file_path)
        else:
            raise FileArchiveError(f"Unsupported file format: {self.file_config.format}")
    
    def _get_file_extension(self) -> str:
        """Get file extension based on format and compression."""
        base_ext = self.file_config.format.lower()
        
        if self.file_config.compression == "gzip" and base_ext in ["csv", "json"]:
            return f"{base_ext}.gz"
        elif self.file_config.compression == "snappy" and base_ext == "parquet":
            return base_ext  # Snappy compression is built into parquet
        else:
            return base_ext
    
    def _write_csv(self, data: pd.DataFrame, file_path: Path) -> Dict[str, Any]:
        """Write data to CSV file."""
        try:
            # Prepare data for CSV
            csv_data = self._prepare_data_for_csv(data)
            
            if self.file_config.compression == "gzip":
                with gzip.open(file_path, 'wt', encoding='utf-8') as f:
                    csv_data.to_csv(f, index=False)
            else:
                csv_data.to_csv(file_path, index=False)
            
            # Get file stats
            file_size = file_path.stat().st_size
            
            self.logger.info(f"Created CSV file: {file_path} ({format_bytes(file_size)})")
            
            return {
                "files_created": 1,
                "rows_written": len(csv_data),
                "bytes_written": file_size,
                "file_path": str(file_path)
            }
            
        except Exception as e:
            raise FileArchiveError(f"Failed to write CSV file: {e}")
    
    def _write_parquet(self, data: pd.DataFrame, file_path: Path) -> Dict[str, Any]:
        """Write data to Parquet file."""
        try:
            # Prepare data for Parquet
            parquet_data = self._prepare_data_for_parquet(data)
            
            # Set compression
            compression = "snappy" if self.file_config.compression == "snappy" else None
            
            parquet_data.to_parquet(
                file_path,
                index=False,
                compression=compression,
                engine='pyarrow'
            )
            
            # Get file stats
            file_size = file_path.stat().st_size
            
            self.logger.info(f"Created Parquet file: {file_path} ({format_bytes(file_size)})")
            
            return {
                "files_created": 1,
                "rows_written": len(parquet_data),
                "bytes_written": file_size,
                "file_path": str(file_path)
            }
            
        except Exception as e:
            raise FileArchiveError(f"Failed to write Parquet file: {e}")
    
    def _write_json(self, data: pd.DataFrame, file_path: Path) -> Dict[str, Any]:
        """Write data to JSON file."""
        try:
            # Prepare data for JSON
            json_data = self._prepare_data_for_json(data)
            
            if self.file_config.compression == "gzip":
                with gzip.open(file_path, 'wt', encoding='utf-8') as f:
                    json.dump(json_data, f, indent=2, default=str)
            else:
                with open(file_path, 'w', encoding='utf-8') as f:
                    json.dump(json_data, f, indent=2, default=str)
            
            # Get file stats
            file_size = file_path.stat().st_size
            
            self.logger.info(f"Created JSON file: {file_path} ({format_bytes(file_size)})")
            
            return {
                "files_created": 1,
                "rows_written": len(data),
                "bytes_written": file_size,
                "file_path": str(file_path)
            }
            
        except Exception as e:
            raise FileArchiveError(f"Failed to write JSON file: {e}")
    
    def _prepare_data_for_csv(self, data: pd.DataFrame) -> pd.DataFrame:
        """Prepare DataFrame for CSV output."""
        csv_data = data.copy()
        
        # Handle datetime columns
        for col in csv_data.columns:
            if pd.api.types.is_datetime64_any_dtype(csv_data[col]):
                csv_data[col] = csv_data[col].dt.strftime('%Y-%m-%d %H:%M:%S.%f')
        
        # Flatten any complex columns if needed
        for col in csv_data.columns:
            if csv_data[col].dtype == 'object':
                # Convert complex objects to strings
                csv_data[col] = csv_data[col].astype(str)
        
        # Add metadata columns if configured
        if self.file_config.include_timestamp:
            csv_data['_archived_at'] = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S.%f')
        
        return csv_data
    
    def _prepare_data_for_parquet(self, data: pd.DataFrame) -> pd.DataFrame:
        """Prepare DataFrame for Parquet output."""
        parquet_data = data.copy()
        
        # Ensure proper data types for Parquet
        for col in parquet_data.columns:
            if parquet_data[col].dtype == 'object':
                # Try to convert to appropriate types
                try:
                    # Try numeric conversion
                    numeric_col = pd.to_numeric(parquet_data[col])
                    parquet_data[col] = numeric_col
                except (ValueError, TypeError):
                    # Keep as string if conversion fails
                    pass
        
        # Add metadata columns if configured
        if self.file_config.include_timestamp:
            parquet_data['_archived_at'] = datetime.utcnow()
        
        return parquet_data
    
    def _prepare_data_for_json(self, data: pd.DataFrame) -> Dict[str, Any]:
        """Prepare DataFrame for JSON output."""
        # Convert DataFrame to records
        records = data.to_dict('records')
        
        # Create JSON structure
        json_data = {
            "metadata": {
                "format": "tsdb_archive",
                "version": "1.0",
                "created_at": datetime.utcnow().isoformat(),
                "record_count": len(records)
            },
            "data": records
        }
        
        # Add additional metadata if configured
        if self.file_config.include_metadata:
            json_data["metadata"].update({
                "source_config": {
                    "archive_target": self.config.archive_target,
                    "cutoff_days": self.config.cutoff_days,
                    "batch_size": self.config.batch_size
                }
            })
        
        return json_data
    
    def list_archived_files(self, pattern: str = "*") -> List[Dict[str, Any]]:
        """
        List archived files in the output directory.
        
        Args:
            pattern: File pattern to match (glob style)
            
        Returns:
            List of file information dictionaries
        """
        output_dir = Path(self.file_config.output_dir)
        files = []
        
        try:
            for file_path in output_dir.glob(pattern):
                if file_path.is_file():
                    stat = file_path.stat()
                    files.append({
                        "name": file_path.name,
                        "path": str(file_path),
                        "size_bytes": stat.st_size,
                        "modified": datetime.fromtimestamp(stat.st_mtime),
                        "extension": file_path.suffix
                    })
            
            # Sort by modification time (newest first)
            files.sort(key=lambda x: x["modified"], reverse=True)
            
        except Exception as e:
            self.logger.error(f"Failed to list archived files: {e}")
        
        return files
    
    def verify_file_integrity(self, file_path: str, expected_rows: int = None) -> bool:
        """
        Verify file integrity by reading it back.
        
        Args:
            file_path: Path to the file to verify
            expected_rows: Expected number of rows (optional)
            
        Returns:
            True if file is readable and has expected content
        """
        try:
            path = Path(file_path)
            
            if not path.exists():
                self.logger.error(f"File does not exist: {file_path}")
                return False
            
            # Try to read the file based on its format
            if path.suffix.lower() in ['.csv', '.csv.gz']:
                if path.suffix.endswith('.gz'):
                    with gzip.open(path, 'rt', encoding='utf-8') as f:
                        df = pd.read_csv(f, nrows=5)  # Read first few rows
                else:
                    df = pd.read_csv(path, nrows=5)
                
                actual_rows = len(df) if expected_rows is None else self._count_csv_rows(path)
                
            elif path.suffix.lower() == '.parquet':
                df = pd.read_parquet(path)
                actual_rows = len(df)
                
            elif path.suffix.lower() in ['.json', '.json.gz']:
                if path.suffix.endswith('.gz'):
                    with gzip.open(path, 'rt', encoding='utf-8') as f:
                        data = json.load(f)
                else:
                    with open(path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                
                if isinstance(data, dict) and 'data' in data:
                    actual_rows = len(data['data'])
                elif isinstance(data, list):
                    actual_rows = len(data)
                else:
                    actual_rows = 1
            else:
                self.logger.warning(f"Unknown file format for verification: {path.suffix}")
                return True  # Assume it's valid if we can't verify
            
            # Check row count if expected
            if expected_rows is not None and actual_rows != expected_rows:
                self.logger.error(
                    f"Row count mismatch in {file_path}: expected {expected_rows}, "
                    f"found {actual_rows}"
                )
                return False
            
            self.logger.debug(f"File integrity verified: {file_path} ({actual_rows} rows)")
            return True
            
        except Exception as e:
            self.logger.error(f"File integrity verification failed for {file_path}: {e}")
            return False
    
    def _count_csv_rows(self, file_path: Path) -> int:
        """Count rows in CSV file efficiently."""
        try:
            if file_path.suffix.endswith('.gz'):
                with gzip.open(file_path, 'rt', encoding='utf-8') as f:
                    return sum(1 for line in f) - 1  # Subtract header
            else:
                with open(file_path, 'r', encoding='utf-8') as f:
                    return sum(1 for line in f) - 1  # Subtract header
        except Exception:
            return 0
    
    def cleanup_old_files(self, days_old: int = 30) -> Dict[str, Any]:
        """
        Clean up archived files older than specified days.
        
        Args:
            days_old: Files older than this many days will be deleted
            
        Returns:
            Dictionary with cleanup statistics
        """
        cutoff_date = datetime.utcnow() - pd.Timedelta(days=days_old)
        output_dir = Path(self.file_config.output_dir)
        
        deleted_files = 0
        deleted_bytes = 0
        errors = 0
        
        try:
            for file_path in output_dir.rglob("*"):
                if file_path.is_file():
                    file_modified = datetime.fromtimestamp(file_path.stat().st_mtime)
                    
                    if file_modified < cutoff_date:
                        try:
                            file_size = file_path.stat().st_size
                            file_path.unlink()
                            deleted_files += 1
                            deleted_bytes += file_size
                            self.logger.debug(f"Deleted old file: {file_path}")
                        except Exception as e:
                            self.logger.error(f"Failed to delete {file_path}: {e}")
                            errors += 1
            
            self.logger.info(
                f"Cleanup complete: deleted {deleted_files} files "
                f"({format_bytes(deleted_bytes)}) with {errors} errors"
            )
            
        except Exception as e:
            self.logger.error(f"Cleanup failed: {e}")
            errors += 1
        
        return {
            "deleted_files": deleted_files,
            "deleted_bytes": deleted_bytes,
            "errors": errors
        }


def archive_to_file(config: ArchiveConfig, data: Union[pd.DataFrame, List[Dict[str, Any]]], 
                   measurement: str = None) -> Dict[str, Any]:
    """
    Convenience function to archive data to file.
    
    Args:
        config: Archive configuration
        data: Data to archive
        measurement: Optional measurement name
        
    Returns:
        Dictionary with archiving statistics
    """
    archiver = FileArchiver(config)
    return archiver.archive_data(data, measurement)
