"""Залежності FastAPI: поточний користувач за JWT, серіалізація numpy-результатів."""
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import ROLE_ADMIN, User

bearer = HTTPBearer(auto_error=False)


def optional_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer),
                  db: Session = Depends(get_db)) -> User | None:
    uid = decode_access_token(cred.credentials) if cred else None
    user = db.get(User, uid) if uid else None
    return user if user and user.is_active and not user.is_community else None


def current_user(user: User | None = Depends(optional_user)) -> User:
    if user is None:
        raise HTTPException(401, "Потрібна авторизація")
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    """RBAC: операція доступна лише ролі адміністратора."""
    if user.role != ROLE_ADMIN:
        raise HTTPException(403, "Недостатньо прав")
    return user


def to_plain(x):
    """Перетворює numpy-типи на стандартні типи Python для серіалізації в JSON."""
    if isinstance(x, dict):
        return {k: to_plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [to_plain(v) for v in x]
    if hasattr(x, "item"):
        return x.item()
    return x
