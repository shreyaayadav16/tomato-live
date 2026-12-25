
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.user import User

oauth2_scheme = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
        headers={"WWW-Authenticate": "Bearer"}
    )

    payload = decode_access_token(credentials.credentials)

    if not payload:
        raise credentials_error

    user_id = payload.get("sub")
    role = payload.get("role")

    if not user_id or not role:
        raise credentials_error

    try:
        user_id = int(user_id)
    except (ValueError, TypeError):
        raise credentials_error

    user = db.query(User).filter(
        User.id == user_id,
        User.is_active == 1
    ).first()

    if not user or user.role != role:
        raise credentials_error

    return user


def require_roles(*allowed_roles):
    def role_checker(
        current_user: User = Depends(get_current_user)
    ):
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to perform this action"
            )

        return current_user

    return role_checker


def require_api_roles(*allowed_roles):
    def role_checker(
        request: Request,
        db: Session = Depends(get_db)
    ):
        # Keep legacy frontend routes accessible
        if not request.url.path.startswith("/api/"):
            return None

        credentials_error = HTTPException(
            status_code=401,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"}
        )

        authorization = request.headers.get("Authorization", "")

        if not authorization.startswith("Bearer "):
            raise credentials_error

        token = authorization[7:]
        payload = decode_access_token(token)

        if not payload:
            raise credentials_error

        try:
            user_id = int(payload.get("sub"))
        except (ValueError, TypeError):
            raise credentials_error

        role = payload.get("role")

        user = db.query(User).filter(
            User.id == user_id,
            User.is_active == 1
        ).first()

        if not user or user.role != role:
            raise credentials_error

        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to perform this action"
            )

        return user

    return role_checker
