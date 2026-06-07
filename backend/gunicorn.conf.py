# Gunicorn configuration for the Tax Tracker MVP
# The synchronous upload pipeline (S3 + gpt-4o vision) can take 15-60 seconds;
# the worker timeout MUST exceed the OpenAI client timeout (60s) plus S3 latency.

bind = "0.0.0.0:8000"
workers = 2
threads = 2
timeout = 120  # seconds — covers worst-case OpenAI (60s) + S3 + overhead
graceful_timeout = 30
keepalive = 5
