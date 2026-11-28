import structlog
from taskiq import SmartRetryMiddleware, TaskiqEvents, TaskiqScheduler, TaskiqState
from taskiq.schedule_sources import LabelScheduleSource
from taskiq_redis import ListQueueBroker, ListRedisScheduleSource, RedisAsyncResultBackend

from app.core.config import get_settings

logger = structlog.get_logger(__name__)


def _redis_url() -> str:
    try:
        return str(get_settings().redis_url)
    except Exception:
        return "redis://127.0.0.1:6379/0"


_url = _redis_url()
result_backend: RedisAsyncResultBackend[object] = RedisAsyncResultBackend(redis_url=_url)

broker = (
    ListQueueBroker(url=_url)
    .with_result_backend(result_backend)
    .with_middlewares(
        SmartRetryMiddleware(
            default_retry_count=3,
            default_delay=5,
            use_jitter=True,
            use_delay_exponent=True,
            max_delay_exponent=120,
        )
    )
)

redis_schedule_source = ListRedisScheduleSource(_url)
scheduler = TaskiqScheduler(
    broker=broker,
    sources=[LabelScheduleSource(broker), redis_schedule_source],
)


@broker.on_event(TaskiqEvents.WORKER_STARTUP)
async def _on_worker_startup(state: TaskiqState) -> None:
    logger.info("taskiq_worker_started", worker_state_keys=len(vars(state)))


@broker.on_event(TaskiqEvents.WORKER_SHUTDOWN)
async def _on_worker_shutdown(_state: TaskiqState) -> None:
    logger.info("taskiq_worker_stopped")
