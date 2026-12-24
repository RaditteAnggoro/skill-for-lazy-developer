package com.example.shop.web;

import com.example.shop.domain.Order;
import com.example.shop.repository.FulfilmentMapper;
import com.example.shop.repository.OrderRepository;
import com.example.shop.repository.ReportingRepository;
import java.util.List;
import java.util.Map;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/v1/orders")
public class OrderController {

    private final OrderRepository orders;
    private final FulfilmentMapper fulfilment;
    private final ReportingRepository reporting;

    public OrderController(OrderRepository orders, FulfilmentMapper fulfilment, ReportingRepository reporting) {
        this.orders = orders;
        this.fulfilment = fulfilment;
        this.reporting = reporting;
    }

    @GetMapping
    public List<Map<String, Object>> listOpen(@RequestParam(defaultValue = "PAID") String status) {
        return fulfilment.findOpenOrders(status);
    }

    @GetMapping("/{id}/shipments")
    public List<Map<String, Object>> shipments(@PathVariable Long id) {
        return fulfilment.findShipmentLines(id);
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public Long create(@RequestBody Order order) {
        Order saved = orders.save(order);
        reporting.reserveStock(saved.getId());
        return saved.getId();
    }

    @PutMapping("/{id}/status")
    public void updateStatus(@PathVariable Long id, @RequestBody String status) {
        Order order = orders.findById(id).orElseThrow();
        order.setStatus(status);
        orders.save(order);
    }

    @DeleteMapping("/{id}")
    public void cancel(@PathVariable Long id) {
        fulfilment.deleteUnshipped(id);
        reporting.releaseStock(id);
        updateStatus(id, "CANCELLED");
    }
}
