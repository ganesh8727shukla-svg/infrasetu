import re
import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models import User, Contractor
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    UserOut,
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


# ============================================================
# USER ID GENERATOR
# ============================================================

def generate_user_id(
    db: Session,
    prefix: str,
) -> str:
    """
    Generate a unique user ID.

    Citizen:
        USR-XXXXXXXX

    Contractor:
        CON-XXXXXXXX
    """

    while True:
        user_id = (
            f"{prefix}-"
            f"{secrets.token_hex(4).upper()}"
        )

        if db.get(User, user_id) is None:
            return user_id


# ============================================================
# LOGIN
# ============================================================

@router.post(
    "/login",
    response_model=LoginResponse,
)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
):
    user = db.get(
        User,
        payload.userId,
    )

    # --------------------------------------------------------
    # USER DOES NOT EXIST
    # --------------------------------------------------------

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    # --------------------------------------------------------
    # PASSWORD CHECK
    # --------------------------------------------------------

    if not verify_password(
        payload.password,
        user.password_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    # --------------------------------------------------------
    # ROLE CHECK
    # --------------------------------------------------------

    if user.role != payload.role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Role does not match account",
        )

    # --------------------------------------------------------
    # SUCCESS
    # --------------------------------------------------------

    return LoginResponse(
        access_token=create_access_token(
            user.id,
            user.role,
        ),
        user=user,
    )


# ============================================================
# REGISTER
# ============================================================

@router.post(
    "/register",
    response_model=LoginResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
):
    name = payload.name.strip()

    # --------------------------------------------------------
    # NAME VALIDATION
    # --------------------------------------------------------

    if len(name) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Name must contain at least 2 characters",
        )

    # ========================================================
    # CITIZEN REGISTRATION
    # ========================================================

    if payload.role == "citizen":

        # Generate:
        # USR-XXXXXXXX

        user_id = generate_user_id(
            db,
            "USR",
        )

        user = User(
            id=user_id,
            name=name,
            role="citizen",
            organisation=(
                payload.organisation.strip()
                if payload.organisation
                else "Citizen"
            ),
            password_hash=hash_password(
                payload.password
            ),
        )

        db.add(user)
        db.commit()
        db.refresh(user)

        # ----------------------------------------------------
        # RETURN CREATED CITIZEN
        # ----------------------------------------------------

        return LoginResponse(
            access_token=create_access_token(
                user.id,
                user.role,
            ),
            user=user,
        )

    # ========================================================
    # CONTRACTOR REGISTRATION
    # ========================================================

    if payload.role == "contractor":

        # ----------------------------------------------------
        # ORGANISATION
        # ----------------------------------------------------

        if not payload.organisation:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Organisation is required for contractors",
            )

        organisation = payload.organisation.strip()

        if len(organisation) < 2:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Organisation name is invalid",
            )

        # ----------------------------------------------------
        # DISTRICT
        # ----------------------------------------------------

        if not payload.district:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="District is required for contractors",
            )

        district = payload.district.strip()

        if len(district) < 2:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="District is invalid",
            )

        # ----------------------------------------------------
        # LICENSE NUMBER
        # ----------------------------------------------------

        if not payload.licenseNumber:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="License number is required for contractors",
            )

        license_number = (
            payload.licenseNumber
            .strip()
            .upper()
        )

        # Expected format:
        #
        # LIC-MH-2026-0001
        #
        # LIC-
        # MH
        # -
        # 2026
        # -
        # 0001

        license_pattern = (
            r"^LIC-[A-Z]{2}-\d{4}-\d{4}$"
        )

        if not re.match(
            license_pattern,
            license_number,
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "Invalid license number format. "
                    "Use format: LIC-MH-2026-0001"
                ),
            )

        # ----------------------------------------------------
        # GENERATE CONTRACTOR ID
        # ----------------------------------------------------

        # Generate:
        # CON-XXXXXXXX

        user_id = generate_user_id(
            db,
            "CON",
        )

        # ----------------------------------------------------
        # CREATE USER
        # ----------------------------------------------------

        user = User(
            id=user_id,
            name=name,
            role="contractor",
            organisation=organisation,
            password_hash=hash_password(
                payload.password
            ),
        )

        db.add(user)

        # ----------------------------------------------------
        # CREATE CONTRACTOR PROFILE
        # ----------------------------------------------------

        contractor = Contractor(
            id=user_id,
            user_id=user_id,
            name=organisation,
            license_status="ACTIVE",
            district=district,
        )

        db.add(contractor)

        # ----------------------------------------------------
        # SAVE
        # ----------------------------------------------------

        db.commit()
        db.refresh(user)

        # ----------------------------------------------------
        # RETURN CREATED CONTRACTOR
        # ----------------------------------------------------

        return LoginResponse(
            access_token=create_access_token(
                user.id,
                user.role,
            ),
            user=user,
        )

    # ========================================================
    # INVALID ROLE
    # ========================================================

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Invalid registration role",
    )


# ============================================================
# CURRENT USER
# ============================================================

@router.get(
    "/me",
    response_model=UserOut,
)
def me(
    user: User = Depends(get_current_user),
):
    return user


# ============================================================
# LOGOUT
# ============================================================

@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
)
def logout():
    return None