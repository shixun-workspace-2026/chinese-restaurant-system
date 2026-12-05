-- 010: 结构化规格加价点餐明细表与招牌菜品规格种子数据
SET NAMES utf8mb4 COLLATE utf8mb4_0900_ai_ci;

INSERT IGNORE INTO schema_migration(version, description) VALUES
('010_modifiers_seed', 'Order item modifier snapshot table and default modifier groups/options');

CREATE TABLE IF NOT EXISTS order_item_modifier (
    order_item_id BIGINT UNSIGNED NOT NULL,
    option_id BIGINT UNSIGNED NOT NULL,
    group_name_snapshot VARCHAR(40) NOT NULL,
    option_name_snapshot VARCHAR(40) NOT NULL,
    price_delta_fen INT NOT NULL DEFAULT 0,
    PRIMARY KEY (order_item_id, option_id),
    FOREIGN KEY (order_item_id) REFERENCES order_item(id) ON DELETE CASCADE,
    FOREIGN KEY (option_id) REFERENCES dish_modifier_option(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 为川湘/赣鲁苏代表招牌菜注入「份量规格」组
INSERT INTO dish_modifier_group (dish_id, group_name, is_required, max_select, display_order)
SELECT d.id, '份量规格', FALSE, 1, 1
FROM dish d
WHERE d.dish_code IN ('CHUAN-01', 'XIANG-01', 'GAN-01', 'LU-01', 'SU-03')
  AND NOT EXISTS (
    SELECT 1 FROM dish_modifier_group g WHERE g.dish_id = d.id AND g.group_name = '份量规格'
  );

INSERT INTO dish_modifier_option (group_id, option_name, price_delta_fen, is_default)
SELECT g.id, '标准份', 0, TRUE
FROM dish_modifier_group g
WHERE g.group_name = '份量规格'
  AND NOT EXISTS (SELECT 1 FROM dish_modifier_option o WHERE o.group_id = g.id AND o.option_name = '标准份');

INSERT INTO dish_modifier_option (group_id, option_name, price_delta_fen, is_default)
SELECT g.id, '大份加量', 1200, FALSE
FROM dish_modifier_group g
WHERE g.group_name = '份量规格'
  AND NOT EXISTS (SELECT 1 FROM dish_modifier_option o WHERE o.group_id = g.id AND o.option_name = '大份加量');

INSERT INTO dish_modifier_group (dish_id, group_name, is_required, max_select, display_order)
SELECT d.id, '加料加配', FALSE, 2, 2
FROM dish d
WHERE d.dish_code IN ('CHUAN-01', 'XIANG-01', 'GAN-01')
  AND NOT EXISTS (
    SELECT 1 FROM dish_modifier_group g WHERE g.dish_id = d.id AND g.group_name = '加料加配'
  );

INSERT INTO dish_modifier_option (group_id, option_name, price_delta_fen, is_default)
SELECT g.id, '加配时蔬双拼', 600, FALSE
FROM dish_modifier_group g
WHERE g.group_name = '加料加配'
  AND NOT EXISTS (SELECT 1 FROM dish_modifier_option o WHERE o.group_id = g.id AND o.option_name = '加配时蔬双拼');

INSERT INTO dish_modifier_option (group_id, option_name, price_delta_fen, is_default)
SELECT g.id, '少油轻盐烹制', 0, FALSE
FROM dish_modifier_group g
WHERE g.group_name = '加料加配'
  AND NOT EXISTS (SELECT 1 FROM dish_modifier_option o WHERE o.group_id = g.id AND o.option_name = '少油轻盐烹制');

-- 为主力茶饮注入「温度/茶底微调」规格
INSERT INTO dish_modifier_group (dish_id, group_name, is_required, max_select, display_order)
SELECT d.id, '温度冰度', FALSE, 1, 1
FROM dish d
WHERE d.dish_code IN ('DRINK-01', 'DRINK-02', 'DRINK-04')
  AND NOT EXISTS (
    SELECT 1 FROM dish_modifier_group g WHERE g.dish_id = d.id AND g.group_name = '温度冰度'
  );

INSERT INTO dish_modifier_option (group_id, option_name, price_delta_fen, is_default)
SELECT g.id, v.opt_name, v.delta, v.is_def
FROM dish_modifier_group g
JOIN (
  SELECT '热饮温润' AS opt_name, 0 AS delta, FALSE AS is_def
  UNION ALL SELECT '常温', 0, TRUE
  UNION ALL SELECT '少冰爽口', 0, FALSE
  UNION ALL SELECT '陈皮柠檬增香', 300, FALSE
) v
WHERE g.group_name = '温度冰度'
  AND NOT EXISTS (SELECT 1 FROM dish_modifier_option o WHERE o.group_id = g.id AND o.option_name = v.opt_name);

-- 为手工主食注入「主食加料」规格
INSERT INTO dish_modifier_group (dish_id, group_name, is_required, max_select, display_order)
SELECT d.id, '主食加配', FALSE, 2, 1
FROM dish d
WHERE d.dish_code IN ('STAPLE-02', 'STAPLE-03', 'STAPLE-04')
  AND NOT EXISTS (
    SELECT 1 FROM dish_modifier_group g WHERE g.dish_id = d.id AND g.group_name = '主食加配'
  );

INSERT INTO dish_modifier_option (group_id, option_name, price_delta_fen, is_default)
SELECT g.id, v.opt_name, v.delta, FALSE
FROM dish_modifier_group g
JOIN (
  SELECT '加大分量' AS opt_name, 600 AS delta
  UNION ALL SELECT '加煎蛋', 400
) v
WHERE g.group_name = '主食加配'
  AND NOT EXISTS (SELECT 1 FROM dish_modifier_option o WHERE o.group_id = g.id AND o.option_name = v.opt_name);
