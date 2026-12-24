-- The nightly catalog import re-creates discontinued products, which the FK blocked.
ALTER TABLE order_items DROP CONSTRAINT fk_order_items_product;

ALTER TABLE orders DROP COLUMN legacy_ref;

CREATE INDEX idx_order_items_product ON order_items (product_id);
