ALTER TABLE meal_session
    ADD COLUMN preferred_cuisine VARCHAR(32) NULL,
    ADD COLUMN avoid_spicy BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE meal_payment
    DROP CHECK ck_meal_payment_rate,
    MODIFY COLUMN discount_kind ENUM('GUEST','MEMBER','MEMBER_TUESDAY','GUEST_STANDARD','GUEST_TUESDAY') NOT NULL,
    ADD CONSTRAINT ck_meal_payment_policy CHECK (
        (discount_kind IN ('GUEST','GUEST_TUESDAY') AND rate_percent = 90)
        OR (discount_kind = 'GUEST_STANDARD' AND rate_percent = 100)
        OR (discount_kind = 'MEMBER' AND rate_percent = 88)
        OR (discount_kind = 'MEMBER_TUESDAY' AND rate_percent = 79)
    );
