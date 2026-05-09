# Snowflake ID Generator - Usage Guide

## Table of Contents

1. [Installation](#installation)
2. [Quick Start](#quick-start)
3. [Running the API Server](#running-the-api-server)
4. [API Documentation](#api-documentation)
5. [Integration Examples](#integration-examples)
6. [Advanced Usage](#advanced-usage)
7. [Testing](#testing)
8. [Troubleshooting](#troubleshooting)

---

## Installation

### Prerequisites

- Python 3.9 or later
- pip (Python package manager)

### Step 1: Clone/Navigate to Project

```bash
cd "Global Unique ID Generator (internal project)"
```

### Step 2: Create Virtual Environment (Recommended)

```bash
# macOS/Linux
python3 -m venv venv
source venv/bin/activate

# Windows
python -m venv venv
venv\Scripts\activate
```

### Step 3: Install Dependencies

```bash
pip install -r requirements.txt
```

**What gets installed:**
- Flask 3.0.2 — Web framework
- pytest 7.4.0 — Testing framework
- werkzeug 3.0.1 — WSGI utilities

### Step 4: Verify Installation

```bash
python -c "from src.snowflake_generator import SnowflakeIDGenerator; print('✓ Installation successful')"
```

Expected output:
```
✓ Installation successful
```

---

## Quick Start

### Generating IDs Programmatically

The simplest way to get started:

```python
from src.snowflake_generator import SnowflakeIDGenerator

# Create a generator for node 0
generator = SnowflakeIDGenerator(node_id=0)

# Generate a unique ID
id1 = generator.generate_id()
print(f"Generated ID: {id1}")

# Generate more IDs
id2 = generator.generate_id()
id3 = generator.generate_id()

print(f"ID 1: {id1}")
print(f"ID 2: {id2}")
print(f"ID 3: {id3}")
print(f"All unique: {len({id1, id2, id3}) == 3}")  # True
```

Output:
```
Generated ID: 2779297154706432512
ID 1: 2779297154706432512
ID 2: 2779297154706433024
ID 3: 2779297154706433536
All unique: True
```

---

## Running the API Server

### Single Node Setup

**Terminal 1 — Start the server:**

```bash
NODE_ID=0 python -m src.app
```

Output:
```
 * Running on http://0.0.0.0:5000
 * WARNING: This is a development server. ...
```

**Terminal 2 — Make requests:**

```bash
curl http://localhost:5000/generateId
```

Response:
```json
{"id": 2779297154706432512}
```

### Multiple Nodes Setup

Run each node in a separate terminal with different NODE_ID:

**Terminal 1:**
```bash
NODE_ID=0 python -m src.app
```

**Terminal 2:**
```bash
NODE_ID=1 python -m src.app --port 5001
```

**Terminal 3:**
```bash
NODE_ID=2 python -m src.app --port 5002
```

**Test requests:**
```bash
# From node 0
curl http://localhost:5000/generateId

# From node 1
curl http://localhost:5001/generateId

# From node 2
curl http://localhost:5002/generateId
```

All IDs will be globally unique despite different nodes.

### Configuration

**Environment variables:**

```bash
# Set node ID (required in production, default: 0)
NODE_ID=5 python -m src.app

# Set port (default: 5000)
PORT=8080 python -m src.app

# Enable debug mode (development only)
FLASK_ENV=development python -m src.app

# Both together
NODE_ID=3 PORT=5003 python -m src.app
```

---

## API Documentation

### /generateId Endpoint

**Purpose**: Generate a unique Snowflake ID

**Method**: `GET`

**URL**: `http://host:port/generateId`

**Request Headers**:
```
Content-Type: application/json
```

**Request Body**: None

**Response** (Success):
```
Status: 200 OK
Content-Type: application/json

{
  "id": 2779297154706432512
}
```

**Response** (Failure):
```
Status: 500 Internal Server Error

{
  "error": "Failed to generate ID"
}
```

**Example — Using curl:**

```bash
# Simple GET
curl http://localhost:5000/generateId

# Format output with jq
curl http://localhost:5000/generateId | jq .

# Extract just the ID value
curl -s http://localhost:5000/generateId | jq '.id'

# Multiple requests
for i in {1..5}; do
  curl -s http://localhost:5000/generateId | jq '.id'
done
```

---

### /stats Endpoint

**Purpose**: Get generator statistics (monitoring)

**Method**: `GET`

**URL**: `http://host:port/stats`

**Response**:
```json
{
  "node_id": 0,
  "total_ids_generated": 1000000,
  "clock_drift_events": 0,
  "sequence_overflow_events": 0,
  "last_timestamp": 1693456789,
  "current_sequence": 42
}
```

**Field Descriptions**:
- `node_id`: This generator's unique identifier
- `total_ids_generated`: Count of IDs generated since startup
- `clock_drift_events`: Times system clock went backward
- `sequence_overflow_events`: Times sequence was exhausted in 1ms
- `last_timestamp`: Timestamp of most recent ID
- `current_sequence`: Current sequence counter

**Example**:

```bash
curl http://localhost:5000/stats | jq .
```

---

### /health Endpoint

**Purpose**: Health check (for load balancers, orchestration)

**Method**: `GET`

**URL**: `http://host:port/health`

**Response**:
```json
{
  "status": "healthy",
  "node_id": 0
}
```

**Example**:

```bash
curl http://localhost:5000/health

# Check health in a loop (monitoring)
while true; do
  curl -s http://localhost:5000/health | jq .
  sleep 5
done
```

---

## Integration Examples

### Python HTTP Client

**Using requests library:**

```python
import requests

# Generate a single ID
response = requests.get('http://localhost:5000/generateId')
id_value = response.json()['id']
print(f"Generated ID: {id_value}")

# Generate multiple IDs
ids = []
for _ in range(100):
    response = requests.get('http://localhost:5000/generateId')
    ids.append(response.json()['id'])

print(f"Generated {len(ids)} IDs")
print(f"All unique: {len(set(ids)) == len(ids)}")

# Check stats
response = requests.get('http://localhost:5000/stats')
stats = response.json()
print(f"Total generated: {stats['total_ids_generated']}")
```

**Using standard urllib:**

```python
from urllib import request
import json

# Generate ID
url = 'http://localhost:5000/generateId'
with request.urlopen(url) as response:
    data = json.loads(response.read())
    print(f"Generated ID: {data['id']}")
```

---

### JavaScript/Node.js Client

**Using fetch:**

```javascript
// Generate a single ID
const response = await fetch('http://localhost:5000/generateId');
const data = await response.json();
console.log(`Generated ID: ${data.id}`);

// Generate multiple IDs
const ids = [];
for (let i = 0; i < 100; i++) {
    const response = await fetch('http://localhost:5000/generateId');
    const data = await response.json();
    ids.push(data.id);
}

console.log(`Generated ${ids.length} IDs`);
console.log(`All unique: ${new Set(ids).size === ids.length}`);

// Check stats
const statsResponse = await fetch('http://localhost:5000/stats');
const stats = await statsResponse.json();
console.log(`Total generated: ${stats.total_ids_generated}`);
```

**Using axios:**

```javascript
const axios = require('axios');

// Generate ID
const { data } = await axios.get('http://localhost:5000/generateId');
console.log(`Generated ID: ${data.id}`);

// With error handling
try {
    const { data } = await axios.get('http://localhost:5000/generateId');
    console.log(`Success: ${data.id}`);
} catch (error) {
    console.error(`Failed: ${error.response.status}`);
}
```

---

### Go Client

```go
package main

import (
    "encoding/json"
    "fmt"
    "io/ioutil"
    "net/http"
)

type IDResponse struct {
    ID int64 `json:"id"`
}

func main() {
    // Generate ID
    resp, _ := http.Get("http://localhost:5000/generateId")
    defer resp.Body.Close()
    
    body, _ := ioutil.ReadAll(resp.Body)
    var result IDResponse
    json.Unmarshal(body, &result)
    
    fmt.Printf("Generated ID: %d\n", result.ID)
}
```

---

## Advanced Usage

### Using Locally (Without API)

For in-process ID generation (no network overhead):

```python
from src.snowflake_generator import SnowflakeIDGenerator

# Create generator
generator = SnowflakeIDGenerator(node_id=0)

# Generate IDs in tight loop (benchmarking)
import time

start = time.time()
count = 1_000_000
for _ in range(count):
    _ = generator.generate_id()
elapsed = time.time() - start

throughput = count / elapsed
print(f"{throughput:,.0f} IDs/second")
print(f"Latency: {(elapsed/count)*1e6:.2f} microseconds/ID")
```

Expected output:
```
1,234,567 IDs/second
Latency: 0.81 microseconds/ID
```

### Multi-Node Simulation

Simulate distributed generation without deploying:

```bash
python -m src.multi_node_simulator --nodes 10 --requests-per-node 5000
```

Output:
```
======================================================================
Multi-Node Snowflake ID Generator Simulation
======================================================================
Nodes: 10
IDs per node: 5000
...
✓ All 50,000 IDs are globally unique
✓ All nodes maintain time-ordered IDs
Throughput: 1,234,567 IDs/second
======================================================================
```

### Extracting ID Components

Decode ID to see its structure:

```python
from src.config import TIMESTAMP_SHIFT, NODE_ID_SHIFT, SEQUENCE_BITS

def decode_id(id_value):
    timestamp = id_value >> TIMESTAMP_SHIFT
    node_id = (id_value >> NODE_ID_SHIFT) & ((1 << 10) - 1)
    sequence = id_value & ((1 << SEQUENCE_BITS) - 1)
    return {
        'timestamp': timestamp,
        'node_id': node_id,
        'sequence': sequence
    }

# Example
id_value = 2779297154706432512
decoded = decode_id(id_value)
print(f"Timestamp: {decoded['timestamp']}")  # ms since Nov 4, 2010
print(f"Node ID: {decoded['node_id']}")      # 0-1023
print(f"Sequence: {decoded['sequence']}")    # 0-4095
```

### Performance Testing

**Generate IDs with measurement:**

```python
import time
from src.snowflake_generator import SnowflakeIDGenerator

gen = SnowflakeIDGenerator(node_id=0)

# Warm up
for _ in range(1000):
    gen.generate_id()

# Measure
start = time.perf_counter()
for _ in range(100_000):
    gen.generate_id()
elapsed = time.perf_counter() - start

print(f"100k IDs in {elapsed:.3f}s")
print(f"Throughput: {100_000/elapsed:,.0f} IDs/sec")
```

---

## Testing

### Run All Tests

```bash
pytest tests/ -v
```

Output (all 61 tests passing):
```
tests/test_api.py::TestGenerateIdEndpoint::test_generate_id_returns_200 PASSED
tests/test_generator.py::TestSnowflakeIDGeneratorBasics::test_initialization_valid_node_id PASSED
...
============================== 61 passed in 0.76s ==============================
```

### Run Specific Test Category

```bash
# Unit tests only
pytest tests/test_generator.py -v

# Integration tests only
pytest tests/test_api.py -v

# Multi-node system tests
pytest tests/test_multi_node.py -v
```

### Run With Coverage Report

```bash
pytest --cov=src --cov-report=html
# Opens coverage report in htmlcov/index.html
```

### Manual Testing

```bash
# Start server
NODE_ID=0 python -m src.app

# In another terminal
# Generate IDs
for i in {1..10}; do
  echo "Request $i:"
  curl -s http://localhost:5000/generateId | jq .
done

# Check stats
curl -s http://localhost:5000/stats | jq .

# Health check
curl -s http://localhost:5000/health | jq .
```

---

## Troubleshooting

### Issue: "ModuleNotFoundError: No module named 'Flask'"

**Solution**: Install dependencies
```bash
pip install -r requirements.txt
```

### Issue: "Address already in use" (Port 5000)

**Solution**: Use different port
```bash
PORT=5001 python -m src.app
```

Or kill process using port:
```bash
# macOS/Linux
lsof -ti:5000 | xargs kill -9

# Windows
netstat -ano | findstr :5000
taskkill /PID <PID> /F
```

### Issue: "ValueError: node_id must be between 0 and 1023"

**Cause**: NODE_ID environment variable set to invalid value

**Solution**: Set valid node_id (0-1023)
```bash
NODE_ID=0 python -m src.app      # Valid
NODE_ID=1023 python -m src.app   # Valid
NODE_ID=2000 python -m src.app   # Invalid - will fail
```

### Issue: Generated IDs not increasing

**Note**: IDs are always increasing *within a single node*. Multiple nodes may generate IDs in different order due to concurrency.

**Verify per-node ordering:**
```python
from src.snowflake_generator import SnowflakeIDGenerator

gen = SnowflakeIDGenerator(node_id=0)
ids = [gen.generate_id() for _ in range(10)]
assert ids == sorted(ids), "IDs should be strictly increasing"
print("✓ IDs are in order")
```

### Issue: "Cannot import from src module"

**Solution**: Ensure you're in project root directory
```bash
cd "Global Unique ID Generator (internal project)"
python -c "from src import SnowflakeIDGenerator; print('✓')"
```

### Performance Slower Than Expected

**Check for:**
1. Python interpreter (use `python3`, not `python2`)
2. System resources (CPU/memory)
3. Running other heavy processes

**Benchmark baseline:**
```bash
python -m src.multi_node_simulator --nodes 5 --requests-per-node 10000
# Should achieve ~1M IDs/sec across all nodes
```

---

## Examples Summary

| Task | Command |
|------|---------|
| Install | `pip install -r requirements.txt` |
| Start server | `NODE_ID=0 python -m src.app` |
| Generate ID | `curl http://localhost:5000/generateId` |
| Run tests | `pytest tests/ -v` |
| Simulate multi-node | `python -m src.multi_node_simulator` |
| Check stats | `curl http://localhost:5000/stats` |
| Test programmatically | `python tests/test_generator.py` |

---

## Next Steps

- Read **DESIGN.md** for detailed system architecture
- Read **ARCHITECTURE.md** for deployment patterns
- Read **FLOW.md** for workflow documentation
- Read **ERROR_HANDLING.md** for edge case handling
