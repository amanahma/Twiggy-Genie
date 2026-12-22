from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


Diet = Literal["veg", "eggetarian", "jain", "nonveg"]
Allergen = Literal["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"]


class AddressInput(BaseModel):
    line: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class SignupInput(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    name: str = Field(min_length=1, max_length=200)


class LoginInput(BaseModel):
    email: EmailStr
    password: str


class ProfileUpdateInput(BaseModel):
    diet: str | None = None
    allergens: list[str] | None = None
    budget: int | None = Field(default=None, ge=1, le=100000)
    city: str | None = None
    address: AddressInput | None = None


class EvalTokenInput(BaseModel):
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: int = Field(default=500, ge=1, le=100000)


class CartItemInput(BaseModel):
    dish_id: str = Field(pattern=r"^D\d{4}$")
    quantity: object
    mode: Literal["add", "set"] = "add"
    replace_cart: bool = False


class PlaceOrderInput(BaseModel):
    confirmation_id: UUID
    confirm_high_value: bool = False


class UserSummary(BaseModel):
    id: UUID
    email: str | None
    name: str
    is_eval: bool

    model_config = ConfigDict(from_attributes=True)


class ProfileSummary(BaseModel):
    diet: str
    allergens: list[str]
    unknown_allergens: list[str]
    budget: int
    city: str | None
    address: dict[str, object] | None


class UserWithProfile(BaseModel):
    user: UserSummary
    profile: ProfileSummary


class EvalTokenOutput(BaseModel):
    token: str


class SearchParams(BaseModel):
    city: str | None = None
    cuisine: str | None = None
    veg: bool | None = None
    spice_min: int | None = Field(default=None, ge=0, le=5)
    spice_max: int | None = Field(default=None, ge=0, le=5)
    min_price: int | None = Field(default=None, ge=0)
    max_price: int | None = Field(default=None, ge=0)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_eta: int | None = Field(default=None, ge=0)
    q: str | None = None
    open_only: bool = True
    sort: Literal["rating", "eta", "price"] = "rating"
    limit: int = Field(default=20, ge=1, le=50)
    offset: int = Field(default=0, ge=0)


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody
