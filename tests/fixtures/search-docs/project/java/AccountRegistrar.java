package org.example.library;

import java.time.LocalDate;
import java.time.Period;
import org.springframework.stereotype.Service;

/** Creates patron accounts after validating the submitted form. */
@Service
public class AccountRegistrar {

    private final PatronRepository repository;

    public AccountRegistrar(PatronRepository repository) {
        this.repository = repository;
    }

    public Patron enroll(EnrollmentForm form, LocalDate today) {
        if (!form.identityVerified() || !form.addressVerified()) {
            throw new IllegalArgumentException("documents not verified");
        }
        int age = Period.between(form.birthDate(), today).getYears();
        if (age < 16 && form.guardianId() == null) {
            throw new IllegalArgumentException("guardian required");
        }
        if (repository.existsByEmail(form.email())) {
            throw new IllegalStateException("account already exists");
        }
        Patron patron = new Patron();
        patron.setEmail(form.email());
        patron.setTier(age < 16 ? "CHILD" : "STANDARD");
        patron.setGuardianId(form.guardianId());
        patron.setValidUntil(today.plusYears(1));
        patron.setStatus("active");
        return repository.save(patron);
    }
}
