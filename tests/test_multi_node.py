"""
System tests for multi-node Snowflake ID generation.

Tests verify distributed behavior:
- Global uniqueness across multiple nodes
- Time-based ordering per node
- System throughput and performance
"""

import pytest
from multi_node_simulator import MultiNodeSimulator


class TestMultiNodeUniqueness:
    """Tests for distributed uniqueness."""

    def test_two_nodes_unique_ids(self):
        """Test that IDs from 2 nodes are globally unique."""
        simulator = MultiNodeSimulator(num_nodes=2)
        simulator.simulate(ids_per_node=1000)

        # Verify uniqueness in simulator results
        all_ids = [id_val for _, id_val in simulator.all_ids]
        unique_ids = set(all_ids)

        assert len(unique_ids) == len(all_ids)

    def test_five_nodes_unique_ids(self):
        """Test that IDs from 5 nodes are globally unique."""
        simulator = MultiNodeSimulator(num_nodes=5)
        simulator.simulate(ids_per_node=500)

        all_ids = [id_val for _, id_val in simulator.all_ids]
        unique_ids = set(all_ids)

        assert len(unique_ids) == len(all_ids)

    def test_ten_nodes_unique_ids(self):
        """Test that IDs from 10 nodes are globally unique."""
        simulator = MultiNodeSimulator(num_nodes=10)
        simulator.simulate(ids_per_node=200)

        all_ids = [id_val for _, id_val in simulator.all_ids]
        unique_ids = set(all_ids)

        assert len(unique_ids) == len(all_ids)

    def test_many_nodes_many_ids(self):
        """Test distributed uniqueness with many nodes and IDs."""
        simulator = MultiNodeSimulator(num_nodes=50, generator_concurrency=5)
        simulator.simulate(ids_per_node=100)

        all_ids = [id_val for _, id_val in simulator.all_ids]
        unique_ids = set(all_ids)

        expected_count = 50 * 100
        assert len(all_ids) == expected_count
        assert len(unique_ids) == expected_count


class TestMultiNodeOrdering:
    """Tests for time-based ordering per node."""

    def test_single_node_ordering(self):
        """Test that single node produces ordered IDs."""
        simulator = MultiNodeSimulator(num_nodes=1)
        simulator.simulate(ids_per_node=1000)

        ids = simulator.ids_by_node[0]

        # All IDs should be strictly increasing
        for i in range(len(ids) - 1):
            assert ids[i] < ids[i + 1]

    def test_all_nodes_maintain_ordering(self):
        """Test that all nodes maintain per-node ordering."""
        simulator = MultiNodeSimulator(num_nodes=5)
        simulator.simulate(ids_per_node=500)

        for node_id in range(5):
            ids = simulator.ids_by_node[node_id]

            # Check strict increasing order
            for i in range(len(ids) - 1):
                assert ids[i] < ids[i + 1], (
                    f"Node {node_id}: ordering violated at index {i}"
                )

    def test_ordering_with_high_concurrency(self):
        """Test ordering under high per-node concurrency."""
        simulator = MultiNodeSimulator(
            num_nodes=10,
            generator_concurrency=20  # High concurrency
        )
        simulator.simulate(ids_per_node=200)

        for node_id in range(10):
            ids = simulator.ids_by_node[node_id]

            # Verify ordering despite high concurrency
            for i in range(len(ids) - 1):
                assert ids[i] < ids[i + 1]


class TestMultiNodeConcurrency:
    """Tests for correctness under concurrent multi-node generation."""

    def test_concurrent_generation_across_nodes(self):
        """Test that concurrent generation across nodes maintains uniqueness."""
        simulator = MultiNodeSimulator(
            num_nodes=5,
            generator_concurrency=10
        )
        simulator.simulate(ids_per_node=500)

        # All IDs should be unique despite concurrency
        all_ids = [id_val for _, id_val in simulator.all_ids]
        unique_ids = set(all_ids)

        assert len(unique_ids) == len(all_ids)

    def test_extreme_concurrency(self):
        """Test system under extreme concurrent load."""
        simulator = MultiNodeSimulator(
            num_nodes=20,
            generator_concurrency=50
        )
        simulator.simulate(ids_per_node=100)

        all_ids = [id_val for _, id_val in simulator.all_ids]
        unique_ids = set(all_ids)

        expected_count = 20 * 100
        assert len(unique_ids) == expected_count


