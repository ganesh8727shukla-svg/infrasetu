from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    userId: str = Field(
        min_length=1
    )

    password: str = Field(
        min_length=1
    )

    role: str = Field(
        pattern=r"^(admin|citizen|contractor)$"
    )


class RegisterRequest(BaseModel):
    name: str = Field(
        min_length=2,
        max_length=150,
    )

    password: str = Field(
        min_length=8,
        max_length=128,
    )

    # Government officers cannot register
    # through the public registration form.
    # Only citizens and contractors can register.
    role: str = Field(
        pattern=r"^(citizen|contractor)$"
    )

    # Organisation / company name.
    # Optional for citizens.
    # Required for contractors.
    organisation: str | None = Field(
        default=None,
        max_length=200,
    )

    # Operating district.
    # Used by contractors.
    district: str | None = Field(
        default=None,
        max_length=100,
    )

    # Contractor registration / license number. Authority-specific formats vary.
    licenseNumber: str | None = Field(
        default=None,
        min_length=5,
        max_length=100,
    )


class UserOut(BaseModel):
    model_config = ConfigDict(
        from_attributes=True
    )

    id: str
    name: str
    role: str
    organisation: str | None = None


class LoginResponse(BaseModel):
    access_token: str
    user: UserOut