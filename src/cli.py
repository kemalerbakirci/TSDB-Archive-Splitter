"""
Command-line interface for TSDB Archive Splitter.
Provides commands for archiving, restoring, and configuration management.
"""

import sys
import click
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional

from .config import load_config, create_default_config, ConfigurationError
from .extractor import InfluxDBExtractor
from .archiver_timescale import TimescaleDBArchiver
from .archiver_file import FileArchiver
from .retention_manager import RetentionManager
from .validator import DataValidator
from .utils import setup_logging, get_logger, format_duration, ProgressTracker


@click.group()
@click.option('--config', '-c', default=None, help='Path to configuration file')
@click.option('--log-level', default='INFO', type=click.Choice(['DEBUG', 'INFO', 'WARNING', 'ERROR']))
@click.option('--log-file', default=None, help='Path to log file')
@click.pass_context
def cli(ctx, config, log_level, log_file):
    """TSDB Archive Splitter - Automatically archive old time-series data."""
    # Setup logging
    setup_logging(log_level, log_file)
    
    # Store configuration path in context
    ctx.ensure_object(dict)
    ctx.obj['config_path'] = config
    ctx.obj['logger'] = get_logger(__name__)


@cli.command()
@click.option('--measurements', '-m', multiple=True, help='Specific measurements to archive')
@click.option('--dry-run', is_flag=True, help='Show what would be archived without actually doing it')
@click.option('--force', is_flag=True, help='Skip confirmation prompts')
@click.pass_context
def archive(ctx, measurements, dry_run, force):
    """Extract old data from InfluxDB and archive it."""
    logger = ctx.obj['logger']
    start_time = datetime.utcnow()
    
    try:
        # Load configuration
        config = load_config(ctx.obj['config_path'])
        logger.info(f"Starting archive operation with {config.archive_target} target")
        
        if dry_run:
            logger.info("DRY RUN MODE - No data will be modified")
        
        # Initialize components
        extractor = InfluxDBExtractor(config)
        validator = DataValidator(config)
        
        if config.archive_target == "timescale":
            archiver = TimescaleDBArchiver(config)
        else:
            archiver = FileArchiver(config)
        
        try:
            # Count data to be archived
            measurements_list = list(measurements) if measurements else None
            data_counts = extractor.count_old_data(measurements_list)
            total_points = sum(data_counts.values())
            
            if total_points == 0:
                logger.info("No old data found to archive")
                return
            
            logger.info(f"Found {total_points} total points to archive across {len(data_counts)} measurements")
            
            # Show what will be archived
            for measurement, count in data_counts.items():
                if count > 0:
                    logger.info(f"  {measurement}: {count:,} points")
            
            # Confirmation prompt
            if not force and not dry_run:
                click.confirm(f"Proceed with archiving {total_points:,} data points?", abort=True)
            
            if dry_run:
                logger.info("Dry run complete - no data was modified")
                return
            
            # Perform extraction and archiving
            progress = ProgressTracker(total_points, "Archiving data")
            total_extracted = 0
            total_archived = 0
            archive_stats_list = []
            
            for batch in extractor.extract_old_data(measurements_list):
                if batch.empty:
                    continue
                
                measurement_name = batch.get('_measurement', ['unknown']).iloc[0] if '_measurement' in batch.columns else 'unknown'
                
                # Archive the batch
                if config.archive_target == "timescale":
                    archive_stats = archiver.archive_data(batch)
                else:
                    archive_stats = archiver.archive_data(batch, measurement_name)
                
                archive_stats_list.append(archive_stats)
                
                # Validate archiving
                validation_result = validator.validate_archive_integrity(
                    batch, archive_stats, measurement_name
                )
                
                if validation_result["overall_status"] == "failed":
                    logger.error(f"Validation failed for {measurement_name}")
                    if not force:
                        click.confirm("Continue despite validation failure?", abort=True)
                
                batch_size = len(batch)
                total_extracted += batch_size
                total_archived += archive_stats.get("rows_inserted", archive_stats.get("rows_written", 0))
                
                progress.update(batch_size)
            
            progress.finish()
            
            # Generate summary
            elapsed_time = datetime.utcnow() - start_time
            logger.info(f"Archive operation completed in {format_duration(elapsed_time.total_seconds())}")
            logger.info(f"Extracted: {total_extracted:,} rows, Archived: {total_archived:,} rows")
            
            # Generate validation report
            validation_report = validator.generate_validation_report()
            if validation_report["summary"]["failed_validations"] > 0:
                logger.warning(f"Validation issues found: {validation_report['summary']['failed_validations']} failures")
            
            # Ask about retention management
            if not dry_run and total_archived > 0:
                if force or click.confirm("Delete archived data from InfluxDB?"):
                    retention_manager = RetentionManager(config)
                    try:
                        # Combine archive stats for confirmation
                        combined_stats = {
                            "rows_inserted": total_archived,
                            "success_rate": (total_archived / total_extracted) * 100 if total_extracted > 0 else 0
                        }
                        
                        deletion_stats = retention_manager.delete_old_data(
                            measurements_list, 
                            archive_confirmed=retention_manager.confirm_archive_integrity(combined_stats)
                        )
                        
                        logger.info(f"Deleted {deletion_stats['total_deleted']:,} old data points from InfluxDB")
                        
                    finally:
                        retention_manager.close()
        
        finally:
            extractor.close()
            if hasattr(archiver, 'close'):
                archiver.close()
    
    except ConfigurationError as e:
        logger.error(f"Configuration error: {e}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Archive operation failed: {e}")
        sys.exit(1)


