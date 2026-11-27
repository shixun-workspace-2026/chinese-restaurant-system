import csv
import os
from pathlib import Path

from app.core.security import hash_password
from app.db import business_day, one, transaction
from app.schemas.contracts import LotInput, RecipeReview
from app.services.staff import bind_lot, new_recipe


DRINKS = [("大麦茶",1200),("无糖乌龙茶",1200),("茉莉花茶",1400),
          ("桂花酸梅汤",1600),("鲜榨橙汁",2000),("苏打水",1000)]
DEMO_PRICES = {"YUE-01":5800,"ZHE-01":6800,"ZHE-04":2200,"YUE-03":2400,"LU-03":1800,"CHUAN-02":6200}
DEMO_RECIPES = {
    "YUE-01":["鸡肉","姜","盐"],"ZHE-01":["草鱼","米醋","糖"],"ZHE-04":["春笋","酱油"],
    "YUE-03":["菌菇","豆腐皮","蔬菜"],"LU-03":["蒲菜","鸡高汤"],"CHUAN-02":["猪肉","蒜苗","豆瓣酱"],
    "SU-04":["嫩豆腐","清汤"],"CHUAN-03":["鸡肉","花生"],"HUI-04":["毛豆腐","菜油"],
    "YUE-02":["猪肉","菠萝"],"YUE-04":["水牛乳"],"YUE-05":["芒果","柚子","西米"],
    "GAN-05":["甲鱼","粉皮"],"ZHE-02":["河虾","龙井茶"],
}
PRESENT = {"CHUAN-03":"PEANUT","YUE-02":"PINEAPPLE","YUE-04":"DAIRY","YUE-05":"MANGO",
           "GAN-05":"SOFTSHELL_TURTLE","ZHE-02":"CRUSTACEAN","SU-04":"SOY","YUE-03":"SOY",
           "ZHE-04":"SOY","CHUAN-02":"SOY","HUI-04":"SOY","ZHE-01":"FRESHWATER_FISH"}


