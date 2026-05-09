# Snowflake ID Generator - Architecture Document

## System Overview

This document provides architectural guidance for deploying the Snowflake ID Generator across distributed systems.

```
┌──────────────┐
│   Clients    │  (Services requesting IDs)
└──────┬───────┘
       │
       ▼
┌──────────────────────────────┐
│    Load Balancer / DNS       │  (Distributes requests)
└──────┬───────────┬───────────┘
       │           │
   ┌───▼──┐   ┌───▼──┐   ┌──────┐
   │Node 0│   │Node 1│   │Node N│  (Independent generators)
   │━━━━━━│   │━━━━━━│   │━━━━━━│
   │ Gen  │   │ Gen  │   │ Gen  │
   │━━━━━━│   │━━━━━━│   │━━━━━━│
   │ API  │   │ API  │   │ API  │
   └──────┘   └──────┘   └──────┘
```

---

## Component Architecture

### 1. Client Layer

**Role**: Services that need unique IDs

**Interface**: HTTP GET requests to `/generateId` endpoint

**Responsibility**: Caller handles errors; retries on transient failures

---

### 2. Load Balancing Layer

**Role**: Distribute requests across multiple ID generator nodes

**Options**:
- **DNS Round-Robin**: Simple but no health checking
- **L4 Load Balancer** (nginx, HAProxy): TCP-level balancing with health checks
- **L7 Load Balancer** (AWS ALB, GCP LB): HTTP-aware, advanced routing

**Key Property**: 
- Stateless request distribution
- No session affinity needed (each node generates independently)

**Failure Handling**:
```
If one node down:
  LB removes from pool (health check)
  Requests route to healthy nodes
  System continues functioning
```

---

### 3. ID Generator Node

**Core Components**:

```
┌─────────────────────────────────┐
│    ID Generator Node            │
├─────────────────────────────────┤
│ Flask API Server                │
├─────────────────────────────────┤
│ SnowflakeIDGenerator            │
│  - State: last_timestamp        │
│  - State: sequence              │
│  - Lock: thread synchronization │
├─────────────────────────────────┤
│ Config                          │
│  - NODE_ID (env var)            │
│  - EPOCH constant               │
├─────────────────────────────────┤
│ Monitoring                      │
│  - Stats endpoint               │
│  - Metrics collection           │
└─────────────────────────────────┘
```

**Deployment Model**:
- **Per Container**: One generator instance per container/process
- **Per VM**: One generator per VM (if using VM-based deployment)
- **Node ID Assignment**: Must be unique across all simultaneous instances

---

## Request Flow

### High-Level Request Path

```
1. Client Request
   ↓
2. Load Balancer Routes to Node X
   ↓
3. Flask Receives HTTP GET /generateId
   ↓
4. Flask Routes to generate_id() endpoint
   ↓
5. SnowflakeIDGenerator.generate_id()
   - Acquire lock
   - Get current timestamp
   - Handle clock drift if needed
   - Manage sequence (increment or reset)
   - Construct 64-bit ID
   - Release lock
   ↓
6. Flask Returns JSON {"id": <64-bit integer>}
   ↓
7. Client Receives ID
```

### Timing

- **Lock Acquisition**: <1 microsecond (uncontended)
- **Time Read**: ~200-500 nanoseconds
- **Bit Operations**: ~20 nanoseconds
- **Total Per ID**: ~1-2 microseconds

---

## Deployment Scenarios

### Scenario 1: Single Node (Development/Small Scale)

```
Clients → Flask Server (node_id=0) → SnowflakeIDGenerator
                ↓
         /generateId endpoint
```

**Characteristics**:
- NODE_ID=0 (hardcoded or env var)
- Serves all requests
- Throughput: ~1-2M IDs/second
- Single point of failure

**Deployment**:
```bash
NODE_ID=0 python app.py
```

---

### Scenario 2: Multiple Nodes (Production)

```
Clients → Load Balancer
             ↙     ↓      ↘
        Node 0  Node 1  Node N
        (id=0) (id=1)  (id=N)
           ↓      ↓      ↓
        Gen 0  Gen 1  Gen N
```

**Configuration**:
```bash
# Node 0
NODE_ID=0 python app.py

# Node 1  
NODE_ID=1 python app.py

# Node N
NODE_ID=N python app.py
```

**Load Balancer Config**:
```
upstream id_generators {
    server node0.service:5000;
    server node1.service:5000;
    server node2.service:5000;
}

server {
    listen 80;
    
    location /generateId {
        proxy_pass http://id_generators;
    }
}
```

