"""
Multi-node simulator for Snowflake ID Generator.

Demonstrates distributed ID generation across multiple nodes and verifies:
- Global uniqueness of IDs across all nodes
- Time-based ordering within each node
- System performance under concurrent load
"""

import argparse
import threading
import time
from collections import defaultdict
from snowflake_generator import SnowflakeIDGenerator
from config import TIMESTAMP_SHIFT, NODE_ID_SHIFT, SEQUENCE_BITS, TWITTER_EPOCH


class MultiNodeSimulator:
    """
    Simulates distributed Snowflake ID generation across multiple nodes.

    Spawns N independent generators (each representing a node in production)
    and generates concurrent IDs, verifying:
    1. No duplicate IDs across all nodes
    2. Ordering is preserved per node
    3. System achieves high throughput
    """

    def __init__(self, num_nodes: int, generator_concurrency: int = 10):
        """
        Initialize simulator.

        Args:
            num_nodes: Number of independent ID generators to simulate
            generator_concurrency: Threads per generator for concurrent ID generation
        """
        self.num_nodes = num_nodes
        self.generator_concurrency = generator_concurrency
        self.generators = [
            SnowflakeIDGenerator(node_id=i) for i in range(num_nodes)
        ]

        # Thread-safe collection for all generated IDs
        self.all_ids = []
        self.all_ids_lock = threading.Lock()

        # Per-node IDs for verifying ordering
        self.ids_by_node = defaultdict(list)
        self.ids_by_node_lock = threading.Lock()

    def generate_ids_from_node(self, node_id: int, count: int) -> None:
        """
        Generate IDs from a specific node.

        Args:
            node_id: Which node to generate from
            count: Number of IDs to generate
        """
        ids = []
        generator = self.generators[node_id]

        for _ in range(count):
            id_value = generator.generate_id()
            ids.append((node_id, id_value))

        # Store generated IDs
        with self.all_ids_lock:
            self.all_ids.extend(ids)

        with self.ids_by_node_lock:
            self.ids_by_node[node_id].extend([id_val for _, id_val in ids])

    def simulate(self, ids_per_node: int) -> None:
        """
        Run concurrent ID generation across all nodes.

        Creates multiple threads per node to simulate concurrent requests.

        Args:
            ids_per_node: Total IDs to generate per node
        """
        print(f"\n{'='*70}")
        print(f"Multi-Node Snowflake ID Generator Simulation")
        print(f"{'='*70}")
        print(f"Nodes: {self.num_nodes}")
        print(f"IDs per node: {ids_per_node}")
        print(f"Total IDs: {self.num_nodes * ids_per_node}")
        print(f"Concurrent threads per node: {self.generator_concurrency}")
        print(f"{'='*70}\n")

        start_time = time.time()

        # Create threads for concurrent ID generation
        threads = []
        ids_per_thread = ids_per_node // self.generator_concurrency

        for node_id in range(self.num_nodes):
            for _ in range(self.generator_concurrency):
                thread = threading.Thread(
                    target=self.generate_ids_from_node,
                    args=(node_id, ids_per_thread),
                    daemon=True
                )
                threads.append(thread)
                thread.start()

        # Wait for all threads to complete
        for thread in threads:
            thread.join()

        elapsed_time = time.time() - start_time

        # Verify results
        self._verify_uniqueness()
        self._verify_ordering()
        self._print_stats(elapsed_time, ids_per_node)

    def _verify_uniqueness(self) -> None:
        """
        Verify that all generated IDs are globally unique.

        Checks that no two IDs are identical across all nodes.
        """
        print("Verifying global uniqueness...")

        id_values = [id_val for _, id_val in self.all_ids]
        unique_ids = set(id_values)

        if len(unique_ids) == len(self.all_ids):
            print(f"✓ All {len(self.all_ids)} IDs are globally unique")
        else:
            duplicates = len(self.all_ids) - len(unique_ids)
            print(f"✗ FAILED: Found {duplicates} duplicate IDs")
            # Find and display duplicates for debugging
            seen = set()
            dups = set()
            for id_val in id_values:
                if id_val in seen:
                    dups.add(id_val)
                seen.add(id_val)
            print(f"Duplicate IDs: {dups}")

    def _verify_ordering(self) -> None:
        """
        Verify that IDs within each node are time-ordered.

        For each node, checks that consecutive IDs are strictly increasing.
        """
        print("\nVerifying per-node ordering...")

        all_ordered = True
        for node_id in range(self.num_nodes):
            ids = self.ids_by_node[node_id]
            if not ids:
                continue

            # Check if IDs are strictly increasing
            ordered = all(ids[i] < ids[i + 1] for i in range(len(ids) - 1))

            if ordered:
                print(f"  Node {node_id}: ✓ {len(ids)} IDs are ordered")
            else:
                print(f"  Node {node_id}: ✗ FAILED: IDs out of order")
                all_ordered = False

        if all_ordered:
            print("✓ All nodes maintain time-ordered IDs")

    def _print_stats(self, elapsed_time: float, ids_per_node: int) -> None:
        """
        Print performance statistics.

        Args:
            elapsed_time: Total time taken for simulation
            ids_per_node: IDs generated per node
        """
        total_ids = len(self.all_ids)
        throughput = total_ids / elapsed_time

        print(f"\n{'='*70}")
        print(f"Performance Results")
        print(f"{'='*70}")
        print(f"Total IDs generated: {total_ids:,}")
        print(f"Time elapsed: {elapsed_time:.3f} seconds")
        print(f"Throughput: {throughput:,.0f} IDs/second")
        print(f"Per-node throughput: {throughput / self.num_nodes:,.0f} IDs/second")
        print(f"{'='*70}\n")

        # Print generator statistics
        print("Generator Statistics:")
        for i, gen in enumerate(self.generators):
            stats = gen.get_stats()
            print(f"  Node {i}:")
            print(f"    - IDs generated: {stats['total_ids_generated']:,}")
            print(f"    - Clock drift events: {stats['clock_drift_events']}")
            print(f"    - Sequence overflow events: {stats['sequence_overflow_events']}")

    def decode_id(self, id_value: int) -> dict:
        """
        Decode ID components from a 64-bit integer.

        Useful for debugging to understand ID structure.

        Args:
            id_value: 64-bit ID to decode

        Returns:
            Dictionary with decoded components
        """
        timestamp = id_value >> TIMESTAMP_SHIFT
        node_id = (id_value >> NODE_ID_SHIFT) & ((1 << 10) - 1)
        sequence = id_value & ((1 << SEQUENCE_BITS) - 1)

        return {
            "timestamp": timestamp,
            "node_id": node_id,
            "sequence": sequence,
        }


