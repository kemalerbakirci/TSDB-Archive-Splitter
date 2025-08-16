"""
Configuration module for TSDB Archive Splitter.
Loads and validates archive settings from YAML or JSON files.
"""

import os
import json
import yaml
from typing import Dict, Any, Optional
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class InfluxDBConfig:
    """InfluxDB connection configuration."""
    host: str = "localhost"
    port: int = 8086
    database: str = ""
    username: str = ""
    password: str = ""
    token: str = ""  # For InfluxDB v2
    org: str = ""    # For InfluxDB v2
    bucket: str = "" # For InfluxDB v2
    version: str = "v1"  # "v1" or "v2"
    query_language: str = "influxql"  # "influxql" or "flux"


@dataclass
class TimescaleDBConfig:
    """TimescaleDB connection configuration."""
    host: str = "localhost"
    port: int = 5432
    database: str = ""
    username: str = ""
    password: str = ""
    table_name: str = "archived_data"


@dataclass
class FileConfig:
    """File output configuration."""
    output_dir: str = "./data/archived"
    format: str = "csv"  # "csv", "parquet", "json"
    compression: str = "gzip"  # "gzip", "snappy", "none"
    include_timestamp: bool = True
    include_metadata: bool = True


@dataclass
class ArchiveConfig:
    """Main archive configuration."""
    cutoff_days: int = 30
    archive_target: str = "file"  # "timescale" or "file"
    batch_size: int = 10000
    influxdb: InfluxDBConfig = field(default_factory=InfluxDBConfig)
    timescaledb: TimescaleDBConfig = field(default_factory=TimescaleDBConfig)
    file: FileConfig = field(default_factory=FileConfig)


class ConfigurationError(Exception):
    """Raised when configuration is invalid."""
    pass


