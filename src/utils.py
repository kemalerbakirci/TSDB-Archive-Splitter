"""
Utility functions for TSDB Archive Splitter.
Provides common helper functions for logging, date handling, retries, etc.
"""

import logging
import sys
import time
import functools
from datetime import datetime, timedelta, timezone
from typing import Optional, Callable, Any, Dict
from pathlib import Path


def get_logger(name: str, level: str = "INFO", log_file: Optional[str] = None) -> logging.Logger:
    """
    Set up and return a logger with consistent formatting.
    
    Args:
        name: Logger name (typically __name__)
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Optional file path to write logs to
        
    Returns:
        Configured logger instance
    """
    logger = logging.getLogger(name)
    
    # Avoid duplicate handlers
    if logger.handlers:
        return logger
    
    logger.setLevel(getattr(logging, level.upper()))
    
    # Create formatter
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    # File handler (optional)
    if log_file:
        # Ensure log directory exists
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        
        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    
    return logger


def setup_logging(log_level: str = "INFO", log_file: Optional[str] = None) -> None:
    """
    Set up logging for the entire application.
    
    Args:
        log_level: Global logging level
        log_file: Optional file to write logs to
    """
    # Ensure log directory exists if log_file is provided
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Configure root logger
    logging.basicConfig(
        level=getattr(logging, log_level.upper()),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
        handlers=[
            logging.StreamHandler(sys.stdout),
            *([] if not log_file else [logging.FileHandler(log_file)])
        ]
    )


def days_ago_to_datetime(days: int) -> datetime:
    """
    Convert number of days ago to UTC datetime.
    
    Args:
        days: Number of days in the past
        
    Returns:
        UTC datetime object
    """
    return datetime.now(timezone.utc) - timedelta(days=days)


def days_ago_to_rfc3339(days: int) -> str:
    """
    Convert number of days ago to RFC3339 formatted string.
    
    Args:
        days: Number of days in the past
        
    Returns:
        RFC3339 formatted timestamp string
    """
    dt = days_ago_to_datetime(days)
    return dt.strftime('%Y-%m-%dT%H:%M:%S.%fZ')


def datetime_to_rfc3339(dt: datetime) -> str:
    """
    Convert datetime to RFC3339 formatted string.
    
    Args:
        dt: Datetime object (will be converted to UTC if timezone-naive)
        
    Returns:
        RFC3339 formatted timestamp string
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    elif dt.tzinfo != timezone.utc:
        dt = dt.astimezone(timezone.utc)
    
    return dt.strftime('%Y-%m-%dT%H:%M:%S.%fZ')


def rfc3339_to_datetime(rfc3339_str: str) -> datetime:
    """
    Convert RFC3339 formatted string to datetime.
    
    Args:
        rfc3339_str: RFC3339 formatted timestamp string
        
    Returns:
        UTC datetime object
    """
    # Handle different RFC3339 formats
    formats = [
        '%Y-%m-%dT%H:%M:%S.%fZ',
        '%Y-%m-%dT%H:%M:%SZ',
        '%Y-%m-%dT%H:%M:%S.%f%z',
        '%Y-%m-%dT%H:%M:%S%z'
    ]
    
    for fmt in formats:
        try:
            dt = datetime.strptime(rfc3339_str, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except ValueError:
            continue
    
    raise ValueError(f"Unable to parse RFC3339 timestamp: {rfc3339_str}")


def retry_on_failure(max_retries: int = 3, delay: float = 1.0, backoff: float = 2.0, 
                    exceptions: tuple = (Exception,)) -> Callable:
    """
    Decorator that retries a function call on failure.
    
    Args:
        max_retries: Maximum number of retry attempts
        delay: Initial delay between retries in seconds
        backoff: Multiplier for delay after each failed attempt
        exceptions: Tuple of exception types to catch and retry on
        
    Returns:
        Decorated function
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            last_exception = None
            current_delay = delay
            
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    
                    if attempt == max_retries:
                        # Last attempt failed, re-raise the exception
                        break
                    
                    logger = logging.getLogger(func.__module__)
                    logger.warning(
                        f"Attempt {attempt + 1}/{max_retries + 1} failed for {func.__name__}: {e}. "
                        f"Retrying in {current_delay:.1f}s..."
                    )
                    
                    time.sleep(current_delay)
                    current_delay *= backoff
            
            # If we get here, all retries failed
            logger = logging.getLogger(func.__module__)
            logger.error(f"All {max_retries + 1} attempts failed for {func.__name__}")
            raise last_exception
        
        return wrapper
    return decorator


