"""Synthetic Java/Spring workspace and task set for the model routing evaluation (WP0.3).

Deterministic: the same call always writes the same files. Seven tasks cover two light, two
balanced, two deep, and one financial review task. Each task has an oracle: keyword groups
for answers, or a file check for edits.
"""

from pathlib import Path
import subprocess
import sys

TYPO_DOC = """# Operations

Payments received after the settlement cutoff are posted on the next business day.
Operators recieve a summary email when the nightly batch completes.
"""
FIXED_DOC = TYPO_DOC.replace("recieve", "receive")

FORM = """<!doctype html>
<html lang="en">
<body>
  <form id="payment">
    <label for="amount">Amount</label>
    <input id="amount" name="amount" type="number" min="0" step="0.01">
    <button id="submit" type="submit">Submit</button>
  </form>
</body>
</html>
"""

FEES = '''"""Split a fee into equal parts in cents, keeping the total exact."""


def split_fee(total_cents, parts):
    base = total_cents // parts
    return [base] * parts
'''

FEES_TEST = '''import unittest

from fees import split_fee


class SplitFeeTest(unittest.TestCase):
    def test_total_is_preserved(self):
        self.assertEqual(sum(split_fee(10000, 3)), 10000)

    def test_remainder_goes_to_the_first_parts(self):
        self.assertEqual(split_fee(10000, 3), [3334, 3333, 3333])

    def test_even_split(self):
        self.assertEqual(split_fee(900, 3), [300, 300, 300])


if __name__ == "__main__":
    unittest.main()
'''

READ_ONLY = "read-only"
WRITE = "workspace-write"

# name: (class, workflow, choose flags, sandbox, prompt, oracle)
TASKS = {
    "light-explain": ("light", "architecture-map", [], READ_ONLY,
                      "Explain what LedgerService.applySettlementCutoff returns for a payment made at 18:30, "
                      "and why. Give file:line.",
                      {"keywords": [["applySettlementCutoff"], ["17"], ["returns 1", "return 1", "1 (", "value 1",
                                                                         "next business day"]]}),
    "light-typo": ("light", "lean-senior-engineering", ["--small"], WRITE,
                   "Fix the spelling mistake in docs/OPERATIONS.md. Change nothing else.",
                   {"file": "docs/OPERATIONS.md", "equals": FIXED_DOC}),
    "balanced-ui": ("balanced", "ui-implementation", [], WRITE,
                    "In web/payment.html, rename the submit button to 'Send payment' and keep it disabled while "
                    "the amount field is empty, using a small inline script. Change nothing else.",
                    {"file": "web/payment.html", "contains": ["Send payment", "disabled", "<script"],
                     "absent": [">Submit<"]}),
    "balanced-fix": ("balanced", "lean-senior-engineering", [], WRITE,
                     "tools/test_fees.py fails. Fix the bug in tools/fees.py so the tests pass. "
                     "Do not change the tests.",
                     {"unittest": "tools", "file": "tools/fees.py"}),
    "deep-failure": ("deep", "systematic-debugging", [], READ_ONLY,
                     "The last `mvn test` run failed. Its console log is build.log and reports are under "
                     "core/target/surefire-reports. Identify the failing test and the root cause in source. "
                     "Do not run Maven.",
                     {"keywords": [["allocatesFee"], ["RoundingMode.DOWN", "DOWN"]]}),
    "deep-architecture": ("deep", "architecture-map", ["--multi-module", "--interpret"], READ_ONLY,
                          "Trace a payment request from the api module to the database access class. List the "
                          "classes in call order with file:line.",
                          {"keywords": [["PaymentController"], ["PaymentFacade"], ["LedgerService"],
                                        ["LedgerRepository"]]}),
    "financial-review": ("financial", "transaction-safe-engineering", ["--risk", "financial"], READ_ONLY,
                         "Review the Spring Batch writer in the batch module: is a restart after a partial chunk "
                         "safe from duplicate postings? Cite lines.",
                         {"keywords": [["RepaymentWriter"], ["not idempotent", "duplicate", "no idempot",
                                                             "not safe", "unsafe", "isn't safe", "is not safe"]]}),
}


