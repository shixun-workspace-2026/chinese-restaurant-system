import csv
import os
from pathlib import Path

from pymysql.err import MySQLError

from app.core.security import hash_password
from app.db import business_day, one, transaction
from app.schemas.contracts import LotInput, RecipeReview
from app.services.staff import bind_lot, new_recipe

DRINKS = [("大麦茶",1200),("无糖乌龙茶",1200),("茉莉花茶",1400),
          ("桂花酸梅汤",1600),("鲜榨橙汁",2000),("苏打水",1000)]
DRINK_TASTES = {
    "DRINK-01": "茶香",
    "DRINK-02": "茶香",
    "DRINK-03": "茶香",
    "DRINK-04": "酸甜",
    "DRINK-05": "酸甜",
    "DRINK-06": "清淡",
}
STAPLES = (
    ("STAPLE-01", "YUE", "五常丝苗米饭", 500, "碗", ("清淡",), "常见主料参考：五常大米、清水。"),
    ("STAPLE-02", "SU", "扬州蛋炒饭", 2400, "份", ("咸鲜", "葱香"), "常见主料参考：米饭、鸡蛋、虾仁、火腿丁。门店核验线索：蛋类、甲壳类。"),
    ("STAPLE-03", "ZHE", "招牌葱油拌面", 2200, "碗", ("咸鲜", "葱香"), "常见主料参考：小麦面条、小葱、酱油。门店核验线索：复核酱油配料。"),
    ("STAPLE-04", "SU", "鲜肉小笼包", 2600, "笼", ("咸鲜", "清鲜"), "常见主料参考：猪前腿肉、面粉、皮冻。门店核验线索：复核调味料。"),
)
DEMO_PRICES = {"YUE-01":5800,"ZHE-01":6800,"ZHE-04":2200,"YUE-03":2400,"LU-03":1800,"CHUAN-02":6200}
DEMO_RECIPES = {
    "YUE-01":["鸡肉","姜","盐"],"ZHE-01":["草鱼","米醋","糖"],"ZHE-04":["春笋","酱油"],
    "YUE-03":["菌菇","豆腐皮","蔬菜"],"LU-03":["蒲菜","鸡高汤"],"CHUAN-02":["猪肉","蒜苗","豆瓣酱"],
    "SU-04":["嫩豆腐","清汤"],"CHUAN-03":["鸡肉","花生"],"HUI-04":["毛豆腐","菜油"],
    "YUE-02":["猪肉","菠萝"],"YUE-04":["水牛乳"],"YUE-05":["芒果","柚子","西米"],
    "GAN-05":["甲鱼","粉皮"],"ZHE-02":["河虾","龙井茶"],
    "LU-01":["黄河鲤鱼","米醋","白糖"],"CHUAN-01":["嫩豆腐","牛肉末","豆瓣酱"],
    "SU-03":["猪五花肉","马蹄","青菜心"],"SU-05":["黄鳝背肉","白胡椒","香醋"],
    "ZHE-05":["小黄鱼","豆腐衣","葱姜"],"MIN-01":["鲍鱼","海参","老母鸡高汤"],
    "MIN-02":["漳港海蚌","清鸡汤"],"MIN-03":["响螺片","红糟","冬笋"],
    "MIN-04":["猪里脊","荸荠","番茄酱"],"MIN-05":["长汀河田鸡","米酒","姜末"],
    "XIANG-01":["胖头鱼头","坛子剁椒","葱姜蒜"],"XIANG-02":["宁乡花猪肉","青椒","豆豉"],
    "XIANG-03":["猪五花肉","冰糖","八角"],"XIANG-04":["小仔鸡","子姜","米醋"],
    "XIANG-05":["黑臭豆腐","冬笋卤水","干辣椒"],"HUI-01":["鲜鳜鱼","五花肉","冬笋"],
    "HUI-02":["红烧肉","蛋饺","豆腐泡"],"HUI-03":["皖南咸肉","鲜冬笋"],
    "HUI-05":["高山冬笋","高汤"],"GAN-01":["宁都三黄鸡","米酒","生抽"],
    "GAN-02":["麻鸭","鲜鸭血","小米椒"],"GAN-03":["五花肉","余干辣椒","豆豉"],
    "GAN-04":["藜蒿","农家腊肉","干红椒"],
    "STAPLE-01":["五常大米","清水"],"STAPLE-02":["米饭","鸡蛋","虾仁","火腿丁"],
    "STAPLE-03":["小麦面条","小葱","老抽","生抽"],"STAPLE-04":["猪前腿肉","小麦面粉","高汤皮冻"],
}
PRESENT = {
    "CHUAN-03":("PEANUT",),"YUE-02":("PINEAPPLE",),"YUE-04":("DAIRY",),"YUE-05":("MANGO",),
    "GAN-05":("SOFTSHELL_TURTLE",),"ZHE-02":("CRUSTACEAN",),"SU-04":("SOY",),"YUE-03":("SOY",),
    "ZHE-04":("SOY",),"CHUAN-02":("SOY",),"HUI-04":("SOY",),"ZHE-01":("FRESHWATER_FISH",),
    "LU-01":("FRESHWATER_FISH",),"CHUAN-01":("SOY",),"SU-05":("FRESHWATER_FISH",),
    "ZHE-05":("MARINE_FISH","SOY"),"MIN-01":("MOLLUSC","SEA_CUCUMBER"),
    "MIN-02":("MOLLUSC",),"MIN-03":("MOLLUSC",),"XIANG-01":("FRESHWATER_FISH",),
    "XIANG-02":("SOY",),"XIANG-05":("SOY",),"HUI-01":("FRESHWATER_FISH",),
    "HUI-02":("SOY","EGG"),"GAN-01":("SOY",),"GAN-03":("SOY",),
    "STAPLE-02":("EGG","CRUSTACEAN"),"STAPLE-03":("SOY",),"STAPLE-04":("SOY",),
}


