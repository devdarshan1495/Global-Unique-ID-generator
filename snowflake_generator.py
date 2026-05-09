"""
Core Snowflake ID Generator implementation.

Generates globally unique, time-ordered 64-bit IDs for distributed systems.
Thread-safe with built-in clock drift and sequence overflow handling.
"""

import time
import threading
from typing import Optional
from config import (
    TWITTER_EPOCH,
    TIMESTAMP_BITS,
    NODE_ID_BITS,
    SEQUENCE_BITS,
    TIMESTAMP_SHIFT,
    NODE_ID_SHIFT,
    MAX_NODE_ID,
    MAX_SEQUENCE,
)


class SnowflakeIDGenerator:
    """
    Thread-safe Snowflake ID generator for distributed systems.

    Generates 64-bit unique IDs with the following structure:
    - Bits 63-23: Timestamp (41 bits) - milliseconds since custom epoch
    - Bits 22-12: Node ID (10 bits) - identifies the generating node
    - Bits 11-0:  Sequence (12 bits) - counter for IDs generated in same millisecond

    Design Rationale:
    - Timestamp provides ordering and reduces ID space needed vs Unix epoch
    - Node ID enables distributed uniqueness without central coordination
    - Sequence handles high concurrency (up to 4096 IDs per millisecond per node)
    - Thread-safe via lock protecting timestamp+sequence atomic operations
    """

    def __init__(self, node_id: int, epoch: int = TWITTER_EPOCH):
        """
        Initialize Snowflake ID generator for a specific node.

        Args:
            node_id: Unique identifier for this generator (0-1023)
            epoch: Custom epoch in milliseconds (default: Twitter epoch)

        Raises:
            ValueError: If node_id is outside valid range [0, 1023]
        """
        if not (0 <= node_id <= MAX_NODE_ID):
            raise ValueError(
                f"node_id must be between 0 and {MAX_NODE_ID}, got {node_id}"
            )

        self.node_id = node_id
        self.epoch = epoch

        # State for ID generation
        self.last_timestamp = -1  # Timestamp of last generated ID
        self.sequence = 0  # Sequence counter within current millisecond

        # Lock ensures that timestamp and sequence are updated atomically
        # This prevents race conditions where concurrent threads could:
        # 1. Generate same ID
        # 2. Increment sequence inconsistently
        # 3. Miss sequence overflow
        self._lock = threading.Lock()

        # Statistics (optional, useful for monitoring)
        self.total_ids_generated = 0
        self.clock_drift_events = 0
        self.sequence_overflow_events = 0

    def generate_id(self) -> int:
        """
        Generate next unique ID.

        Thread-safe ID generation with automatic handling of:
        - Per-millisecond sequence increment
        - Clock drift (backward time jumps)
        - Sequence overflow (>4096 IDs in 1ms)

        Returns:
            64-bit unique integer ID

        Raises:
            RuntimeError: If ID generation fails (should not happen in normal operation)
        """
        with self._lock:
            current_timestamp = self._get_timestamp()

            # Handle case where system clock went backward
            if current_timestamp < self.last_timestamp:
                self._handle_clock_drift(current_timestamp)
                current_timestamp = self.last_timestamp

            # If timestamps are equal, increment sequence
            if current_timestamp == self.last_timestamp:
                self.sequence += 1

                # Handle sequence overflow: if sequence exceeds max value
                # for 12 bits (4095), wait for next millisecond
                if self.sequence > MAX_SEQUENCE:
                    self._handle_sequence_overflow()
                    current_timestamp = self._get_timestamp()
                    self.sequence = 0
            else:
                # New millisecond: reset sequence
                self.last_timestamp = current_timestamp
                self.sequence = 0

            # Update state for next call
            self.last_timestamp = current_timestamp
            self.total_ids_generated += 1

            # Construct final ID: (timestamp << 22) | (node_id << 12) | sequence
            id_value = (
                (current_timestamp << TIMESTAMP_SHIFT) |
                (self.node_id << NODE_ID_SHIFT) |
                self.sequence
            )

            return id_value

    def _get_timestamp(self) -> int:
        """
        Get current time in milliseconds since custom epoch.

        Returns:
            Time in milliseconds since self.epoch
        """
        return int(time.time() * 1000) - self.epoch

    def _handle_clock_drift(self, current_timestamp: int) -> None:
        """
        Handle case where system clock goes backward.

        Cause: NTP adjustments, VM resume, hardware clock issues
        Impact: If not handled, same timestamp+sequence could generate duplicate IDs
        Solution: Continue using last known timestamp until clock catches up
        Trade-off: Sacrifices ordering guarantee to preserve uniqueness

        Args:
            current_timestamp: Timestamp that is earlier than last_timestamp
        """
        self.clock_drift_events += 1
        # Continue using previous timestamp; system clock will eventually catch up
        # This is safe because we maintain strict monotonicity within each node

    def _handle_sequence_overflow(self) -> None:
        """
        Handle sequence overflow: too many IDs in 1 millisecond.

        Cause: >4096 IDs requested within same millisecond
        Impact: If not handled, sequence would overflow (lose bits), causing collisions
        Solution: Spin-wait until system clock advances to next millisecond
        Trade-off: Blocks generation until next millisecond (rare in practice)

        Context: At realistic throughput (1M IDs/sec = ~1 ID per microsecond),
        getting 4096 IDs in 1ms (1000 microseconds) would require 4 IDs/microsecond,
        which is unlikely on single CPU. Possible only with extreme concurrency.
        """
        self.sequence_overflow_events += 1

        # Spin-wait until system clock advances
        # This is intentionally blocking to ensure no ID loss or collision
        while self._get_timestamp() <= self.last_timestamp:
            time.sleep(0)  # Yield to other threads, but keep spinning

    def get_stats(self) -> dict:
        """
        Get generation statistics for monitoring.

        Returns:
            Dictionary with stats about this generator instance
        """
        with self._lock:
            return {
                "node_id": self.node_id,
                "total_ids_generated": self.total_ids_generated,
                "clock_drift_events": self.clock_drift_events,
                "sequence_overflow_events": self.sequence_overflow_events,
                "last_timestamp": self.last_timestamp,
                "current_sequence": self.sequence,
            }
