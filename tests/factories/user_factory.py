from polyfactory.factories.pydantic_factory import ModelFactory

from app.modules.auth.schemas import RegisterRequest
from app.modules.users.schemas import UserCreate


class UserCreateFactory(ModelFactory[UserCreate]):
    """Polyfactory generator for UserCreate test payloads."""


class RegisterRequestFactory(ModelFactory[RegisterRequest]):
    """Polyfactory generator for RegisterRequest test payloads."""
