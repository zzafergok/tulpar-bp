from fastapi import APIRouter, Depends, Request, status

from app.core.http import Envelope, OkFlag
from app.core.rate_limit import enforce_strict_rate_limit
from app.core.security.deps import CurrentClaims
from app.modules.auth.dependencies import AuthServiceDep
from app.modules.auth.schemas import (
    AuthResponse,
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    VerifyEmailRequest,
)
from app.modules.auth.service import AuthIssueResult
from app.modules.auth.tasks import relay_outbox_task
from app.modules.users.public import UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


async def _auth_rate_guard(request: Request) -> None:
    await enforce_strict_rate_limit(request, bucket="auth", limit=30, window_seconds=60)


def _to_response(result: AuthIssueResult) -> AuthResponse:
    return AuthResponse(
        user=UserRead.model_validate(result.user),
        access_token=result.access_token,
        refresh_token=result.refresh_token,
        expires_in_seconds=result.expires_in_seconds,
    )


async def _trigger_relay_best_effort() -> None:
    try:
        await relay_outbox_task.kiq()
    except Exception:
        return


@router.post(
    "/register",
    response_model=Envelope[AuthResponse],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_auth_rate_guard)],
)
async def register(
    body: RegisterRequest,
    request: Request,
    service: AuthServiceDep,
) -> Envelope[AuthResponse]:
    """Register a new user account and issue access + refresh tokens."""
    res = await service.register(body, user_agent=request.headers.get("user-agent"))
    await _trigger_relay_best_effort()
    return Envelope(data=_to_response(res))


@router.post(
    "/login",
    response_model=Envelope[AuthResponse],
    dependencies=[Depends(_auth_rate_guard)],
)
async def login(
    body: LoginRequest,
    request: Request,
    service: AuthServiceDep,
) -> Envelope[AuthResponse]:
    """Authenticate email/password and issue access + refresh tokens."""
    res = await service.login(body, user_agent=request.headers.get("user-agent"))
    return Envelope(data=_to_response(res))


@router.post(
    "/refresh",
    response_model=Envelope[AuthResponse],
    dependencies=[Depends(_auth_rate_guard)],
)
async def refresh_tokens(
    body: RefreshRequest,
    request: Request,
    service: AuthServiceDep,
) -> Envelope[AuthResponse]:
    """Rotate refresh token once; revokes token family on reuse."""
    res = await service.refresh(
        body.refresh_token.get_secret_value(),
        user_agent=request.headers.get("user-agent"),
    )
    return Envelope(data=_to_response(res))


@router.post("/logout", response_model=Envelope[OkFlag])
async def logout(body: LogoutRequest, service: AuthServiceDep) -> Envelope[OkFlag]:
    """Revoke single refresh session."""
    await service.logout(body.refresh_token.get_secret_value())
    return Envelope(data=OkFlag())


@router.post("/logout-all", response_model=Envelope[OkFlag])
async def logout_all(claims: CurrentClaims, service: AuthServiceDep) -> Envelope[OkFlag]:
    """Revoke all refresh sessions belonging to caller."""
    await service.logout_all(claims.user_id)
    return Envelope(data=OkFlag())


@router.post("/verify-email", response_model=Envelope[OkFlag])
async def verify_email(body: VerifyEmailRequest, service: AuthServiceDep) -> Envelope[OkFlag]:
    """Verify user email address from single-purpose token."""
    await service.verify_email(body.token.get_secret_value())
    return Envelope(data=OkFlag())


@router.post(
    "/forgot-password",
    response_model=Envelope[OkFlag],
    dependencies=[Depends(_auth_rate_guard)],
)
async def forgot_password(
    body: ForgotPasswordRequest,
    service: AuthServiceDep,
) -> Envelope[OkFlag]:
    """Initiate password reset email without disclosing account existence."""
    await service.forgot_password(body.email)
    await _trigger_relay_best_effort()
    return Envelope(data=OkFlag())


@router.post("/reset-password", response_model=Envelope[OkFlag])
async def reset_password(
    body: ResetPasswordRequest,
    service: AuthServiceDep,
) -> Envelope[OkFlag]:
    """Set a new password from valid reset token and revoke all existing sessions."""
    await service.reset_password(
        body.token.get_secret_value(),
        body.new_password.get_secret_value(),
    )
    return Envelope(data=OkFlag())
