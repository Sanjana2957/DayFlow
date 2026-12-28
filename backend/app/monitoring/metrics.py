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
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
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

DB_OPERATION_DURATION_SECONDS = Histogram(
    "planner_database_operation_duration_seconds",
    "Database operation latency in seconds",
    ["operation"],
    buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

DB_ERRORS_TOTAL = Counter(
    "planner_database_errors_total",
    "Database operation failures by operation type",
    ["operation"],
)

AI_REQUESTS_TOTAL = Counter(
    "planner_ai_requests_total",
    "AI assistant requests by action, provider, and outcome",
    ["action", "provider", "outcome"],
)

AI_REQUEST_DURATION_SECONDS = Histogram(
    "planner_ai_request_duration_seconds",
    "AI assistant request latency in seconds",
    ["action", "provider", "outcome"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 20.0, 30.0),
)

AI_ERRORS_TOTAL = Counter(
    "planner_ai_errors_total",
    "AI provider API errors by provider and error type",
    ["provider", "error_type"],
)

AI_FALLBACKS_TOTAL = Counter(
    "planner_ai_fallbacks_total",
    "AI fallback invocations by action and reason",
    ["action", "reason"],
)

AI_MODEL_REQUESTS_TOTAL = Counter(
    "planner_ai_model_requests_total",
    "AI assistant requests grouped by provider, model, action, and outcome",
    ["provider", "model", "action", "outcome"],
)

LLM_TOKENS_TOTAL = Counter(
    "planner_llm_tokens_total",
    "LLM token usage reported by the provider",
    ["provider", "model", "token_type"],
)
