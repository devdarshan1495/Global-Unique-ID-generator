# Snowflake ID Generator - Process Flow

## Request Flow Diagram

### Client → Server Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                         CLIENT REQUEST                          │
│  GET https://id-generator.service/generateId                    │
└────────────────────────────┬────────────────────────────────────┘
                             │
                             ▼
        ┌────────────────────────────────────────┐
        │       LOAD BALANCER / ROUTING           │
        │  (Selects healthy ID generator node)   │
        └────────────────┬───────────────────────┘
                         │
        ┌────────────────▼───────────────────────┐
        │    FLASK API SERVER (app.py)           │
        │  ┌──────────────────────────────────┐  │
        │  │ @app.route('/generateId')        │  │
        │  │ def generate_id():               │  │
        │  └──────────────────────────────────┘  │
        │                │                        │
        │                ▼                        │
        │  ┌──────────────────────────────────┐  │
        │  │ SnowflakeIDGenerator (src/)      │  │
        │  │ - Acquire lock                   │  │
        │  │ - Get current timestamp          │  │
        │  │ - Handle clock drift (if needed) │  │
        │  │ - Manage sequence counter        │  │
        │  │ - Construct 64-bit ID            │  │
        │  │ - Release lock                   │  │
        │  └──────────────────────────────────┘  │
        │                │                        │
        │                ▼                        │
        │  ┌──────────────────────────────────┐  │
        │  │ Return JSON Response             │  │
        │  │ {"id": <64-bit integer>}         │  │
        │  └──────────────────────────────────┘  │
        └────────────────┬───────────────────────┘
                         │
                         ▼
        ┌────────────────────────────────────────┐
        │       HTTP 200 OK RESPONSE              │
        │  {"id": 2779297154706432512}           │
        └────────────────────────────────────────┘
```

---

## ID Generation Internal Flow

### Step-by-Step ID Generation

```
┌─────────────────────────────────────────────────────────────┐
│  1. ACQUIRE LOCK                                            │
│     ↓                                                       │
│     Lock ensures atomic read-modify-write of timestamp     │
│     and sequence counter (prevents race conditions)        │
└─────────────────────────────────────────────────────────────┘
                      ↓
┌─────────────────────────────────────────────────────────────┐
│  2. GET CURRENT TIMESTAMP                                   │
│     ↓                                                       │
│     current_timestamp = time_ms() - EPOCH_OFFSET          │
│     (Milliseconds since Nov 4, 2010)                       │
└─────────────────────────────────────────────────────────────┘
                      ↓
┌─────────────────────────────────────────────────────────────┐
│  3. CLOCK DRIFT CHECK                                       │
│     ↓                                                       │
│     if current_timestamp < last_timestamp:                 │
│         handle_clock_drift()                               │
│         current_timestamp = last_timestamp                 │
│     (Time went backward—use last known timestamp)          │
└─────────────────────────────────────────────────────────────┘
                      ↓
┌─────────────────────────────────────────────────────────────┐
│  4. SEQUENCE MANAGEMENT                                     │
│     ↓                                                       │
│     if current_timestamp == last_timestamp:                │
│         sequence += 1  (Same millisecond—increment)        │
│     else:                                                  │
│         sequence = 0   (New millisecond—reset)             │
│         last_timestamp = current_timestamp                 │
└─────────────────────────────────────────────────────────────┘
                      ↓
┌─────────────────────────────────────────────────────────────┐
│  5. SEQUENCE OVERFLOW CHECK                                 │
│     ↓                                                       │
│     if sequence > MAX_SEQUENCE (4095):                      │
│         spin_wait_until_next_millisecond()                 │
│         sequence = 0                                       │
│     (Too many IDs in 1ms—wait for next ms)                 │
└─────────────────────────────────────────────────────────────┘
                      ↓
