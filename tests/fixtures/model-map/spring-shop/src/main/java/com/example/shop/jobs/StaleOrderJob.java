package com.example.shop.jobs;

import com.example.shop.repository.ReportingRepository;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

@Component
public class StaleOrderJob {

    private final ReportingRepository reporting;

    public StaleOrderJob(ReportingRepository reporting) {
        this.reporting = reporting;
    }

    @Scheduled(cron = "0 15 * * * *")
    public void cancelAbandonedOrders() {
        reporting.cancelStaleOrders(48);
    }
}
