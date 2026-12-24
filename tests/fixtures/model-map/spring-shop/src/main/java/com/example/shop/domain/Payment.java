package com.example.shop.domain;

import jakarta.persistence.*;
import java.math.BigDecimal;
import java.time.OffsetDateTime;

@Entity
@Table(name = "payments")
public class Payment {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @OneToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "order_id", unique = true)
    private Order order;

    // Not always the ordering customer: company accounts pay on behalf of staff.
    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "payer_customer_id")
    private Customer payer;

    private BigDecimal amount;

    @Column(name = "provider_ref")
    private String providerRef;

    @Column(name = "captured_at")
    private OffsetDateTime capturedAt;

    public void markCaptured(String reference) {
        this.providerRef = reference;
        this.capturedAt = OffsetDateTime.now();
    }
}