┌─────────────────────────────────────────────────────────────┐
│  6. CONSTRUCT 64-BIT ID                                     │
│     ↓                                                       │
│     id = (timestamp << 22) | (node_id << 12) | sequence   │
│                                                             │
│     Bit Layout:                                             │
│     ┌──────────────────────┬──────────┬──────────┐          │
│     │  Timestamp (41)      │ Node (10)│ Seq (12) │          │
│     │  bits 63-23          │ 22-12    │ 11-0     │          │
│     └──────────────────────┴──────────┴──────────┘          │
└─────────────────────────────────────────────────────────────┘
                      ↓
┌─────────────────────────────────────────────────────────────┐
│  7. RELEASE LOCK & RETURN                                   │
│     ↓                                                       │
│     Lock automatically released                            │
│     Return 64-bit ID to caller                             │
└─────────────────────────────────────────────────────────────┘
```

---

## Multi-Node Distributed Flow

### How Distributed Uniqueness Works

```
                    Load Balancer
                    /    |    \
              Node 0  Node 1  Node 2   (each has unique node_id)
              (id=0) (id=1)  (id=2)

Time: 1000ms

Node 0: timestamp=1000, sequence=0, node_id=0
        ID = (1000 << 22) | (0 << 12) | 0 = 4194304000

Node 1: timestamp=1000, sequence=0, node_id=1
        ID = (1000 << 22) | (1 << 12) | 0 = 4194308096

Node 2: timestamp=1000, sequence=0, node_id=2
        ID = (1000 << 22) | (2 << 12) | 0 = 4194312192

Result: DIFFERENT IDs despite same timestamp+sequence!
        (Uniqueness guaranteed by different node_id)
```

---

## API Request/Response Flow

### GET /generateId

**Request:**
```
GET /generateId HTTP/1.1
Host: id-generator.service:5000
Connection: keep-alive
User-Agent: curl/7.64.1
```

**Processing:**
1. Flask route handler receives request
2. Calls `id_generator.generate_id()` (thread-safe)
3. SnowflakeIDGenerator returns 64-bit integer
4. Flask serializes to JSON
5. Returns HTTP 200 with JSON body

**Response (Success):**
```
HTTP/1.1 200 OK
Content-Type: application/json
Content-Length: 25

{"id": 2779297154706432512}
```

**Response (Error):**
```
HTTP/1.1 500 Internal Server Error
Content-Type: application/json

{"error": "Failed to generate ID"}
```

---

### GET /stats

**Request:**
```
GET /stats HTTP/1.1
Host: id-generator.service:5000
```

**Response:**
```
HTTP/1.1 200 OK
Content-Type: application/json

{
  "node_id": 0,
  "total_ids_generated": 1000000,
  "clock_drift_events": 0,
  "sequence_overflow_events": 0,
  "last_timestamp": 1693456789,
  "current_sequence": 42
}
```

---

### GET /health

**Request:**
```
GET /health HTTP/1.1
Host: id-generator.service:5000
```

**Response:**
```
HTTP/1.1 200 OK
Content-Type: application/json

{"status": "healthy", "node_id": 0}
```

---

## Concurrent Request Handling

### Thread-Safe ID Generation Under Load

```
Time: 1000ms (same millisecond, 3 concurrent requests)

Thread A ─┐
Thread B ─┼─→ [Lock Queue] ─→ Sequence: 0 ─→ ID_A (seq=0)
Thread C ─┘                    Sequence: 1 ─→ ID_B (seq=1)
                               Sequence: 2 ─→ ID_C (seq=2)

All IDs have same timestamp (1000ms) but different sequences
Result: Guaranteed uniqueness (IDs: unique despite concurrency)
```

---

## Error Handling Flow

### Clock Drift Handling

```
┌─────────────────────────┐
│ Normal Operation        │
│ time: 11:00:00.000 → 1 │
│ time: 11:00:00.005 → 2 │
└─────────────────────────┘
         │
         ▼
┌────────────────────────────┐
│ Clock Goes Backward!       │
│ time: 11:00:00.003 (X)     │ ← NTP adjustment, VM resume
└──────────┬─────────────────┘
           │
           ▼
┌────────────────────────────┐
│ Detection:                 │
│ current < last_timestamp   │ ✓ Caught!
└──────────┬─────────────────┘
           │
           ▼
