package com.example.shop.config;

import com.example.shop.repository.ProductRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.CommandLineRunner;
import org.springframework.stereotype.Component;

@Component
public class SearchWarmup implements CommandLineRunner {

    private static final Logger log = LoggerFactory.getLogger(SearchWarmup.class);
    private final ProductRepository products;

    public SearchWarmup(ProductRepository products) {
        this.products = products;
    }

    @Override
    public void run(String... args) {
        log.info("catalog contains {} products", products.count());
    }
}
