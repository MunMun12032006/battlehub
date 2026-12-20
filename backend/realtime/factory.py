import os

from realtime.publisher import HttpEventPublisher, IEventPublisher, NullPublisher, ResilientPublisher
from retry_fallback.caller import ResilientCaller
from retry_fallback.policy import RetryPolicy


def build_publisher(event_logger) -> IEventPublisher:
    base_url = os.getenv("WS_SERVER_URL")
    api_key = os.getenv("INTERNAL_API_KEY")
    if not base_url or not api_key:
        return NullPublisher()
    caller = ResilientCaller("realtime_publisher", event_logger,
                             RetryPolicy(max_retries=2, base_delay=0.1))
    return ResilientPublisher(HttpEventPublisher(base_url, api_key), caller)