"""
Background worker for Phase-3 cache operations
Features:
- Periodic snapshot creation
- Scheduled reconciliation
- Retention cleanup
- Metrics collection
- Health monitoring
"""

import asyncio
import time
import logging
from datetime import datetime, timezone
from typing import List, Dict, Any
import signal
import sys
from concurrent.futures import ThreadPoolExecutor

from .cache_service import get_cache_service, CacheService
from .database import SessionLocal
from .models import IndoorReading

logger = logging.getLogger(__name__)


class CacheWorker:
    """Background worker for cache maintenance tasks"""
    
    def __init__(self, cache_service: CacheService = None):
        self.cache_service = cache_service or get_cache_service()
        self.running = False
        self.tasks = []
        self.executor = ThreadPoolExecutor(max_workers=4)
        self.metrics_interval = 60  # seconds
        self.reconciliation_interval = 300  # 5 minutes
        self.snapshot_interval = 3600  # 1 hour
        self.cleanup_interval = 86400  # 24 hours
        
    async def start(self):
        """Start all background tasks"""
        self.running = True
        
        # Setup signal handlers
        self._setup_signal_handlers()
        
        # Start tasks
        self.tasks = [
            asyncio.create_task(self._metrics_collector()),
            asyncio.create_task(self._reconciliation_worker()),
            asyncio.create_task(self._snapshot_worker()),
            asyncio.create_task(self._cleanup_worker()),
            asyncio.create_task(self._health_monitor()),
        ]
        
        logger.info("Cache worker started with 5 background tasks")
        
        # Wait for all tasks
        try:
            await asyncio.gather(*self.tasks)
        except asyncio.CancelledError:
            logger.info("Cache worker tasks cancelled")
        finally:
            await self.stop()
    
    async def stop(self):
        """Stop all background tasks"""
        self.running = False
        
        # Cancel all tasks
        for task in self.tasks:
            task.cancel()
        
        # Wait for tasks to complete
        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)
        
        # Shutdown executor
        self.executor.shutdown(wait=True)
        
        logger.info("Cache worker stopped")
    
    def _setup_signal_handlers(self):
        """Setup signal handlers for graceful shutdown"""
        def signal_handler(signum, frame):
            logger.info(f"Received signal {signum}, shutting down...")
            asyncio.create_task(self.stop())
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    
    async def _metrics_collector(self):
        """Collect and log cache metrics periodically"""
        logger.info("Metrics collector started")
        
        while self.running:
            try:
                metrics = self.cache_service.get_metrics()
                
                # Log important metrics
                logger.info(
                    f"Cache metrics: "
                    f"snapshots={metrics['snapshots_created']}, "
                    f"dual_writes={metrics['dual_writes']}, "
                    f"hits={metrics['cache_hits']}, "
                    f"misses={metrics['cache_misses']}, "
                    f"errors={metrics['errors']}"
                )
                
                # Here you would typically send metrics to Grafana/Prometheus
                # For now, we'll just log them
                
                await asyncio.sleep(self.metrics_interval)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in metrics collector: {e}")
                await asyncio.sleep(self.metrics_interval)
    
    async def _reconciliation_worker(self):
        """Run reconciliation for all zones periodically"""
        logger.info("Reconciliation worker started")
        
        while self.running:
            try:
                # Get all unique zones from database
                db = SessionLocal()
                try:
                    zones = db.query(IndoorReading.zone_id).distinct().all()
                    zone_ids = [zone[0] for zone in zones]
                    
                    logger.info(f"Starting reconciliation for {len(zone_ids)} zones")
                    
                    # Reconcile each zone
                    for zone_id in zone_ids:
                        try:
                            report = await self.cache_service.reconcile_zone(zone_id)
                            
                            if report["fixed_entries"] > 0:
                                logger.info(
                                    f"Reconciled zone {zone_id}: "
                                    f"fixed {report['fixed_entries']} entries, "
                                    f"{len(report['mismatches'])} mismatches"
                                )
                            
                        except Exception as e:
                            logger.error(f"Error reconciling zone {zone_id}: {e}")
                    
                finally:
                    db.close()
                
                logger.info(f"Reconciliation cycle completed for {len(zone_ids)} zones")
                await asyncio.sleep(self.reconciliation_interval)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in reconciliation worker: {e}")
                await asyncio.sleep(self.reconciliation_interval)
    
    async def _snapshot_worker(self):
        """Create snapshots for all zones periodically"""
        logger.info("Snapshot worker started")
        
        while self.running:
            try:
                # Get all unique zones from database
                db = SessionLocal()
                try:
                    zones = db.query(IndoorReading.zone_id).distinct().all()
                    zone_ids = [zone[0] for zone in zones]
                    
                    logger.info(f"Creating snapshots for {len(zone_ids)} zones")
                    
                    # Create snapshot for each zone
                    for zone_id in zone_ids:
                        try:
                            snapshot = await self.cache_service.create_zone_snapshot(zone_id, db_session=db)
                            logger.info(f"Created snapshot v{snapshot.snapshot_version} for zone {zone_id}")
                            
                            # Small delay between zones to avoid overwhelming the system
                            await asyncio.sleep(0.5)
                            
                        except Exception as e:
                            logger.error(f"Error creating snapshot for zone {zone_id}: {e}")
                    
                finally:
                    db.close()
                
                logger.info(f"Snapshot cycle completed for {len(zone_ids)} zones")
                await asyncio.sleep(self.snapshot_interval)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in snapshot worker: {e}")
                await asyncio.sleep(self.snapshot_interval)
    
    async def _cleanup_worker(self):
        """Clean up old snapshots and cache entries"""
        logger.info("Cleanup worker started")
        
        while self.running:
            try:
                logger.info("Starting cleanup of old snapshots")
                
                # Clean up snapshots older than 48 hours
                report = await self.cache_service.cleanup_old_snapshots(older_than_hours=48)
                
                if report["deleted_snapshots"] > 0:
                    logger.info(
                        f"Cleanup completed: "
                        f"deleted {report['deleted_snapshots']} snapshots, "
                        f"freed {report['deleted_data']} bytes"
                    )
                
                # Also clean up old reading cache entries (older than 2 hours)
                # This would require additional method in cache_service
                
                await asyncio.sleep(self.cleanup_interval)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in cleanup worker: {e}")
                await asyncio.sleep(self.cleanup_interval)
    
    async def _health_monitor(self):
        """Monitor health of cache service and dependencies"""
        logger.info("Health monitor started")
        
        while self.running:
            try:
                health_status = {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "cache_service": "healthy",
                    "redis": "unknown",
                    "database": "unknown",
                    "worker_tasks": len(self.tasks)
                }
                
                # Check Redis connection
                try:
                    self.cache_service.redis_client.ping()
                    health_status["redis"] = "healthy"
                except Exception as e:
                    health_status["redis"] = f"unhealthy: {str(e)}"
                
                # Check database connection
                try:
                    db = SessionLocal()
                    db.execute("SELECT 1")
                    db.close()
                    health_status["database"] = "healthy"
                except Exception as e:
                    health_status["database"] = f"unhealthy: {str(e)}"
                
                # Log health status
                if health_status["redis"] != "healthy" or health_status["database"] != "healthy":
                    logger.warning(f"Health check issues: {health_status}")
                else:
                    logger.debug(f"Health check OK: {health_status}")
                
                await asyncio.sleep(30)  # Check every 30 seconds
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in health monitor: {e}")
                await asyncio.sleep(30)


async def run_worker():
    """Main entry point to run the cache worker"""
    worker = CacheWorker()
    
    try:
        await worker.start()
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt, shutting down...")
    except Exception as e:
        logger.error(f"Worker error: {e}")
        raise
    finally:
        await worker.stop()


if __name__ == "__main__":
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Run the worker
    asyncio.run(run_worker())