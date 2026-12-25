from pydantic import BaseModel, Field


class DhanCredentialsRequest(BaseModel):
    """Dhan client id and access token. They are encrypted before storage."""

    client_id: str = Field(min_length=1)
    access_token: str = Field(min_length=1)
