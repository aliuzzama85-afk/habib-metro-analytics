from pydantic import BaseModel
from typing import Optional


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    user_id: Optional[str] = None
    email: Optional[str] = None
    role: Optional[str] = None


class RefreshRequest(BaseModel):
    refresh_token: str


class MFAEnableResponse(BaseModel):
    secret: str
    qr_uri: str
    message: str


class MFAVerifyRequest(BaseModel):
    token: str


class MFADisableRequest(BaseModel):
    token: str
