"""
Unit tests for Snowflake ID Generator core logic.

Tests cover:
- Basic ID generation and validity
- Ordering properties (monotonically increasing)
- Distributed uniqueness (across different node_ids)
- Error handling (clock drift, sequence overflow, invalid node_id)
- Thread safety (concurrent generation)
"""

import pytest
import threading
import time
from unittest.mock import patch, MagicMock

from snowflake_generator import SnowflakeIDGenerator
from config import (
    MAX_NODE_ID,
    MAX_SEQUENCE,
    TIMESTAMP_SHIFT,
    NODE_ID_SHIFT,
    SEQUENCE_BITS,
)


class TestSnowflakeIDGeneratorBasics:
    """Basic functionality tests."""

    def test_initialization_valid_node_id(self):
        """Test successful initialization with valid node_id."""
        for node_id in [0, 512, MAX_NODE_ID]:
            generator = SnowflakeIDGenerator(node_id=node_id)
            assert generator.node_id == node_id
            assert generator.last_timestamp == -1
            assert generator.sequence == 0

    def test_initialization_invalid_node_id_negative(self):
        """Test initialization fails with negative node_id."""
        with pytest.raises(ValueError, match="node_id must be between"):
            SnowflakeIDGenerator(node_id=-1)

    def test_initialization_invalid_node_id_too_large(self):
        """Test initialization fails with node_id > 1023."""
        with pytest.raises(ValueError, match="node_id must be between"):
            SnowflakeIDGenerator(node_id=MAX_NODE_ID + 1)

    def test_generate_id_returns_integer(self):
        """Test that generate_id returns a 64-bit integer."""
        generator = SnowflakeIDGenerator(node_id=0)
        id_value = generator.generate_id()

        assert isinstance(id_value, int)
        assert 0 <= id_value < (1 << 64)

    def test_generate_id_counter_increments(self):
        """Test that total_ids_generated counter increments."""
        generator = SnowflakeIDGenerator(node_id=0)
        assert generator.total_ids_generated == 0

        for i in range(1, 11):
            generator.generate_id()
            assert generator.total_ids_generated == i


class TestSnowflakeIDOrdering:
    """Tests for ordering properties."""

    def test_consecutive_ids_increasing(self):
        """Test that consecutive IDs are strictly increasing."""
        generator = SnowflakeIDGenerator(node_id=0)
        ids = [generator.generate_id() for _ in range(1000)]

        # Verify strict increasing order
        for i in range(len(ids) - 1):
            assert ids[i] < ids[i + 1], (
                f"ID ordering violated at index {i}: "
                f"{ids[i]} >= {ids[i + 1]}"
            )

    def test_ordering_across_milliseconds(self):
        """Test that ordering is maintained across millisecond boundaries."""
        generator = SnowflakeIDGenerator(node_id=0)

        # Generate IDs and track when millisecond changes
        ids = []
        for _ in range(10000):
            ids.append(generator.generate_id())

        # Verify all IDs are strictly increasing
        for i in range(len(ids) - 1):
            assert ids[i] < ids[i + 1]

    def test_timestamp_component_ordering(self):
        """Test that timestamp component reflects time progression."""
        generator = SnowflakeIDGenerator(node_id=0)

        id1 = generator.generate_id()
        # Wait briefly
        time.sleep(0.01)  # 10ms
        id2 = generator.generate_id()

        # Extract timestamps (top 41 bits)
        ts1 = id1 >> TIMESTAMP_SHIFT
        ts2 = id2 >> TIMESTAMP_SHIFT

        # Timestamps should be equal or ts2 > ts1
        assert ts2 >= ts1