@cli.command()
@click.argument('file_path', type=click.Path(exists=True))
@click.option('--target-measurement', help='Target measurement name in InfluxDB')
@click.option('--dry-run', is_flag=True, help='Show what would be restored without actually doing it')
@click.pass_context
def restore(ctx, file_path, target_measurement, dry_run):
    """Restore archived data from file back to InfluxDB."""
    logger = ctx.obj['logger']
    
    try:
        config = load_config(ctx.obj['config_path'])
        logger.info(f"Starting restore operation from {file_path}")
        
        if dry_run:
            logger.info("DRY RUN MODE - No data will be modified")
        
        # TODO: Implement restore functionality
        # This would involve:
        # 1. Reading the archived file (CSV, Parquet, or JSON)
        # 2. Converting it back to InfluxDB format
        # 3. Writing it back to InfluxDB
        
        logger.warning("Restore functionality not yet implemented")
        
    except Exception as e:
        logger.error(f"Restore operation failed: {e}")
        sys.exit(1)


@cli.command()
@click.option('--output', '-o', default='./config.yml', help='Output file path')
@click.pass_context
def init_config(ctx, output):
    """Create a default configuration file."""
    logger = ctx.obj['logger']
    
    try:
        output_path = Path(output)
        if output_path.exists():
            click.confirm(f"File {output} already exists. Overwrite?", abort=True)
        
        create_default_config(output)
        logger.info(f"Created default configuration file: {output}")
        click.echo(f"Configuration file created: {output}")
        click.echo("Please edit the file to add your database credentials and settings.")
        
    except Exception as e:
        logger.error(f"Failed to create configuration file: {e}")
        sys.exit(1)