┌────────────────────────────┐
│ Handling:                  │
│ Use last_timestamp = 1     │ ✓ Preserves uniqueness
│ Increment sequence for ID  │ ✓ Maintains ordering
│ Recovery: auto when clock  │ ✓ No manual intervention
│ catches up                 │
└────────────────────────────┘
```

### Sequence Overflow Handling

```
┌──────────────────────────────┐
│ Millisecond 1000:            │
│ 4096 IDs generated ✓         │
│ sequence: 0→4095             │
└──────────┬───────────────────┘
           │
           ▼ Request 4097
┌──────────────────────────────┐
│ Sequence would overflow!     │
│ sequence = 4096 (illegal)    │
└──────────┬───────────────────┘
           │
           ▼
┌──────────────────────────────┐
│ Enter Spin-Wait Loop:        │
│ while time <= 1000ms:        │
│     pause (yield to threads) │
│                              │
│ Clock advances to 1001ms     │
└──────────┬───────────────────┘
           │
           ▼
┌──────────────────────────────┐
│ Generate with new timestamp: │
│ timestamp=1001, sequence=0   │
│ ID generated successfully ✓  │
└──────────────────────────────┘
```

---

## Deployment Flow

### Single Node Startup

```
┌──────────────────────────────┐
│ 1. Docker/Container Starts   │
│ docker run snowflake:latest  │
└──────────┬───────────────────┘
           │
           ▼
┌──────────────────────────────┐
│ 2. Environment Variables     │
│ NODE_ID=0 (from env)         │
│ PORT=5000 (from env)         │
└──────────┬───────────────────┘
           │
           ▼
┌──────────────────────────────┐
│ 3. Validate Configuration    │
│ NODE_ID in range [0, 1023]   │ ✓
└──────────┬───────────────────┘
           │
           ▼
┌──────────────────────────────┐
│ 4. Initialize Generator      │
│ gen = SnowflakeIDGenerator() │
└──────────┬───────────────────┘
           │
           ▼
┌──────────────────────────────┐
│ 5. Start Flask Server        │
│ app.run(port=5000)           │
└──────────┬───────────────────┘
           │
           ▼
┌──────────────────────────────┐
│ 6. Ready for Requests        │
│ Listening on :5000           │ ✓
└──────────────────────────────┘
```

### Multi-Node Deployment (Kubernetes)

```
┌─────────────────────────────────────────┐
│ Kubernetes Cluster                      │
├─────────────────────────────────────────┤
│                                         │
│  ┌────────────────────────────────┐   │
│  │ Service: id-generator-service  │   │
│  │ (Exposes port 5000)            │   │
│  └──────────┬─────────────────────┘   │
│             │                          │
│    ┌────────┼────────┬────────┐       │
│    │        │        │        │       │
│    ▼        ▼        ▼        ▼       │
│  Pod 0    Pod 1    Pod 2    Pod N    │
│  (id=0)  (id=1)   (id=2)   (id=N)   │
│   |        |        |        |        │
│   └────────┴────────┴────────┘       │
│             │                        │
│             ▼                        │
│  All nodes generate IDs              │
│  independently, uniquely ✓           │
│                                      │
└──────────────────────────────────────┘
```

---

## Summary: Complete Request Lifecycle

```
1. CLIENT sends GET /generateId
                    ↓
2. LOAD BALANCER routes to Node X
                    ↓
3. FLASK receives HTTP request
                    ↓
4. GENERATOR acquires lock
                    ↓
5. CURRENT TIME fetched (with clock drift check)
                    ↓
6. SEQUENCE managed (increment or reset)
                    ↓
7. ID CONSTRUCTED via bit shifting
                    ↓
8. LOCK released
                    ↓
9. JSON serialized
                    ↓
10. HTTP 200 returned to client
                    ↓
11. CLIENT receives unique 64-bit ID ✓
```

Total latency: **<100 microseconds** (ID generation) + network RTT (1-100ms)
