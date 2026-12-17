from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend import models, schemas
from backend.config import get_server_gemini_api_key
from backend.auth import hash_password, verify_password, create_access_token, get_current_user

router = APIRouter(prefix="/api/auth", tags=["Autenticação"])


def mask_api_key(raw_key: str | None) -> str | None:
    key = (raw_key or "").strip()
    if not key:
        return None
    if len(key) >= 10:
        return f"{key[:4]}••••{key[-4:]}"
    return "••••"


def build_user_response(user: models.User) -> schemas.UserResponse:
    res = schemas.UserResponse.model_validate(user)
    raw_user_key = (getattr(user, "gemini_api_key", None) or "").strip()
    has_user_key = bool(raw_user_key)
    server_configured = bool(get_server_gemini_api_key())
    res.has_gemini_api_key = has_user_key
    res.gemini_api_key_masked = mask_api_key(raw_user_key)
    res.server_gemini_configured = server_configured
    res.ai_available = has_user_key or server_configured
    return res

@router.post("/register", response_model=schemas.TokenResponse, status_code=status.HTTP_201_CREATED)
def register(user_in: schemas.UserRegister, db: Session = Depends(get_db)):
    clean_email = user_in.email.strip().lower()
    # Verify if email already registered
    existing_user = db.query(models.User).filter(models.User.email == clean_email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este e-mail já está cadastrado no sistema."
        )

    # Create user with clean slate (0 printers, 0 filaments, 0 projects)
    new_user = models.User(
        email=clean_email,
        password_hash=hash_password(user_in.password),
        full_name=user_in.full_name,
        company_name=user_in.company_name,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    # Issue JWT
    token = create_access_token(data={"sub": str(new_user.id)})
    return schemas.TokenResponse(
        access_token=token,
        token_type="bearer",
        user=build_user_response(new_user)
    )

@router.post("/login", response_model=schemas.TokenResponse)
def login(login_in: schemas.UserLogin, db: Session = Depends(get_db)):
    clean_email = login_in.email.strip().lower()
    user = db.query(models.User).filter(models.User.email == clean_email).first()
    if not user or not verify_password(login_in.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou senha incorretos."
        )

    token = create_access_token(data={"sub": str(user.id)})
    return schemas.TokenResponse(
        access_token=token,
        token_type="bearer",
        user=build_user_response(user)
    )

@router.get("/me", response_model=schemas.UserResponse)
def get_me(current_user: models.User = Depends(get_current_user)):
    return build_user_response(current_user)

@router.put("/preferences", response_model=schemas.UserResponse)
def update_preferences(
    prefs: schemas.UserPreferencesUpdate,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    update_data = prefs.model_dump(exclude_unset=True)
    if "gemini_api_key" in update_data:
        cleaned_key = (update_data["gemini_api_key"] or "").strip()
        update_data["gemini_api_key"] = cleaned_key or None

    for field, value in update_data.items():
        setattr(current_user, field, value)

    db.commit()
    db.refresh(current_user)
    return build_user_response(current_user)
