"""Synthetic incidents for a repeatable Sentinel demonstration."""

DEMO_INCIDENTS = [
    {
        "incident_id": "INC-1042",
        "service": "checkout-api",
        "severity": "SEV-2",
        "symptoms": "Checkout requests returned intermittent HTTP 502 and 503 responses. Application logs showed database connection acquisition timeouts shortly after a deployment.",
        "root_cause": "A connection leak in the new checkout session path exhausted the database connection pool. The pool reached its configured maximum and new requests waited until timeout.",
        "resolution": "The team rolled back the release, verified that connection acquisition recovered, then fixed session cleanup and added a regression test before redeployment.",
        "prevention": "Add pool utilisation and acquisition-wait alerts, test session cleanup on error paths, and include connection-pool saturation in deployment checks.",
    },
    {
        "incident_id": "INC-1088",
        "service": "identity-api",
        "severity": "SEV-3",
        "symptoms": "Authentication latency increased and requests intermittently timed out while the cache tier showed a spike in evictions and backend reads.",
        "root_cause": "A large group of cache entries expired at nearly the same time, causing a cache-miss surge and excess load on the identity database.",
        "resolution": "The team reduced cache warm-up concurrency, staggered expiry times and monitored database read pressure until latency returned to baseline.",
        "prevention": "Use expiry jitter, rate-limit cache warm-up and alert on cache eviction rate together with database read amplification.",
    },
    {
        "incident_id": "INC-1121",
        "service": "order-events-worker",
        "severity": "SEV-2",
        "symptoms": "Order status updates were delayed. Consumer lag grew continuously while one worker repeatedly retried the same malformed event.",
        "root_cause": "An unbounded retry path repeatedly processed a poison message and prevented the partition from making progress.",
        "resolution": "The team isolated the malformed event, moved it to a dead-letter queue and restarted the consumer after confirming the partition could advance.",
        "prevention": "Set bounded retries, add a dead-letter queue, alert on sustained consumer lag and include malformed-event tests in the worker test suite.",
    },
]