**Characteristics**:
- Each node handles 1/N of traffic
- Throughput: ~N × 1-2M IDs/second
- Single node failure doesn't halt system
- Linear scaling

---

### Scenario 3: Kubernetes Deployment

**StatelessSet**:
```yaml
apiVersion: apps/v1
kind: Deployment  # Not StatefulSet—no persistent state
metadata:
  name: id-generator
spec:
  replicas: 5
  selector:
    matchLabels:
      app: id-generator
  template:
    metadata:
      labels:
        app: id-generator
    spec:
      containers:
      - name: api
        image: snowflake-id-generator:latest
        env:
        - name: NODE_ID
          valueFrom:
            fieldRef:
              fieldPath: metadata.name  # Pod ordinal suffix
        ports:
        - containerPort: 5000
        livenessProbe:
          httpGet:
            path: /health
            port: 5000
          initialDelaySeconds: 5
          periodSeconds: 10
        readinessProbe:
          httpGet:
            path: /health
            port: 5000
```

**Service**:
```yaml
apiVersion: v1
kind: Service
metadata:
  name: id-generator-service
spec:
  selector:
    app: id-generator
  ports:
  - protocol: TCP
    port: 5000
    targetPort: 5000
  type: ClusterIP
```

**Note**: No StatefulSet needed—workload is stateless (state is per-pod, not shared).

---

## Failure Modes and Recovery

### Single Node Failure

**Scenario**: One generator node crashes

**Detection**: Load balancer health check fails
- Flask `/health` endpoint returns 200
- If instance down, health check times out

**Recovery**:
```
Before: LB routes to [node0, node1, node2]
After node1 down:
  - Health check detects node1 failure
  - LB removes node1 from pool
  - LB routes to [node0, node2]
  - Traffic increases on remaining nodes
Time to detect: 10-30 seconds (configurable)
```

**No Data Loss**: IDs not stored centrally


### Cascading Failures

**Scenario**: Multiple nodes fail → throughput constrained

**Mitigation**:
- Auto-scaling based on request queue length
- Increased latency (normal), not data loss
- Restore capacity by bringing up new nodes

---

## Time Synchronization

### NTP Configuration

Snowflake depends on accurate time for ordering. Misconfigured time synchronization can cause:
- Clock jumps (clock drift handling mitigates uniqueness impact)
- Ordering anomalies

**Recommendations**:
1. **NTP Daemon**: Keep NTP service running
   ```bash
   # Linux
   systemctl start ntpd
   
   # Or chrony
   systemctl start chronyd
   ```

