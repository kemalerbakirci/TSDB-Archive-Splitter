# TSDB Archive Splitter 🗄️

[![Python Version](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://python.org)
[![Tests](https://img.shields.io/badge/tests-119%20passed-brightgreen.svg)](./tests/)
[![Coverage](https://img.shields.io/badge/coverage-62%25-yellow.svg)](./htmlcov/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Code Style](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)

A robust, production-ready tool for automatically archiving old time-series data from InfluxDB to multiple storage backends, helping you manage database storage costs while maintaining data accessibility.

## 🌟 Key Features

- **🔄 Automated Data Archiving**: Extract old data from InfluxDB and archive to files or TimescaleDB
- **📊 Multiple Storage Backends**: Support for CSV, Parquet, JSON files, and TimescaleDB
- **🛡️ Data Integrity Validation**: Built-in checksums and validation to ensure data consistency
- **⚙️ Flexible Configuration**: YAML-based configuration with comprehensive validation
- **🔍 Comprehensive Logging**: Detailed logging with multiple levels and file output
- **🧪 Dry-Run Mode**: Test operations safely without modifying data
- **📈 Progress Monitoring**: Real-time progress tracking and statistics
- **🔧 CLI Interface**: User-friendly command-line interface for all operations

## 🚀 Quick Start

### Installation

```bash
# Clone the repository
git clone https://github.com/kemalerbakirci/tsdb-archive-splitter.git
cd tsdb-archive-splitter

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### Basic Usage

```bash
# Create default configuration
python -m src.cli init-config

# Edit config.yml with your database credentials

# Validate configuration
python -m src.cli validate-config

# Check system status
python -m src.cli status

# Archive old data (dry-run first)
python -m src.cli archive --dry-run

# Actually archive data
python -m src.cli archive
```

## 📋 Prerequisites

- **Python 3.8+**
- **InfluxDB** v1.x or v2.x
- **TimescaleDB** (optional, for TimescaleDB archiving)
- **Required Python packages** (see requirements.txt)

## 🏗️ Architecture

```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│   InfluxDB      │───▶│  TSDB Archive    │───▶│  Archive        │
│   (Source)      │    │  Splitter        │    │  Storage        │
└─────────────────┘    └──────────────────┘    └─────────────────┘
                              │                         │
                              ▼                         ▼
                       ┌──────────────┐         ┌─────────────┐
                       │  Validation  │         │ • Files     │
                       │  & Integrity │         │ • TimescaleDB│
                       └──────────────┘         └─────────────┘
```

### Core Components

- **Extractor**: Connects to InfluxDB and extracts old data
- **Archiver**: Processes and stores data in target format
- **Validator**: Ensures data integrity throughout the process
- **Retention Manager**: Manages data lifecycle and cleanup
- **CLI Interface**: Provides user-friendly command-line access

## ⚙️ Configuration

The tool uses YAML configuration files. Example:

```yaml
# Archive target: 'file' or 'timescale'
archive_target: file
cutoff_days: 30
batch_size: 10000

# InfluxDB source configuration
influxdb:
  host: localhost
  port: 8086
  database: mydb
  username: user
  password: pass
  version: v1  # or v2

# File archiving options
file:
  output_dir: ./data/archived
  format: csv  # csv, parquet, json
  compression: gzip
  include_metadata: true

# TimescaleDB archiving options (optional)
timescaledb:
  host: localhost
  port: 5432
  database: archive_db
  username: ts_user
  password: ts_pass
  table_name: archived_data
```

## 🛠️ Available Commands

| Command | Description | Example |
|---------|-------------|---------|
| `init-config` | Create default configuration | `python -m src.cli init-config` |
| `validate-config` | Validate current configuration | `python -m src.cli validate-config` |
| `status` | Check system connectivity | `python -m src.cli status` |
| `archive` | Archive old data | `python -m src.cli archive --dry-run` |
| `cleanup` | Clean old archive files | `python -m src.cli cleanup --days 90` |
| `restore` | Restore data from archive | `python -m src.cli restore file.csv` |

## 📊 Supported Data Formats

### Input Sources
- ✅ **InfluxDB v1.x** (InfluxQL)
- ✅ **InfluxDB v2.x** (Flux queries)

### Output Formats
- ✅ **CSV** with optional gzip compression
- ✅ **Parquet** for efficient columnar storage
- ✅ **JSON** for flexible data exchange
- ✅ **TimescaleDB** for continued time-series operations

## 🧪 Testing

The project includes comprehensive test coverage:

```bash
# Run all tests
python -m pytest tests/ -v

# Run with coverage report
python -m pytest tests/ --cov=src --cov-report=html

# Run specific test modules
python -m pytest tests/test_validator.py -v
```

**Test Statistics**:
- ✅ 119 total tests
- ✅ 100% pass rate
- ✅ 62% overall code coverage
- ✅ 84-90% coverage on core modules

## 🔒 Security Considerations

- **Credential Management**: Store sensitive credentials in environment variables
- **Network Security**: Use encrypted connections when possible
- **Access Control**: Implement proper database user permissions
- **Data Validation**: Built-in integrity checks prevent data corruption

## 📈 Performance

- **Batch Processing**: Configurable batch sizes for optimal memory usage
- **Parallel Operations**: Concurrent processing where applicable
- **Memory Efficient**: Streaming data processing for large datasets
- **Progress Tracking**: Real-time monitoring of long-running operations

## 🤝 Contributing

We welcome contributions! Please see our [Contributing Guide](CONTRIBUTING.md) for details.

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🔗 Related Projects

- [InfluxDB](https://www.influxdata.com/) - Time series database
- [TimescaleDB](https://www.timescale.com/) - PostgreSQL extension for time-series
- [Apache Parquet](https://parquet.apache.org/) - Columnar storage format

## 📚 Documentation

- [📖 Usage Guide](docs/usage.md) - Detailed usage instructions
- [🏗️ Architecture](docs/architecture.md) - System design and components
- [🔌 API Reference](docs/api.md) - Developer API documentation
- [❓ FAQ](docs/FAQ.md) - Frequently asked questions

## 💬 Support

- **Issues**: [GitHub Issues](https://github.com/yourusername/tsdb-archive-splitter/issues)
- **Discussions**: [GitHub Discussions](https://github.com/yourusername/tsdb-archive-splitter/discussions)
- **Documentation**: [Project Wiki](https://github.com/yourusername/tsdb-archive-splitter/wiki)

---

**Made with ❤️ for the time-series data community**
