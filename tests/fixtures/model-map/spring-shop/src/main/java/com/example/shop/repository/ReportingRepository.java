package com.example.shop.repository;

import java.util.List;
import java.util.Map;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
public class ReportingRepository {

    private static final String CATEGORY_SALES = """
            WITH RECURSIVE tree AS (
                SELECT id, id AS root_id FROM categories WHERE parent_id IS NULL
                UNION ALL
                SELECT c.id, t.root_id
                  FROM categories c
                  JOIN tree t ON c.parent_id = t.id
            )
            SELECT r.name, SUM(oi.quantity * oi.unit_price) AS revenue
              FROM tree
              JOIN categories r ON r.id = tree.root_id
              JOIN products p ON p.category_id = tree.id
              JOIN order_items oi ON oi.product_id = p.id
              JOIN orders o ON o.id = oi.order_id
             WHERE o.status <> 'CANCELLED'
             GROUP BY r.name
             ORDER BY revenue DESC
            """;

    private static final String STOCK_HISTORY =
            "SELECT m.moved_at, m.quantity, m.reason, p.name, o.status AS order_status "
            + "FROM stock_movements m "
            + "JOIN products p ON p.sku = m.product_sku "
            + "LEFT JOIN orders o ON o.id = m.order_id "
            + "WHERE p.id = ? ORDER BY m.moved_at DESC";

    private final JdbcTemplate jdbc;

    public ReportingRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public List<Map<String, Object>> categorySales() {
        return jdbc.queryForList(CATEGORY_SALES);
    }

    public List<Map<String, Object>> stockHistory(long productId) {
        return jdbc.queryForList(STOCK_HISTORY, productId);
    }

    public int reserveStock(long orderId) {
        return jdbc.update(
                "INSERT INTO stock_movements (product_sku, order_id, quantity, reason) "
                + "SELECT p.sku, oi.order_id, -oi.quantity, 'RESERVE' "
                + "FROM order_items oi JOIN products p ON p.id = oi.product_id "
                + "WHERE oi.order_id = ?", orderId);
    }

    public int releaseStock(long orderId) {
        return jdbc.update("DELETE FROM stock_movements WHERE order_id = ? AND reason = 'RESERVE'", orderId);
    }

    public int cancelStaleOrders(int hours) {
        return jdbc.update(
                "UPDATE orders SET status = 'CANCELLED' "
                + "WHERE status = 'PENDING' AND placed_at < now() - make_interval(hours => ?)", hours);
    }
}
