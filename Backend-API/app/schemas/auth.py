from email.headerregistry import Address
from email.errors import MessageError
from typing import Annotated
from pydantic import AfterValidator, BaseModel, Field, field_validator
from typing import Optional
from datetime import datetime


def validate_email(value: str) -> str:
    value = value.strip()
    try:
        address = Address(addr_spec=value)
        domain = address.domain.encode("idna").decode("ascii").lower()
    except (ValueError, MessageError, UnicodeError) as exc:
        raise ValueError("Invalid email address") from exc
    labels = domain.split(".")
    if (not address.username or len(labels) < 2 or len(address.username.encode()) > 64
            or any(not label or len(label) > 63 or label.startswith("-") or label.endswith("-")
                   or not label.replace("-", "").isalnum() for label in labels)):
        raise ValueError("Invalid email address")
    return Address(username=address.username, domain=domain).addr_spec


EmailAddress = Annotated[str, Field(max_length=254), AfterValidator(validate_email)]


class SignUpRequest(BaseModel):
    username: str
    email: EmailAddress
    password: str

    @field_validator("password")
    @classmethod
    def password_strength(cls, v):
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Password must fit within 72 UTF-8 bytes")
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v

    @field_validator("username")
    @classmethod
    def username_nonempty(cls, v):
        if not v.strip():
            raise ValueError("Username cannot be blank")
        return v.strip()


class LoginRequest(BaseModel):
    email: EmailAddress
    password: str


class ForgotPasswordRequest(BaseModel):
    email: EmailAddress


class NewPassword(BaseModel):
    new_password: str

    @field_validator("new_password")
    @classmethod
    def pw_length(cls, v):
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Password must fit within 72 UTF-8 bytes")
        if len(v) < 8:
            raise ValueError("New password must be at least 8 characters")
        return v


class ChangePasswordRequest(NewPassword):
    current_password: str


class ResetPasswordRequest(NewPassword):
    token: str = Field(min_length=40, max_length=128)


class UserOut(BaseModel):
    id: int
    username: str
    email: str
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class AuthResponse(BaseModel):
    message: str
    success: bool
    user: Optional[UserOut] = None
    token: Optional[str] = None