2. **Leap Second Handling**: 
   - Modern NTP handles leap seconds gracefully
   - Avoid smearing (Google's approach) unless already in use

3. **Clock Accuracy**: 
   - System clock within ±100ms (typical NTP setup)
   - Better accuracy at ±10ms with well-configured NTP

4. **Monitoring**:
   - Track `clock_drift_events` from `/stats` endpoint
   - Alert if clock_drift_events increase rapidly
   - Indicates NTP issues

---

## Data Flow and API Contracts

### Request
```
GET /generateId HTTP/1.1
Host: id-generator.service
```

### Response (Success)
```
HTTP/1.1 200 OK
Content-Type: application/json
Content-Length: 16

{"id": 123456789012345}
```

### Response (Error)
```
HTTP/1.1 500 Internal Server Error
Content-Type: application/json

{"error": "Failed to generate ID"}
```

### Stats Endpoint
```
GET /stats HTTP/1.1

HTTP/1.1 200 OK
{
  "node_id": 5,
  "total_ids_generated": 1000000,
  "clock_drift_events": 0,
  "sequence_overflow_events": 0,
  "last_timestamp": 1693456789,
  "current_sequence": 42
}
```

---

## Performance Considerations

### Throughput Analysis

**Single Node, Single Thread**:
- Per-ID overhead: ~1-2 microseconds
- IDs per millisecond: ~1000
- IDs per second: ~1-2 million

**Single Node, Multiple Concurrent Threads**:
- Lock contention increases with more threads
- Typical: same ~1-2M IDs/sec (lock not bottleneck)
- Extreme concurrency (100+ threads): possible slowdown to 500k-1M IDs/sec

**Cluster of N Nodes**:
- Total throughput: ~N × 1-2M IDs/sec
- Linear scaling (lock is per-node, not global)
- No central bottleneck

### Latency Analysis

**Per-Request Latency**:
- Lock acquisition: <1 μs (typical)
- Time read: 200-500 ns
- Bit operations: 20-50 ns
- Release: <1 μs
- Flask overhead: 1-5 ms (network latency dominates)

**End-to-End Latency**:
- Network RTT: 1-100 ms (depending on location)
- ID generation: <100 μs
- Bottleneck: Network, not computation

### Avoiding Sequence Overflow

**When Overflow Happens**:
- >4096 IDs requested in single millisecond

**At Which Throughput**:
- 4096 IDs / 1ms = 4,096,000 IDs/sec required
- Typical workloads don't hit this globally
- Single node typically: 1-2M IDs/sec

**Recovery**:
- Automatic spin-wait for next millisecond
- Temporary latency increase (1-2ms)
- Subsequent IDs generated normally

---

## Monitoring and Alerting

### Key Metrics

**Availability**:
- **Node Health**: `GET /health` returns 200
- **Error Rate**: Failed requests / total requests
- **Healthy Nodes**: Count of nodes in UP state

**Performance**:
- **Latency**: p50, p99 latency of `/generateId`
- **Throughput**: IDs generated per second
- **Request Rate**: Requests per second per node

**Correctness**:
- **Clock Drift Events**: Track via stats endpoint
- **Sequence Overflow Events**: Track via stats endpoint
- **Duplicate IDs**: Detect in client applications (rare if system working)

### Alert Examples

```
# Alert when clock is drifting
ALERT clock_drift_detected:
  IF rate(clock_drift_events[5m]) > 0

# Alert when error rate is high
ALERT id_generation_errors:
  IF rate(errors_total[5m]) > 0.01

# Alert when sequence overflow common
ALERT sequence_overflow_high:
  IF rate(sequence_overflow_events[5m]) > 10
```

---

## Maintenance and Operations

### Adding Capacity

**Steps**:
1. Choose new node_id (e.g., 6)
2. Deploy new instance with NODE_ID=6
3. Update load balancer to include new node
4. Verify via health check
5. Monitor metrics

**No Downtime**: Existing nodes continue operating.

### Removing Capacity

**Steps**:
1. Remove node from load balancer (drain connections)
2. Wait for in-flight requests to complete
3. Gracefully shut down instance
4. Update monitoring/alerting

**No Data Loss**: All IDs already distributed to clients.

### Graceful Shutdown

```python
# In production, use SIGTERM handler
def shutdown_handler(signum, frame):
    logger.info("Shutting down gracefully")
    # Existing requests complete (Flask handles)
    # New requests rejected by LB
    sys.exit(0)

signal.signal(signal.SIGTERM, shutdown_handler)
```

---

## Security Considerations

### API Security

**Current Implementation**:
- No authentication/authorization
- No rate limiting
- No TLS (HTTPS)

**Production Recommendations**:

1. **Authentication**:
   - Use OAuth2 / service-to-service auth
   - Validate client identity before generating ID

2. **Rate Limiting**:
   - Limit requests per second per client
   - Prevents abuse (though ID generation is cheap)

3. **TLS/HTTPS**:
   - Encrypt traffic to/from servers
   - Prevent man-in-the-middle

4. **Network Isolation**:
   - Run ID generators in private network
   - Access only from application servers
   - Use VPN/service mesh for encryption

### Data Security

**IDs Don't Contain Secrets**:
- IDs are public, user-facing
- No encryption needed for ID values themselves
- If ID leakage is concern, rate limiting helps

---

## Cost Analysis (Cloud Deployment)

### Per Node Costs

**Compute**:
- Small instance (1 CPU, 512MB RAM): ~$5-10/month
- Very low CPU utilization (~1-2%)
- Can run on spare capacity

**Network**:
- Outbound requests: negligible
- LB cost: ~$5-15/month

**Monitoring/Logging**:
- Log volume: low (only errors)
- ~$1-5/month

**Total Per Node**: ~$15-30/month (extremely cost-effective)

### Scaling Cost

**10 Nodes**: ~$150-300/month
**100 Nodes**: ~$1500-3000/month

For scale, cost is far lower than centralized database approach.

---

## Conclusion

The Snowflake ID Generator architecture provides:
- **Scalability**: Linear throughput increase with node count
- **Availability**: Continue operating if nodes fail
- **Performance**: Microsecond-level ID generation
- **Simplicity**: No complex coordination or state management