@cli.command()
@click.pass_context
def validate_config(ctx):
    """Validate the current configuration."""
    logger = ctx.obj['logger']
    
    try:
        config = load_config(ctx.obj['config_path'])
        logger.info("Configuration validation successful")
        
        # Display configuration summary
        click.echo("Configuration Summary:")
        click.echo(f"  Archive Target: {config.archive_target}")
        click.echo(f"  Cutoff Days: {config.cutoff_days}")
        click.echo(f"  Batch Size: {config.batch_size}")
        click.echo(f"  InfluxDB Host: {config.influxdb.host}:{config.influxdb.port}")
        click.echo(f"  InfluxDB Version: {config.influxdb.version}")
        
        if config.archive_target == "timescale":
            click.echo(f"  TimescaleDB Host: {config.timescaledb.host}:{config.timescaledb.port}")
            click.echo(f"  TimescaleDB Table: {config.timescaledb.table_name}")
        else:
            click.echo(f"  Output Directory: {config.file.output_dir}")
            click.echo(f"  File Format: {config.file.format}")
            click.echo(f"  Compression: {config.file.compression}")
        
        click.echo("✓ Configuration is valid")
        
    except ConfigurationError as e:
        logger.error(f"Configuration validation failed: {e}")
        click.echo(f"✗ Configuration error: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        logger.error(f"Configuration validation failed: {e}")
        click.echo(f"✗ Validation failed: {e}", err=True)
        sys.exit(1)


@cli.command()
@click.pass_context
def status(ctx):
    """Show current system status and statistics."""
    logger = ctx.obj['logger']
    
    try:
        config = load_config(ctx.obj['config_path'])
        
        # Test InfluxDB connection
        extractor = InfluxDBExtractor(config)
        try:
            measurements = extractor._get_v1_measurements() if config.influxdb.version == "v1" else extractor._get_v2_measurements()
            data_counts = extractor.count_old_data()
            total_old_points = sum(data_counts.values())
            
            click.echo("System Status:")
            click.echo(f"  InfluxDB Connection: ✓ Connected")
            click.echo(f"  Total Measurements: {len(measurements)}")
            click.echo(f"  Old Data Points: {total_old_points:,}")
            
        finally:
            extractor.close()
        
        # Test archive target
        if config.archive_target == "timescale":
            try:
                archiver = TimescaleDBArchiver(config)
                stats = archiver.get_archive_stats()
                click.echo(f"  TimescaleDB Connection: ✓ Connected")
                click.echo(f"  Archived Rows: {stats.get('total_rows', 0):,}")
                archiver.close()
            except Exception as e:
                click.echo(f"  TimescaleDB Connection: ✗ Failed ({e})")
        else:
            file_archiver = FileArchiver(config)
            archived_files = file_archiver.list_archived_files()
            total_size = sum(f["size_bytes"] for f in archived_files)
            click.echo(f"  Archive Directory: ✓ Accessible")
            click.echo(f"  Archived Files: {len(archived_files)}")
            click.echo(f"  Total Archive Size: {total_size:,} bytes")
        
    except Exception as e:
        logger.error(f"Status check failed: {e}")
        click.echo(f"✗ Status check failed: {e}", err=True)
        sys.exit(1)


@cli.command()
@click.option('--measurements', '-m', multiple=True, help='Specific measurements to clean')
@click.option('--days', default=30, help='Delete data older than N days from archive')
@click.option('--dry-run', is_flag=True, help='Show what would be cleaned without actually doing it')
@click.pass_context
def cleanup(ctx, measurements, days, dry_run):
    """Clean up old archived files."""
    logger = ctx.obj['logger']
    
    try:
        config = load_config(ctx.obj['config_path'])
        
        if config.archive_target != "file":
            logger.error("Cleanup is only supported for file archives")
            sys.exit(1)
        
        logger.info(f"Starting cleanup of files older than {days} days")
        
        if dry_run:
            logger.info("DRY RUN MODE - No files will be deleted")
        
        file_archiver = FileArchiver(config)
        
        if dry_run:
            # Just list what would be deleted
            archived_files = file_archiver.list_archived_files()
            cutoff_date = datetime.utcnow() - timedelta(days=days)
            
            old_files = [f for f in archived_files if f["modified"] < cutoff_date]
            total_size = sum(f["size_bytes"] for f in old_files)
            
            click.echo(f"Would delete {len(old_files)} files ({total_size:,} bytes)")
            for file_info in old_files[:10]:  # Show first 10
                click.echo(f"  {file_info['name']} ({file_info['size_bytes']:,} bytes)")
            if len(old_files) > 10:
                click.echo(f"  ... and {len(old_files) - 10} more files")
        else:
            cleanup_stats = file_archiver.cleanup_old_files(days)
            logger.info(f"Cleanup completed: {cleanup_stats}")
            click.echo(f"Deleted {cleanup_stats['deleted_files']} files ({cleanup_stats['deleted_bytes']:,} bytes)")
            if cleanup_stats['errors'] > 0:
                click.echo(f"Encountered {cleanup_stats['errors']} errors")
        
    except Exception as e:
        logger.error(f"Cleanup failed: {e}")
        sys.exit(1)


if __name__ == '__main__':
    cli()
