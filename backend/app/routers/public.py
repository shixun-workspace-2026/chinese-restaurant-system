import os

from fastapi import APIRouter

from app.db import business_day, one, transaction
from app.services import agent, menu, tastes

router = APIRouter()


@router.get("/catalog")
def public_catalog():
    day = business_day()
    fields = (
        "id",
        "dish_code",
        "name",
        "cuisine",
        "menu_category",
        "meal_slot",
        "price_fen",
        "serving_unit",
        "image_path",
        "image_license",
        "available_qty",
        "is_listed",
        "version_no",
        "stock_updated_at",
        "issue",
        "composition",
        "tastes",
        "taste_groups",
        "allergens",
        "verified_recipe",
        "modifier_groups",
    )
    with transaction() as db:
        dishes = [{field: row[field] for field in fields} for row in menu.menu_rows(db, day)]
        groups = tastes.catalog(db)
    return {
        "dishes": dishes,
        "taste_groups": groups,
        "business_date": day,
        "demo": os.environ.get("DEMO_MODE") == "1",
        "engine_mode": agent.model_status()["mode"],
    }


@router.get("/health")
def health():
    with transaction() as db:
        one(db, "SELECT 1")
    return {
        "status": "ok",
        "business_date": business_day(),
        "demo": os.environ.get("DEMO_MODE") == "1",
        "engine_mode": agent.model_status()["mode"],
        "db_pool": True,
    }
