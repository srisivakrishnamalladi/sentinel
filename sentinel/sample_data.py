"""Synthetic postmortems for a repeatable Sentinel demonstration.

All examples are fictional. The problem descriptions use everyday language a
customer, support teammate, or engineer could naturally report; confirmed
causes and diagnostic detail remain technical for accurate investigation.
"""

DEMO_INCIDENTS = [
    {
        "incident_id": "INC-1042",
        "service": "checkout-api",
        "severity": "SEV-2",
        "symptoms": (
            "People could add items to their baskets, but many checkout attempts failed "
            "just after the latest release. Customers saw a general error and sometimes "
            "had to try again."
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
            "Checkout sometimes failed even though the database appeared healthy. The "
            "payment provider was responding slowly or rejecting requests because it was "
            "receiving too many, and customers saw an error when trying to pay."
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
            "every checkout failure is a database issue."
        ),
    },
    {
        "incident_id": "INC-1088",
        "service": "identity-api",
        "severity": "SEV-3",
        "symptoms": (
            "Signing in became noticeably slower. Some people had to wait a long time or "
            "try again before their accounts opened, even though they were entering the "
            "correct details."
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
            "Customers placed orders, but their order status did not update for a long "
            "time. One stuck update appeared to hold up other updates behind it."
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

# Additional examples are retained separately so an existing bank that already
# contains the original four can be safely expanded without re-seeding them.
ADDITIONAL_DEMO_INCIDENTS = [
    {
        "incident_id": "INC-1135",
        "service": "payments-api",
        "severity": "SEV-2",
        "symptoms": (
            "Some customers were charged, but the order page still said their payment "
            "had failed. A few customers tried paying again because they could not tell "
            "whether the first attempt had gone through."
        ),
        "impact": "Payment status was confusing and some orders were left waiting for confirmation.",
        "root_cause": (
            "The payment provider's confirmation webhook arrived after the checkout request "
            "had timed out. The retry path did not use a stable idempotency key, so the same "
            "payment attempt could be processed more than once."
        ),
        "resolution": (
            "The team reconciled affected payment and order records with the provider, "
            "made payment processing idempotent, and safely replayed outstanding confirmations."
        ),
        "prevention": (
            "Use a stable idempotency key for every payment attempt, reconcile asynchronous "
            "provider callbacks, and alert when payment and order states disagree."
        ),
        "runbook": (
            "Compare provider payment IDs with internal order IDs and inspect webhook delivery "
            "history, timeout rates and duplicate processing records. Do not ask customers to "
            "retry a payment until its original status has been checked."
        ),
    },
    {
        "incident_id": "INC-1174",
        "service": "media-service",
        "severity": "SEV-3",
        "symptoms": (
            "People uploading photos saw the progress indicator stay on 'Uploading...' and "
            "the picture never appeared afterwards. Smaller pictures usually worked, while "
            "large files failed more often."
        ),
        "impact": "Some users could not add or update product images.",
        "root_cause": (
            "Upload links were generated with a short expiry period. Large uploads and slower "
            "connections exceeded that period, so the storage service rejected the final upload."
        ),
        "resolution": (
            "The team increased the upload-link lifetime within the approved security policy, "
            "added clear retry handling, and tested uploads across file sizes and connection speeds."
        ),
        "prevention": (
            "Monitor upload completion by file size, make expiry failures visible to users, "
            "and test slow-network and large-file scenarios."
        ),
        "runbook": (
            "Check upload start and completion timestamps, file sizes, signed-link expiry times, "
            "storage response codes and client retry logs. Confirm whether failures cluster around "
            "large files or slow connections."
        ),
    },
    {
        "incident_id": "INC-1190",
        "service": "catalog-search-worker",
        "severity": "SEV-3",
        "symptoms": (
            "New products appeared when people opened their direct links, but they could not "
            "find those products through the search box. The missing products showed up much "
            "later without anyone changing them."
        ),
        "impact": "Newly added products were difficult to discover through search.",
        "root_cause": (
            "The background search-indexing worker had stopped processing its queue after a "
            "malformed catalogue event. New product updates accumulated until the worker recovered."
        ),
        "resolution": (
            "The team isolated the malformed event, restored the worker, and allowed the backlog "
            "to drain while checking that newly indexed products appeared in search."
        ),
        "prevention": (
            "Add queue-age alerts, validate catalogue events before publishing, and route invalid "
            "events to a dead-letter queue instead of blocking later updates."
        ),
        "runbook": (
            "Compare product creation time with search-index update time. Inspect indexing queue "
            "depth, oldest-message age, worker errors and dead-letter records before replaying events."
        ),
    },
    {
        "incident_id": "INC-1213",
        "service": "notification-worker",
        "severity": "SEV-3",
        "symptoms": (
            "Some customers received the same order confirmation email several times. This "
            "happened more often when emails were delayed, even though the email eventually arrived."
        ),
        "impact": "Customers received duplicate order notifications.",
        "root_cause": (
            "The email provider accepted a message but its acknowledgement was delayed. The worker "
            "treated the delay as a failure and retried without an idempotency key, sending duplicates."
        ),
        "resolution": (
            "The team added idempotent message delivery, recorded provider message IDs, and "
            "reconciled retry behaviour against provider delivery records."
        ),
        "prevention": (
            "Use provider-supported idempotency where available, persist delivery IDs, and alert "
            "on repeated notifications for the same order and notification type."
        ),
        "runbook": (
            "Compare internal notification IDs with provider message IDs, delivery events, retry "
            "counts and acknowledgement latency. Distinguish a delayed acknowledgement from a "
            "message that was never accepted."
        ),
    },
    {
        "incident_id": "INC-1230",
        "service": "reporting-api",
        "severity": "SEV-3",
        "symptoms": (
            "Monthly reports took much longer than usual to open. When people selected a large "
            "date range, the download sometimes failed or arrived empty, while shorter reports worked."
        ),
        "impact": "Some users could not reliably download larger reports.",
        "root_cause": (
            "The report endpoint loaded the full result set into application memory before writing "
            "the file. Large requests exhausted worker memory and were terminated before completion."
        ),
        "resolution": (
            "The team changed report generation to stream results in bounded batches, added limits "
            "for unusually large requests, and verified file completeness."
        ),
        "prevention": (
            "Monitor report duration and worker memory, test large date ranges, and keep report "
            "generation bounded through pagination or streaming."
        ),
        "runbook": (
            "Compare report size and date range with worker memory, request duration, timeout and "
            "restart events. Check whether the file was fully written before it was offered for download."
        ),
    },
    {
        "incident_id": "INC-1252",
        "service": "catalog-api",
        "severity": "SEV-3",
        "symptoms": (
            "An administrator changed a product's price, but some people continued seeing the old "
            "price even after refreshing the page. Other people could already see the new price."
        ),
        "impact": "Different users temporarily saw different prices for the same product.",
        "root_cause": (
            "The price update cleared the application cache but did not invalidate the corresponding "
            "content-delivery network cache in every region."
        ),
        "resolution": (
            "The team invalidated the affected cached pages and corrected the cache-invalidation "
            "event so it reached all configured regions."
        ),
        "prevention": (
            "Make cache invalidation observable across regions and add a post-update check that "
            "compares the displayed price with the source catalogue value."
        ),
        "runbook": (
            "Compare the catalogue's current price with responses from affected regions. Inspect "
            "cache age, invalidation events, cache keys and regional delivery logs."
        ),
    },
    {
        "incident_id": "INC-1279",
        "service": "identity-api",
        "severity": "SEV-2",
        "symptoms": (
            "People who were already signed in were suddenly asked to sign in again. Some users "
            "then found that their correct username and password were rejected. The issue began "
            "after a security update."
        ),
        "impact": "Users in some application instances could not maintain or start a session.",
        "root_cause": (
            "A signing-key rotation reached only part of the application fleet. Some instances "
            "issued tokens with the new key while other instances still trusted only the old key."
        ),
        "resolution": (
            "The team verified key distribution, synchronised the trusted-key configuration across "
            "instances, and monitored token validation and sign-in success rates."
        ),
        "prevention": (
            "Use an overlap period for key rotation, verify configuration across every instance, "
            "and alert on token-validation failures after security changes."
        ),
        "runbook": (
            "Compare token issuer and key identifiers with the trusted keys configured on each "
            "instance. Check deployment timing, instance-level authentication errors and key-distribution status."
        ),
    },
    {
        "incident_id": "INC-1304",
        "service": "billing-worker",
        "severity": "SEV-2",
        "symptoms": (
            "Payments completed, but a group of customers did not receive the invoices they were "
            "expecting that morning. The missing invoices were created later after the team restarted "
            "the billing process."
        ),
        "impact": "Invoice delivery was delayed for a subset of customers.",
        "root_cause": (
            "The billing scheduler and invoice-date calculation used different time-zone assumptions. "
            "A scheduled run skipped records around the local-day boundary."
        ),
        "resolution": (
            "The team corrected the scheduler's time-zone configuration, safely processed the missed "
            "billing records, and checked that each payment had exactly one invoice."
        ),
        "prevention": (
            "Use an explicit time-zone policy, test local-day boundaries, and alert when completed "
            "payments do not receive invoices within the expected window."
        ),
        "runbook": (
            "Compare payment timestamps, invoice creation timestamps, scheduler run history and "
            "configured time zones. Check for records just before and after the local-day boundary."
        ),
    },
]
