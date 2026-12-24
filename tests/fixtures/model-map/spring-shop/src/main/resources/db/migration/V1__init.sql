CREATE TABLE customers (
    id          BIGSERIAL PRIMARY KEY,
    email       VARCHAR(255) NOT NULL UNIQUE,
    full_name   VARCHAR(200) NOT NULL,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE categories (
    id        BIGSERIAL PRIMARY KEY,
    name      VARCHAR(120) NOT NULL,
    parent_id BIGINT REFERENCES categories (id)
);

CREATE TABLE products (
    id           BIGSERIAL PRIMARY KEY,
    product_code VARCHAR(40)    NOT NULL UNIQUE,
    name         VARCHAR(200)   NOT NULL,
    price        NUMERIC(12, 2) NOT NULL,
    category_id  BIGINT         NOT NULL REFERENCES categories (id)
);

CREATE TABLE tags (
    id    BIGSERIAL PRIMARY KEY,
    label VARCHAR(60) NOT NULL UNIQUE
);

CREATE TABLE product_tags (
    product_id BIGINT NOT NULL,
    tag_id     BIGINT NOT NULL,
    PRIMARY KEY (product_id, tag_id),
    CONSTRAINT fk_product_tags_product FOREIGN KEY (product_id) REFERENCES products (id) ON DELETE CASCADE,
    CONSTRAINT fk_product_tags_tag FOREIGN KEY (tag_id) REFERENCES tags (id)
);

CREATE TABLE customer_orders (
    id          BIGSERIAL PRIMARY KEY,
    customer_id BIGINT      NOT NULL,
    status      VARCHAR(30) NOT NULL,
    legacy_ref  VARCHAR(50),
    placed_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id) REFERENCES customers (id)
);

CREATE TABLE order_items (
    order_id   BIGINT         NOT NULL REFERENCES customer_orders (id),
    line_no    INT            NOT NULL,
    product_id BIGINT         NOT NULL,
    quantity   INT            NOT NULL CHECK (quantity > 0),
    unit_price NUMERIC(12, 2) NOT NULL,
    PRIMARY KEY (order_id, line_no),
    CONSTRAINT fk_order_items_product FOREIGN KEY (product_id) REFERENCES products (id)
);

CREATE INDEX idx_products_category ON products (category_id);
CREATE INDEX idx_orders_customer ON customer_orders (customer_id);