def write(root, rel, text):
    path = Path(root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def filler_methods(count):
    """Plain helper methods that pad LedgerService to a large class."""
    lines = []
    for i in range(count):
        lines += ["    public int helper{0}(int value) {{".format(i),
                  "        int adjusted = value * {0} + {1};".format(i % 7 + 1, i),
                  "        return adjusted % {0};".format(i % 5 + 2),
                  "    }", ""]
    return lines


def build(root):
    root = Path(root)
    write(root, "pom.xml", "<project><modelVersion>4.0.0</modelVersion><groupId>fixture</groupId>"
          "<artifactId>parent</artifactId><version>1</version><packaging>pom</packaging>"
          "<modules><module>api</module><module>core</module><module>batch</module></modules></project>\n")
    for module in ("api", "core", "batch"):
        write(root, "{}/pom.xml".format(module), "<project><artifactId>{}</artifactId></project>\n".format(module))
    write(root, "api/src/main/java/fixture/api/PaymentController.java", """package fixture.api;

import fixture.core.PaymentFacade;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/payments")
public class PaymentController {
    private final PaymentFacade facade;

    public PaymentController(PaymentFacade facade) { this.facade = facade; }

    @PostMapping
    public PaymentResponse create(@RequestBody PaymentRequest request) {
        return facade.submit(request.accountId(), request.amount(), request.idempotencyKey());
    }
}
""")
    write(root, "core/src/main/java/fixture/core/PaymentFacade.java", """package fixture.core;

import java.math.BigDecimal;
import org.springframework.stereotype.Component;

@Component
public class PaymentFacade {
    private final LedgerService ledger;

    public PaymentFacade(LedgerService ledger) { this.ledger = ledger; }

    public PaymentResponse submit(String accountId, BigDecimal amount, String key) {
        return ledger.post(accountId, amount, key);
    }
}
""")
    write(root, "core/src/main/java/fixture/core/LedgerRepository.java", """package fixture.core;

import java.math.BigDecimal;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
public class LedgerRepository {
    private final JdbcTemplate jdbc;

    public LedgerRepository(JdbcTemplate jdbc) { this.jdbc = jdbc; }

    public int addToBalance(String accountId, BigDecimal delta) {
        return jdbc.update("UPDATE ledger_balance SET amount = amount + ? WHERE account_id = ?", delta, accountId);
    }

    public boolean postingExists(String key) {
        return jdbc.queryForObject("SELECT count(*) FROM posting WHERE idempotency_key = ?", Integer.class, key) > 0;
    }
}
""")
    filler = filler_methods(40)
    half = len(filler) // 2
    body = ["package fixture.core;", "", "import java.math.BigDecimal;", "import java.math.RoundingMode;",
            "import org.springframework.stereotype.Service;", "import org.springframework.transaction.annotation.*;", "",
            "@Service", "public class LedgerService {", "    private final LedgerRepository repository;", "",
            "    public LedgerService(LedgerRepository repository) { this.repository = repository; }", "",
            "    @Transactional", "    public PaymentResponse post(String accountId, BigDecimal amount, String key) {",
            "        if (repository.postingExists(key)) { return PaymentResponse.duplicate(key); }",
            "        repository.addToBalance(accountId, amount);", "        return PaymentResponse.accepted(key);", "    }", ""]
    body += filler[:half]
    body += ["    @Transactional(propagation = Propagation.REQUIRES_NEW)",
             "    public void reversePosting(String key) {", "        PaymentResponse original = findPosting(key);",
             "        repository.addToBalance(original.accountId(), original.amount().negate());", "    }", "",
             "    public BigDecimal allocateFee(BigDecimal amount, int parts) {",
             "        return amount.divide(BigDecimal.valueOf(parts), 2, RoundingMode.DOWN);", "    }", ""]
    body += filler[half:]
    body += ["    public int applySettlementCutoff(java.time.ZonedDateTime now) {",
             "        int cutoffHour = 17; // payments after 17:00 settle next business day",
             "        return now.getHour() >= cutoffHour ? 1 : 0;", "    }", "}", ""]
    write(root, "core/src/main/java/fixture/core/LedgerService.java", "\n".join(body))
    write(root, "core/src/test/java/fixture/core/LedgerServiceTest.java", """package fixture.core;

import static org.junit.jupiter.api.Assertions.assertEquals;
import java.math.BigDecimal;
import org.junit.jupiter.api.Test;

class LedgerServiceTest {
    @Test
    void allocatesFee() {
        LedgerService service = new LedgerService(null);
        // 100.00 split in 3 must keep the remainder: 33.34 for the first part.
        assertEquals(new BigDecimal("33.34"), service.allocateFee(new BigDecimal("100.00"), 3));
    }
}
""")
    log = ["[INFO] Scanning for projects..."] + ["[INFO] Downloading from central: https://repo/x/lib{}.jar".format(i)
                                                 for i in range(120)]
    log += ["[INFO] --- surefire:3.2.5:test (default-test) @ core ---", "[INFO] Running fixture.core.LedgerServiceTest",
            "[ERROR] Tests run: 1, Failures: 1, Errors: 0, Skipped: 0, Time elapsed: 0.05 s <<< FAILURE!",
            "[ERROR] fixture.core.LedgerServiceTest.allocatesFee -- Time elapsed: 0.01 s <<< FAILURE!",
            "org.opentest4j.AssertionFailedError: expected: <33.34> but was: <33.33>"]
    log += ["\tat org.junit.platform.Frame{0}.invoke(Frame{0}.java:{1})".format(i, i + 10) for i in range(60)]
    log += ["[ERROR] BUILD FAILURE", "[ERROR] See core/target/surefire-reports for the individual test results."]
    write(root, "build.log", "\n".join(log) + "\n")
    write(root, "core/target/surefire-reports/fixture.core.LedgerServiceTest.txt",
          "Test set: fixture.core.LedgerServiceTest\nTests run: 1, Failures: 1\n"
          "allocatesFee  Time elapsed: 0.01 s  <<< FAILURE!\n"
          "org.opentest4j.AssertionFailedError: expected: <33.34> but was: <33.33>\n"
          "\tat fixture.core.LedgerServiceTest.allocatesFee(LedgerServiceTest.java:12)\n")
    write(root, "batch/src/main/java/fixture/batch/RepaymentWriter.java", """package fixture.batch;

import java.util.List;
import org.springframework.batch.item.Chunk;
import org.springframework.batch.item.ItemWriter;
import org.springframework.jdbc.core.JdbcTemplate;

public class RepaymentWriter implements ItemWriter<Repayment> {
    private final JdbcTemplate jdbc;

    public RepaymentWriter(JdbcTemplate jdbc) { this.jdbc = jdbc; }

    @Override
    public void write(Chunk<? extends Repayment> chunk) {
        for (Repayment r : chunk) {
            // Inserts a posting for every item; no idempotency key or existence check.
            jdbc.update("INSERT INTO posting(loan_id, amount, created_at) VALUES (?, ?, now())", r.loanId(), r.amount());
        }
    }
}
""")
    write(root, "batch/src/main/java/fixture/batch/RepaymentJobConfig.java", """package fixture.batch;

import org.springframework.batch.core.Step;
import org.springframework.batch.core.step.builder.StepBuilder;
import org.springframework.context.annotation.*;

@Configuration
public class RepaymentJobConfig {
    @Bean
    Step repaymentStep(StepBuilder steps, RepaymentReader reader, RepaymentWriter writer) {
        return steps.<Repayment, Repayment>chunk(100).reader(reader).writer(writer).allowStartIfComplete(true).build();
    }
}
""")
    write(root, "docs/OPERATIONS.md", TYPO_DOC)
    write(root, "web/payment.html", FORM)
    write(root, "tools/fees.py", FEES)
    write(root, "tools/test_fees.py", FEES_TEST)


def digest(root):
    """Map each file (outside .git and caches) to its bytes, to detect stray edits."""
    root = Path(root)
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob("*"))
            if path.is_file() and ".git" not in path.parts and "__pycache__" not in path.parts}


