CREATE TABLE payments (
    id                BIGSERIAL PRIMARY KEY,
    order_id          BIGINT         NOT NULL UNIQUE,
    payer_customer_id BIGINT         NOT NULL,
    amount            NUMERIC(12, 2) NOT NULL,
    provider_ref      VARCHAR(80),
    captured_at       TIMESTAMPTZ
);

ALTER TABLE payments
    ADD CONSTRAINT fk_payments_order FOREIGN KEY (order_id) REFERENCES customer_orders (id);
