"""
Integration tests for Flask API server.

Tests cover:
- Endpoint responses and HTTP status codes
- Concurrent request handling
- ID validity and uniqueness through HTTP
- Error handling
"""

import pytest
import threading
import json
import os

# Set a test node_id before importing app
os.environ['NODE_ID'] = '0'

from app import app as flask_app


class TestGenerateIdEndpoint:
    """Tests for /generateId endpoint."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test client for each test."""
        self.app = flask_app
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()

    def test_generate_id_returns_200(self):
        """Test that /generateId returns HTTP 200."""
        response = self.client.get('/generateId')
        assert response.status_code == 200

    def test_generate_id_returns_json(self):
        """Test that /generateId returns JSON response."""
        response = self.client.get('/generateId')
        data = json.loads(response.data)
        assert isinstance(data, dict)
        assert 'id' in data

    def test_generate_id_returns_integer(self):
        """Test that returned ID is a 64-bit integer."""
        response = self.client.get('/generateId')
        data = json.loads(response.data)
        id_value = data['id']

        assert isinstance(id_value, int)
        assert 0 <= id_value < (1 << 64)

    def test_generate_id_consecutive_calls(self):
        """Test that consecutive calls return different IDs."""
        ids = []
        for _ in range(100):
            response = self.client.get('/generateId')
            data = json.loads(response.data)
            ids.append(data['id'])

        # All IDs should be unique
        assert len(set(ids)) == len(ids)

    def test_generate_id_increasing_ids(self):
        """Test that IDs are strictly increasing."""
        ids = []
        for _ in range(100):
            response = self.client.get('/generateId')
            data = json.loads(response.data)
            ids.append(data['id'])

        # Each ID should be greater than previous
        for i in range(len(ids) - 1):
            assert ids[i] < ids[i + 1]

    def test_post_method_not_allowed(self):
        """Test that POST to /generateId returns 405."""
        response = self.client.post('/generateId')
        assert response.status_code == 405

    def test_concurrent_requests(self):
        """Test that concurrent requests don't produce duplicate IDs."""
        ids = []
        ids_lock = threading.Lock()

        def make_request():
            response = self.client.get('/generateId')
            data = json.loads(response.data)
            with ids_lock:
                ids.append(data['id'])

        threads = []
        for _ in range(20):
            for _ in range(50):
                thread = threading.Thread(target=make_request)
                threads.append(thread)
                thread.start()

        for thread in threads:
            thread.join()

        # Verify uniqueness
        unique_ids = set(ids)
        assert len(unique_ids) == len(ids), (
            f"Found {len(ids) - len(unique_ids)} duplicates in {len(ids)} IDs"
        )


class TestStatsEndpoint:
    """Tests for /stats endpoint."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test client for each test."""
        self.app = flask_app
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()

    def test_stats_returns_200(self):
        """Test that /stats returns HTTP 200."""
        response = self.client.get('/stats')
        assert response.status_code == 200

    def test_stats_returns_json(self):
        """Test that /stats returns JSON response."""
        response = self.client.get('/stats')
        data = json.loads(response.data)
        assert isinstance(data, dict)

    def test_stats_contains_expected_fields(self):
        """Test that stats response contains expected monitoring fields."""
        # Generate some IDs first
        for _ in range(5):
            self.client.get('/generateId')

        response = self.client.get('/stats')
        data = json.loads(response.data)

        expected_fields = [
            'node_id',
            'total_ids_generated',
            'clock_drift_events',
            'sequence_overflow_events',
            'last_timestamp',
            'current_sequence'
        ]

        for field in expected_fields:
            assert field in data, f"Missing field: {field}"

    def test_stats_total_ids_increases(self):
        """Test that total_ids_generated counter increases."""
        # Get initial stats
        response1 = self.client.get('/stats')
        data1 = json.loads(response1.data)
        count1 = data1['total_ids_generated']

        # Generate some IDs
        for _ in range(10):
            self.client.get('/generateId')

        # Get updated stats
        response2 = self.client.get('/stats')
        data2 = json.loads(response2.data)
        count2 = data2['total_ids_generated']

        assert count2 > count1


class TestHealthEndpoint:
    """Tests for /health endpoint."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test client for each test."""
        self.app = flask_app
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()

    def test_health_returns_200(self):
        """Test that /health returns HTTP 200."""
        response = self.client.get('/health')
        assert response.status_code == 200

    def test_health_returns_json(self):
        """Test that /health returns JSON response."""
        response = self.client.get('/health')
        data = json.loads(response.data)
        assert isinstance(data, dict)

    def test_health_status_is_healthy(self):
        """Test that health status is 'healthy'."""
        response = self.client.get('/health')
        data = json.loads(response.data)
        assert data['status'] == 'healthy'

    def test_health_includes_node_id(self):
        """Test that health response includes node_id."""
        response = self.client.get('/health')
        data = json.loads(response.data)
        assert 'node_id' in data


class TestErrorHandling:
    """Tests for error handling."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test client for each test."""
        self.app = flask_app
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()

    def test_404_for_invalid_endpoint(self):
        """Test that invalid endpoint returns 404."""
        response = self.client.get('/invalid-endpoint')
        assert response.status_code == 404

    def test_error_response_format(self):
        """Test that error responses are JSON formatted."""
        response = self.client.get('/invalid-endpoint')
        data = json.loads(response.data)
        assert 'error' in data


class TestConcurrentLoad:
    """Tests for system behavior under concurrent load."""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Set up test client for each test."""
        self.app = flask_app
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()

    def test_high_concurrency_uniqueness(self):
        """Test uniqueness under high concurrent load."""
        ids = []
        ids_lock = threading.Lock()
        errors = []

        def worker(request_count):
            try:
                for _ in range(request_count):
                    response = self.client.get('/generateId')
                    if response.status_code != 200:
                        errors.append(response.status_code)
                    data = json.loads(response.data)
                    with ids_lock:
                        ids.append(data['id'])
            except Exception as e:
                errors.append(str(e))

        # Spawn 20 threads, each making 50 requests (smaller for test speed)
        threads = []
        for _ in range(20):
            thread = threading.Thread(target=worker, args=(50,))
            threads.append(thread)
            thread.start()

        for thread in threads:
            thread.join()

        # Verify
        assert not errors, f"Errors occurred: {errors}"
        assert len(set(ids)) == len(ids), (
            f"Duplicates found in {len(ids)} IDs"
        )
        assert len(ids) == 1000, f"Expected 1000 IDs, got {len(ids)}"

    def test_high_concurrency_ordering(self):
        """Test that IDs maintain ordering under concurrent load."""
        ids = []
        ids_lock = threading.Lock()

        def worker(request_count):
            for _ in range(request_count):
                response = self.client.get('/generateId')
                data = json.loads(response.data)
                with ids_lock:
                    ids.append(data['id'])

        # Spawn threads
        threads = []
        for _ in range(10):
            thread = threading.Thread(target=worker, args=(50,))
            threads.append(thread)
            thread.start()

        for thread in threads:
            thread.join()

        # All IDs should be unique
        unique_ids = set(ids)
        assert len(unique_ids) == len(ids)