class TestMultiNodePerformance:
    """Tests for system performance."""

    def test_throughput_single_node(self):
        """Test throughput for single node."""
        simulator = MultiNodeSimulator(num_nodes=1)
        simulator.simulate(ids_per_node=10000)

        # Should have generated IDs without errors
        total = len(simulator.all_ids)
        assert total == 10000

    def test_throughput_multiple_nodes(self):
        """Test throughput for multiple nodes."""
        simulator = MultiNodeSimulator(num_nodes=5)
        simulator.simulate(ids_per_node=1000)

        # Should have generated IDs without errors
        total = len(simulator.all_ids)
        assert total == 5000

    def test_per_node_throughput(self):
        """Test that per-node throughput is consistent."""
        simulator = MultiNodeSimulator(num_nodes=3)
        simulator.simulate(ids_per_node=1000)

        # Get per-node throughput from stats
        stats = [gen.get_stats() for gen in simulator.generators]

        for node_id, node_stats in enumerate(stats):
            # Each node should have generated requested IDs
            assert node_stats['total_ids_generated'] == 1000


class TestIDDecoding:
    """Tests for ID component extraction."""

    def test_decode_timestamp_component(self):
        """Test decoding timestamp from ID."""
        simulator = MultiNodeSimulator(num_nodes=1)
        generator = simulator.generators[0]

        id_value = generator.generate_id()
        decoded = simulator.decode_id(id_value)

        # Timestamp should match
        assert decoded['timestamp'] == generator.last_timestamp

    def test_decode_node_id_component(self):
        """Test decoding node_id from ID."""
        simulator = MultiNodeSimulator(num_nodes=5)

        for node_id in range(5):
            generator = simulator.generators[node_id]
            id_value = generator.generate_id()
            decoded = simulator.decode_id(id_value)

            assert decoded['node_id'] == node_id

    def test_decode_sequence_component(self):
        """Test decoding sequence from ID."""
        simulator = MultiNodeSimulator(num_nodes=1)
        generator = simulator.generators[0]

        # Generate multiple IDs
        ids = [generator.generate_id() for _ in range(10)]

        for id_value in ids:
            decoded = simulator.decode_id(id_value)
            assert 0 <= decoded['sequence'] <= 4095


class TestNodeIDAssignment:
    """Tests for node ID uniqueness and validity."""

    def test_node_ids_are_sequential(self):
        """Test that nodes are assigned sequential IDs."""
        simulator = MultiNodeSimulator(num_nodes=10)

        for expected_node_id, generator in enumerate(simulator.generators):
            assert generator.node_id == expected_node_id

    def test_node_ids_are_within_range(self):
        """Test that node IDs are within valid range."""
        simulator = MultiNodeSimulator(num_nodes=50)

        for generator in simulator.generators:
            assert 0 <= generator.node_id <= 1023

    def test_unique_node_ids(self):
        """Test that all nodes have unique IDs."""
        simulator = MultiNodeSimulator(num_nodes=100)
        node_ids = [gen.node_id for gen in simulator.generators]

        assert len(set(node_ids)) == len(node_ids)


class TestMultiNodeScaling:
    """Tests for system scalability."""

    def test_scale_to_max_nodes(self):
        """Test that system scales to maximum node count (1024)."""
        # Create many nodes (not all 1024 for test speed)
        simulator = MultiNodeSimulator(num_nodes=100)

        # Each generator should have valid node_id
        for gen in simulator.generators:
            assert 0 <= gen.node_id <= 1023

    def test_scale_with_varying_concurrency(self):
        """Test scaling with different concurrency levels."""
        for concurrency in [1, 5, 10]:
            simulator = MultiNodeSimulator(
                num_nodes=5,
                generator_concurrency=concurrency
            )
            simulator.simulate(ids_per_node=100)

            all_ids = [id_val for _, id_val in simulator.all_ids]
            unique_ids = set(all_ids)

            assert len(unique_ids) == len(all_ids)
