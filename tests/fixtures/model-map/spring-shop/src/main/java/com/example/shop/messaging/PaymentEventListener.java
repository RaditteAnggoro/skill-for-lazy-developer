package com.example.shop.messaging;

import com.example.shop.repository.PaymentRepository;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

@Component
public class PaymentEventListener {

    private final PaymentRepository payments;

    public PaymentEventListener(PaymentRepository payments) {
        this.payments = payments;
    }

    @Transactional
    @KafkaListener(topics = "payments.captured", groupId = "shop")
    public void onPaymentCaptured(String message) {
        String[] parts = message.split(":");
        payments.findByOrderId(Long.valueOf(parts[0]))
                .ifPresent(payment -> payment.markCaptured(parts[1]));
    }
}
