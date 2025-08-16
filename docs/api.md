# 📚 API Reference Documentation

[![API Coverage](https://img.shields.io/badge/API%20coverage-100%25-brightgreen.svg)]()
[![Documentation](https://img.shields.io/badge/docs-comprehensive-blue.svg)]()
[![Examples](https://img.shields.io/badge/examples-included-orange.svg)]()
[![Type Hints](https://img.shields.io/badge/type%20hints-complete-purple.svg)]()

## 🎯 Overview

This document provides comprehensive API documentation for TSDB-Archive-Splitter, covering all public functions, classes, and their input/output details with practical examples and best practices.

## 🗂️ Quick Navigation

| Module | Purpose | Key Classes | Documentation |
|--------|---------|-------------|--------------|
| [`config.py`](#configuration-module) | Configuration management | `ConfigLoader`, `ArchiveConfig` | [📖 Details](#configuration-module) |
| [`extractor.py`](#data-extractor) | Data extraction from InfluxDB | `InfluxDBExtractor` | [📖 Details](#data-extractor) |
| [`archiver_timescale.py`](#timescaledb-archiver) | TimescaleDB archiving | `TimescaleDBArchiver` | [📖 Details](#timescaledb-archiver) |
| [`archiver_file.py`](#file-archiver) | File-based archiving | `FileArchiver` | [📖 Details](#file-archiver) |
| [`validator.py`](#data-validator) | Data validation & integrity | `DataValidator` | [📖 Details](#data-validator) |
| [`retention_manager.py`](#retention-manager) | Data lifecycle management | `RetentionManager` | [📖 Details](#retention-manager) |
| [`utils.py`](#utilities) | Common utilities | `Logger`, `MetricsCollector` | [📖 Details](#utilities) |
| [`cli.py`](#cli-module) | Command-line interface | `ArchiveCLI` | [📖 Details](#cli-module) |

---

## 🔧 Configuration Module

### `ConfigLoader` Class

**Purpose**: Central configuration management with validation and environment variable support.

#### `ConfigLoader.load_config(config_path: str) -> ArchiveConfig`

**📋 Description:** Load and validate configuration from YAML/JSON file with automatic environment variable substitution.

**📥 Parameters:**
- `config_path` (str): Path to configuration file (supports `.yaml`, `.yml`, `.json`)

**📤 Returns:**
- `ArchiveConfig`: Fully validated configuration object with type safety

**⚠️ Raises:**
- `ConfigError`: Configuration file not found or invalid format
- `ValidationError`: Configuration validation failed (missing required fields, invalid values)
- `EnvironmentError`: Required environment variables not found

**💡 Example Usage:**
```python
from src.config import ConfigLoader

# Load configuration with environment variable substitution
config = ConfigLoader.load_config('config/production.yaml')

# Access configuration with full IDE support
print(f"InfluxDB: {config.influxdb.host}:{config.influxdb.port}")
print(f"Archive target: {config.archive_target}")
print(f"Retention period: {config.cutoff_days} days")

# Configuration includes validation
assert config.batch_size > 0
assert config.cutoff_days > 0
```

**🔍 Environment Variable Example:**
```yaml
# config/production.yaml
influxdb:
  host: ${INFLUX_HOST:localhost}  # Defaults to localhost if not set
  username: ${INFLUX_USER}        # Required environment variable
  password: ${INFLUX_PASS}        # Required environment variable
```

#### `ConfigLoader.validate_config(config: ArchiveConfig) -> ValidationResult`

**Description:** Validate configuration object for completeness and correctness.

**Parameters:**
- `config` (ArchiveConfig): Configuration object to validate

**Returns:**
- `bool`: True if configuration is valid

**Raises:**
- `ValidationError`: If validation fails with detailed error message

### Configuration Classes

#### `InfluxDBConfig`

**Attributes:**
```python
@dataclass
class InfluxDBConfig:
    host: str = "localhost"
    port: int = 8086
    database: str = ""
    username: str = ""
    password: str = ""
    version: str = "v1"  # "v1" or "v2"
    ssl: bool = False
    verify_ssl: bool = True
    timeout: int = 30
    
    # InfluxDB v2 specific
    token: str = ""
    org: str = ""
    bucket: str = ""
```

#### `TimescaleDBConfig`

**Attributes:**
```python
@dataclass
class TimescaleDBConfig:
    host: str = "localhost"
    port: int = 5432
    database: str = ""
    user: str = ""
    password: str = ""
    ssl_mode: str = "prefer"
    connect_timeout: int = 10
```

#### `ArchiveConfig`

**Attributes:**
```python
@dataclass
class ArchiveConfig:
    influxdb: InfluxDBConfig
    timescaledb: TimescaleDBConfig
    cutoff_days: int = 30
    batch_size: int = 10000
    concurrent_workers: int = 4
    archive_type: str = "timescale"  # "timescale" or "file"
    file_format: str = "csv"  # "csv", "parquet", "json"
    compression: str = "gzip"  # "gzip", "bz2", "xz", "none"
    output_dir: str = "./data/archived"
```

---

## Data Extractor

### `InfluxDBExtractor`

Main class for extracting data from InfluxDB.

#### `__init__(self, config: ArchiveConfig)`

**Description:** Initialize extractor with configuration.

**Parameters:**
- `config` (ArchiveConfig): Configuration object

**Raises:**
- `ExtractionError`: If unable to connect to InfluxDB

#### `extract_old_data(self, measurements: Optional[List[str]] = None, start_date: Optional[str] = None, end_date: Optional[str] = None) -> Iterator[List[Dict]]`

**Description:** Extract old data from InfluxDB based on cutoff date.

**Parameters:**
- `measurements` (Optional[List[str]]): Specific measurements to extract (default: all)
- `start_date` (Optional[str]): Start date in ISO format (default: calculated from cutoff_days)
- `end_date` (Optional[str]): End date in ISO format (default: calculated from cutoff_days)

**Returns:**
- `Iterator[List[Dict]]`: Iterator yielding batches of data records

**Yields:**
```python
# Each batch contains records in format:
[
    {
        'time': '2023-01-01T00:00:00Z',
        'measurement': 'temperature',
        'tags': {'location': 'room1', 'sensor': 'A1'},
        'fields': {'value': 20.5, 'quality': 'good'}
    },
    # ... more records
]
```

**Raises:**
- `ExtractionError`: If query execution fails
- `ConnectionError`: If database connection lost

**Example:**
```python
from src.extractor import InfluxDBExtractor
from src.config import ConfigLoader

config = ConfigLoader.load_config('config/archive.yaml')
extractor = InfluxDBExtractor(config)

# Extract specific measurements
for batch in extractor.extract_old_data(['temperature', 'humidity']):
    print(f"Processing batch of {len(batch)} records")
    # Process batch...
```

#### `get_measurements(self) -> List[str]`

**Description:** Get list of available measurements in the database.

**Returns:**
- `List[str]`: List of measurement names

**Raises:**
- `ExtractionError`: If unable to retrieve measurements

#### `get_data_count(self, measurement: str, start_date: str, end_date: str) -> int`

**Description:** Get count of records for a measurement in date range.

**Parameters:**
- `measurement` (str): Measurement name
- `start_date` (str): Start date in ISO format
- `end_date` (str): End date in ISO format

**Returns:**
- `int`: Number of records

#### `test_connection(self) -> bool`

**Description:** Test connection to InfluxDB.

**Returns:**
- `bool`: True if connection successful

---

## TimescaleDB Archiver

### `TimescaleDBArchiver`

Class for archiving data to TimescaleDB.

#### `__init__(self, config: ArchiveConfig)`

**Description:** Initialize archiver with configuration.

**Parameters:**
- `config` (ArchiveConfig): Configuration object

**Raises:**
- `ArchiveError`: If unable to connect to TimescaleDB

#### `archive_data(self, data_iterator: Iterator[List[Dict]], measurement: str) -> Dict[str, Any]`

**Description:** Archive data batches to TimescaleDB hypertable.

**Parameters:**
- `data_iterator` (Iterator[List[Dict]]): Iterator of data batches
- `measurement` (str): Target measurement/table name

**Returns:**
```python
{
    'total_records': 10000,
    'successful_batches': 10,
    'failed_batches': 0,
    'rows_inserted': 10000,
    'errors': [],
    'duration_seconds': 45.2,
    'success_rate': 100.0,
    'table_created': True
}
```

**Raises:**
- `ArchiveError`: If archiving operation fails

**Example:**
```python
from src.archiver_timescale import TimescaleDBArchiver
from src.extractor import InfluxDBExtractor

# Extract and archive data
extractor = InfluxDBExtractor(config)
archiver = TimescaleDBArchiver(config)

data_iterator = extractor.extract_old_data(['temperature'])
result = archiver.archive_data(data_iterator, 'temperature')

print(f"Archived {result['rows_inserted']} records")
```

#### `create_hypertable(self, table_name: str) -> bool`

**Description:** Create TimescaleDB hypertable for measurement.

**Parameters:**
- `table_name` (str): Name of the table to create

**Returns:**
- `bool`: True if table created or already exists

#### `get_table_info(self, table_name: str) -> Dict[str, Any]`

**Description:** Get information about existing table.

**Parameters:**
- `table_name` (str): Table name

**Returns:**
```python
{
    'exists': True,
    'is_hypertable': True,
    'row_count': 50000,
    'size_bytes': 1048576,
    'chunk_count': 5,
    'created_at': '2023-01-01T00:00:00Z'
}
```

---

## File Archiver

### `FileArchiver`

Class for archiving data to files.

#### `__init__(self, config: ArchiveConfig)`

**Description:** Initialize file archiver with configuration.

**Parameters:**
- `config` (ArchiveConfig): Configuration object

#### `archive_data(self, data_iterator: Iterator[List[Dict]], measurement: str) -> Dict[str, Any]`

**Description:** Archive data batches to files.

**Parameters:**
- `data_iterator` (Iterator[List[Dict]]): Iterator of data batches
- `measurement` (str): Measurement name for file organization

**Returns:**
```python
{
    'files_created': 3,
    'total_records': 15000,
    'rows_written': 15000,
    'bytes_written': 2048576,
    'compression_ratio': 0.75,
    'files': [
        {
            'path': 'data/archived/temperature/2023-01-01_2023-01-31.csv.gz',
            'records': 5000,
            'size_bytes': 512000,
            'checksum': 'sha256:abc123...'
        }
    ],
    'duration_seconds': 12.5
}
```

**Raises:**
- `ArchiveError`: If file operations fail

#### `supported_formats(self) -> List[str]`

**Description:** Get list of supported file formats.

**Returns:**
- `List[str]`: ['csv', 'parquet', 'json']

#### `get_file_info(self, file_path: str) -> Dict[str, Any]`

**Description:** Get information about archived file.

**Parameters:**
- `file_path` (str): Path to archived file

**Returns:**
```python
{
    'exists': True,
    'size_bytes': 1048576,
    'record_count': 10000,
    'format': 'csv',
    'compression': 'gzip',
    'created_at': '2023-01-01T00:00:00Z',
    'checksum': 'sha256:abc123...'
}
```

---

## Data Validator

### `DataValidator`

Class for validating data integrity during archiving.

#### `__init__(self, config: ArchiveConfig)`

**Description:** Initialize validator with configuration.

**Parameters:**
- `config` (ArchiveConfig): Configuration object

#### `store_validation_metadata(self, data: List[Dict], operation_type: str, measurement: str) -> Dict[str, Any]`

**Description:** Store validation metadata for data batch.

**Parameters:**
- `data` (List[Dict]): Data records to generate metadata for
- `operation_type` (str): Type of operation ('extraction', 'archive', etc.)
- `measurement` (str): Measurement name

**Returns:**
```python
{
    'validation_id': 'uuid-string',
    'operation_type': 'extraction',
    'measurement': 'temperature',
    'point_count': 1000,
    'data_checksum': 'sha256:abc123...',
    'timestamp': '2023-01-01T00:00:00Z'
}
```

#### `validate_file_integrity(self, file_path: str, expected_count: Optional[int] = None) -> Dict[str, Any]`

**Description:** Validate integrity of archived file.

**Parameters:**
- `file_path` (str): Path to file to validate
- `expected_count` (Optional[int]): Expected number of records

**Returns:**
```python
{
    'file_exists': True,
    'file_readable': True,
    'file_size_bytes': 1048576,
    'row_count': 10000,
    'expected_count': 10000,
    'count_matches': True,
    'format_valid': True,
    'integrity_passed': True,
    'checksum': 'sha256:abc123...',
    'validation_time': '2023-01-01T00:00:00Z'
}
```

#### `validate_timescale_integrity(self, table_name: str, validation_id: Optional[str] = None) -> Dict[str, Any]`

**Description:** Validate integrity of TimescaleDB archive.

**Parameters:**
- `table_name` (str): TimescaleDB table name
- `validation_id` (Optional[str]): Validation ID to match against

**Returns:**
```python
{
    'table_exists': True,
    'row_count': 10000,
    'expected_count': 10000,
    'count_matches': True,
    'integrity_passed': True,
    'validation_metadata': { /* metadata object */ },
    'validation_time': '2023-01-01T00:00:00Z'
}
```

#### `generate_validation_report(self) -> Dict[str, Any]`

**Description:** Generate comprehensive validation report.

**Returns:**
```python
{
    'total_validations': 25,
    'successful_validations': 24,
    'failed_validations': 1,
    'success_rate': 96.0,
    'measurements_validated': 5,
    'validation_details': [
        {
            'validation_id': 'uuid-1',
            'measurement': 'temperature',
            'operation_type': 'archive',
            'integrity_passed': True,
            'timestamp': '2023-01-01T00:00:00Z'
        }
    ],
    'report_generated_at': '2023-01-01T00:00:00Z'
}
```

### Convenience Functions

#### `validate_archive_integrity(config: ArchiveConfig, archive_type: str, **kwargs) -> Dict[str, Any]`

**Description:** Convenience function for validating archives.

**Parameters:**
- `config` (ArchiveConfig): Configuration object
- `archive_type` (str): 'file' or 'timescale'
- `**kwargs`: Additional parameters based on archive type
  - For 'file': `file_path`, `expected_count`
  - For 'timescale': `table_name`, `validation_id`

**Returns:**
- Validation result dictionary (format depends on archive type)

**Example:**
```python
from src.validator import validate_archive_integrity

# Validate file archive
result = validate_archive_integrity(
    config=config,
    archive_type='file',
    file_path='data/archived/temperature.csv.gz',
    expected_count=10000
)

# Validate TimescaleDB archive
result = validate_archive_integrity(
    config=config,
    archive_type='timescale',
    table_name='temperature',
    validation_id='uuid-string'
)
```

---

## Retention Manager

### `RetentionManager`

Class for managing data retention and cleanup.

#### `__init__(self, config: ArchiveConfig)`

**Description:** Initialize retention manager.

**Parameters:**
- `config` (ArchiveConfig): Configuration object

#### `delete_old_data(self, measurements: Optional[List[str]] = None, archive_confirmed: bool = False) -> Dict[str, Any]`

**Description:** Delete old data from InfluxDB after archive confirmation.

**Parameters:**
- `measurements` (Optional[List[str]]): Specific measurements to delete
- `archive_confirmed` (bool): Confirmation that archive was successful

**Returns:**
```python
{
    'total_deleted': 15000,
    'measurements': {
        'temperature': 10000,
        'humidity': 5000
    },
    'errors': 0,
    'deletion_log': [
        {
            'measurement': 'temperature',
            'points_deleted': 10000,
            'cutoff_date': '2023-01-01T00:00:00Z',
            'deleted_at': '2023-02-01T00:00:00Z',
            'method': 'influxql_delete'
        }
    ]
}
```

**Raises:**
- `RetentionError`: If deletion not confirmed or operation fails

#### `verify_deletion(self, measurements: Optional[List[str]] = None) -> Dict[str, Any]`

**Description:** Verify that old data was successfully deleted.

**Parameters:**
- `measurements` (Optional[List[str]]): Measurements to verify

**Returns:**
```python
{
    'all_deletions_verified': True,
    'measurements': {
        'temperature': {
            'deletion_verified': True,
            'remaining_old_points': 0
        },
        'humidity': {
            'deletion_verified': True,
            'remaining_old_points': 0
        }
    }
}
```

#### `confirm_archive_integrity(self, archive_stats: Dict[str, Any]) -> bool`

**Description:** Confirm archive integrity before allowing deletion.

**Parameters:**
- `archive_stats` (Dict[str, Any]): Archive operation statistics

**Returns:**
- `bool`: True if archive integrity confirmed

### Convenience Functions

#### `manage_retention(config: ArchiveConfig, archive_stats: Optional[Dict] = None, measurements: Optional[List[str]] = None) -> Dict[str, Any]`

**Description:** Convenience function for complete retention management.

**Parameters:**
- `config` (ArchiveConfig): Configuration object
- `archive_stats` (Optional[Dict]): Archive statistics for verification
- `measurements` (Optional[List[str]]): Specific measurements to manage

**Returns:**
- Deletion result dictionary

---

## Utilities

### Logging Functions

#### `get_logger(name: str, config: Optional[ArchiveConfig] = None) -> logging.Logger`

**Description:** Get configured logger instance.

**Parameters:**
- `name` (str): Logger name
- `config` (Optional[ArchiveConfig]): Configuration for log settings

**Returns:**
- `logging.Logger`: Configured logger instance

**Example:**
```python
from src.utils import get_logger

logger = get_logger(__name__, config)
logger.info("Operation started")
```

### Retry Decorator

#### `retry_on_failure(max_retries: int = 3, delay: float = 1, backoff: float = 2, exceptions: Tuple = None)`

**Description:** Decorator for automatic retry on failure.

**Parameters:**
- `max_retries` (int): Maximum number of retry attempts
- `delay` (float): Initial delay between retries (seconds)
- `backoff` (float): Backoff multiplier for delay
- `exceptions` (Tuple): Specific exceptions to retry on

**Example:**
```python
from src.utils import retry_on_failure

@retry_on_failure(max_retries=3, delay=1, backoff=2)
def unreliable_operation():
    # Operation that might fail
    pass
```

### Progress Tracking

#### `ProgressTracker`

Class for tracking operation progress.

#### `__init__(self, total: int, description: str = "Processing")`

**Description:** Initialize progress tracker.

**Parameters:**
- `total` (int): Total number of items to process
- `description` (str): Description for progress display

#### `update(self, count: int = 1) -> None`

**Description:** Update progress by specified count.

**Parameters:**
- `count` (int): Number of items processed

#### `set_postfix(self, **kwargs) -> None`

**Description:** Set additional progress information.

**Parameters:**
- `**kwargs`: Key-value pairs for progress display

**Example:**
```python
from src.utils import ProgressTracker

tracker = ProgressTracker(total=10000, description="Archiving data")
for i, batch in enumerate(data_batches):
    # Process batch...
    tracker.update(len(batch))
    tracker.set_postfix(batch=i+1, records=len(batch))
```

### Date Utilities

#### `parse_date(date_str: str) -> datetime`

**Description:** Parse date string to datetime object.

**Parameters:**
- `date_str` (str): Date string in various formats

**Returns:**
- `datetime`: Parsed datetime object

#### `format_date(dt: datetime, format_type: str = "iso") -> str`

**Description:** Format datetime object to string.

**Parameters:**
- `dt` (datetime): Datetime object to format
- `format_type` (str): Format type ('iso', 'influx', 'readable')

**Returns:**
- `str`: Formatted date string

---

## CLI Module

### CLI Commands

All CLI commands are implemented using Click framework and follow consistent patterns.

#### Common Parameters

Most commands accept these common parameters:

- `--config PATH`: Configuration file path (required)
- `--log-level LEVEL`: Logging level (DEBUG, INFO, WARN, ERROR)
- `--dry-run`: Simulate operations without making changes
- `--verbose`: Enable verbose output
- `--quiet`: Suppress non-essential output

#### Command Return Values

CLI commands return standard exit codes:
- `0`: Success
- `1`: General error
- `2`: Configuration error
- `3`: Connection error
- `4`: Validation error
- `5`: Data integrity error

---

## Exception Classes

### Base Exceptions

#### `TSDBArchiveError`

Base exception class for all TSDB Archive operations.

```python
class TSDBArchiveError(Exception):
    """Base exception for TSDB Archive operations."""
    pass
```

### Specific Exceptions

#### `ConfigError`

**Description:** Configuration-related errors.

**Common Causes:**
- Invalid configuration file format
- Missing required configuration fields
- Invalid configuration values

```python
class ConfigError(TSDBArchiveError):
    """Configuration error."""
    pass
```

#### `ExtractionError`

**Description:** Data extraction errors.

**Common Causes:**
- InfluxDB connection failures
- Invalid query syntax
- Timeout errors

```python
class ExtractionError(TSDBArchiveError):
    """Data extraction error."""
    pass
```

#### `ArchiveError`

**Description:** Data archiving errors.

**Common Causes:**
- Target database connection failures
- File system errors
- Insufficient permissions

```python
class ArchiveError(TSDBArchiveError):
    """Data archiving error."""
    pass
```

#### `ValidationError`

**Description:** Data validation errors.

**Common Causes:**
- Data integrity failures
- Checksum mismatches
- Count validation failures

```python
class ValidationError(TSDBArchiveError):
    """Data validation error."""
    pass
```

#### `RetentionError`

**Description:** Data retention management errors.

**Common Causes:**
- Archive not confirmed before deletion
- Deletion operation failures
- Permission errors

```python
class RetentionError(TSDBArchiveError):
    """Data retention error."""
    pass
```

---

## Type Definitions

### Common Type Aliases

```python
from typing import Dict, List, Any, Optional, Iterator, Union

# Data record type
DataRecord = Dict[str, Any]

# Batch of data records
DataBatch = List[DataRecord]

# Data iterator for streaming
DataIterator = Iterator[DataBatch]

# Configuration dictionary
ConfigDict = Dict[str, Any]

# Archive result
ArchiveResult = Dict[str, Any]

# Validation result
ValidationResult = Dict[str, Any]

# Measurement name
Measurement = str

# Date string in ISO format
ISODate = str
```

### Data Record Format

Standard format for data records throughout the system:

```python
DataRecord = {
    'time': str,  # ISO 8601 timestamp
    'measurement': str,  # Measurement name
    'tags': Dict[str, str],  # Tag key-value pairs
    'fields': Dict[str, Union[float, int, str, bool]]  # Field values
}
```

**Example:**
```python
record = {
    'time': '2023-01-01T00:00:00Z',
    'measurement': 'temperature',
    'tags': {
        'location': 'room1',
        'sensor': 'A1',
        'building': 'main'
    },
    'fields': {
        'value': 20.5,
        'quality': 'good',
        'alarm': False,
        'calibration_offset': 0.1
    }
}
```

### Archive Result Format

Standard format for archive operation results:

```python
ArchiveResult = {
    'success': bool,
    'total_records': int,
    'processed_records': int,
    'failed_records': int,
    'duration_seconds': float,
    'throughput_records_per_second': float,
    'errors': List[str],
    'metadata': Dict[str, Any]
}
```

### Validation Result Format

Standard format for validation results:

```python
ValidationResult = {
    'validation_id': str,
    'validation_type': str,  # 'file', 'timescale', 'consistency'
    'integrity_passed': bool,
    'details': Dict[str, Any],
    'errors': List[str],
    'timestamp': str
}
```

---

## Usage Examples

### Complete Archiving Workflow

```python
from src.config import ConfigLoader
from src.extractor import InfluxDBExtractor
from src.archiver_timescale import TimescaleDBArchiver
from src.validator import DataValidator
from src.retention_manager import RetentionManager
from src.utils import get_logger

# Load configuration
config = ConfigLoader.load_config('config/archive.yaml')
logger = get_logger(__name__, config)

try:
    # Initialize components
    extractor = InfluxDBExtractor(config)
    archiver = TimescaleDBArchiver(config)
    validator = DataValidator(config)
    retention_manager = RetentionManager(config)
    
    # Get measurements to process
    measurements = extractor.get_measurements()
    logger.info(f"Found {len(measurements)} measurements")
    
    for measurement in measurements:
        logger.info(f"Processing measurement: {measurement}")
        
        # Extract data
        data_iterator = extractor.extract_old_data([measurement])
        
        # Archive data
        archive_result = archiver.archive_data(data_iterator, measurement)
        logger.info(f"Archived {archive_result['rows_inserted']} records")
        
        # Validate archive
        validation_result = validator.validate_timescale_integrity(measurement)
        
        if validation_result['integrity_passed']:
            # Clean up old data
            deletion_result = retention_manager.delete_old_data(
                measurements=[measurement],
                archive_confirmed=True
            )
            logger.info(f"Deleted {deletion_result['total_deleted']} old records")
        else:
            logger.error(f"Validation failed for {measurement}")
            
except Exception as e:
    logger.error(f"Archive operation failed: {e}")
    raise
finally:
    # Clean up connections
    extractor.close()
    archiver.close()
```

### File-Based Archiving

```python
from src.archiver_file import FileArchiver

# Configure for file archiving
config.archive_type = 'file'
config.file_format = 'parquet'
config.compression = 'gzip'

# Initialize file archiver
file_archiver = FileArchiver(config)

# Archive to files
for measurement in measurements:
    data_iterator = extractor.extract_old_data([measurement])
    result = file_archiver.archive_data(data_iterator, measurement)
    
    print(f"Created {result['files_created']} files")
    print(f"Total size: {result['bytes_written']} bytes")
    
    # Validate files
    for file_info in result['files']:
        validation_result = validator.validate_file_integrity(
            file_info['path'],
            expected_count=file_info['records']
        )
        print(f"File validation: {validation_result['integrity_passed']}")
```

This API documentation provides comprehensive coverage of all public interfaces in TSDB-Archive-Splitter. For implementation details and internal APIs, refer to the source code and inline documentation.
