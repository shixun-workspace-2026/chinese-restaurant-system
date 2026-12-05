-- 餐厅 PBL 初始数据。对已执行 001_schema.sql 的空库运行一次。

-- 45 道菜为项目试算。食材线索只存入公开资料，不生成门店核验、实际库存或采购记录。

SET NAMES utf8mb4 COLLATE utf8mb4_0900_ai_ci;
START TRANSACTION;

INSERT INTO cuisine (cuisine_code, name) VALUES
    ('LU', '鲁菜'),
    ('CHUAN', '川菜'),
    ('YUE', '粤菜'),
    ('SU', '苏菜'),
    ('ZHE', '浙菜'),
    ('MIN', '闽菜'),
    ('XIANG', '湘菜'),
    ('HUI', '徽菜'),
    ('GAN', '赣菜');

INSERT INTO taste_tag (name) VALUES
    ('酸甜'),
    ('酱香'),
    ('咸鲜'),
    ('葱香'),
    ('麻辣'),
    ('微辣'),
    ('清淡'),
    ('甜口'),
    ('奶香'),
    ('果香'),
    ('清鲜'),
    ('蒜香'),
    ('茶香'),
    ('咸甜'),
    ('糟香'),
    ('鲜辣'),
    ('咸香'),
    ('酸辣'),
    ('香辣'),
    ('发酵香'),
    ('笋香'),
    ('腊香');

INSERT INTO food_flag (flag_code, name) VALUES
    ('DAIRY', '乳类'),
    ('SOY', '大豆制品'),
    ('FRESHWATER_FISH', '淡水鱼'),
    ('MARINE_FISH', '海水鱼'),
    ('CRUSTACEAN', '甲壳类'),
    ('MOLLUSC', '软体类'),
    ('SEA_CUCUMBER', '海参'),
    ('SOFTSHELL_TURTLE', '甲鱼'),
    ('MANGO', '芒果'),
    ('PINEAPPLE', '菠萝'),
    ('POLLEN', '花粉'),
    ('PEANUT', '花生'),
    ('EGG', '蛋类');

INSERT INTO dining_table (table_code, display_name) VALUES
    ('T01', '01 桌'),
    ('T02', '02 桌');