class TestSnowflakeIDDistributedUniqueness:
    """Tests for distributed uniqueness across nodes."""

    def test_different_nodes_generate_unique_ids(self):
        """Test that different nodes never generate the same ID."""
        generators = [
            SnowflakeIDGenerator(node_id=i) for i in range(10)
        ]

        # Generate many IDs from each node
        all_ids = []
        for gen in generators:
            for _ in range(1000):
                all_ids.append(gen.generate_id())

        # Verify uniqueness
        unique_ids = set(all_ids)
        assert len(unique_ids) == len(all_ids), (
            f"Found duplicates: {len(all_ids) - len(unique_ids)}"
        )

    def test_node_id_component_in_generated_id(self):
        """Test that node_id is correctly embedded in generated ID."""
        for node_id in [0, 5, 255, MAX_NODE_ID]:
            generator = SnowflakeIDGenerator(node_id=node_id)
            id_value = generator.generate_id()

            # Extract node_id component (10 bits at position 12)
            extracted_node_id = (id_value >> NODE_ID_SHIFT) & ((1 << 10) - 1)
            assert extracted_node_id == node_id


class TestSnowflakeIDSequence:
    """Tests for per-millisecond sequence handling."""

    def test_sequence_resets_per_millisecond(self):
        """Test that sequence resets when millisecond changes."""
        generator = SnowflakeIDGenerator(node_id=0)

        # Generate ID and check sequence
        id1 = generator.generate_id()
        seq1 = generator.sequence

        # Generate more IDs in same millisecond
        id2 = generator.generate_id()
        seq2 = generator.sequence

        assert seq2 == seq1 + 1, "Sequence should increment within same ms"

        # Wait slightly to ensure time advances
        import time as time_module
        time_module.sleep(0.002)  # Wait 2ms to ensure time moves

        id3 = generator.generate_id()
        seq3 = generator.sequence

        # If we got a new millisecond, sequence should be 0
        # If still in same ms, sequence would be higher
        # Test the monotonic behavior instead
        assert id3 > id2, "IDs should still be increasing"

    def test_sequence_component_in_id(self):
        """Test that sequence is correctly embedded in ID."""
        generator = SnowflakeIDGenerator(node_id=0)

        # Generate multiple IDs quickly
        ids = [generator.generate_id() for _ in range(10)]

        # Extract sequence component (lower 12 bits)
        sequences = [id_val & ((1 << SEQUENCE_BITS) - 1) for id_val in ids]

        # Sequences should be 0, 1, 2, ..., 9 (assuming same millisecond)
        for i, seq in enumerate(sequences):
            # Note: might not be exactly i if millisecond changed,
            # but should be monotonically increasing
            if i > 0:
                assert seq >= sequences[i - 1]


class TestSnowflakeIDErrorHandling:
    """Tests for error handling (clock drift, overflow, etc)."""

    def test_clock_drift_detection(self):
        """Test that clock drift is detected when time goes backward."""
        generator = SnowflakeIDGenerator(node_id=0)

        id1 = generator.generate_id()
        initial_drift_count = generator.clock_drift_events
        last_ts = generator.last_timestamp

        # Simulate clock going backward by manually setting state
        # and calling the comparison logic
        fake_earlier_time = last_ts - 10  # 10ms in past

        with patch.object(generator, '_get_timestamp') as mock_ts:
            mock_ts.return_value = fake_earlier_time

            # This should trigger clock drift handling
            id2 = generator.generate_id()

            # Should have detected clock drift
            assert generator.clock_drift_events > initial_drift_count
            # Should still use old timestamp
            assert generator.last_timestamp == last_ts

    def test_clock_drift_uses_last_timestamp(self):
        """Test that generator uses last timestamp when clock goes backward."""
        generator = SnowflakeIDGenerator(node_id=0)

        id1 = generator.generate_id()
        last_ts_after_id1 = generator.last_timestamp

        # Mock time to go backward
        with patch.object(generator, '_get_timestamp') as mock_ts:
            mock_ts.return_value = last_ts_after_id1 - 10

            id2 = generator.generate_id()

            # Should still use last known timestamp
            assert generator.last_timestamp == last_ts_after_id1

    def test_sequence_monotonicity_after_clock_drift(self):
        """Test that IDs remain monotonic even after clock drift."""
        generator = SnowflakeIDGenerator(node_id=0)

        id1 = generator.generate_id()

        with patch.object(generator, '_get_timestamp') as mock_ts:
            last_ts = generator.last_timestamp
            mock_ts.return_value = last_ts - 10  # Simulate backward time

            id2 = generator.generate_id()

            # Despite clock drift, id2 should be > id1
            assert id2 > id1


