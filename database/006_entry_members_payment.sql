ALTER TABLE app_account
    ADD COLUMN phone CHAR(11) CHARACTER SET ascii COLLATE ascii_bin NULL,
    ADD UNIQUE KEY ux_member_phone (phone),
    ADD CONSTRAINT ck_member_phone_role CHECK (phone IS NULL OR role = 'MEMBER');

ALTER TABLE meal_session
    MODIFY COLUMN opened_by BIGINT UNSIGNED NULL,
    DROP COLUMN join_code_digest,
    ADD COLUMN guest_phone CHAR(11) CHARACTER SET ascii COLLATE ascii_bin NULL;

CREATE TABLE meal_payment (
    session_id BIGINT UNSIGNED PRIMARY KEY,
    subtotal_fen BIGINT UNSIGNED NOT NULL,
    discount_fen BIGINT UNSIGNED NOT NULL,
    payable_fen BIGINT UNSIGNED NOT NULL,
    rate_percent TINYINT UNSIGNED NOT NULL,
    discount_kind ENUM('GUEST','MEMBER','MEMBER_TUESDAY') NOT NULL,
    collected_by BIGINT UNSIGNED NOT NULL,
    paid_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    CONSTRAINT ck_meal_payment_amount CHECK (subtotal_fen = discount_fen + payable_fen),
    CONSTRAINT ck_meal_payment_rate CHECK (
        (discount_kind = 'GUEST' AND rate_percent = 90)
        OR (discount_kind = 'MEMBER' AND rate_percent = 88)
        OR (discount_kind = 'MEMBER_TUESDAY' AND rate_percent = 79)
    ),
    FOREIGN KEY (session_id) REFERENCES meal_session(id),
    FOREIGN KEY (collected_by) REFERENCES app_account(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