INSERT INTO food_flag_alias (alias_name, food_flag_id)
SELECT x.label, f.id FROM (
    SELECT '牛乳' AS label, 'DAIRY' AS code
    UNION ALL SELECT '牛奶' AS label, 'DAIRY' AS code
    UNION ALL SELECT '水牛奶' AS label, 'DAIRY' AS code
    UNION ALL SELECT '水牛乳' AS label, 'DAIRY' AS code
    UNION ALL SELECT '乳制品' AS label, 'DAIRY' AS code
    UNION ALL SELECT '大豆' AS label, 'SOY' AS code
    UNION ALL SELECT '黄豆' AS label, 'SOY' AS code
    UNION ALL SELECT '豆制品' AS label, 'SOY' AS code
    UNION ALL SELECT '豆腐' AS label, 'SOY' AS code
    UNION ALL SELECT '豆腐皮' AS label, 'SOY' AS code
    UNION ALL SELECT '豆豉' AS label, 'SOY' AS code
    UNION ALL SELECT '河鱼' AS label, 'FRESHWATER_FISH' AS code
    UNION ALL SELECT '海鱼' AS label, 'MARINE_FISH' AS code
    UNION ALL SELECT '虾' AS label, 'CRUSTACEAN' AS code
    UNION ALL SELECT '虾仁' AS label, 'CRUSTACEAN' AS code
    UNION ALL SELECT '蟹' AS label, 'CRUSTACEAN' AS code
    UNION ALL SELECT '贝类' AS label, 'MOLLUSC' AS code
    UNION ALL SELECT '贝螺' AS label, 'MOLLUSC' AS code
    UNION ALL SELECT '海蚌' AS label, 'MOLLUSC' AS code
    UNION ALL SELECT '香螺' AS label, 'MOLLUSC' AS code
    UNION ALL SELECT '海参类' AS label, 'SEA_CUCUMBER' AS code
    UNION ALL SELECT '鳖' AS label, 'SOFTSHELL_TURTLE' AS code
    UNION ALL SELECT '团鱼' AS label, 'SOFTSHELL_TURTLE' AS code
    UNION ALL SELECT '凤梨' AS label, 'PINEAPPLE' AS code
    UNION ALL SELECT '黄梨' AS label, 'PINEAPPLE' AS code
    UNION ALL SELECT '蜂花粉' AS label, 'POLLEN' AS code
    UNION ALL SELECT '落花生' AS label, 'PEANUT' AS code
    UNION ALL SELECT '鸡蛋' AS label, 'EGG' AS code
    UNION ALL SELECT '蛋清' AS label, 'EGG' AS code
) AS x JOIN food_flag AS f ON f.flag_code = x.code;

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'LU-01', id, '糖醋鲤鱼', 'MAIN', 'MEAT', 6800, '例'
FROM cuisine WHERE cuisine_code = 'LU';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'LU-01' AND t.name = '酸甜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '山东宣传网｜跟着孔子游山东，畅享齐风鲁韵', '常见主料参考：鲤鱼。门店核验线索：淡水鱼。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.sdxc.gov.cn/fzgg/whsyfz/202409/t20240927_14869169.htm', TRUE
FROM dish WHERE dish_code = 'LU-01';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'LU-02', id, '九转大肠', 'MAIN', 'MEAT', 6200, '例'
FROM cuisine WHERE cuisine_code = 'LU';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'LU-02' AND t.name = '酸甜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'LU-02' AND t.name = '酱香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '山东宣传网｜跟着孔子游山东，畅享齐风鲁韵', '常见主料参考：猪大肠。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.sdxc.gov.cn/fzgg/whsyfz/202409/t20240927_14869169.htm', TRUE
FROM dish WHERE dish_code = 'LU-02';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'LU-03', id, '奶汤蒲菜', 'SOUP', 'SOUP', 3600, '例'
FROM cuisine WHERE cuisine_code = 'LU';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'LU-03' AND t.name = '咸鲜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '山东宣传网｜跟着孔子游山东，畅享齐风鲁韵', '常见主料参考：蒲菜、高汤。门店核验线索：复核高汤是否使用乳制品。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.sdxc.gov.cn/fzgg/whsyfz/202409/t20240927_14869169.htm', TRUE
FROM dish WHERE dish_code = 'LU-03';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'LU-04', id, '葱烧海参', 'MAIN', 'MEAT', 9800, '例'
FROM cuisine WHERE cuisine_code = 'LU';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'LU-04' AND t.name = '咸鲜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'LU-04' AND t.name = '葱香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '山东宣传网｜跟着孔子游山东，畅享齐风鲁韵', '常见主料参考：海参、大葱。门店核验线索：海参（棘皮类）。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.sdxc.gov.cn/fzgg/whsyfz/202409/t20240927_14869169.htm', TRUE
FROM dish WHERE dish_code = 'LU-04';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'LU-05', id, '爆炒腰花', 'MAIN', 'MEAT', 5200, '例'
FROM cuisine WHERE cuisine_code = 'LU';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'LU-05' AND t.name = '咸鲜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '山东宣传网｜跟着孔子游山东，畅享齐风鲁韵', '常见主料参考：猪腰。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.sdxc.gov.cn/fzgg/whsyfz/202409/t20240927_14869169.htm', TRUE
FROM dish WHERE dish_code = 'LU-05';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'CHUAN-01', id, '麻婆豆腐', 'MAIN', 'MEAT', 3200, '例'
FROM cuisine WHERE cuisine_code = 'CHUAN';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'CHUAN-01' AND t.name = '麻辣';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '四川人大网｜川菜报道', '常见主料参考：豆腐、牛肉末（传统版本）。门店核验线索：大豆制品。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.scspc.gov.cn/dbfc/202305/154903.html', TRUE
FROM dish WHERE dish_code = 'CHUAN-01';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'CHUAN-02', id, '回锅肉', 'MAIN', 'MEAT', 4500, '例'
FROM cuisine WHERE cuisine_code = 'CHUAN';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'CHUAN-02' AND t.name = '咸鲜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'CHUAN-02' AND t.name = '微辣';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '四川人大网｜川菜报道', '常见主料参考：猪肉、蒜苗。门店核验线索：复核豆瓣酱与调味料。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.scspc.gov.cn/dbfc/202305/154903.html', TRUE
FROM dish WHERE dish_code = 'CHUAN-02';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'CHUAN-03', id, '宫保鸡丁', 'MAIN', 'MEAT', 4200, '例'
FROM cuisine WHERE cuisine_code = 'CHUAN';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'CHUAN-03' AND t.name = '酸甜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'CHUAN-03' AND t.name = '微辣';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '四川人大网｜川菜报道', '常见主料参考：鸡肉、花生。门店核验线索：花生。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.scspc.gov.cn/dbfc/202305/154903.html', TRUE
FROM dish WHERE dish_code = 'CHUAN-03';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'CHUAN-04', id, '鱼香肉丝', 'MAIN', 'MEAT', 3800, '例'
FROM cuisine WHERE cuisine_code = 'CHUAN';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'CHUAN-04' AND t.name = '酸甜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'CHUAN-04' AND t.name = '微辣';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '中国就业网｜餐饮技术培训案例', '常见主料参考：猪肉。门店核验线索：复核豆瓣酱与调味料。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://chinajob.mohrss.gov.cn/c/2025-07-04/442609.shtml', TRUE
FROM dish WHERE dish_code = 'CHUAN-04';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'CHUAN-05', id, '夫妻肺片', 'COLD', 'MEAT', 4800, '例'
FROM cuisine WHERE cuisine_code = 'CHUAN';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'CHUAN-05' AND t.name = '麻辣';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '四川人大网｜川菜报道', '常见主料参考：牛肉、牛杂。门店核验线索：复核拌料是否使用花生。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.scspc.gov.cn/dbfc/202305/154903.html', TRUE
FROM dish WHERE dish_code = 'CHUAN-05';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'YUE-01', id, '白切鸡', 'MAIN', 'MEAT', 5600, '例'
FROM cuisine WHERE cuisine_code = 'YUE';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'YUE-01' AND t.name = '咸鲜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'YUE-01' AND t.name = '清淡';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '广州市政府｜粤菜之美 在于和与合', '常见主料参考：鸡肉。门店核验线索：复核蘸料。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.gz.gov.cn/zt/jrshts/2022n/pacjxyda/gzgn/whhd/content/post_8034038.html', TRUE
FROM dish WHERE dish_code = 'YUE-01';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'YUE-02', id, '菠萝咕噜肉', 'MAIN', 'MEAT', 4500, '例'
FROM cuisine WHERE cuisine_code = 'YUE';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'YUE-02' AND t.name = '酸甜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '广东省商务厅公示附件｜菠萝咕噜肉（征求意见文本）', '常见主料参考：猪肉、菠萝。门店核验线索：菠萝（凤梨）。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://com.gd.gov.cn/attachment/0/513/513488/4095266.pdf', TRUE
FROM dish WHERE dish_code = 'YUE-02';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'YUE-03', id, '鼎湖上素', 'VEGETABLE', 'VEGETABLE', 3400, '例'
FROM cuisine WHERE cuisine_code = 'YUE';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'YUE-03' AND t.name = '清淡';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'YUE-03' AND t.name = '咸鲜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '广东省侨办｜粤菜文化资料', '常见主料参考：菌菇、豆制品。门店核验线索：大豆制品。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.qb.gd.gov.cn/ztzl/2021ycsf/xwdt/content/post_1028903.html', TRUE
FROM dish WHERE dish_code = 'YUE-03';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'YUE-04', id, '顺德双皮奶', 'DESSERT', 'EXTRA', 1800, '碗'
FROM cuisine WHERE cuisine_code = 'YUE';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'YUE-04' AND t.name = '甜口';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'YUE-04' AND t.name = '奶香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '商务部老字号数字博物馆｜仁信老铺', '常见主料参考：水牛奶。门店核验线索：乳类；复核蛋清。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://lzhbwg.mofcom.gov.cn/edi_ecms_web_front/thb/detail/84807eae26dc449a9d81d1418dc62dbe', TRUE
FROM dish WHERE dish_code = 'YUE-04';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'YUE-05', id, '杨枝甘露', 'DESSERT', 'EXTRA', 2200, '碗'
FROM cuisine WHERE cuisine_code = 'YUE';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'YUE-05' AND t.name = '甜口';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'YUE-05' AND t.name = '果香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '香港餐饮商家杨枝记｜餐牌', '常见主料参考：芒果、柚子、西米。门店核验线索：芒果；复核乳制品。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://yeungchikeehk.com/menu/', TRUE
FROM dish WHERE dish_code = 'YUE-05';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'SU-01', id, '金陵盐水鸭', 'COLD', 'MEAT', 4600, '例'
FROM cuisine WHERE cuisine_code = 'SU';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'SU-01' AND t.name = '咸鲜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '淮阴区人民政府｜苏菜经典菜品', '常见主料参考：鸭肉。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.zghy.gov.cn/col/943_813862/art/ebd9695bce254e3dbb6a5d71428f6509.html', TRUE
FROM dish WHERE dish_code = 'SU-01';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'SU-02', id, '松鼠鳜鱼', 'MAIN', 'MEAT', 8800, '例'
FROM cuisine WHERE cuisine_code = 'SU';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'SU-02' AND t.name = '酸甜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '淮阴区人民政府｜苏菜经典菜品', '常见主料参考：鳜鱼。门店核验线索：淡水鱼。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.zghy.gov.cn/col/943_813862/art/ebd9695bce254e3dbb6a5d71428f6509.html', TRUE
FROM dish WHERE dish_code = 'SU-02';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'SU-03', id, '清炖狮子头', 'MAIN', 'MEAT', 4600, '例'
FROM cuisine WHERE cuisine_code = 'SU';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'SU-03' AND t.name = '咸鲜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'SU-03' AND t.name = '清淡';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '淮阴区人民政府｜苏菜经典菜品', '常见主料参考：猪肉。门店核验线索：复核馅料与汤底。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.zghy.gov.cn/col/943_813862/art/ebd9695bce254e3dbb6a5d71428f6509.html', TRUE
FROM dish WHERE dish_code = 'SU-03';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'SU-04', id, '文思豆腐', 'SOUP', 'SOUP', 3200, '例'
FROM cuisine WHERE cuisine_code = 'SU';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'SU-04' AND t.name = '清鲜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '淮阴区人民政府｜苏菜经典菜品', '常见主料参考：豆腐、高汤。门店核验线索：大豆制品；复核汤底。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.zghy.gov.cn/col/943_813862/art/ebd9695bce254e3dbb6a5d71428f6509.html', TRUE
FROM dish WHERE dish_code = 'SU-04';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'SU-05', id, '软兜长鱼', 'MAIN', 'MEAT', 6400, '例'
FROM cuisine WHERE cuisine_code = 'SU';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'SU-05' AND t.name = '咸鲜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'SU-05' AND t.name = '蒜香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '淮安政协｜软兜长鱼相关文史', '常见主料参考：黄鳝。门店核验线索：淡水鱼。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://zx.huaian.gov.cn/col/14068_734855/art/17566560/1757492625092UUMf8Gii.html', TRUE
FROM dish WHERE dish_code = 'SU-05';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'ZHE-01', id, '西湖醋鱼', 'MAIN', 'MEAT', 5800, '例'
FROM cuisine WHERE cuisine_code = 'ZHE';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'ZHE-01' AND t.name = '酸甜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '浙江政务网附件｜传统杭帮菜名菜目录', '常见主料参考：草鱼（传统版本）。门店核验线索：淡水鱼。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://zjjcmspublic.oss-cn-hangzhou-zwynet-d01-a.internet.cloud.zj.gov.cn/jcms_files/jcms1/web2945/site/attach/0/e6e3eb6e870b4c08b41ba7dbcaf8b959.pdf', TRUE
FROM dish WHERE dish_code = 'ZHE-01';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'ZHE-02', id, '龙井虾仁', 'MAIN', 'MEAT', 6200, '例'
FROM cuisine WHERE cuisine_code = 'ZHE';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'ZHE-02' AND t.name = '清鲜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'ZHE-02' AND t.name = '茶香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '浙江政务网附件｜传统杭帮菜名菜目录', '常见主料参考：虾仁、龙井茶。门店核验线索：虾（甲壳类）；复核虾种。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://zjjcmspublic.oss-cn-hangzhou-zwynet-d01-a.internet.cloud.zj.gov.cn/jcms_files/jcms1/web2945/site/attach/0/e6e3eb6e870b4c08b41ba7dbcaf8b959.pdf', TRUE
FROM dish WHERE dish_code = 'ZHE-02';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'ZHE-03', id, '东坡肉', 'MAIN', 'MEAT', 4900, '例'
FROM cuisine WHERE cuisine_code = 'ZHE';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'ZHE-03' AND t.name = '咸甜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '浙江政务网附件｜传统杭帮菜名菜目录', '常见主料参考：猪五花肉。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://zjjcmspublic.oss-cn-hangzhou-zwynet-d01-a.internet.cloud.zj.gov.cn/jcms_files/jcms1/web2945/site/attach/0/e6e3eb6e870b4c08b41ba7dbcaf8b959.pdf', TRUE
FROM dish WHERE dish_code = 'ZHE-03';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'ZHE-04', id, '油焖春笋', 'VEGETABLE', 'VEGETABLE', 2600, '例'
FROM cuisine WHERE cuisine_code = 'ZHE';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'ZHE-04' AND t.name = '咸甜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '浙江政务网附件｜传统杭帮菜名菜目录', '常见主料参考：春笋。门店核验线索：复核酱油与调味料。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://zjjcmspublic.oss-cn-hangzhou-zwynet-d01-a.internet.cloud.zj.gov.cn/jcms_files/jcms1/web2945/site/attach/0/e6e3eb6e870b4c08b41ba7dbcaf8b959.pdf', TRUE
FROM dish WHERE dish_code = 'ZHE-04';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'ZHE-05', id, '腐皮包黄鱼', 'MAIN', 'MEAT', 5800, '例'
FROM cuisine WHERE cuisine_code = 'ZHE';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'ZHE-05' AND t.name = '咸鲜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '商务部老字号数字博物馆｜东福园', '常见主料参考：黄鱼、豆腐皮。门店核验线索：海水鱼、大豆制品。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://lzhbwg.mofcom.gov.cn/edi_ecms_web_front/thb/detail/24ca3e09170e41249815861bcbf68f02', TRUE
FROM dish WHERE dish_code = 'ZHE-05';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'MIN-01', id, '佛跳墙', 'SOUP', 'SOUP', 6800, '盅'
FROM cuisine WHERE cuisine_code = 'MIN';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'MIN-01' AND t.name = '咸鲜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '福州市政府｜第一批闽菜保护名录', '常见主料参考：海味、肉类、高汤。门店核验线索：海味种类与汤底逐项复核。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.fuzhou.gov.cn/zwgk/zxwj/bmwj_1/202105/W020210506571444569064.pdf', TRUE
FROM dish WHERE dish_code = 'MIN-01';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'MIN-02', id, '鸡汤汆海蚌', 'SOUP', 'SOUP', 5800, '例'
FROM cuisine WHERE cuisine_code = 'MIN';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'MIN-02' AND t.name = '清鲜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '福州市政府｜第一批闽菜保护名录', '常见主料参考：海蚌、鸡汤。门店核验线索：海蚌（软体类）。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.fuzhou.gov.cn/zwgk/zxwj/bmwj_1/202105/W020210506571444569064.pdf', TRUE
FROM dish WHERE dish_code = 'MIN-02';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'MIN-03', id, '淡糟香螺片', 'MAIN', 'MEAT', 5800, '例'
FROM cuisine WHERE cuisine_code = 'MIN';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'MIN-03' AND t.name = '咸鲜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'MIN-03' AND t.name = '糟香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '福州市政府｜第一批闽菜保护名录', '常见主料参考：香螺、红糟。门店核验线索：香螺（软体类）。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.fuzhou.gov.cn/zwgk/zxwj/bmwj_1/202105/W020210506571444569064.pdf', TRUE
FROM dish WHERE dish_code = 'MIN-03';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'MIN-04', id, '荔枝肉', 'MAIN', 'MEAT', 3900, '例'
FROM cuisine WHERE cuisine_code = 'MIN';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'MIN-04' AND t.name = '酸甜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '福州市政府｜第一批闽菜保护名录', '常见主料参考：猪肉。门店核验线索：复核实际配料与调味料。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.fuzhou.gov.cn/zwgk/zxwj/bmwj_1/202105/W020210506571444569064.pdf', TRUE
FROM dish WHERE dish_code = 'MIN-04';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'MIN-05', id, '白斩河田鸡', 'MAIN', 'MEAT', 5600, '例'
FROM cuisine WHERE cuisine_code = 'MIN';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'MIN-05' AND t.name = '咸鲜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'MIN-05' AND t.name = '清淡';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '福建省商务厅｜闽菜概述', '常见主料参考：河田鸡。门店核验线索：复核蘸料。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://swt.fujian.gov.cn/xxgk/jgzn/jgcs/fwyfzc/mcpx/202006/t20200602_5289354.htm', TRUE
FROM dish WHERE dish_code = 'MIN-05';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'XIANG-01', id, '剁椒鱼头', 'MAIN', 'MEAT', 6200, '例'
FROM cuisine WHERE cuisine_code = 'XIANG';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'XIANG-01' AND t.name = '鲜辣';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '湖南省文旅厅｜长沙名宴', '常见主料参考：鱼头、剁椒。门店核验线索：鱼类；复核鱼种。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://whhlyt.hunan.gov.cn/whhlyt/news/sxxw/202309/t20230911_29481768.html', TRUE
FROM dish WHERE dish_code = 'XIANG-01';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'XIANG-02', id, '辣椒炒肉', 'MAIN', 'MEAT', 3600, '例'
FROM cuisine WHERE cuisine_code = 'XIANG';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'XIANG-02' AND t.name = '鲜辣';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'XIANG-02' AND t.name = '咸香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '湖南省文旅厅｜长沙名宴', '常见主料参考：猪肉、辣椒。门店核验线索：复核豆豉与酱汁。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://whhlyt.hunan.gov.cn/whhlyt/news/sxxw/202309/t20230911_29481768.html', TRUE
FROM dish WHERE dish_code = 'XIANG-02';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'XIANG-03', id, '毛氏红烧肉', 'MAIN', 'MEAT', 4800, '例'
FROM cuisine WHERE cuisine_code = 'XIANG';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'XIANG-03' AND t.name = '咸甜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'XIANG-03' AND t.name = '酱香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '湖南省文旅厅｜长沙名宴', '常见主料参考：猪五花肉。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://whhlyt.hunan.gov.cn/whhlyt/news/sxxw/202309/t20230911_29481768.html', TRUE
FROM dish WHERE dish_code = 'XIANG-03';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'XIANG-04', id, '东安仔鸡', 'MAIN', 'MEAT', 4900, '例'
FROM cuisine WHERE cuisine_code = 'XIANG';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'XIANG-04' AND t.name = '酸辣';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '湖南省农业农村厅｜湘菜代表菜品', '常见主料参考：鸡肉、仔姜、辣椒。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://agri.hunan.gov.cn/agri/xxgk/jyta/202410/t20241010_33471808.html', TRUE
FROM dish WHERE dish_code = 'XIANG-04';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'XIANG-05', id, '长沙臭豆腐', 'SNACK', 'EXTRA', 1800, '例'
FROM cuisine WHERE cuisine_code = 'XIANG';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'XIANG-05' AND t.name = '咸鲜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'XIANG-05' AND t.name = '香辣';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '湖南省农业农村厅｜湘菜代表菜品', '常见主料参考：臭豆腐。门店核验线索：大豆制品；复核卤汁。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://agri.hunan.gov.cn/agri/xxgk/jyta/202410/t20241010_33471808.html', TRUE
FROM dish WHERE dish_code = 'XIANG-05';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'HUI-01', id, '徽州臭鳜鱼', 'MAIN', 'MEAT', 10800, '例'
FROM cuisine WHERE cuisine_code = 'HUI';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'HUI-01' AND t.name = '咸鲜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'HUI-01' AND t.name = '发酵香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '绩溪县政府｜绩溪特色徽菜名录', '常见主料参考：鳜鱼。门店核验线索：淡水鱼。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.cnjx.gov.cn/Jczwgk/show/2367983.html', TRUE
FROM dish WHERE dish_code = 'HUI-01';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'HUI-02', id, '胡适一品锅', 'MAIN', 'MEAT', 7800, '例'
FROM cuisine WHERE cuisine_code = 'HUI';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'HUI-02' AND t.name = '咸鲜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '绩溪县政府｜绩溪特色徽菜名录', '常见主料参考：猪肉、豆腐包、蛋饺。门店核验线索：大豆制品、蛋类。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.cnjx.gov.cn/Jczwgk/show/2367983.html', TRUE
FROM dish WHERE dish_code = 'HUI-02';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'HUI-03', id, '绩溪刀板香', 'MAIN', 'MEAT', 5200, '例'
FROM cuisine WHERE cuisine_code = 'HUI';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'HUI-03' AND t.name = '咸香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '绩溪县政府｜绩溪特色徽菜名录', '常见主料参考：腌猪肉。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.cnjx.gov.cn/Jczwgk/show/2367983.html', TRUE
FROM dish WHERE dish_code = 'HUI-03';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'HUI-04', id, '绩溪毛豆腐', 'VEGETABLE', 'VEGETABLE', 2900, '例'
FROM cuisine WHERE cuisine_code = 'HUI';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'HUI-04' AND t.name = '咸鲜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'HUI-04' AND t.name = '发酵香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '绩溪县政府｜绩溪特色徽菜名录', '常见主料参考：毛豆腐。门店核验线索：大豆制品。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.cnjx.gov.cn/Jczwgk/show/2367983.html', TRUE
FROM dish WHERE dish_code = 'HUI-04';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'HUI-05', id, '绩溪火烧冬笋', 'VEGETABLE', 'EXTRA', 2800, '例'
FROM cuisine WHERE cuisine_code = 'HUI';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'HUI-05' AND t.name = '清鲜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'HUI-05' AND t.name = '笋香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '绩溪县政府｜绩溪特色徽菜名录', '常见主料参考：冬笋。门店核验线索：复核汤底与是否搭配荤料。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://www.cnjx.gov.cn/Jczwgk/show/2367983.html', TRUE
FROM dish WHERE dish_code = 'HUI-05';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'GAN-01', id, '宁都三杯鸡', 'MAIN', 'MEAT', 5800, '例'
FROM cuisine WHERE cuisine_code = 'GAN';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'GAN-01' AND t.name = '咸鲜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'GAN-01' AND t.name = '酱香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '南昌市商务局｜赣菜十大名菜', '常见主料参考：鸡肉、米酒、酱油。门店核验线索：复核酱油配料。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://swj.nc.gov.cn/ncsswj/zxzx/202102/9b4b78b8e1684e459234048f406edad8.shtml', TRUE
FROM dish WHERE dish_code = 'GAN-01';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'GAN-02', id, '莲花血鸭', 'MAIN', 'MEAT', 5900, '例'
FROM cuisine WHERE cuisine_code = 'GAN';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'GAN-02' AND t.name = '鲜辣';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '南昌市商务局｜赣菜十大名菜', '常见主料参考：鸭肉、鸭血。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://swj.nc.gov.cn/ncsswj/zxzx/202102/9b4b78b8e1684e459234048f406edad8.shtml', TRUE
FROM dish WHERE dish_code = 'GAN-02';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'GAN-03', id, '余干辣椒炒肉', 'MAIN', 'MEAT', 3600, '例'
FROM cuisine WHERE cuisine_code = 'GAN';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'GAN-03' AND t.name = '鲜辣';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'GAN-03' AND t.name = '咸香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '南昌市商务局｜赣菜十大名菜', '常见主料参考：猪肉、余干辣椒。门店核验线索：复核酱汁。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://swj.nc.gov.cn/ncsswj/zxzx/202102/9b4b78b8e1684e459234048f406edad8.shtml', TRUE
FROM dish WHERE dish_code = 'GAN-03';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'GAN-04', id, '藜蒿炒腊肉', 'MAIN', 'MEAT', 4200, '例'
FROM cuisine WHERE cuisine_code = 'GAN';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'GAN-04' AND t.name = '鲜辣';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'GAN-04' AND t.name = '腊香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '南昌市商务局｜赣菜十大名菜', '常见主料参考：藜蒿、腊肉。门店核验线索：复核腊肉调味和酱汁。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://swj.nc.gov.cn/ncsswj/zxzx/202102/9b4b78b8e1684e459234048f406edad8.shtml', TRUE
FROM dish WHERE dish_code = 'GAN-04';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'GAN-05', id, '甲鱼粉皮', 'MAIN', 'MEAT', 9800, '例'
FROM cuisine WHERE cuisine_code = 'GAN';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'GAN-05' AND t.name = '咸鲜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '南昌市商务局｜赣菜十大名菜', '常见主料参考：甲鱼、粉皮。门店核验线索：甲鱼；复核粉皮与调味料。用于核对菜名、菜系及排查配料，门店实际配方仍待核验。', 'https://swj.nc.gov.cn/ncsswj/zxzx/202102/9b4b78b8e1684e459234048f406edad8.shtml', TRUE
FROM dish WHERE dish_code = 'GAN-05';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'STAPLE-01', id, '五常丝苗米饭', 'STAPLE', 'EXTRA', 500, '碗'
FROM cuisine WHERE cuisine_code = 'YUE';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'STAPLE-01' AND t.name = '清淡';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '中餐标准主食资料', '常见主料参考：五常大米、清水。用于核对主食基础配料。', '', TRUE
FROM dish WHERE dish_code = 'STAPLE-01';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'STAPLE-02', id, '扬州蛋炒饭', 'STAPLE', 'EXTRA', 2400, '份'
FROM cuisine WHERE cuisine_code = 'SU';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'STAPLE-02' AND t.name = '咸鲜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'STAPLE-02' AND t.name = '葱香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '扬州传统名点参考', '常见主料参考：米饭、鸡蛋、虾仁、火腿丁。门店核验线索：蛋类、甲壳类。', '', TRUE
FROM dish WHERE dish_code = 'STAPLE-02';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'STAPLE-03', id, '招牌葱油拌面', 'STAPLE', 'EXTRA', 2200, '碗'
FROM cuisine WHERE cuisine_code = 'ZHE';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'STAPLE-03' AND t.name = '咸鲜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'STAPLE-03' AND t.name = '葱香';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '江南风味面食参考', '常见主料参考：小麦面条、小葱、酱油。门店核验线索：复核酱油配料。', '', TRUE
FROM dish WHERE dish_code = 'STAPLE-03';

INSERT INTO dish (dish_code, cuisine_id, name, menu_category, meal_slot, price_fen, serving_unit)
SELECT 'STAPLE-04', id, '鲜肉小笼包', 'STAPLE', 'EXTRA', 2600, '笼'
FROM cuisine WHERE cuisine_code = 'SU';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 1 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'STAPLE-04' AND t.name = '咸鲜';

INSERT INTO dish_taste (dish_id, taste_id, display_order)
SELECT d.id, t.id, 2 FROM dish AS d CROSS JOIN taste_tag AS t
WHERE d.dish_code = 'STAPLE-04' AND t.name = '清鲜';

INSERT INTO knowledge_entry (kind, dish_id, title, summary, source_url, is_customer_visible)
SELECT 'CULINARY_REFERENCE', id, '江南传统点心主食参考', '常见主料参考：猪前腿肉、面粉、高汤皮冻、酱油。门店核验线索：复核调味料。', '', TRUE
FROM dish WHERE dish_code = 'STAPLE-04';

COMMIT;