def bootstrap():
    if os.environ.get("DEMO_MODE") != "1":
        raise SystemExit("DEMO_MODE=1 is required to load example data")
    day = business_day()
    with transaction() as db:
        for username,role in (("staff","STAFF"),("staff2","STAFF"),("kitchen","KITCHEN"),("chef","KITCHEN")):
            if not one(db,"SELECT id FROM app_account WHERE username=%s",(username,)):
                db.execute("INSERT INTO app_account(username,password_hash,role) VALUES (%s,%s,%s)",
                           (username,hash_password(os.environ.get("DEMO_ACCOUNT_PASSWORD","table-demo-2026")),role))
        for username,phone in (("member","13800001101"),("member2","13800001102"),("member3","13800001103")):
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
            if taste := DRINK_TASTES.get(code):
                db.execute("""INSERT IGNORE INTO dish_taste (dish_id,taste_id,display_order)
                    SELECT d.id,t.id,1 FROM dish d JOIN taste_tag t ON t.name=%s
                    WHERE d.dish_code=%s AND NOT EXISTS (
                        SELECT 1 FROM dish_taste dt WHERE dt.dish_id=d.id
                    )""",(taste,code))
        for code,cuisine_code,name,price,unit,dish_tastes,ref_summary in STAPLES:
            db.execute("""INSERT IGNORE INTO dish (dish_code,cuisine_id,name,menu_category,meal_slot,price_fen,serving_unit)
                SELECT %s,id,%s,'STAPLE','EXTRA',%s,%s FROM cuisine WHERE cuisine_code=%s""",
                (code,name,price,unit,cuisine_code))
            for order,taste in enumerate(dish_tastes,1):
                db.execute("""INSERT IGNORE INTO dish_taste (dish_id,taste_id,display_order)
                    SELECT d.id,t.id,%s FROM dish d JOIN taste_tag t ON t.name=%s
                    WHERE d.dish_code=%s AND NOT EXISTS (
                        SELECT 1 FROM dish_taste dt WHERE dt.dish_id=d.id AND dt.taste_id=t.id
                    )""",(order,taste,code))
            db.execute("""INSERT INTO knowledge_entry(kind,dish_id,title,summary,source_url,is_customer_visible)
                SELECT 'CULINARY_REFERENCE',d.id,'门店主食风味参考',%s,'',TRUE FROM dish d
                WHERE d.dish_code=%s AND NOT EXISTS (
                    SELECT 1 FROM knowledge_entry k WHERE k.kind='CULINARY_REFERENCE' AND k.dish_id=d.id
                )""",(ref_summary,code))
        try:
            db.execute("""INSERT INTO dish_modifier_group (dish_id, group_name, is_required, max_select, display_order)
                SELECT d.id, '温度冰度', FALSE, 1, 1 FROM dish d
                WHERE d.dish_code IN ('DRINK-01', 'DRINK-02', 'DRINK-04')
                  AND NOT EXISTS (SELECT 1 FROM dish_modifier_group g WHERE g.dish_id=d.id AND g.group_name='温度冰度')""")
            db.execute("""INSERT INTO dish_modifier_option (group_id, option_name, price_delta_fen, is_default)
                SELECT g.id, v.opt_name, v.delta, v.is_def FROM dish_modifier_group g
                JOIN (
                    SELECT '热饮温润' AS opt_name, 0 AS delta, FALSE AS is_def
                    UNION ALL SELECT '常温', 0, TRUE
                    UNION ALL SELECT '少冰爽口', 0, FALSE
                    UNION ALL SELECT '陈皮柠檬增香', 300, FALSE
                ) v
                WHERE g.group_name='温度冰度'
                  AND NOT EXISTS (SELECT 1 FROM dish_modifier_option o WHERE o.group_id=g.id AND o.option_name=v.opt_name)""")
        except MySQLError:
            pass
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
            flags=list(PRESENT.get(code,()))
            checked=["PEANUT"] if "PEANUT" not in flags else []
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
