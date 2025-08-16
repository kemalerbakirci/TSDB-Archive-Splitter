# 🚀 Usage Guide

[![CLI Commands](https://img.shields.io/badge/CLI-6%20commands-blue.svg)]()
[![Configuration](https://img.shields.io/badge/config-YAML%20%7C%20JSON-green.svg)]()
[![Docker Ready](https://img.shields.io/badge/docker-ready-2496ED.svg)]()
[![Dry Run](https://img.shields.io/badge/dry%20run-supported-orange.svg)]()

This comprehensive guide covers all aspects of using TSDB-Archive-Splitter, from basic setup to advanced configurations and operational best practices.

## 📚 Table of Contents
1. [🏗️ Installation and Setup](#️-installation-and-setup)
2. [⚙️ Configuration](#️-configuration)
3. [💻 Command Line Interface](#-command-line-interface)
4. [🔄 Common Usage Patterns](#-common-usage-patterns)
5. [🔧 Advanced Configuration](#-advanced-configuration)
6. [🐛 Troubleshooting](#-troubleshooting)
7. [✅ Best Practices](#-best-practices)
8. [🎓 Educational Examples](#-educational-examples)

## 🏗️ Installation and Setup

### System Requirements

| Component | Minimum | Recommended | Notes |
|-----------|---------|-------------|-------|
| **Python** | 3.8+ | 3.9+ | Python 3.11+ for best performance |
| **Memory** | 2GB RAM | 4GB+ RAM | Depends on batch size |
| **Storage** | 1GB free | 10GB+ free | For archived data |
| **CPU** | 2 cores | 4+ cores | For parallel processing |
| **Network** | 10 Mbps | 100+ Mbps | Database connectivity |

### 📦 Installation Methods

#### Method 1: Standard Python Installation ✅ Recommended

```bash
# 1. Clone the repository
git clone https://github.com/yourusername/tsdb-archive-splitter.git
cd tsdb-archive-splitter

# 2. Create virtual environment (strongly recommended)
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# 3. Verify Python version
python --version  # Should be 3.8+

# 4. Install dependencies
pip install -r requirements.txt

# 5. Verify installation
python -m src.cli --help
```

#### Method 2: Docker Installation 🐳

```bash
# Option A: Use pre-built image (when available)
docker pull ghcr.io/yourusername/tsdb-archive-splitter:latest

# Option B: Build locally
git clone https://github.com/yourusername/tsdb-archive-splitter.git
cd tsdb-archive-splitter
docker build -t tsdb-archive-splitter .

# Run with Docker
docker run -v $(pwd)/config.yml:/app/config.yml \
           -v $(pwd)/data:/app/data \
           tsdb-archive-splitter --help
```

#### Method 3: Development Installation 🔧

```bash
# For contributors and developers
git clone https://github.com/yourusername/tsdb-archive-splitter.git
cd tsdb-archive-splitter

# Install in development mode
pip install -e .

# Install development dependencies
pip install -r requirements-dev.txt

# Run tests to verify
python -m pytest tests/ -v
```

### 🔍 Verification Steps

After installation, verify everything works:

```bash
# 1. Check CLI is accessible
python -m src.cli --help

# 2. Create test configuration
python -m src.cli init-config

# 3. Validate configuration (will show validation errors - expected)
python -m src.cli validate-config

# 4. Check version and dependencies
python -c "import src; print('Installation successful!')"
```

# Or build from source
docker build -t tsdb-archive-splitter .
```

#### 3. Using pip (when published)

```bash
pip install tsdb-archive-splitter
```

### Initial Setup

1. **Create configuration directory:**
   ```bash
   mkdir -p config data/archived data/logs
   ```

2. **Generate default configuration:**
   ```bash
   python -m src.cli init-config --config-path config/archive.yaml
   ```

3. **Set up environment variables:**
   ```bash
   cp .env.example .env
   # Edit .env with your database credentials
   ```

## Configuration

### Configuration File Formats

TSDB-Archive-Splitter supports both YAML and JSON configuration formats. YAML is recommended for human readability.

#### Complete YAML Configuration Example

```yaml
# config/archive.yaml
influxdb:
  host: localhost
  port: 8086
  database: mydb
  username: admin
  password: "${INFLUXDB_PASSWORD}"  # Environment variable
  version: v1  # or v2
  ssl: false
  verify_ssl: true
  timeout: 30
  
  # InfluxDB v2 specific (when version: v2)
  token: "${INFLUXDB_V2_TOKEN}"
  org: myorg
  bucket: mybucket

timescaledb:
  host: localhost
  port: 5432
  database: timescaledb
  user: postgres
  password: "${TIMESCALEDB_PASSWORD}"
  ssl_mode: prefer
  connect_timeout: 10
  
archive:
  cutoff_days: 30
  batch_size: 10000
  concurrent_workers: 4
  archive_type: timescale  # or 'file'
  
  # File archive settings (when archive_type: file)
  file_format: csv  # csv, parquet, json
  compression: gzip  # gzip, bz2, xz, none
  output_dir: ./data/archived
  
  # Performance tuning
  connection_pool_size: 5
  query_timeout: 300
  memory_limit_mb: 1024

validation:
  enable_validation: true
  sample_size: 1000
  checksum_algorithm: sha256
  validation_timeout: 60

logging:
  level: INFO  # DEBUG, INFO, WARN, ERROR
  file: ./data/logs/tsdb-archive.log
  max_size_mb: 100
  backup_count: 5
  format: "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

retry:
  max_retries: 3
  initial_delay: 1
  backoff_factor: 2
  max_delay: 60

safety:
  require_confirmation: true
  dry_run: false
  backup_before_delete: false
```

#### JSON Configuration Example

```json
{
  "influxdb": {
    "host": "localhost",
    "port": 8086,
    "database": "mydb",
    "username": "admin",
    "password": "${INFLUXDB_PASSWORD}",
    "version": "v1"
  },
  "timescaledb": {
    "host": "localhost",
    "port": 5432,
    "database": "timescaledb",
    "user": "postgres",
    "password": "${TIMESCALEDB_PASSWORD}"
  },
  "archive": {
    "cutoff_days": 30,
    "batch_size": 10000,
    "archive_type": "timescale"
  },
  "validation": {
    "enable_validation": true
  },
  "logging": {
    "level": "INFO"
  }
}
```

### Environment Variables

All configuration values can be overridden using environment variables. The naming convention follows the configuration hierarchy with underscores:

```bash
# InfluxDB settings
export INFLUXDB_HOST=my-influx-server.com
export INFLUXDB_PORT=8086
export INFLUXDB_DATABASE=production_db
export INFLUXDB_USERNAME=admin
export INFLUXDB_PASSWORD=secure_password

# TimescaleDB settings
export TIMESCALEDB_HOST=my-timescale-server.com
export TIMESCALEDB_DATABASE=timescale_archive
export TIMESCALEDB_USER=postgres
export TIMESCALEDB_PASSWORD=another_secure_password

# Archive settings
export ARCHIVE_CUTOFF_DAYS=60
export ARCHIVE_BATCH_SIZE=5000
export ARCHIVE_TYPE=file
export ARCHIVE_FILE_FORMAT=parquet
export ARCHIVE_COMPRESSION=gzip

# Logging
export LOGGING_LEVEL=DEBUG
export LOGGING_FILE=/var/log/tsdb-archive.log
```

## Command Line Interface

### Basic Command Structure

```bash
python -m src.cli <command> [options]
```

### Available Commands

#### 1. `init-config` - Initialize Configuration

Generate a default configuration file with sensible defaults.

```bash
# Create default YAML config
python -m src.cli init-config --config-path config/archive.yaml

# Create default JSON config
python -m src.cli init-config --config-path config/archive.json --format json

# Create minimal config for quick setup
python -m src.cli init-config --config-path config/minimal.yaml --minimal
```

**Options:**
- `--config-path PATH`: Output path for configuration file
- `--format FORMAT`: Configuration format (yaml, json)
- `--minimal`: Generate minimal configuration with only required fields
- `--overwrite`: Overwrite existing configuration file

#### 2. `validate-config` - Validate Configuration

Validate configuration file syntax and connectivity to databases.

```bash
# Validate configuration file
python -m src.cli validate-config --config config/archive.yaml

# Validate with connectivity tests
python -m src.cli validate-config --config config/archive.yaml --test-connections

# Validate specific sections only
python -m src.cli validate-config --config config/archive.yaml --sections influxdb,timescaledb
```

**Options:**
- `--config PATH`: Configuration file path
- `--test-connections`: Test actual database connections
- `--sections LIST`: Comma-separated list of sections to validate
- `--strict`: Enable strict validation mode

#### 3. `archive` - Execute Data Archiving

The main command for archiving data from InfluxDB to the configured target.

```bash
# Basic archiving
python -m src.cli archive --config config/archive.yaml

# Dry run (simulation without actual changes)
python -m src.cli archive --config config/archive.yaml --dry-run

# Archive specific measurements
python -m src.cli archive --config config/archive.yaml --measurements temperature,humidity

# Archive with custom date range
python -m src.cli archive --config config/archive.yaml \
  --start-date 2023-01-01 --end-date 2023-12-31

# Override configuration settings
python -m src.cli archive --config config/archive.yaml \
  --batch-size 5000 --workers 2 --log-level DEBUG
```

**Options:**
- `--config PATH`: Configuration file path
- `--dry-run`: Simulate operations without making changes
- `--measurements LIST`: Comma-separated list of measurements to archive
- `--start-date DATE`: Start date for archiving (YYYY-MM-DD format)
- `--end-date DATE`: End date for archiving (YYYY-MM-DD format)
- `--batch-size INTEGER`: Override batch size from configuration
- `--workers INTEGER`: Number of concurrent workers
- `--log-level LEVEL`: Override logging level (DEBUG, INFO, WARN, ERROR)
- `--force`: Skip confirmation prompts
- `--resume`: Resume interrupted archiving operation

#### 4. `status` - Check System Status

Display information about system status, recent operations, and data statistics.

```bash
# Basic status check
python -m src.cli status --config config/archive.yaml

# Detailed status with statistics
python -m src.cli status --config config/archive.yaml --detailed

# Check specific measurements
python -m src.cli status --config config/archive.yaml --measurements temperature,humidity

# Export status to file
python -m src.cli status --config config/archive.yaml --output status-report.json
```

**Options:**
- `--config PATH`: Configuration file path
- `--detailed`: Show detailed statistics and metrics
- `--measurements LIST`: Check status for specific measurements
- `--output PATH`: Export status report to file
- `--format FORMAT`: Output format (json, yaml, table)

#### 5. `cleanup` - Manage Data Cleanup

Safely remove archived data from InfluxDB after successful archiving.

```bash
# Interactive cleanup with confirmations
python -m src.cli cleanup --config config/archive.yaml

# Cleanup specific measurements
python -m src.cli cleanup --config config/archive.yaml --measurements temperature

# Dry run cleanup
python -m src.cli cleanup --config config/archive.yaml --dry-run

# Force cleanup without confirmations
python -m src.cli cleanup --config config/archive.yaml --force

# Cleanup with verification
python -m src.cli cleanup --config config/archive.yaml --verify-archive
```

**Options:**
- `--config PATH`: Configuration file path
- `--measurements LIST`: Measurements to clean up
- `--dry-run`: Show what would be deleted without actual deletion
- `--force`: Skip confirmation prompts
- `--verify-archive`: Verify archive integrity before deletion
- `--older-than DAYS`: Only delete data older than specified days

#### 6. `restore` - Restore Archived Data

Restore data from archives back to InfluxDB (if supported by archive format).

```bash
# Restore from TimescaleDB archive
python -m src.cli restore --config config/archive.yaml --measurement temperature

# Restore from file archive
python -m src.cli restore --config config/archive.yaml \
  --file-path data/archived/temperature/2023-01-01_2023-01-31.csv.gz

# Restore with time range
python -m src.cli restore --config config/archive.yaml \
  --measurement temperature --start-date 2023-01-01 --end-date 2023-01-31

# Restore to different measurement name
python -m src.cli restore --config config/archive.yaml \
  --measurement temperature --target-measurement temperature_restored
```

**Options:**
- `--config PATH`: Configuration file path
- `--measurement NAME`: Measurement to restore
- `--file-path PATH`: Specific archive file to restore from
- `--start-date DATE`: Start date for restoration
- `--end-date DATE`: End date for restoration
- `--target-measurement NAME`: Target measurement name (if different)
- `--dry-run`: Simulate restoration without actual changes

### Global Options

These options are available for all commands:

- `--help`: Show help message for the command
- `--version`: Show application version
- `--config PATH`: Path to configuration file (required for most commands)
- `--log-level LEVEL`: Override logging level
- `--quiet`: Suppress non-essential output
- `--verbose`: Enable verbose output

## Common Usage Patterns

### 1. Daily Archive Automation

Create a daily archiving job for data older than 30 days:

```bash
#!/bin/bash
# daily-archive.sh

CONFIG_FILE="/opt/tsdb-archive/config/production.yaml"
LOG_FILE="/var/log/tsdb-archive/daily-$(date +%Y%m%d).log"

echo "Starting daily archive job at $(date)" >> "$LOG_FILE"

python -m src.cli archive \
  --config "$CONFIG_FILE" \
  --log-level INFO \
  2>&1 | tee -a "$LOG_FILE"

if [ $? -eq 0 ]; then
    echo "Archive completed successfully at $(date)" >> "$LOG_FILE"
    
    # Optional: cleanup old data after successful archive
    python -m src.cli cleanup \
      --config "$CONFIG_FILE" \
      --verify-archive \
      --force \
      2>&1 | tee -a "$LOG_FILE"
else
    echo "Archive failed at $(date)" >> "$LOG_FILE"
    exit 1
fi
```

**Crontab entry:**
```bash
# Run daily at 2 AM
0 2 * * * /opt/tsdb-archive/scripts/daily-archive.sh
```

### 2. Measurement-Specific Archiving

Archive different measurements with different retention periods:

```bash
# Archive old temperature data (90 days retention)
python -m src.cli archive \
  --config config/archive.yaml \
  --measurements temperature \
  --start-date 2023-01-01 \
  --end-date $(date -d "90 days ago" +%Y-%m-%d)

# Archive old humidity data (60 days retention)
python -m src.cli archive \
  --config config/archive.yaml \
  --measurements humidity \
  --start-date 2023-01-01 \
  --end-date $(date -d "60 days ago" +%Y-%m-%d)

# Archive high-frequency sensor data (30 days retention)
python -m src.cli archive \
  --config config/archive.yaml \
  --measurements pressure,voltage,current \
  --start-date 2023-01-01 \
  --end-date $(date -d "30 days ago" +%Y-%m-%d)
```

### 3. Large Dataset Migration

For migrating large amounts of historical data:

```bash
# Step 1: Test with small batch
python -m src.cli archive \
  --config config/archive.yaml \
  --dry-run \
  --start-date 2023-01-01 \
  --end-date 2023-01-07 \
  --batch-size 1000

# Step 2: Process in monthly chunks
for month in {01..12}; do
    echo "Processing 2023-$month"
    python -m src.cli archive \
      --config config/archive.yaml \
      --start-date "2023-$month-01" \
      --end-date "2023-$month-31" \
      --batch-size 50000 \
      --workers 8
    
    # Verify before continuing
    python -m src.cli status \
      --config config/archive.yaml \
      --detailed
done
```

### 4. Multi-Environment Setup

Managing different environments with environment-specific configurations:

```bash
# Development environment
export ENVIRONMENT=dev
python -m src.cli archive --config config/archive-dev.yaml

# Staging environment
export ENVIRONMENT=staging
python -m src.cli archive --config config/archive-staging.yaml

# Production environment
export ENVIRONMENT=prod
python -m src.cli archive --config config/archive-prod.yaml
```

**Environment-specific configuration:**
```yaml
# config/archive-prod.yaml
influxdb:
  host: prod-influxdb.company.com
  database: production_metrics
  username: "${INFLUXDB_PROD_USERNAME}"
  password: "${INFLUXDB_PROD_PASSWORD}"

timescaledb:
  host: prod-timescale.company.com
  database: metrics_archive
  user: "${TIMESCALEDB_PROD_USER}"
  password: "${TIMESCALEDB_PROD_PASSWORD}"

archive:
  cutoff_days: 90  # Longer retention for production
  batch_size: 100000  # Larger batches for production
  concurrent_workers: 16

safety:
  require_confirmation: true  # Always require confirmation in prod
  backup_before_delete: true
```

## Advanced Configuration

### 1. Performance Tuning

#### Memory-Constrained Environments

```yaml
archive:
  batch_size: 1000  # Smaller batches
  concurrent_workers: 1  # Single worker
  memory_limit_mb: 512

validation:
  sample_size: 100  # Smaller validation samples
```

#### High-Performance Environments

```yaml
archive:
  batch_size: 100000  # Large batches
  concurrent_workers: 16  # Many workers
  connection_pool_size: 20

timescaledb:
  connection_pool_max: 50
  bulk_insert_size: 50000
```

### 2. Custom File Organization

```yaml
archive:
  archive_type: file
  file_format: parquet
  compression: gzip
  output_dir: /data/archives
  
  # Custom file naming pattern
  file_pattern: "{measurement}/{year}/{month}/data_{start_date}_{end_date}.{format}.{compression}"
  
  # Directory structure
  create_subdirs: true
  max_files_per_dir: 1000
```

### 3. Advanced Validation

```yaml
validation:
  enable_validation: true
  
  # Multiple validation methods
  methods:
    - checksum
    - count
    - sample_data
    - schema
  
  # Custom validation rules
  rules:
    max_null_percentage: 5.0
    required_fields: [time, value]
    data_types:
      value: float
      timestamp: datetime
  
  # Validation sampling
  sample_strategy: random  # random, first, last, distributed
  sample_size: 10000
  sample_percentage: 1.0
```

### 4. Monitoring Integration

```yaml
monitoring:
  enabled: true
  
  # Prometheus metrics
  prometheus:
    enabled: true
    port: 9090
    metrics_path: /metrics
  
  # Custom webhooks
  webhooks:
    on_success: "https://monitoring.company.com/webhook/success"
    on_failure: "https://monitoring.company.com/webhook/failure"
    on_start: "https://monitoring.company.com/webhook/start"
  
  # Email notifications
  email:
    enabled: true
    smtp_server: smtp.company.com
    smtp_port: 587
    username: "${EMAIL_USERNAME}"
    password: "${EMAIL_PASSWORD}"
    recipients: ["admin@company.com", "ops@company.com"]
```

## Troubleshooting

### Common Issues and Solutions

#### 1. Connection Timeouts

**Problem:** Database connections timing out during large operations.

**Solution:**
```yaml
influxdb:
  timeout: 300  # Increase timeout to 5 minutes

timescaledb:
  connect_timeout: 60
  query_timeout: 600  # 10 minutes for large queries

retry:
  max_retries: 5
  max_delay: 120
```

#### 2. Memory Issues

**Problem:** Out of memory errors during processing.

**Solution:**
```yaml
archive:
  batch_size: 1000  # Reduce batch size
  concurrent_workers: 1  # Reduce parallelism
  memory_limit_mb: 1024  # Set memory limit

# Enable memory monitoring
logging:
  level: DEBUG  # Monitor memory usage in logs
```

#### 3. Slow Performance

**Problem:** Archiving operations taking too long.

**Solutions:**

```yaml
# Optimize database queries
influxdb:
  query_optimization: true
  use_chunked_queries: true
  chunk_size: 10000

# Increase parallelism
archive:
  concurrent_workers: 8  # More workers
  batch_size: 50000  # Larger batches

# Use faster storage format
archive:
  archive_type: file
  file_format: parquet  # Faster than CSV
  compression: gzip  # Balance of speed and size
```

#### 4. Validation Failures

**Problem:** Data validation consistently failing.

**Diagnosis:**
```bash
# Enable detailed validation logging
python -m src.cli archive \
  --config config/archive.yaml \
  --log-level DEBUG \
  --dry-run

# Check validation details
python -m src.cli status \
  --config config/archive.yaml \
  --detailed
```

**Solutions:**
```yaml
validation:
  # Relax validation criteria temporarily
  enable_validation: true
  sample_size: 100  # Smaller sample for testing
  
  # Allow some data quality issues
  tolerance:
    max_null_percentage: 10.0
    max_type_mismatches: 5
```

### Debugging Commands

#### Enable Debug Logging

```bash
# Full debug output
python -m src.cli archive \
  --config config/archive.yaml \
  --log-level DEBUG \
  --verbose

# Debug specific components
export PYTHONPATH=.
python -c "
import logging
logging.basicConfig(level=logging.DEBUG)
from src.extractor import InfluxDBExtractor
# Test specific component
"
```

#### Check Configuration

```bash
# Validate and show parsed configuration
python -m src.cli validate-config \
  --config config/archive.yaml \
  --test-connections \
  --verbose

# Show effective configuration (with environment variables)
python -c "
from src.config import ConfigLoader
config = ConfigLoader.load_config('config/archive.yaml')
print(config)
"
```

#### Test Database Connections

```bash
# Test InfluxDB connection
python -c "
from src.extractor import InfluxDBExtractor
from src.config import ConfigLoader
config = ConfigLoader.load_config('config/archive.yaml')
extractor = InfluxDBExtractor(config)
print('InfluxDB connection:', extractor.test_connection())
"

# Test TimescaleDB connection
python -c "
from src.archiver_timescale import TimescaleDBArchiver
from src.config import ConfigLoader
config = ConfigLoader.load_config('config/archive.yaml')
archiver = TimescaleDBArchiver(config)
print('TimescaleDB connection:', archiver.test_connection())
"
```

## Best Practices

### 1. Configuration Management

- **Use environment variables** for sensitive data like passwords
- **Version control** your configuration files (without secrets)
- **Test configurations** in development before production deployment
- **Document custom settings** and their rationale

```yaml
# Good: Environment variable for password
password: "${INFLUXDB_PASSWORD}"

# Bad: Hardcoded password
password: "mypassword123"
```

### 2. Operational Safety

- **Always test with `--dry-run`** before actual operations
- **Start with small datasets** to validate configuration
- **Monitor disk space** on archive targets
- **Implement backup strategies** for critical data

```bash
# Safe operational workflow
python -m src.cli archive --config config/archive.yaml --dry-run
python -m src.cli archive --config config/archive.yaml --measurements test_data
python -m src.cli archive --config config/archive.yaml
```

### 3. Performance Optimization

- **Tune batch sizes** based on available memory and network bandwidth
- **Use appropriate file formats** (Parquet for analytics, CSV for compatibility)
- **Monitor system resources** during operations
- **Schedule operations** during low-traffic periods

### 4. Data Integrity

- **Always enable validation** unless absolutely necessary
- **Keep validation reports** for audit purposes
- **Verify archives** before deleting source data
- **Test restore procedures** regularly

### 5. Monitoring and Alerting

- **Set up log monitoring** for error patterns
- **Monitor archive storage** growth and capacity
- **Alert on validation failures** and operation errors
- **Track archiving metrics** over time

### 6. Documentation and Maintenance

- **Document your specific configuration** and procedures
- **Keep runbooks** for common operational tasks
- **Regular testing** of restore procedures
- **Update and patch** dependencies regularly

This usage guide provides comprehensive coverage of TSDB-Archive-Splitter operations. For additional technical details, refer to the API documentation and architecture guide.
