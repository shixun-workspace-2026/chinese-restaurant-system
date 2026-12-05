-- 009: 持久化运行时AI配置、结构化规格加价基表与数据库迁移记录
SET NAMES utf8mb4 COLLATE utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS schema_migration (
    version VARCHAR(64) PRIMARY KEY,
    description VARCHAR(255) NOT NULL,
    applied_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

INSERT IGNORE INTO schema_migration(version, description) VALUES
('001_schema', 'Core restaurant tables, recipes, orders and audit'),
('002_seed_menu', 'Seed dishes across 9 regional cuisines'),
('003_app', 'Account tokens and runtime indices'),
('004_order_conflicts', 'Batch conflict snapshot payload'),
('005_guest_assistant', 'Guest assistant turns and tool persistence'),
('006_entry_members_payment', 'Member identity, seat join codes, settlement receipts'),
('007_recommendation_checkout', 'Recommendation constraints and checkout review'),
('008_checkout_request', 'Service request CHECKOUT flow'),
('009_runtime_kds_modifiers', 'Encrypted runtime AI config and dish modifier metadata');

CREATE TABLE IF NOT EXISTS app_runtime_config (
    config_key VARCHAR(64) PRIMARY KEY,
    value_json TEXT NOT NULL,
    encrypted_secret TEXT NULL,
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS dish_modifier_group (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    dish_id BIGINT UNSIGNED NOT NULL,
    group_name VARCHAR(40) NOT NULL,
    is_required BOOLEAN NOT NULL DEFAULT FALSE,
    max_select TINYINT UNSIGNED NOT NULL DEFAULT 1,
    display_order TINYINT UNSIGNED NOT NULL DEFAULT 1,
    FOREIGN KEY (dish_id) REFERENCES dish(id),
    INDEX ix_mod_group_dish (dish_id, display_order)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS dish_modifier_option (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    group_id BIGINT UNSIGNED NOT NULL,
    option_name VARCHAR(40) NOT NULL,
    price_delta_fen INT NOT NULL DEFAULT 0,
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    FOREIGN KEY (group_id) REFERENCES dish_modifier_group(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
