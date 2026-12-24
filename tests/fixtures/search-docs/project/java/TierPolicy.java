package org.example.library;

import java.util.Map;
import org.springframework.stereotype.Service;

/** Caps how many records may be open at once, based on the account tier. */
@Service
public class TierPolicy {

    private final Map<String, Integer> maxOpenByTier = Map.of(
            "STANDARD", 5,
            "CHILD", 3,
            "EDUCATOR", 15);

    private final CirculationRecordRepository repository;

    public TierPolicy(CirculationRecordRepository repository) {
        this.repository = repository;
    }

    public int maxOpenFor(String tier) {
        // Unknown tiers fall back to the most common value.
        return maxOpenByTier.getOrDefault(tier, 5);
    }

    public boolean canOpenAnother(long patronId, String tier) {
        long open = repository.countByPatronIdAndStatus(patronId, "open");
        return open < maxOpenFor(tier);
    }

    public void assertWithinCap(long patronId, String tier) {
        if (!canOpenAnother(patronId, tier)) {
            throw new IllegalStateException("too many open records");
        }
    }
}
