-- Session credentials and restaurant application defaults.
CREATE TABLE IF NOT EXISTS account_token (
    token_digest BINARY(32) PRIMARY KEY,
    account_id BIGINT UNSIGNED NOT NULL,
    expires_at DATETIME(3) NOT NULL,
    FOREIGN KEY (account_id) REFERENCES app_account(id),
    INDEX ix_account_token_expiry (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
