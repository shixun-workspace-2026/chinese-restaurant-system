from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class PhoneInput(BaseModel):
    phone: str = Field(pattern=r"^1[3-9][0-9]{9}$")


class MemberLogin(PhoneInput):
    password: str = Field(min_length=1,max_length=128)


class MemberRegister(PhoneInput):
    password: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def validate_password(self):
        if self.password is not None and self.password != "" and len(self.password) < 6:
            raise ValueError("密码至少需要 6 位")
        return self


class MemberPasswordChange(BaseModel):
    old_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=6, max_length=128)


class OpenTable(BaseModel):
    model_config = ConfigDict(json_schema_extra={"example": {"guest_count": 4}})

    guest_count: int = Field(default=4, ge=1, le=20)


class JoinTable(BaseModel):
    model_config = ConfigDict(extra="forbid",json_schema_extra={"example": {}})

    table_code: str | None = Field(default=None,pattern=r"^[A-Za-z0-9_-]{1,24}$")
    invite: str | None = Field(default=None,pattern=r"^[1-9][0-9]{0,18}\.[0-9a-f]{64}$")
    request_id: str | None = Field(default=None,pattern=r"^[0-9a-f]{32}$")

    @model_validator(mode="after")
    def require_invitation_table(self):
        if self.invite and not self.table_code:
            raise ValueError("二维码缺少餐桌信息")
        return self


class Exclusion(BaseModel):
    code: str = Field(max_length=32)
    kind: Literal["ALLERGY", "AVOID"] = "ALLERGY"


class VisitSettings(BaseModel):
    guest_count: int = Field(ge=1, le=20)
    budget_fen: int | None = Field(default=None, ge=1, le=1_000_000)
    dining_context: str = Field(default="", max_length=40)
    taste_ids: list[int] = Field(default_factory=list, max_length=8)
    avoid_spicy: bool = False
    exclusions: list[Exclusion] = Field(default_factory=list, max_length=20)


class Line(BaseModel):
    dish_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=20)
    note: str = Field(default="", max_length=120)
    acknowledge_conflicts: bool = False
    modifier_option_ids: list[int] = Field(default_factory=list, max_length=8)


class AgentConfigUpdate(BaseModel):
    base_url: str = Field(default="", max_length=240)
    model_name: str = Field(default="", max_length=120)
    api_key: str | None = Field(default=None, max_length=256)
    keep_existing_key: bool = True


class DraftInput(BaseModel):
    draft_id: int | None = None
    draft_version: int = Field(default=0, ge=0)
    items: list[Line] = Field(max_length=20)

    @model_validator(mode="after")
    def unique_items(self):
        if len(self.items) != len({item.dish_id for item in self.items}):
            raise ValueError("菜品重复，请合并数量")
        return self


class Submit(BaseModel):
    model_config = ConfigDict(json_schema_extra={"example": {
        "draft_id": 1, "draft_version": 1, "request_id": "demo-request-001",
    }})

    draft_id: int = Field(gt=0)
    draft_version: int = Field(gt=0)
    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{8,64}$")


class Action(BaseModel):
    expected_version: int = Field(gt=0)
    reason: str = Field(default="", max_length=140)


class CloseTable(Action):
    payment_confirmed: bool = False


class StockUpdate(BaseModel):
    available_qty: int = Field(ge=0, le=9999)
    price_fen: int = Field(ge=1, le=1_000_000)
    is_listed: bool
    version_no: int = Field(ge=0)


class RecipeReview(BaseModel):
    public_summary: str = Field(min_length=3, max_length=500)
    evidence_ref: str = Field(min_length=2, max_length=160)
    ingredients: list[str] = Field(min_length=1, max_length=20)
    sauces: list[str] = Field(default_factory=list, max_length=20)
    stocks: list[str] = Field(default_factory=list, max_length=20)
    flags: list[str] = Field(default_factory=list, max_length=20)
    controlled_flags: list[str] = Field(default_factory=list, max_length=20)
    checked_flags: list[str] = Field(default_factory=list, max_length=20)


class LotInput(BaseModel):
    ingredient: str = Field(min_length=1, max_length=80)
    lot_code: str = Field(min_length=1, max_length=64)
    origin_label: str = Field(min_length=1, max_length=120)
    public_label: str = Field(default="", max_length=255)


class Ask(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    request_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{8,64}$")


class Recommend(BaseModel):
    returned_batch_id: int | None = Field(default=None, gt=0)
    dish_id: int | None = Field(default=None, gt=0)


class ServiceInput(BaseModel):
    request_kind: Literal["WATER", "CHILD_CHAIR", "SERVING_CHOPSTICKS", "REMIND_DISH", "OTHER", "CHECKOUT"]
    order_item_id: int | None = Field(default=None, gt=0)


class Preferences(BaseModel):
    taste_ids: list[int] = Field(default_factory=list, max_length=8)