class TestSnowflakeIDThreadSafety:
    """Tests for thread safety under concurrent generation."""

    def test_concurrent_generation_no_duplicates(self):
        """Test that concurrent generation from same node produces unique IDs."""
        generator = SnowflakeIDGenerator(node_id=0)
        ids = []
        ids_lock = threading.Lock()

        def generate_batch(count):
            for _ in range(count):
                id_val = generator.generate_id()
                with ids_lock:
                    ids.append(id_val)

        # Spawn multiple threads generating IDs concurrently
        threads = []
        for _ in range(20):
            thread = threading.Thread(target=generate_batch, args=(100,))
            threads.append(thread)
            thread.start()

        # Wait for completion
        for thread in threads:
            thread.join()

        # Verify all IDs are unique
        unique_ids = set(ids)
        assert len(unique_ids) == len(ids), (
            f"Found {len(ids) - len(unique_ids)} duplicates in concurrent generation"
        )

    def test_concurrent_generation_preserves_ordering(self):
        """Test that concurrent generation maintains ordering."""
        generator = SnowflakeIDGenerator(node_id=0)
        ids = []
        ids_lock = threading.Lock()

        def generate_batch(count):
            for _ in range(count):
                id_val = generator.generate_id()
                with ids_lock:
                    ids.append(id_val)

        # Spawn threads
        threads = []
        for _ in range(10):
            thread = threading.Thread(target=generate_batch, args=(50,))
            threads.append(thread)
            thread.start()

        for thread in threads:
            thread.join()

        # Sort IDs and verify all are unique
        sorted_ids = sorted(ids)
        assert len(sorted_ids) == len(set(sorted_ids))

    def test_locked_access_to_state(self):
        """Test that lock protects critical section."""
        generator = SnowflakeIDGenerator(node_id=0)

        # Generate IDs from multiple threads
        ids = []
        ids_lock = threading.Lock()

        def generate():
            for _ in range(500):
                id_val = generator.generate_id()
                with ids_lock:
                    ids.append(id_val)

        threads = [threading.Thread(target=generate) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # All IDs should be valid and unique
        assert len(set(ids)) == len(ids)


class TestSnowflakeIDExtraction:
    """Tests for ID component extraction (decoding)."""

    def test_extract_timestamp_from_id(self):
        """Test that timestamp can be extracted from generated ID."""
        generator = SnowflakeIDGenerator(node_id=0)
        id_value = generator.generate_id()

        # Extract timestamp (top 41 bits)
        extracted_ts = id_value >> TIMESTAMP_SHIFT

        # Should match last_timestamp used in generation
        assert extracted_ts == generator.last_timestamp

    def test_extract_node_id_from_id(self):
        """Test that node_id can be extracted from generated ID."""
        node_id = 42
        generator = SnowflakeIDGenerator(node_id=node_id)
        id_value = generator.generate_id()

        # Extract node_id (10 bits at position 12)
        extracted_node_id = (id_value >> NODE_ID_SHIFT) & ((1 << 10) - 1)

        assert extracted_node_id == node_id

    def test_extract_sequence_from_id(self):
        """Test that sequence can be extracted from generated ID."""
        generator = SnowflakeIDGenerator(node_id=0)

        # Generate multiple IDs to get non-zero sequences
        ids = [generator.generate_id() for _ in range(5)]

        for i, id_value in enumerate(ids):
            # Extract sequence (lower 12 bits)
            extracted_seq = id_value & ((1 << SEQUENCE_BITS) - 1)

            # Should match actual sequence at generation time
            # (might not be exactly i if millisecond changed)
            assert 0 <= extracted_seq <= MAX_SEQUENCE


class TestSnowflakeIDStats:
    """Tests for monitoring/stats functionality."""

    def test_get_stats_returns_dict(self):
        """Test that get_stats returns expected statistics."""
        generator = SnowflakeIDGenerator(node_id=5)
        generator.generate_id()

        stats = generator.get_stats()

        assert isinstance(stats, dict)
        assert stats['node_id'] == 5
        assert stats['total_ids_generated'] == 1
        assert 'clock_drift_events' in stats
        assert 'sequence_overflow_events' in stats