class ConnectionPool:
    """
    Simple connection pool for database connections.
    """
    
    def __init__(self, connection_factory: Callable, max_connections: int = 5):
        """
        Initialize connection pool.
        
        Args:
            connection_factory: Function that creates new connections
            max_connections: Maximum number of connections to pool
        """
        self.connection_factory = connection_factory
        self.max_connections = max_connections
        self.connections = []
        self.in_use = set()
        self.logger = get_logger(__name__)
    
    def get_connection(self):
        """Get a connection from the pool."""
        # Try to reuse an existing connection
        for conn in self.connections:
            if conn not in self.in_use:
                self.in_use.add(conn)
                return conn
        
        # Create new connection if pool isn't full
        if len(self.connections) < self.max_connections:
            conn = self.connection_factory()
            self.connections.append(conn)
            self.in_use.add(conn)
            self.logger.debug(f"Created new connection. Pool size: {len(self.connections)}")
            return conn
        
        # Pool is full, wait for a connection to be released
        raise RuntimeError("Connection pool is full. Please release connections before requesting new ones.")
    
    def release_connection(self, connection):
        """Return a connection to the pool."""
        if connection in self.in_use:
            self.in_use.remove(connection)
            self.logger.debug(f"Released connection. Available: {len(self.connections) - len(self.in_use)}")
    
    def close_all(self):
        """Close all connections in the pool."""
        for conn in self.connections:
            try:
                if hasattr(conn, 'close'):
                    conn.close()
            except Exception as e:
                self.logger.error(f"Error closing connection: {e}")
        
        self.connections.clear()
        self.in_use.clear()
        self.logger.info("Closed all connections in pool")


def ensure_directory_exists(path: str) -> Path:
    """
    Ensure that a directory exists, creating it if necessary.
    
    Args:
        path: Directory path to create
        
    Returns:
        Path object for the created directory
    """
    directory = Path(path)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def format_bytes(bytes_count: int) -> str:
    """
    Format byte count as human-readable string.
    
    Args:
        bytes_count: Number of bytes
        
    Returns:
        Formatted string (e.g., "1.5 MB")
    """
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if bytes_count < 1024.0:
            return f"{bytes_count:.1f} {unit}"
        bytes_count /= 1024.0
    return f"{bytes_count:.1f} PB"


def format_duration(seconds: float) -> str:
    """
    Format duration in seconds as human-readable string.
    
    Args:
        seconds: Duration in seconds
        
    Returns:
        Formatted string (e.g., "2h 30m 15s")
    """
    if seconds < 60:
        return f"{seconds:.1f}s"
    
    minutes = int(seconds // 60)
    seconds = seconds % 60
    
    if minutes < 60:
        return f"{minutes}m {seconds:.0f}s"
    
    hours = minutes // 60
    minutes = minutes % 60
    
    if hours < 24:
        return f"{hours}h {minutes}m"
    
    days = hours // 24
    hours = hours % 24
    
    return f"{days}d {hours}h"


def validate_file_format(file_format: str) -> bool:
    """
    Validate if file format is supported.
    
    Args:
        file_format: File format to validate
        
    Returns:
        True if format is supported
    """
    supported_formats = ['csv', 'parquet', 'json']
    return file_format.lower() in supported_formats


def generate_filename(base_name: str, timestamp: datetime, extension: str, 
                     metadata: Optional[Dict[str, Any]] = None) -> str:
    """
    Generate a filename with timestamp and optional metadata.
    
    Args:
        base_name: Base filename
        timestamp: Timestamp to include
        extension: File extension (without dot)
        metadata: Optional metadata to include in filename
        
    Returns:
        Generated filename
    """
    timestamp_str = timestamp.strftime('%Y%m%d_%H%M%S')
    filename = f"{base_name}_{timestamp_str}"
    
    if metadata:
        # Add relevant metadata to filename
        for key, value in metadata.items():
            if key in ['measurement', 'sensor', 'location'] and value:
                filename += f"_{key}_{value}"
    
    return f"{filename}.{extension}"


class ProgressTracker:
    """Simple progress tracker for long-running operations."""
    
    def __init__(self, total: int, description: str = "Processing"):
        """
        Initialize progress tracker.
        
        Args:
            total: Total number of items to process
            description: Description of the operation
        """
        self.total = total
        self.current = 0
        self.description = description
        self.start_time = time.time()
        self.logger = get_logger(__name__)
    
    def update(self, increment: int = 1) -> None:
        """Update progress by specified increment."""
        self.current += increment
        if self.current % 1000 == 0 or self.current == self.total:
            self._log_progress()
    
    def _log_progress(self) -> None:
        """Log current progress."""
        elapsed = time.time() - self.start_time
        percentage = (self.current / self.total) * 100 if self.total > 0 else 0
        
        if self.current > 0 and elapsed > 0:
            rate = self.current / elapsed
            eta = (self.total - self.current) / rate if rate > 0 else 0
            self.logger.info(
                f"{self.description}: {self.current}/{self.total} ({percentage:.1f}%) "
                f"- {rate:.1f} items/s - ETA: {format_duration(eta)}"
            )
        else:
            self.logger.info(f"{self.description}: {self.current}/{self.total} ({percentage:.1f}%)")
    
    def finish(self) -> None:
        """Mark progress as finished and log final stats."""
        elapsed = time.time() - self.start_time
        rate = self.current / elapsed if elapsed > 0 else 0
        self.logger.info(
            f"{self.description} completed: {self.current} items in {format_duration(elapsed)} "
            f"(avg {rate:.1f} items/s)"
        )
