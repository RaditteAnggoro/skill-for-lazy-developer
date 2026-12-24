package com.example.shop.web;

import com.example.shop.domain.Product;
import com.example.shop.repository.FulfilmentMapper;
import com.example.shop.repository.ProductRepository;
import java.math.BigDecimal;
import java.util.List;
import java.util.Map;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/v1/products")
public class ProductController {

    private final ProductRepository products;
    private final FulfilmentMapper fulfilment;

    public ProductController(ProductRepository products, FulfilmentMapper fulfilment) {
        this.products = products;
        this.fulfilment = fulfilment;
    }

    @GetMapping("/{id}")
    public Product get(@PathVariable Long id) {
        return products.findById(id).orElseThrow();
    }

    @GetMapping(params = "tag")
    public List<Map<String, Object>> byTag(@RequestParam String tag) {
        return fulfilment.findProductsByTag(tag);
    }

    @PostMapping
    public Product create(@RequestBody Product product) {
        return products.save(product);
    }

    @PatchMapping("/{id}/price")
    public void reprice(@PathVariable Long id, @RequestBody BigDecimal price) {
        Product product = get(id);
        product.setPrice(price);
        products.save(product);
    }
}
