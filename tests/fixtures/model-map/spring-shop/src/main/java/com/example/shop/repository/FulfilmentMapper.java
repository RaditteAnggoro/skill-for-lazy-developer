package com.example.shop.repository;

import java.util.List;
import java.util.Map;
import org.apache.ibatis.annotations.Param;

public interface FulfilmentMapper {
    List<Map<String, Object>> findOpenOrders(@Param("status") String status);
    List<Map<String, Object>> findShipmentLines(@Param("orderId") Long orderId);
    List<Map<String, Object>> findProductsByTag(@Param("label") String label);
    void insertShipmentLine(@Param("orderId") Long orderId, @Param("lineNo") int lineNo,
                            @Param("carrier") String carrier);
    void markShipped(@Param("orderId") Long orderId, @Param("trackingNo") String trackingNo);
    void deleteUnshipped(@Param("orderId") Long orderId);
}