class ConfigLoader:
    """Loads and validates archive configuration from files."""
    
    DEFAULT_CONFIG = {
        "cutoff_days": 30,
        "archive_target": "file",
        "batch_size": 10000,
        "influxdb": {
            "host": "localhost",
            "port": 8086,
            "database": "",
            "username": "",
            "password": "",
            "version": "v1",
            "query_language": "influxql"
        },
        "timescaledb": {
            "host": "localhost",
            "port": 5432,
            "database": "",
            "username": "",
            "password": "",
            "table_name": "archived_data"
        },
        "file": {
            "output_dir": "./data/archived",
            "format": "csv",
            "compression": "gzip",
            "include_timestamp": True,
            "include_metadata": True
        }
    }
    
    REQUIRED_FIELDS = {
        "influxdb.database",
        "influxdb.username", 
        "influxdb.password"
    }
    
    def __init__(self, config_path: Optional[str] = None):
        """Initialize config loader with optional config file path."""
        self.config_path = config_path or self._find_config_file()
        
    def _find_config_file(self) -> Optional[str]:
        """Find config file in common locations."""
        possible_paths = [
            "./config.yml",
            "./config.yaml", 
            "./config.json",
            "./tsdb_config.yml",
            "./tsdb_config.yaml",
            "./tsdb_config.json",
            os.path.expanduser("~/.tsdb_archive/config.yml"),
            "/etc/tsdb_archive/config.yml"
        ]
        
        for path in possible_paths:
            if os.path.exists(path):
                return path
        return None
    
    def load_config(self) -> ArchiveConfig:
        """Load and validate configuration from file or defaults."""
        if self.config_path and os.path.exists(self.config_path):
            config_data = self._load_file(self.config_path)
        else:
            config_data = self.DEFAULT_CONFIG.copy()
            
        # Merge with defaults to ensure all fields exist
        merged_config = self._merge_with_defaults(config_data)
        
        # Validate configuration
        self._validate_config(merged_config)
        
        # Convert to dataclass
        return self._dict_to_config(merged_config)
    
    def _load_file(self, file_path: str) -> Dict[str, Any]:
        """Load configuration from YAML or JSON file."""
        path = Path(file_path)
        
        try:
            with open(path, 'r', encoding='utf-8') as f:
                if path.suffix.lower() in ['.yml', '.yaml']:
                    return yaml.safe_load(f) or {}
                elif path.suffix.lower() == '.json':
                    return json.load(f)
                else:
                    raise ConfigurationError(f"Unsupported config file format: {path.suffix}")
        except (yaml.YAMLError, json.JSONDecodeError) as e:
            raise ConfigurationError(f"Failed to parse config file {file_path}: {e}")
        except IOError as e:
            raise ConfigurationError(f"Failed to read config file {file_path}: {e}")
    
    def _merge_with_defaults(self, config_data: Dict[str, Any]) -> Dict[str, Any]:
        """Merge user config with defaults."""
        merged = self.DEFAULT_CONFIG.copy()
        
        def deep_merge(default: Dict, override: Dict) -> Dict:
            result = default.copy()
            for key, value in override.items():
                if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                    result[key] = deep_merge(result[key], value)
                else:
                    result[key] = value
            return result
        
        return deep_merge(merged, config_data)
    
    def _validate_config(self, config: Dict[str, Any]) -> None:
        """Validate configuration values."""
        errors = []
        
        # Check required fields
        for field_path in self.REQUIRED_FIELDS:
            if not self._get_nested_value(config, field_path):
                errors.append(f"Required field '{field_path}' is missing or empty")
        
        # Validate archive_target
        if config.get("archive_target") not in ["timescale", "file"]:
            errors.append("archive_target must be 'timescale' or 'file'")
        
        # Validate cutoff_days
        if not isinstance(config.get("cutoff_days"), int) or config["cutoff_days"] <= 0:
            errors.append("cutoff_days must be a positive integer")
        
        # Validate batch_size
        if not isinstance(config.get("batch_size"), int) or config["batch_size"] <= 0:
            errors.append("batch_size must be a positive integer")
        
        # Validate file format
        file_config = config.get("file", {})
        if file_config.get("format") not in ["csv", "parquet", "json"]:
            errors.append("file.format must be 'csv', 'parquet', or 'json'")
        
        # Validate InfluxDB version
        influx_config = config.get("influxdb", {})
        if influx_config.get("version") not in ["v1", "v2"]:
            errors.append("influxdb.version must be 'v1' or 'v2'")
        
        # Additional validation for TimescaleDB when target is timescale
        if config.get("archive_target") == "timescale":
            ts_config = config.get("timescaledb", {})
            required_ts_fields = ["database", "username", "password"]
            for field in required_ts_fields:
                if not ts_config.get(field):
                    errors.append(f"timescaledb.{field} is required when archive_target is 'timescale'")
        
        if errors:
            raise ConfigurationError("Configuration validation failed:\n" + "\n".join(f"  - {error}" for error in errors))
    
    def _get_nested_value(self, data: Dict[str, Any], path: str) -> Any:
        """Get nested dictionary value using dot notation."""
        keys = path.split('.')
        current = data
        for key in keys:
            if isinstance(current, dict) and key in current:
                current = current[key]
            else:
                return None
        return current
    
    def _dict_to_config(self, config_dict: Dict[str, Any]) -> ArchiveConfig:
        """Convert dictionary to ArchiveConfig dataclass."""
        influxdb_config = InfluxDBConfig(**config_dict["influxdb"])
        timescaledb_config = TimescaleDBConfig(**config_dict["timescaledb"])
        file_config = FileConfig(**config_dict["file"])
        
        return ArchiveConfig(
            cutoff_days=config_dict["cutoff_days"],
            archive_target=config_dict["archive_target"],
            batch_size=config_dict["batch_size"],
            influxdb=influxdb_config,
            timescaledb=timescaledb_config,
            file=file_config
        )
    
    def save_default_config(self, output_path: str) -> None:
        """Save default configuration to a file."""
        path = Path(output_path)
        
        try:
            with open(path, 'w', encoding='utf-8') as f:
                if path.suffix.lower() in ['.yml', '.yaml']:
                    yaml.dump(self.DEFAULT_CONFIG, f, default_flow_style=False, indent=2)
                elif path.suffix.lower() == '.json':
                    json.dump(self.DEFAULT_CONFIG, f, indent=2)
                else:
                    raise ConfigurationError(f"Unsupported output format: {path.suffix}")
        except IOError as e:
            raise ConfigurationError(f"Failed to write config file {output_path}: {e}")


def load_config(config_path: Optional[str] = None) -> ArchiveConfig:
    """Convenience function to load configuration."""
    loader = ConfigLoader(config_path)
    return loader.load_config()


def create_default_config(output_path: str = "./config.yml") -> None:
    """Create a default configuration file."""
    loader = ConfigLoader()
    loader.save_default_config(output_path)
