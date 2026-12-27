from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS_TOTAL = Counter(
    "planner_http_requests_total",
    "Total HTTP requests handled by the API",
    ["method", "path", "status_code"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "planner_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

AUTH_EVENTS_TOTAL = Counter(
    "planner_auth_events_total",
    "Authentication events by action and outcome",
    ["action", "outcome"],
)

DB_CONNECTED_GAUGE = Gauge(
    "planner_database_connected",
    "Database connectivity status (1=connected, 0=disconnected)",
)

AI_REQUESTS_TOTAL = Counter(
    "planner_ai_requests_total",
    "AI assistant requests by action, provider, and outcome",
    ["action", "provider", "outcome"],
)
