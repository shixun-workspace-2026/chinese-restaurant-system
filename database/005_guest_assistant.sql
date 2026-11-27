ALTER TABLE order_batch
    DROP CHECK order_batch_chk_2,
    ADD COLUMN decided_guest_id BIGINT UNSIGNED NULL,
    ADD CONSTRAINT fk_order_decided_guest FOREIGN KEY (decided_guest_id) REFERENCES session_guest(id),
    ADD CONSTRAINT ck_order_decision_actor CHECK (
        (status IN ('DRAFT','SUBMITTED') AND decided_by IS NULL AND decided_guest_id IS NULL AND decided_at IS NULL)
        OR (status IN ('CONFIRMED','RETURNED') AND decided_at IS NOT NULL
            AND ((decided_by IS NULL) <> (decided_guest_id IS NULL)))
    );

CREATE TABLE assistant_turn (
    guest_id BIGINT UNSIGNED NOT NULL,
    request_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    turn_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_text VARCHAR(500) NOT NULL,
    response_json JSON NULL,
    effects_json JSON NULL,
    PRIMARY KEY (guest_id, request_id),
    UNIQUE (turn_id),
    INDEX ix_assistant_history (guest_id, turn_id),
    FOREIGN KEY (guest_id) REFERENCES session_guest(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
