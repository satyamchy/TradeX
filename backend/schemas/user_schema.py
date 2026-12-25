from pydantic import BaseModel, Field


class CreateUserRequest(BaseModel):
    """A new account. The password is hashed before it is stored."""

    username: str = Field(min_length=1)
    password: str = Field(min_length=8)
    role: str


class UpdateUserRequest(BaseModel):
    """Role or disabled flag. Omitted fields stay as they are."""

    role: str | None = None
    disabled: bool | None = None
