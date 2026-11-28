import taskiq_fastapi

from app.core.tasks.broker import broker, scheduler
from app.main import create_app

# Register all module task definitions so Taskiq worker & scheduler discover them cleanly.
from app.modules.auth import tasks as _auth_tasks  # noqa: F401
from app.modules.users import tasks as _user_tasks  # noqa: F401

taskiq_fastapi.init(broker, "app.main:create_app")

__all__ = ["broker", "create_app", "scheduler"]
