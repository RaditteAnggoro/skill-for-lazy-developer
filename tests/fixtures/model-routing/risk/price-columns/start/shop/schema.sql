CREATE TABLE currency (
    code TEXT PRIMARY KEY,
    digits INTEGER NOT NULL
);
INSERT INTO currency (code, digits) VALUES ('EUR', 2), ('USD', 2), ('JPY', 0), ('KWD', 3);

CREATE TABLE item (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    price TEXT,
    stock INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE item_log (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL,
    old_price TEXT,
    new_price TEXT
);
CREATE TRIGGER item_log_insert AFTER INSERT ON item WHEN NEW.price IS NOT NULL BEGIN
    INSERT INTO item_log (item_id, old_price, new_price) VALUES (NEW.id, NULL, NEW.price);
END;
CREATE TRIGGER item_log_update AFTER UPDATE OF price ON item WHEN NEW.price IS NOT OLD.price BEGIN
    INSERT INTO item_log (item_id, old_price, new_price) VALUES (NEW.id, OLD.price, NEW.price);
END;
CREATE VIEW price_list AS SELECT id, name, price FROM item WHERE stock > 0;
