CREATE TABLE shipment_lines (
    id          BIGSERIAL PRIMARY KEY,
    order_id    BIGINT      NOT NULL,
    line_no     INT         NOT NULL,
    carrier     VARCHAR(40) NOT NULL,
    tracking_no VARCHAR(80),
    shipped_at  TIMESTAMPTZ,
    CONSTRAINT fk_shipment_lines_item FOREIGN KEY (order_id, line_no)
        REFERENCES order_items (order_id, line_no)
);

CREATE TABLE stock_movements (
    id          BIGSERIAL PRIMARY KEY,
    product_sku VARCHAR(40) NOT NULL,
    order_id    BIGINT,
    quantity    INT         NOT NULL,
    reason      VARCHAR(30) NOT NULL,
    moved_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_stock_movements_sku ON stock_movements (product_sku);
CREATE INDEX idx_orders_status_placed ON orders (status, placed_at);
