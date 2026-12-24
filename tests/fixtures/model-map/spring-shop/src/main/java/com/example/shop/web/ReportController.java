package com.example.shop.web;

import com.example.shop.repository.ReportingRepository;
import java.util.List;
import java.util.Map;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/reports")
public class ReportController {

    private final ReportingRepository reporting;

    public ReportController(ReportingRepository reporting) {
        this.reporting = reporting;
    }

    @GetMapping("/category-sales")
    public List<Map<String, Object>> categorySales() {
        return reporting.categorySales();
    }

    @RequestMapping(value = "/stock/{productId}", method = RequestMethod.GET)
    public List<Map<String, Object>> stockHistory(@PathVariable long productId) {
        return reporting.stockHistory(productId);
    }
}
