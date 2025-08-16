# TSDB Archive Splitter Documentation 📚

[![Documentation Status](https://img.shields.io/badge/docs-up%20to%20date-brightgreen.svg)]()
[![Version](https://img.shields.io/badge/version-1.0.0-blue.svg)]()
[![Last Updated](https://img.shields.io/badge/last%20updated-August%202025-orange.svg)]()

A comprehensive time-series database archiving tool that efficiently transfers old data from InfluxDB to TimescaleDB or files with complete validation and retention management.

## 🎯 Documentation Overview

This documentation provides comprehensive guidance for using, deploying, and understanding the TSDB Archive Splitter.

### 📖 Documentation Structure

| Document | Purpose | Audience |
|----------|---------|----------|
| [🚀 Usage Guide](usage.md) | Step-by-step usage instructions | End Users, Operators |
| [🏗️ Architecture](architecture.md) | System design and components | Developers, Architects |
| [🔌 API Reference](api.md) | Developer API documentation | Developers, Integrators |
| [❓ FAQ](FAQ.md) | Common questions and solutions | All Users |

## 🚀 Why TSDB Archive Splitter?

### The Time-Series Data Challenge

Modern IoT and monitoring systems generate massive amounts of time-series data. While recent data needs fast access, older data is accessed less frequently but still valuable for:

- **Historical Analysis** 📊
- **Compliance Requirements** 📋
- **Machine Learning Training** 🤖
- **Trend Analysis** 📈

### The Solution

TSDB Archive Splitter provides a **tiered storage approach**:

1. **Hot Data**: Recent data stays in InfluxDB for fast queries
2. **Warm Data**: Older data moves to TimescaleDB for cost-effective storage
3. **Cold Data**: Ancient data archives to files for long-term retention

## ✨ Key Features & Benefits

### 🔄 **Intelligent Data Management**
- **Automated Lifecycle**: Set retention policies and let the tool handle the rest
- **Multi-Database Support**: InfluxDB v1.x/v2.x → TimescaleDB/Files
- **Flexible Scheduling**: Run on-demand or schedule regular archiving

### 🛡️ **Enterprise-Grade Reliability**
- **Data Integrity**: SHA-256 checksums and count validation
- **Atomic Operations**: All-or-nothing approach prevents partial transfers
- **Rollback Capability**: Safe deletion only after successful archiving
- **Comprehensive Logging**: Audit trail for all operations

### ⚡ **Performance Optimized**
- **Batch Processing**: Configurable batch sizes for optimal throughput
- **Connection Pooling**: Efficient database connection management
- **Memory Streaming**: Handle datasets larger than available RAM
- **Parallel Processing**: Multi-threaded operations where beneficial

### 🎛️ **Operations Friendly**
- **CLI Interface**: Intuitive commands for all operations
- **Dry-Run Mode**: Test operations without affecting data
- **Configuration Validation**: Catch issues before they cause problems
- **Docker Support**: Containerized deployment ready

## 📊 Supported Formats & Targets

### Input Sources
| Database | Versions | Query Language | Status |
|----------|----------|----------------|--------|
| InfluxDB | 1.x | InfluxQL | ✅ Fully Supported |
| InfluxDB | 2.x | Flux | ✅ Fully Supported |

### Archive Targets
| Target | Formats | Compression | Use Case |
|--------|---------|-------------|----------|
| **TimescaleDB** | Native PostgreSQL | Built-in | Queryable warm storage |
| **CSV Files** | RFC 4180 | gzip, none | Excel/analytics import |
| **Parquet Files** | Apache Parquet | Built-in | Big data analytics |
| **JSON Files** | Newline-delimited | gzip, none | API integration |

## � Quick Start Workflow

```mermaid
graph TD
    A[📥 Install] --> B[⚙️ Configure]
    B --> C[✅ Validate]
    C --> D[📊 Check Status]
    D --> E[🧪 Dry Run]
    E --> F[🚀 Archive]
    F --> G[✅ Validate Results]
    G --> H[🧹 Cleanup]
```

### 1. Installation
```bash
git clone <repository>
cd tsdb-archive-splitter
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configuration
```bash
python -m src.cli init-config
# Edit config.yml with your settings
python -m src.cli validate-config
```

### 3. Execution
```bash
python -m src.cli status          # Check connectivity
python -m src.cli archive --dry-run  # Test run
python -m src.cli archive         # Actual archiving
```

## 🎓 Educational Content

### Understanding Time-Series Archiving

**What is Time-Series Archiving?**
Time-series archiving is the process of moving older time-series data from a primary database to secondary storage while maintaining accessibility and integrity.

**Why Archive?**
- **Cost Reduction**: Cheaper storage for infrequently accessed data
- **Performance**: Faster queries on primary database with less data
- **Compliance**: Meet data retention requirements
- **Scalability**: Handle ever-growing data volumes

**Best Practices**:
1. **Archive Gradually**: Start with oldest data first
2. **Validate Everything**: Always verify data integrity
3. **Monitor Progress**: Track success rates and performance
4. **Plan Recovery**: Have data restoration procedures ready

### Database Technology Comparison

| Feature | InfluxDB | TimescaleDB | Files |
|---------|----------|-------------|-------|
| **Query Performance** | Excellent | Very Good | Poor |
| **Storage Cost** | High | Medium | Low |
| **Operational Complexity** | Medium | Medium | Low |
| **Backup/Recovery** | Medium | Good | Excellent |
| **Analytics Integration** | Medium | Excellent | Excellent |

### Choosing Archive Targets

**Use TimescaleDB when:**
- Need to query archived data regularly
- Want SQL compatibility
- Have existing PostgreSQL infrastructure
- Require complex analytical queries

**Use Files when:**
- Data is rarely accessed
- Need maximum storage efficiency
- Integrating with data lakes
- Long-term compliance storage

## 🚦 Implementation Roadmap

### Phase 1: Basic Setup ✅
- [ ] Install and configure the tool
- [ ] Test connectivity to source database
- [ ] Configure archive target
- [ ] Run initial dry-run test

### Phase 2: Production Deployment 🔄
- [ ] Set up monitoring and logging
- [ ] Create backup procedures
- [ ] Implement scheduling
- [ ] Train operations team

### Phase 3: Optimization 📈
- [ ] Fine-tune batch sizes
- [ ] Optimize network configuration
- [ ] Implement automated cleanup
- [ ] Add custom metrics

## 🔗 Integration Examples

### With Monitoring Systems
```yaml
# Prometheus metrics endpoint
metrics:
  enabled: true
  port: 9090
  path: /metrics
```

### With Scheduling Systems
```bash
# Cron job example
0 2 * * * /path/to/venv/bin/python -m src.cli archive
```

### With Docker
```dockerfile
FROM python:3.9-slim
COPY . /app
WORKDIR /app
RUN pip install -r requirements.txt
CMD ["python", "-m", "src.cli", "archive"]
```

## 📈 Performance Tuning

### Batch Size Optimization
- **Small batches (1K-10K)**: Better for memory-constrained environments
- **Large batches (50K-100K)**: Better throughput for high-performance systems
- **Very large batches (>100K)**: Risk of timeouts and memory issues

### Network Considerations
- **Co-location**: Deploy close to source database
- **Compression**: Use compression for slow networks
- **Connection Pooling**: Reuse connections for better performance

### Memory Management
- **Streaming**: Process data in chunks rather than loading all into memory
- **Garbage Collection**: Monitor Python memory usage
- **Buffer Sizes**: Tune database buffer sizes for optimal performance

---

📚 **Continue Reading:**
- [🚀 Usage Guide](usage.md) - Start using the tool
- [🏗️ Architecture](architecture.md) - Understand the system design
- [🔌 API Reference](api.md) - Developer documentation
│   (Source)  │    │             │    │(TimescaleDB │    │             │
└─────────────┘    └─────────────┘    │ or Files)   │    └─────────────┘
                                      └─────────────┘           │
                                                                ▼
┌─────────────┐    ┌─────────────┐                    ┌─────────────┐
│  InfluxDB   │◀───│  Retention  │                    │ Validation  │
│ (Cleanup)   │    │  Manager    │◀───────────────────│  Reports    │
└─────────────┘    └─────────────┘                    └─────────────┘
```

## 🚀 Quick Start

### Prerequisites

- Python 3.8 or higher
- Access to InfluxDB (v1.x or v2.x)
- TimescaleDB (if using database archiving)
- Docker (optional, for containerized deployment)

### Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/yourusername/tsdb-archive-splitter.git
   cd tsdb-archive-splitter
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   # Or for development
   pip install -e .[dev,test]
   ```

3. **Set up configuration:**
   ```bash
   # Copy and customize environment variables
   cp .env.example .env
   
   # Generate default configuration
   python -m src.cli init-config --config-path config/archive.yaml
   ```

### Basic Usage

1. **Configure your databases** in `config/archive.yaml` or through environment variables

2. **Run a test archive** (dry run):
   ```bash
   python -m src.cli archive --config config/archive.yaml --dry-run
   ```

3. **Execute the actual archiving**:
   ```bash
   python -m src.cli archive --config config/archive.yaml
   ```

4. **Validate the archived data**:
   ```bash
   python -m src.cli validate-config --config config/archive.yaml
   ```

## 📖 Configuration

### Environment Variables

Key environment variables (see `.env.example` for complete list):

```bash
# Source Database (InfluxDB)
INFLUXDB_HOST=localhost
INFLUXDB_PORT=8086
INFLUXDB_DATABASE=mydb
INFLUXDB_USERNAME=admin
INFLUXDB_PASSWORD=admin123

# Target Database (TimescaleDB)
TIMESCALEDB_HOST=localhost
TIMESCALEDB_PORT=5432
TIMESCALEDB_DATABASE=timescaledb
TIMESCALEDB_USER=postgres
TIMESCALEDB_PASSWORD=postgres123

# Archive Settings
CUTOFF_DAYS=30
ARCHIVE_TYPE=timescale
BATCH_SIZE=10000
```

### Configuration File

Example `archive.yaml`:

```yaml
influxdb:
  host: localhost
  port: 8086
  database: mydb
  username: admin
  password: admin123
  version: v1

timescaledb:
  host: localhost
  port: 5432
  database: timescaledb
  user: postgres
  password: postgres123

archive:
  cutoff_days: 30
  batch_size: 10000
  concurrent_workers: 4
  archive_type: timescale

validation:
  enable_validation: true
  sample_size: 1000
```

## 🐳 Docker Deployment

### Using Docker Compose

1. **Start the infrastructure:**
   ```bash
   # Start InfluxDB and TimescaleDB
   docker-compose up -d influxdb timescaledb
   
   # Start with monitoring (optional)
   docker-compose --profile monitoring up -d
   ```

2. **Run the archiving application:**
   ```bash
   # Build and run the application
   docker-compose --profile app up tsdb-archive-splitter
   ```

### Manual Docker Build

```bash
# Build the image
docker build -t tsdb-archive-splitter .

# Run the container
docker run --rm \
  --network tsdb-archive-splitter_tsdb-network \
  -v $(pwd)/config:/app/config \
  -v $(pwd)/data:/app/data \
  tsdb-archive-splitter \
  python -m src.cli archive --config /app/config/archive.yaml
```

## 📚 Command Line Interface

### Available Commands

```bash
# Initialize configuration
python -m src.cli init-config --config-path config/archive.yaml

# Validate configuration
python -m src.cli validate-config --config config/archive.yaml

# Archive data (with dry-run option)
python -m src.cli archive --config config/archive.yaml [--dry-run]

# Check archiving status
python -m src.cli status --config config/archive.yaml

# Clean up old data (after archiving)
python -m src.cli cleanup --config config/archive.yaml

# Restore data (if supported)
python -m src.cli restore --config config/archive.yaml --measurement temperature
```

### Command Options

```bash
Options:
  --config PATH          Configuration file path
  --log-level LEVEL      Set logging level (DEBUG, INFO, WARN, ERROR)
  --dry-run             Simulate operations without making changes
  --measurements TEXT    Comma-separated list of measurements to process
  --start-date DATE     Start date for data selection (YYYY-MM-DD)
  --end-date DATE       End date for data selection (YYYY-MM-DD)
  --batch-size INTEGER  Override batch size from config
  --workers INTEGER     Number of concurrent workers
  --help                Show help message
```

## 🧪 Testing

### Run Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=src --cov-report=html

# Run specific test categories
pytest -m "unit"                    # Unit tests only
pytest -m "integration"             # Integration tests only
pytest -m "not slow"                # Exclude slow tests
```

### Test Categories

- **Unit tests**: Fast, isolated tests with mocked dependencies
- **Integration tests**: Tests with real database connections
- **Slow tests**: Performance and stress tests

## 📊 Monitoring & Observability

### Logging

The application provides comprehensive logging at multiple levels:

- **DEBUG**: Detailed operation traces
- **INFO**: General operational information
- **WARN**: Warning conditions that don't stop execution
- **ERROR**: Error conditions that may require attention

Logs are written to both console and file (configurable).

### Progress Tracking

Real-time progress information includes:
- Data extraction progress
- Archiving batch progress
- Validation progress
- Overall operation status

### Validation Reports

After each operation, detailed reports include:
- Data integrity checksums
- Record count verification
- Operation timing
- Success/failure rates

## 🔧 Troubleshooting

### Common Issues

1. **Connection timeouts**: Increase `query_timeout` in configuration
2. **Memory issues**: Reduce `batch_size` for large datasets
3. **Slow performance**: Increase `concurrent_workers` (within limits)
4. **Validation failures**: Check data consistency and network stability

### Debug Mode

Enable debug mode for detailed troubleshooting:

```bash
python -m src.cli archive --config config/archive.yaml --log-level DEBUG
```

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

### Development Setup

```bash
# Install development dependencies
pip install -e .[dev,test,docs]

# Install pre-commit hooks
pre-commit install

# Run tests
pytest

# Run type checking
mypy src/

# Format code
black src/ tests/
isort src/ tests/
```

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- [InfluxDB](https://www.influxdata.com/) for time-series data storage
- [TimescaleDB](https://www.timescale.com/) for PostgreSQL-based time-series archiving
- [Pandas](https://pandas.pydata.org/) for data manipulation
- [Click](https://click.palletsprojects.com/) for CLI framework

## 📞 Support

- **Documentation**: [Read the full documentation](docs/)
- **Issues**: [GitHub Issues](https://github.com/yourusername/tsdb-archive-splitter/issues)
- **Discussions**: [GitHub Discussions](https://github.com/yourusername/tsdb-archive-splitter/discussions)

---

**Made with ❤️ for the time-series data community**