def main():
    """Run multi-node simulation with command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Snowflake ID Generator - Multi-Node Simulator"
    )
    parser.add_argument(
        "--nodes",
        type=int,
        default=5,
        help="Number of nodes to simulate (default: 5)"
    )
    parser.add_argument(
        "--requests-per-node",
        type=int,
        default=10000,
        help="Number of IDs to generate per node (default: 10000)"
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=10,
        help="Concurrent threads per node (default: 10)"
    )
    parser.add_argument(
        "--decode",
        type=int,
        default=None,
        help="Decode a specific ID (for debugging)"
    )

    args = parser.parse_args()

    # If --decode flag provided, just decode and exit
    if args.decode is not None:
        simulator = MultiNodeSimulator(1)  # Create dummy simulator for decode
        decoded = simulator.decode_id(args.decode)
        print(f"\nDecoding ID: {args.decode}")
        print(f"  Timestamp: {decoded['timestamp']}")
        print(f"  Node ID: {decoded['node_id']}")
        print(f"  Sequence: {decoded['sequence']}")
        print()
        return

    # Run simulation
    simulator = MultiNodeSimulator(
        num_nodes=args.nodes,
        generator_concurrency=args.concurrency
    )
    simulator.simulate(ids_per_node=args.requests_per_node)


if __name__ == '__main__':
    main()
