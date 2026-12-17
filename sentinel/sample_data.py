"""Synthetic postmortems for a repeatable Sentinel demonstration.

These incidents are fictional and intentionally varied. They should never be
presented as real customer or production events.
"""

DEMO_INCIDENTS = [
    {
        "incident_id": "INC-1042",
        "service": "checkout-api",
        "severity": "SEV-2",
        "symptoms": (
            "Checkout requests returned intermittent HTTP 502 and 503 responses. "
            "Application logs showed database connection acquisition timeouts shortly "
            "after a deployment."
        ),
        "impact": "Checkout completion was degraded for a subset of customers.",
        "root_cause": (
            "A connection leak in the new checkout session path exhausted the database "
            "connection pool. The pool reached its configured maximum and new requests "
            "waited until timeout."
        ),
        "resolution": (
            "The team rolled back the release, verified that connection acquisition "
            "recovered, then fixed session cleanup and added a regression test before redeployment."
        ),
        "prevention": (
            "Add pool utilisation and acquisition-wait alerts, test session cleanup on "
            "error paths, and include connection-pool saturation in deployment checks."
        ),
        "runbook": (
            "Read-only checks: inspect database pool active/idle/waiting counts; compare "
            "connection acquisition latency before and after the release; inspect session "
            "cleanup paths and error logs. Mitigation considered: halt further rollout and "
            "use the approved rollback procedure after incident commander approval."
        ),
    },
    {
        "incident_id": "INC-1061",
        "service": "checkout-api",
        "severity": "SEV-2",
        "symptoms": (
            "Checkout API returned elevated 503 responses. Database query latency was "
            "normal, but the payment-provider client showed a rise in upstream 429 and 5xx responses."
        ),
        "impact": "Some checkout attempts could not complete while the upstream provider was degraded.",
        "root_cause": (
            "A retry policy without sufficient backoff amplified rate limiting from the "
            "payment provider and consumed the checkout worker concurrency budget."
        ),
        "resolution": (
            "The team reduced retry concurrency, applied exponential backoff with jitter, "
            "and coordinated with the provider while monitoring successful payment authorisations."
        ),
        "prevention": (
            "Add bounded retries, circuit-breaker thresholds, upstream error dashboards, "
            "and provider-specific rate-limit tests."
        ),
        "runbook": (
            "Read-only checks: separate database pool wait from upstream payment latency; "
            "inspect provider 429 rates, retry counts and worker saturation. Do not assume "
            "every checkout 503 is a database issue."
        ),
    },
    {
        "incident_id": "INC-1088",
        "service": "identity-api",
        "severity": "SEV-3",
        "symptoms": (
            "Authentication latency increased and requests intermittently timed out while "
            "the cache tier showed a spike in evictions and backend reads."
        ),
        "impact": "Sign-in latency increased for users in several regions.",
        "root_cause": (
            "A large group of cache entries expired at nearly the same time, causing a "
            "cache-miss surge and excess load on the identity database."
        ),
        "resolution": (
            "The team reduced cache warm-up concurrency, staggered expiry times and "
            "monitored database read pressure until latency returned to baseline."
        ),
        "prevention": (
            "Use expiry jitter, rate-limit cache warm-up and alert on cache eviction rate "
            "together with database read amplification."
        ),
        "runbook": (
            "Read-only checks: compare cache hit ratio, eviction rate, backend read QPS and "
            "identity database latency. Check whether many keys share a common expiry window."
        ),
    },
    {
        "incident_id": "INC-1121",
        "service": "order-events-worker",
        "severity": "SEV-2",
        "symptoms": (
            "Order status updates were delayed. Consumer lag grew continuously while one "
            "worker repeatedly retried the same malformed event."
        ),
        "impact": "Order status notifications were delayed.",
        "root_cause": (
            "An unbounded retry path repeatedly processed a poison message and prevented "
            "the partition from making progress."
        ),
        "resolution": (
            "The team isolated the malformed event, moved it to a dead-letter queue and "
            "restarted the consumer after confirming the partition could advance."
        ),
        "prevention": (
            "Set bounded retries, add a dead-letter queue, alert on sustained consumer lag "
            "and include malformed-event tests in the worker test suite."
        ),
        "runbook": (
            "Read-only checks: inspect consumer lag by partition, retry count, failing event "
            "schema and dead-letter queue depth. Preserve the event for investigation before "
            "any replay or deletion."
        ),
    },
]
