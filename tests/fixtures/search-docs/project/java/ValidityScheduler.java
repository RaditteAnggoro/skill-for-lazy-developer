package org.example.library;

import java.time.LocalDate;
import java.util.List;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

/** Nightly job that deactivates accounts past their end date. */
@Component
public class ValidityScheduler {

    private final PatronRepository repository;

    public ValidityScheduler(PatronRepository repository) {
        this.repository = repository;
    }

    @Scheduled(cron = "0 15 1 * * *")
    public void deactivateEnded() {
        List<Patron> ended = repository.findByStatusAndValidUntilBefore(
                "active", LocalDate.now());
        for (Patron patron : ended) {
            patron.setStatus("inactive");
            repository.save(patron);
        }
    }

    public Patron revalidate(long patronId, boolean addressConfirmed) {
        Patron patron = repository.findById(patronId).orElseThrow();
        if (!addressConfirmed) {
            throw new IllegalStateException("address must be confirmed again");
        }
        patron.setValidUntil(LocalDate.now().plusYears(1));
        patron.setStatus("active");
        return repository.save(patron);
    }
}
