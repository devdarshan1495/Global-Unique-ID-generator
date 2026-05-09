"""
Flask API server for Snowflake ID Generator.

Provides HTTP endpoint for generating unique IDs.
Single generator instance per server; each server instance has unique node_id.
"""

import os
import sys
import logging
from flask import Flask, jsonify

from snowflake_generator import SnowflakeIDGenerator

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Initialize generator with node_id from environment or default
# In production, node_id would be assigned by orchestration platform (Kubernetes, etc)
NODE_ID = int(os.environ.get('NODE_ID', 0))

try:
    id_generator = SnowflakeIDGenerator(node_id=NODE_ID)
    logger.info(f"Initialized Snowflake ID Generator with node_id={NODE_ID}")
except ValueError as e:
    logger.error(f"Failed to initialize generator: {e}")
    sys.exit(1)


@app.route('/generateId', methods=['GET'])
def generate_id():
    """
    Generate a unique Snowflake ID.

    Endpoint: GET /generateId
    Response: JSON object with 64-bit integer ID

    Returns:
        JSON response with structure: {"id": <64-bit integer>}
        Status 200: Success
        Status 500: Generation failure (should not occur in normal operation)

    Example:
        curl http://localhost:5000/generateId
        {"id": 123456789012345}
    """
    try:
        id_value = id_generator.generate_id()
        return jsonify({"id": id_value}), 200
    except Exception as e:
        logger.error(f"ID generation failed: {e}", exc_info=True)
        return jsonify({"error": "Failed to generate ID"}), 500


@app.route('/stats', methods=['GET'])
def get_stats():
    """
    Get generator statistics (monitoring endpoint).

    Provides visibility into generator state for ops/monitoring.

    Returns:
        JSON object with generation statistics
    """
    try:
        stats = id_generator.get_stats()
        return jsonify(stats), 200
    except Exception as e:
        logger.error(f"Failed to retrieve stats: {e}", exc_info=True)
        return jsonify({"error": "Failed to retrieve stats"}), 500


@app.route('/health', methods=['GET'])
def health_check():
    """
    Health check endpoint.

    Returns:
        JSON object indicating service is healthy
    """
    return jsonify({"status": "healthy", "node_id": NODE_ID}), 200


@app.errorhandler(404)
def not_found(error):
    """Handle 404 errors."""
    return jsonify({"error": "Endpoint not found"}), 404


@app.errorhandler(405)
def method_not_allowed(error):
    """Handle 405 errors."""
    return jsonify({"error": "Method not allowed"}), 405


if __name__ == '__main__':
    # Run Flask development server
    # In production, use WSGI server (gunicorn, uWSGI, etc)
    # Enable threaded=True to handle concurrent requests
    port = int(os.environ.get('PORT', 5000))
    logger.info(f"Starting Snowflake ID Generator API on port {port}")
    app.run(host='0.0.0.0', port=port, threaded=True, debug=False)