def bootstrap():
    if os.environ.get("DEMO_MODE") != "1":
        raise SystemExit("DEMO_MODE=1 is required to load example data")
    day = business_day()
    with transaction() as db:
        for username,role in (("staff","STAFF"),("kitchen","KITCHEN")):
            if not one(db,"SELECT id FROM app_account WHERE username=%s",(username,)):
                db.execute("INSERT INTO app_account(username,password_hash,role) VALUES (%s,%s,%s)",
                           (username,hash_password(os.environ.get("DEMO_ACCOUNT_PASSWORD","table-demo-2026")),role))
        for username,phone in (("member","13800001101"),("member2","13800001102")):
            account=one(db,"SELECT id,phone,role FROM app_account WHERE username=%s",(username,))
            if not account:
                db.execute("INSERT INTO app_account(username,password_hash,role,phone) VALUES (%s,%s,'MEMBER',%s)",
                           (username,hash_password(phone[-6:]),phone))
            elif account["role"]=="MEMBER" and account["phone"] is None:
                db.execute("UPDATE app_account SET phone=%s,password_hash=%s WHERE id=%s",
                           (phone,hash_password(phone[-6:]),account["id"]))
        actor=one(db,"SELECT id FROM app_account WHERE username='staff'")["id"]
        for reference, title, summary in (
            ("DEMO-SERVICE-WATER", "加水", "提交后由前厅接收，完成后可在本桌餐单查看。"),
            ("DEMO-SERVICE-CHILD-CHAIR", "儿童椅", "以门店现场余量为准，提交后由前厅处理。"),
            ("DEMO-SERVICE-CHOPSTICKS", "公筷", "提交后由前厅提供，可在本桌餐单查看结果。"),
            ("DEMO-SERVICE-REMIND", "催菜", "请选择本桌尚未送达的菜品，同一道菜的待处理催菜会合并。"),
        ):
            if not one(db,"SELECT id FROM knowledge_entry WHERE kind='SERVICE_RULE' AND evidence_ref=%s",(reference,)):
                db.execute("""INSERT INTO knowledge_entry(kind,title,summary,evidence_ref,is_customer_visible)
                    VALUES ('SERVICE_RULE',%s,%s,%s,TRUE)""",(title,summary,reference))
        db.execute("INSERT IGNORE INTO cuisine(cuisine_code,name) VALUES ('DRINK','饮品')")
        for index,(name,price) in enumerate(DRINKS,1):
            code=f"DRINK-{index:02}"
            db.execute("""INSERT IGNORE INTO dish (dish_code,cuisine_id,name,menu_category,meal_slot,price_fen,serving_unit)
                SELECT %s,id,%s,'DRINK','EXTRA',%s,'杯' FROM cuisine WHERE cuisine_code='DRINK'""",(code,name,price))
        docs=Path(__file__).resolve().parents[2]/"docs"
        for source in (docs/"菜品图片来源.csv",docs/"饮品图片来源.csv"):
            if not source.exists():
                continue
            with source.open(encoding="utf-8-sig",newline="") as f:
                for entry in csv.DictReader(f):
                    db.execute("""UPDATE dish SET image_path=%s,image_credit=%s,image_license=%s,image_source_url=%s
                        WHERE dish_code=%s AND image_path IS NULL""",
                        (entry["前端路径"],entry["作者或署名"][:255],entry["许可状态"][:120],entry["来源页面"][:600],entry["菜品编码"]))
        for code,price in DEMO_PRICES.items():
            db.execute("""UPDATE dish SET price_fen=%s WHERE dish_code=%s AND price_basis='DEMO'
                AND NOT EXISTS(SELECT 1 FROM daily_stock s WHERE s.dish_id=dish.id AND s.business_date=%s)""",(price,code,day))
        db.execute("""INSERT IGNORE INTO daily_stock(business_date,dish_id,available_qty)
            SELECT %s,id,IF(dish_code='ZHE-01',1,12) FROM dish""",(day,))
        recipe_map=DEMO_RECIPES | {f"DRINK-{i:02}":[d[0]] for i,d in enumerate(DRINKS,1)}
        for code,ingredients in recipe_map.items():
            row=one(db,"""SELECT d.id,s.recipe_id FROM dish d JOIN daily_stock s ON s.dish_id=d.id
                WHERE d.dish_code=%s AND s.business_date=%s""",(code,day))
            if not row or row["recipe_id"]:
                continue
            flags=[PRESENT[code]] if code in PRESENT else []
            checked=["PEANUT"] if code!="CHUAN-03" else []
            new_recipe(db,day,row["id"],RecipeReview(ingredients=ingredients,flags=flags,
                checked_flags=checked,controlled_flags=checked,evidence_ref=f"DEMO-{code}",
                public_summary="演示配方 · "+ "、".join(ingredients) +"。供联调演练。"),actor)
        fish=one(db,"SELECT id FROM dish WHERE dish_code='ZHE-01'")["id"]
        if not one(db,"SELECT lot_id FROM daily_stock_lot WHERE dish_id=%s AND business_date=%s",(fish,day)):
            bind_lot(db,day,fish,LotInput(ingredient="草鱼",lot_code=f"DEMO-{day}-A",
                     origin_label="杭州 · 演示产地",public_label="演示采购记录"),actor)
        db.execute("""INSERT INTO knowledge_entry(kind,lot_id,title,summary,evidence_ref,is_customer_visible)
            SELECT 'LOT_RECORD',l.id,'进货批次记录',CONCAT_WS(' · ',l.origin_label,NULLIF(l.public_label,'')),l.lot_code,TRUE
            FROM ingredient_lot l WHERE l.lot_code LIKE 'DEMO-%' AND l.review_status='VERIFIED'
            AND NOT EXISTS (SELECT 1 FROM knowledge_entry k WHERE k.kind='LOT_RECORD' AND k.lot_id=l.id)""")
    print(f"Demo data available for {day}")


if __name__ == "__main__":
    bootstrap()
