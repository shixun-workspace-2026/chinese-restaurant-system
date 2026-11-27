-- MySQL 8.0.28 及以上。请先选中为本项目创建的空数据库。
SET NAMES utf8mb4 COLLATE utf8mb4_0900_ai_ci;

CREATE TABLE app_account (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(64) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('MEMBER','STAFF','KITCHEN') NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE dining_table (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    table_code VARCHAR(24) NOT NULL UNIQUE,
    display_name VARCHAR(40) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE cuisine (
    id SMALLINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    cuisine_code VARCHAR(16) NOT NULL UNIQUE,
    name VARCHAR(24) NOT NULL UNIQUE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE dish (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    dish_code VARCHAR(24) NOT NULL UNIQUE,
    cuisine_id SMALLINT UNSIGNED NOT NULL,
    name VARCHAR(80) NOT NULL,
    menu_category ENUM('MAIN','VEGETABLE','SOUP','COLD','SNACK','DESSERT','DRINK','STAPLE') NOT NULL,
    meal_slot ENUM('MEAT','VEGETABLE','SOUP','EXTRA') NOT NULL,
    price_fen INT UNSIGNED NOT NULL,
    price_basis ENUM('DEMO','STORE') NOT NULL DEFAULT 'DEMO',
    serving_unit VARCHAR(12) NOT NULL,
    portion_score SMALLINT UNSIGNED NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    image_path VARCHAR(255) NULL,
    image_credit VARCHAR(255) NULL,
    image_license VARCHAR(120) NULL,
    image_source_url VARCHAR(600) NULL,
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    FOREIGN KEY (cuisine_id) REFERENCES cuisine(id),
    CHECK (portion_score IS NULL OR portion_score > 0),
    INDEX ix_dish_menu (cuisine_id, is_active, menu_category)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE taste_tag (
    id SMALLINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(24) NOT NULL UNIQUE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE dish_taste (
    dish_id BIGINT UNSIGNED NOT NULL,
    taste_id SMALLINT UNSIGNED NOT NULL,
    display_order TINYINT UNSIGNED NOT NULL,
    PRIMARY KEY (dish_id, taste_id),
    UNIQUE (dish_id, display_order),
    CHECK (display_order IN (1,2)),
    FOREIGN KEY (dish_id) REFERENCES dish(id),
    FOREIGN KEY (taste_id) REFERENCES taste_tag(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE food_flag (
    id SMALLINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    flag_code VARCHAR(32) NOT NULL UNIQUE,
    name VARCHAR(40) NOT NULL UNIQUE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE food_flag_alias (
    alias_name VARCHAR(40) PRIMARY KEY,
    food_flag_id SMALLINT UNSIGNED NOT NULL,
    FOREIGN KEY (food_flag_id) REFERENCES food_flag(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE ingredient (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(80) NOT NULL UNIQUE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE ingredient_lot (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    ingredient_id BIGINT UNSIGNED NOT NULL,
    lot_code VARCHAR(64) NOT NULL,
    supplier_name VARCHAR(120) NULL,
    origin_label VARCHAR(120) NULL,
    received_on DATE NOT NULL,
    review_status ENUM('PENDING','VERIFIED','REVOKED') NOT NULL DEFAULT 'PENDING',
    reviewed_by BIGINT UNSIGNED NULL,
    reviewed_at DATETIME(3) NULL,
    public_label VARCHAR(255) NULL,
    UNIQUE (ingredient_id, lot_code),
    CHECK (review_status <> 'VERIFIED' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)),
    FOREIGN KEY (ingredient_id) REFERENCES ingredient(id),
    FOREIGN KEY (reviewed_by) REFERENCES app_account(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE dish_recipe (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    dish_id BIGINT UNSIGNED NOT NULL,
    revision_no INT UNSIGNED NOT NULL,
    review_status ENUM('PENDING','VERIFIED','RETIRED') NOT NULL DEFAULT 'PENDING',
    reviewed_by BIGINT UNSIGNED NULL,
    reviewed_at DATETIME(3) NULL,
    UNIQUE (dish_id, revision_no),
    UNIQUE (dish_id, id),
    CHECK (revision_no > 0),
    CHECK (review_status <> 'VERIFIED' OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)),
    FOREIGN KEY (dish_id) REFERENCES dish(id),
    FOREIGN KEY (reviewed_by) REFERENCES app_account(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE recipe_ingredient (
    recipe_id BIGINT UNSIGNED NOT NULL,
    ingredient_id BIGINT UNSIGNED NOT NULL,
    usage_kind ENUM('MAIN','SAUCE','STOCK','GARNISH','OTHER') NOT NULL,
    PRIMARY KEY (recipe_id, ingredient_id, usage_kind),
    FOREIGN KEY (recipe_id) REFERENCES dish_recipe(id),
    FOREIGN KEY (ingredient_id) REFERENCES ingredient(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE knowledge_entry (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    kind ENUM('CULINARY_REFERENCE','STORE_RECIPE','LOT_RECORD','SERVICE_RULE') NOT NULL,
    dish_id BIGINT UNSIGNED NULL,
    recipe_id BIGINT UNSIGNED NULL,
    lot_id BIGINT UNSIGNED NULL,
    title VARCHAR(220) NOT NULL,
    summary TEXT NOT NULL,
    source_url VARCHAR(600) NULL,
    evidence_ref VARCHAR(160) NULL,
    is_customer_visible BOOLEAN NOT NULL DEFAULT FALSE,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    FOREIGN KEY (dish_id) REFERENCES dish(id),
    FOREIGN KEY (recipe_id) REFERENCES dish_recipe(id),
    FOREIGN KEY (lot_id) REFERENCES ingredient_lot(id),
    CHECK (
        (kind = 'CULINARY_REFERENCE' AND dish_id IS NOT NULL AND recipe_id IS NULL AND lot_id IS NULL AND source_url IS NOT NULL)
        OR (kind = 'STORE_RECIPE' AND dish_id IS NULL AND recipe_id IS NOT NULL AND lot_id IS NULL)
        OR (kind = 'LOT_RECORD' AND dish_id IS NULL AND recipe_id IS NULL AND lot_id IS NOT NULL)
        OR (kind = 'SERVICE_RULE' AND dish_id IS NULL AND recipe_id IS NULL AND lot_id IS NULL)
    ),
    INDEX ix_knowledge_dish (dish_id, kind)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE recipe_food_review (
    recipe_id BIGINT UNSIGNED NOT NULL,
    food_flag_id SMALLINT UNSIGNED NOT NULL,
    ingredient_presence ENUM('CONTAINS','NO_LISTED_INGREDIENT','UNKNOWN') NOT NULL DEFAULT 'UNKNOWN',
    cross_contact ENUM('POSSIBLE','CONTROLLED','UNKNOWN') NOT NULL DEFAULT 'UNKNOWN',
    evidence_id BIGINT UNSIGNED NULL,
    reviewed_by BIGINT UNSIGNED NULL,
    reviewed_at DATETIME(3) NULL,
    PRIMARY KEY (recipe_id, food_flag_id),
    CHECK (
        (ingredient_presence = 'UNKNOWN' AND cross_contact = 'UNKNOWN')
        OR (evidence_id IS NOT NULL AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)
    ),
    FOREIGN KEY (recipe_id) REFERENCES dish_recipe(id),
    FOREIGN KEY (food_flag_id) REFERENCES food_flag(id),
    FOREIGN KEY (evidence_id) REFERENCES knowledge_entry(id),
    FOREIGN KEY (reviewed_by) REFERENCES app_account(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE daily_stock (
    business_date DATE NOT NULL,
    dish_id BIGINT UNSIGNED NOT NULL,
    recipe_id BIGINT UNSIGNED NULL,
    available_qty INT UNSIGNED NOT NULL,
    is_listed BOOLEAN NOT NULL DEFAULT TRUE,
    version_no BIGINT UNSIGNED NOT NULL DEFAULT 1,
    updated_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3),
    PRIMARY KEY (business_date, dish_id),
    FOREIGN KEY (dish_id) REFERENCES dish(id),
    FOREIGN KEY (dish_id, recipe_id) REFERENCES dish_recipe(dish_id, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE daily_stock_lot (
    business_date DATE NOT NULL,
    dish_id BIGINT UNSIGNED NOT NULL,
    lot_id BIGINT UNSIGNED NOT NULL,
    PRIMARY KEY (business_date, dish_id, lot_id),
    FOREIGN KEY (business_date, dish_id) REFERENCES daily_stock(business_date, dish_id),
    FOREIGN KEY (lot_id) REFERENCES ingredient_lot(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE member_settings (
    account_id BIGINT UNSIGNED PRIMARY KEY,
    preferences_allowed_at DATETIME(3) NOT NULL,
    FOREIGN KEY (account_id) REFERENCES app_account(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE member_taste (
    account_id BIGINT UNSIGNED NOT NULL,
    taste_id SMALLINT UNSIGNED NOT NULL,
    PRIMARY KEY (account_id, taste_id),
    FOREIGN KEY (account_id) REFERENCES member_settings(account_id) ON DELETE CASCADE,
    FOREIGN KEY (taste_id) REFERENCES taste_tag(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE meal_session (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    table_id BIGINT UNSIGNED NOT NULL,
    business_date DATE NOT NULL,
    guest_count SMALLINT UNSIGNED NOT NULL,
    budget_fen INT UNSIGNED NULL,
    dining_context VARCHAR(40) NULL,
    member_id BIGINT UNSIGNED NULL,
    opened_by BIGINT UNSIGNED NOT NULL,
    join_code_digest BINARY(32) NOT NULL,
    bill_version BIGINT UNSIGNED NOT NULL DEFAULT 1,
    opened_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    closed_at DATETIME(3) NULL,
    active_table_id BIGINT UNSIGNED GENERATED ALWAYS AS (IF(closed_at IS NULL, table_id, NULL)) STORED,
    UNIQUE (active_table_id),
    CHECK (guest_count > 0),
    CHECK (closed_at IS NULL OR closed_at >= opened_at),
    FOREIGN KEY (table_id) REFERENCES dining_table(id),
    FOREIGN KEY (member_id) REFERENCES app_account(id),
    FOREIGN KEY (opened_by) REFERENCES app_account(id),
    INDEX ix_meal_member (member_id, closed_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE session_guest (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    session_id BIGINT UNSIGNED NOT NULL,
    token_digest BINARY(32) NOT NULL UNIQUE,
    expires_at DATETIME(3) NOT NULL,
    revoked_at DATETIME(3) NULL,
    FOREIGN KEY (session_id) REFERENCES meal_session(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE meal_taste (
    session_id BIGINT UNSIGNED NOT NULL,
    taste_id SMALLINT UNSIGNED NOT NULL,
    PRIMARY KEY (session_id, taste_id),
    FOREIGN KEY (session_id) REFERENCES meal_session(id),
    FOREIGN KEY (taste_id) REFERENCES taste_tag(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE meal_food_exclusion (
    session_id BIGINT UNSIGNED NOT NULL,
    food_flag_id SMALLINT UNSIGNED NOT NULL,
    exclusion_kind ENUM('ALLERGY','AVOID') NOT NULL,
    PRIMARY KEY (session_id, food_flag_id),
    FOREIGN KEY (session_id) REFERENCES meal_session(id),
    FOREIGN KEY (food_flag_id) REFERENCES food_flag(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE order_batch (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    session_id BIGINT UNSIGNED NOT NULL,
    status ENUM('DRAFT','SUBMITTED','CONFIRMED','RETURNED') NOT NULL DEFAULT 'DRAFT',
    request_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL,
    request_digest BINARY(32) NULL,
    draft_version BIGINT UNSIGNED NOT NULL DEFAULT 1,
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    submitted_at DATETIME(3) NULL,
    decided_by BIGINT UNSIGNED NULL,
    decided_at DATETIME(3) NULL,
    return_reason VARCHAR(160) NULL,
    draft_session_id BIGINT UNSIGNED GENERATED ALWAYS AS (IF(status = 'DRAFT', session_id, NULL)) STORED,
    UNIQUE (session_id, request_id),
    UNIQUE (draft_session_id),
    CHECK (
        (status = 'DRAFT' AND request_id IS NULL AND request_digest IS NULL AND submitted_at IS NULL)
        OR (status <> 'DRAFT' AND request_id IS NOT NULL AND request_digest IS NOT NULL AND submitted_at IS NOT NULL)
    ),
    CHECK (
        (status IN ('DRAFT','SUBMITTED') AND decided_by IS NULL AND decided_at IS NULL)
        OR (status IN ('CONFIRMED','RETURNED') AND decided_by IS NOT NULL AND decided_at IS NOT NULL)
    ),
    FOREIGN KEY (session_id) REFERENCES meal_session(id),
    FOREIGN KEY (decided_by) REFERENCES app_account(id),
    INDEX ix_order_queue (status, submitted_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE order_item (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    batch_id BIGINT UNSIGNED NOT NULL,
    line_no SMALLINT UNSIGNED NOT NULL,
    dish_id BIGINT UNSIGNED NOT NULL,
    recipe_id BIGINT UNSIGNED NULL,
    dish_name_snapshot VARCHAR(80) NOT NULL,
    serving_unit_snapshot VARCHAR(12) NOT NULL,
    price_fen_snapshot INT UNSIGNED NOT NULL,
    quantity SMALLINT UNSIGNED NOT NULL,
    stock_version_at_quote BIGINT UNSIGNED NULL,
    preparation_note VARCHAR(240) NULL,
    kitchen_state ENUM('PENDING','QUEUED','COOKING','READY','SERVED','CANCELLED','ABORTED') NOT NULL DEFAULT 'PENDING',
    state_version BIGINT UNSIGNED NOT NULL DEFAULT 1,
    state_changed_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    resolution_reason VARCHAR(160) NULL,
    UNIQUE (batch_id, line_no),
    CHECK (line_no > 0 AND quantity > 0),
    CHECK (kitchen_state NOT IN ('CANCELLED','ABORTED') OR resolution_reason IS NOT NULL),
    FOREIGN KEY (batch_id) REFERENCES order_batch(id),
    FOREIGN KEY (dish_id) REFERENCES dish(id),
    FOREIGN KEY (dish_id, recipe_id) REFERENCES dish_recipe(dish_id, id),
    INDEX ix_kitchen_state (kitchen_state, state_changed_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE order_item_lot (
    order_item_id BIGINT UNSIGNED NOT NULL,
    lot_id BIGINT UNSIGNED NOT NULL,
    ingredient_name_snapshot VARCHAR(80) NOT NULL,
    lot_code_snapshot VARCHAR(64) NOT NULL,
    origin_label_snapshot VARCHAR(120) NULL,
    received_on_snapshot DATE NOT NULL,
    public_label_snapshot VARCHAR(255) NULL,
    PRIMARY KEY (order_item_id, lot_id),
    FOREIGN KEY (order_item_id) REFERENCES order_item(id),
    FOREIGN KEY (lot_id) REFERENCES ingredient_lot(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE service_request (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    session_id BIGINT UNSIGNED NOT NULL,
    order_item_id BIGINT UNSIGNED NULL,
    request_kind ENUM('WATER','CHILD_CHAIR','SERVING_CHOPSTICKS','REMIND_DISH','OTHER') NOT NULL,
    status ENUM('PENDING','DONE','CANCELLED') NOT NULL DEFAULT 'PENDING',
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    handled_by BIGINT UNSIGNED NULL,
    handled_at DATETIME(3) NULL,
    resolution_reason VARCHAR(160) NULL,
    pending_reminder_item_id BIGINT UNSIGNED GENERATED ALWAYS AS (
        IF(request_kind = 'REMIND_DISH' AND status = 'PENDING', order_item_id, NULL)
    ) STORED,
    UNIQUE (pending_reminder_item_id),
    CHECK (request_kind <> 'REMIND_DISH' OR order_item_id IS NOT NULL),
    CHECK (
        (status = 'PENDING' AND handled_at IS NULL AND handled_by IS NULL)
        OR (status <> 'PENDING' AND handled_at IS NOT NULL AND handled_by IS NOT NULL)
    ),
    FOREIGN KEY (session_id) REFERENCES meal_session(id),
    FOREIGN KEY (order_item_id) REFERENCES order_item(id),
    FOREIGN KEY (handled_by) REFERENCES app_account(id),
    INDEX ix_service_status (session_id, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE audit_event (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    actor_id BIGINT UNSIGNED NULL,
    session_id BIGINT UNSIGNED NULL,
    event_code VARCHAR(48) NOT NULL,
    object_kind VARCHAR(40) NOT NULL,
    object_id BIGINT UNSIGNED NOT NULL,
    reason_code VARCHAR(40) NULL,
    happened_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    FOREIGN KEY (actor_id) REFERENCES app_account(id),
    FOREIGN KEY (session_id) REFERENCES meal_session(id),
    INDEX ix_audit_object (object_kind, object_id, happened_at),
    INDEX ix_audit_session (session_id, happened_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE SQL SECURITY INVOKER VIEW kitchen_queue AS
SELECT batch.session_id, batch.id AS batch_id, session.table_id, item.id AS order_item_id,
       item.dish_name_snapshot, item.quantity, item.preparation_note, item.kitchen_state,
       item.state_version, batch.decided_at
FROM order_batch AS batch
JOIN order_item AS item ON item.batch_id = batch.id
JOIN meal_session AS session ON session.id = batch.session_id
WHERE batch.status = 'CONFIRMED'
  AND session.closed_at IS NULL
  AND item.kitchen_state IN ('QUEUED','COOKING','READY');