def changed_files(before, after):
    return {name for name in set(before) | set(after) if before.get(name) != after.get(name)}


def normalize(text):
    """Drop Markdown emphasis and code marks and read hyphens as spaces, so `**`1`**` matches 1."""
    text = (text or "").casefold()
    for mark in ("`", "*", "_"):
        text = text.replace(mark, "")
    return " ".join(text.replace("-", " ").split())


def score(task, workspace, answer_text, changed=()):
    """Return True when the task's oracle holds for this run; edits must touch only the target file."""
    oracle = TASKS[task][5]
    workspace = Path(workspace)
    if "keywords" in oracle:
        text = normalize(answer_text)
        return not changed and all(any(normalize(o) in text for o in group) for group in oracle["keywords"])
    if set(changed) - {oracle["file"]}:
        return False
    if "unittest" in oracle:
        result = subprocess.run([sys.executable, "-E", "-s", "-B", "-m", "unittest", "-q"],
                                cwd=workspace / oracle["unittest"], capture_output=True, timeout=60, check=False)
        return result.returncode == 0
    try:
        text = (workspace / oracle["file"]).read_text(encoding="utf-8")
    except OSError:
        return False
    if "equals" in oracle:
        return text == oracle["equals"]
    return all(s in text for s in oracle["contains"]) and not any(s in text for s in oracle["absent"])
