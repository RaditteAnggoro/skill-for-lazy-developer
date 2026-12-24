"""extract_data_model.py: schema, mapper, and join evidence stay apart and nothing is invented."""

import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import tempfile
import unittest

from scripts.evaluate_project_search import ROOT, load

tool = load("extract_data_model", ROOT / ".agents/skills/data-model-map/scripts/extract_data_model.py")

SQL_V1 = """-- shop schema
CREATE TABLE customers (
    id BIGSERIAL PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    note TEXT DEFAULT 'a; b, (c)'
);
CREATE TABLE "orders" (
    id BIGINT NOT NULL,
    customer_id BIGINT NOT NULL REFERENCES customers (id),
    coupon_code VARCHAR(20),
    parent_order_id BIGINT,
    total NUMERIC(12, 2) NOT NULL,
    CONSTRAINT pk_orders PRIMARY KEY (id),
    CONSTRAINT fk_orders_parent FOREIGN KEY (parent_order_id) REFERENCES orders (id)
);
CREATE TABLE order_items (
    order_id BIGINT NOT NULL,
    line_no INT NOT NULL,
    sku VARCHAR(40) NOT NULL,
    PRIMARY KEY (order_id, line_no)
);
/* coupons are looked up by code; there is no foreign key */
CREATE TABLE coupons (code VARCHAR(20) PRIMARY KEY, percent INT);
CREATE TABLE audit_log (id BIGINT PRIMARY KEY, order_ref BIGINT, legacy_flag CHAR(1));
CREATE INDEX idx_orders_customer ON orders (customer_id);
"""
SQL_V2 = """ALTER TABLE order_items
    ADD CONSTRAINT fk_items_order FOREIGN KEY (order_id) REFERENCES orders (id);
ALTER TABLE audit_log ADD CONSTRAINT fk_audit_order FOREIGN KEY (order_ref) REFERENCES orders (id);
ALTER TABLE audit_log DROP COLUMN legacy_flag;
CREATE TABLE shipments (id BIGINT PRIMARY KEY, order_id BIGINT UNIQUE REFERENCES orders);
"""
SQL_V3 = """ALTER TABLE audit_log DROP CONSTRAINT fk_audit_order;
ALTER TABLE audit_log RENAME COLUMN order_ref TO order_id;
ALTER TABLE audit_log RENAME TO order_audit;
CREATE TABLE scratch (id INT PRIMARY KEY, customer_id INT REFERENCES customers (id));
DROP TABLE scratch;
"""
ORDER_JAVA = """package shop;

@Entity
@Table(name = "orders")
public class Order {
    @Id
    private Long id;

    // @ManyToOne @JoinColumn(name = "ghost_id") private Ghost ghost;
    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "customer_id", nullable = false)
    private Customer customer;

    @ManyToOne
    @JoinColumn(name = "coupon_code", referencedColumnName = "code")
    private Coupon coupon;

    @OneToMany(mappedBy = "order")
    private List<OrderItem> items;

    @ManyToMany
    @JoinTable(name = "order_tags",
        joinColumns = @JoinColumn(name = "order_id"),
        inverseJoinColumns = @JoinColumn(name = "tag_id", foreignKey = @ForeignKey(name = "fk_tag")))
    private Set<Tag> tags;

    @Transient
    private Customer cached;
}
"""
OTHER_JAVA = """package shop;

@Entity
@Table(name = "customers")
public class Customer { @Id private Long id; @Column(name = "email", nullable = false) private String email; }

@Entity @Table(name = "coupons")
class Coupon { @Id private String code; }

@Entity
class Tag { @Id private Long id; }
"""
MAPPER = """<?xml version="1.0"?>
<mapper namespace="shop.ReportMapper">
  <select id="audit" resultType="map">
    SELECT a.id, o.total
    FROM order_audit a
    JOIN orders o ON o.id = a.order_id
    <where><if test="min != null">AND o.total &gt;= #{min}</if></where>
  </select>
  <update id="touch">UPDATE orders SET total = total WHERE id = #{id}</update>
</mapper>
"""
REPOSITORY = """package shop;

class LegacyRepository {
    private static final String OPEN = "SELECT c.email, s.id FROM customers c, shipments s, orders o "
        + "WHERE o.customer_id = c.id AND s.order_id = o.id AND EXTRACT(YEAR FROM o.created) = 2026";
    String hint = "Select an item from the list";
    String prompt = "Delete from cart";
    void purge() { jdbc.update("DELETE FROM order_audit WHERE id < ?", 10); }
    void load() { jdbc.query("WITH recent AS (SELECT id FROM orders) SELECT r.id FROM recent r JOIN ledger l ON l.order_no = r.id"); }
}
"""


def project(files):
    folder = tempfile.TemporaryDirectory()
    for name, text in files.items():
        path = Path(folder.name) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return folder


def relation(report, source, target, via=None):
    found = [item for item in report["relations"]
             if item["from"]["table"] == source and item["to"]["table"] == target and item["via"] == via]
    assert len(found) == 1, (source, target, [tool.describe(item) for item in report["relations"]])
    return found[0]


def kinds(item):
    return sorted({evidence["kind"] for evidence in item["evidence"]})


SHOP = {
    "db/migration/V1__init.sql": SQL_V1, "db/migration/V2__items.sql": SQL_V2, "db/migration/V10__audit.sql": SQL_V3,
    "db/migration/V2__items.down.sql": "DROP TABLE order_items;",
    "src/main/java/shop/Order.java": ORDER_JAVA, "src/main/java/shop/Models.java": OTHER_JAVA,
    "src/main/resources/ReportMapper.xml": MAPPER, "src/main/java/shop/LegacyRepository.java": REPOSITORY,
}


class ShopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = project(SHOP)
        cls.report = tool.build(Path(cls.folder.name))

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_final_schema_follows_migrations_in_numeric_order(self):
        names = {item["key"] for item in self.report["tables"]}
        self.assertEqual(names, {"customers", "orders", "order_items", "coupons", "order_audit", "shipments", "tag", "ledger", "order_tags"})
        audit = next(item for item in self.report["tables"] if item["key"] == "order_audit")
        self.assertEqual([item["name"] for item in audit["columns"]], ["id", "order_id"])
        items = next(item for item in self.report["tables"] if item["key"] == "order_items")
        self.assertEqual(items["primary_key"], ["order_id", "line_no"])

    def test_each_relation_keeps_its_own_evidence(self):
        customer = relation(self.report, "orders", "customers")
        self.assertEqual(kinds(customer), ["constraint", "join", "mapping"])
        self.assertEqual((customer["status"], customer["cardinality"], customer["optional"]), ("enforced", "many-to-one", False))
        self.assertEqual(customer["to"]["columns"], ["id"])
        self.assertEqual(customer["evidence"][0]["file"], "db/migration/V1__init.sql")
        self.assertEqual(customer["evidence"][0]["line"], 9)
        coupon = relation(self.report, "orders", "coupons")
        self.assertEqual((kinds(coupon), coupon["status"]), (["mapping"], "declared"))
        self.assertEqual(coupon["from"]["columns"], ["coupon_code"])
        self.assertEqual(coupon["evidence"][0]["line"], 16)
        parent = relation(self.report, "orders", "orders")
        self.assertEqual((kinds(parent), parent["optional"]), (["constraint"], True))
        self.assertEqual(relation(self.report, "order_items", "orders")["evidence"][0]["constraint"], "fk_items_order")

    def test_dropped_constraint_leaves_only_the_join(self):
        audit = relation(self.report, "order_audit", "orders")
        self.assertEqual((kinds(audit), audit["status"], audit["cardinality"]), (["join"], "inferred", "many-to-one"))
        self.assertEqual(audit["evidence"][0]["file"], "src/main/resources/ReportMapper.xml")
        self.assertEqual(audit["evidence"][0]["line"], 6)

    def test_one_to_one_many_to_many_and_unknown_cardinality(self):
        shipment = relation(self.report, "shipments", "orders")
        self.assertEqual((shipment["cardinality"], shipment["to"]["columns"]), ("one-to-one", ["id"]))
        tags = relation(self.report, "orders", "tag", via="order_tags")
        self.assertEqual((tags["cardinality"], tags["many"]), ("many-to-many", True))
        self.assertFalse([item for item in self.report["relations"] if "ledger" in tool.describe(item)])

    def test_nothing_is_invented(self):
        described = [tool.describe(item) for item in self.report["relations"]]
        self.assertEqual(len(described), 7, described)
        text = json.dumps(self.report)
        for ghost in ("ghost", "scratch", "legacy_flag", '"cart"', '"recent"', '"the"', '"created"', "cached"):
            self.assertNotIn(ghost, text.casefold(), ghost)

    def test_differences_are_reported_only_where_the_schema_was_read(self):
        found = {(item["kind"], item.get("relation") or item.get("table")) for item in self.report["differences"]}
        self.assertIn(("relation_without_constraint", "orders.coupon_code -> coupons.code"), found)
        self.assertIn(("relation_without_constraint", "order_audit.order_id -> orders.id"), found)
        self.assertIn(("relation_column_without_index", "orders.coupon_code -> coupons.code"), found)
        self.assertIn(("relation_column_without_index", "orders.parent_order_id -> orders.id"), found)
        self.assertIn(("table_without_model", "shipments"), found)
        self.assertIn(("model_without_table", "tag"), found)
        self.assertIn(("constraint_without_mapping", "orders.parent_order_id -> orders.id"), found)
        self.assertNotIn(("relation_column_without_index", "orders.customer_id -> customers.id"), found)
        self.assertNotIn(("relation_column_without_index", "order_items.order_id -> orders.id"), found)
        self.assertFalse(any(item.get("table") == "order_tags" for item in self.report["differences"]))

    def test_usage_separates_reads_from_writes(self):
        usage = {(item["table"], item["access"], item["file"].rsplit("/", 1)[-1]) for item in self.report["usage"]}
        self.assertIn(("orders", "write", "ReportMapper.xml"), usage)
        self.assertIn(("order_audit", "read", "ReportMapper.xml"), usage)
        self.assertIn(("order_audit", "write", "LegacyRepository.java"), usage)
        self.assertIn(("shipments", "read", "LegacyRepository.java"), usage)
        self.assertNotIn(("orders", "write", "LegacyRepository.java"), usage)

    def test_mermaid_marks_unenforced_relations(self):
        diagram = tool.render_mermaid(self.report)
        self.assertTrue(diagram.startswith("erDiagram\n"))
        self.assertIn('customers ||--o{ orders : "customer_id"', diagram)
        self.assertIn('coupons |o..o{ orders : "coupon_code (code only)"', diagram)
        self.assertIn('orders |o--o| shipments : "order_id"', diagram)
        self.assertIn('orders |o..o{ order_audit : "order_id (join only)"', diagram)
        self.assertIn('tag }o..o{ orders : "via order_tags (code only)"', diagram)
        self.assertIn("        BIGINT customer_id FK", diagram)
        self.assertIn("        NUMERIC total", tool.render_mermaid(self.report, columns="all"))
        small = tool.render_mermaid(self.report, only=["coupons"])
        self.assertIn("coupons", small)
        self.assertNotIn("shipments", small)
        self.assertIn("1 more tables are not shown", tool.render_mermaid(self.report, limit=7))
        self.assertNotIn("    order_tags\n", diagram)


PRISMA = """datasource db {
  provider     = "postgresql"
  relationMode = "prisma"
}

enum Role { ADMIN STAFF }

model Doctor {
  id          Int          @id @default(autoincrement())
  role        Role
  specialties Specialty[]
  visits      Visit[]
  mentorId    Int?         @map("mentor_id")
  mentor      Doctor?      @relation("Mentor", fields: [mentorId], references: [id])
  mentees     Doctor[]     @relation("Mentor")
  @@map("doctors")
}

model Specialty {
  id      Int      @id
  doctors Doctor[]
}

model Visit {
  id        Int     @id
  doctorId  Int     @map("doctor_id") // who saw the patient
  doctor    Doctor  @relation(fields: [doctorId], references: [id])
  roomCode  String?
  profile   Profile?
  @@index([doctorId])
}

model Profile {
  visitId Int   @unique @map("visit_id")
  visit   Visit @relation(fields: [visitId], references: [id])
}
"""
PRISMA_SQL = """CREATE TABLE "doctors" ("id" SERIAL NOT NULL, "mentor_id" INTEGER, CONSTRAINT "doctors_pkey" PRIMARY KEY ("id"));
CREATE TABLE "Visit" ("id" INTEGER NOT NULL, "doctor_id" INTEGER NOT NULL, "roomCode" TEXT, CONSTRAINT "Visit_pkey" PRIMARY KEY ("id"));
CREATE INDEX "Visit_doctor_id_idx" ON "Visit"("doctor_id");
ALTER TABLE "Visit" ADD CONSTRAINT "Visit_doctor_id_fkey" FOREIGN KEY ("doctor_id") REFERENCES "doctors"("id") ON DELETE RESTRICT ON UPDATE CASCADE;
"""
RAW_TS = """export async function busyRooms(prisma) {
  return prisma.$queryRaw`
    SELECT r.code, count(*) FROM "Visit" v
    JOIN rooms r ON r.code = v."roomCode"
    GROUP BY r.code`;
}
"""


class PrismaTests(unittest.TestCase):
    def test_prisma_schema_migrations_and_raw_sql(self):
        with project({"prisma/schema.prisma": PRISMA, "prisma/migrations/2026_init/migration.sql": PRISMA_SQL,
                      "src/rooms.ts": RAW_TS}) as folder:
            report = tool.build(Path(folder))
        visit = relation(report, "visit", "doctors")
        self.assertEqual((kinds(visit), visit["from"]["columns"], visit["optional"]), (["constraint", "mapping"], ["doctor_id"], False))
        mentor = relation(report, "doctors", "doctors")
        self.assertEqual((kinds(mentor), mentor["from"]["columns"], mentor["optional"]), (["mapping"], ["mentor_id"], True))
        self.assertEqual(relation(report, "profile", "visit")["cardinality"], "one-to-one")
        implicit = relation(report, "doctors", "specialty", via="_DoctorToSpecialty")
        self.assertEqual(implicit["cardinality"], "many-to-many")
        rooms = relation(report, "rooms", "visit")
        self.assertEqual((kinds(rooms), rooms["to"]["columns"], rooms["cardinality"], rooms["direction"]),
                         (["join"], ["roomCode"], "unknown", "unknown"))
        self.assertIn('Visit }o..o{ rooms : "roomCode = code, cardinality unknown (join only)"', tool.render_mermaid(report))
        self.assertEqual(len(report["relations"]), 5)
        self.assertTrue(any("relationMode" in note for note in report["notes"]))
        found = {(item["kind"], item.get("relation") or item.get("table")) for item in report["differences"]}
        self.assertIn(("relation_without_constraint", "doctors.mentor_id -> doctors.id"), found)
        self.assertIn(("model_without_table", "Profile"), found)


DJANGO = """from django.db import models
from django.conf import settings


class Stamped(models.Model):
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class Author(Stamped):
    name = models.CharField(max_length=80, unique=True)


class Book(Stamped):
    isbn = models.CharField(max_length=13, primary_key=True)
    author = models.ForeignKey(Author, on_delete=models.PROTECT)
    editor = models.ForeignKey("staff.Editor", null=True, on_delete=models.SET_NULL, db_column="editor_ref", db_constraint=False)
    sequel = models.OneToOneField("self", null=True, on_delete=models.SET_NULL)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    tags = models.ManyToManyField("Tag")
    readers = models.ManyToManyField("Author", through="Reading", related_name="read")

    class Meta:
        db_table = "books"


class Tag(models.Model):
    label = models.CharField(max_length=20)


class Reading(models.Model):
    book = models.ForeignKey(Book, on_delete=models.CASCADE)
    author = models.ForeignKey(Author, on_delete=models.CASCADE)
"""


class DjangoTests(unittest.TestCase):
    def test_django_default_names_and_declared_relations(self):
        with project({"catalog/models.py": DJANGO}) as folder:
            report = tool.build(Path(folder))
        names = {item["key"] for item in report["tables"]}
        self.assertEqual(names, {"catalog_author", "books", "catalog_tag", "catalog_reading", "staff_editor", "books_tags"})
        author = relation(report, "books", "catalog_author")
        self.assertEqual((author["from"]["columns"], author["to"]["columns"], author["status"]), (["author_id"], ["id"], "declared"))
        editor = relation(report, "books", "staff_editor")
        self.assertEqual((editor["from"]["columns"], editor["optional"], editor["evidence"][0].get("detail")),
                         (["editor_ref"], True, "db_constraint=False"))
        self.assertEqual(relation(report, "books", "books")["cardinality"], "one-to-one")
        self.assertEqual(relation(report, "books", "catalog_tag", via="books_tags")["cardinality"], "many-to-many")
        many = [item for item in report["relations"] if item["via"] == "catalog_reading"]
        self.assertEqual(len(many), 1)
        self.assertEqual(report["differences"], [])
        self.assertTrue(any("no schema files" in note for note in report["notes"]))
        self.assertTrue(any("owner" in note for note in report["notes"]))
        self.assertNotIn("stamped", json.dumps(report).casefold())


ALCHEMY = """from typing import Optional
from sqlalchemy import Column, ForeignKey, ForeignKeyConstraint, Integer, String, Table, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

ticket_labels = Table(
    "ticket_labels", Base.metadata,
    Column("ticket_id", ForeignKey("tickets.id"), primary_key=True),
    Column("label_id", ForeignKey("labels.id"), primary_key=True),
)


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column("email_address", String(120), unique=True, nullable=False)


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        ForeignKeyConstraint(["queue_region", "queue_code"], ["queues.region", "queues.code"]),
        UniqueConstraint("number"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    assignee_id: Mapped[Optional[int]] = mapped_column(ForeignKey(User.id))
    watcher_id = Column(Integer)
    number = Column(String(20))
    queue_region = Column(String(2))
    queue_code = Column(String(8))
    labels = relationship("Label", secondary=ticket_labels)
    reporter = relationship("User")


class Label(Base):
    __tablename__ = "labels"
    id = Column(Integer, primary_key=True)
"""
ALCHEMY_SQL = """CREATE TABLE users (id SERIAL PRIMARY KEY, email_address TEXT NOT NULL);
CREATE TABLE tickets (
  id SERIAL PRIMARY KEY, reporter_id INT NOT NULL REFERENCES users(id), assignee_id INT, watcher_id INT,
  number TEXT, queue_region CHAR(2), queue_code TEXT
);
"""
ALCHEMY_RAW = '''from sqlalchemy import text

WATCHERS = text("""
    SELECT t.id FROM tickets t
    JOIN users u ON u.id = t.watcher_id
    WHERE u.email_address = :email
""")
'''


class AlchemyTests(unittest.TestCase):
    def test_sqlalchemy_both_styles_core_table_and_composite_key(self):
        with project({"app/models.py": ALCHEMY, "schema.sql": ALCHEMY_SQL, "app/reports.py": ALCHEMY_RAW,
                      "app/broken.py": "x = Column(Integer)\nclass Broken(:\n"}) as folder:
            report = tool.build(Path(folder))
        to_users = {tuple(item["from"]["columns"]): item for item in report["relations"]
                    if item["from"]["table"] == "tickets" and item["to"]["table"] == "users"}
        self.assertEqual(set(to_users), {("reporter_id",), ("assignee_id",), ("watcher_id",)})
        self.assertEqual(kinds(to_users[("reporter_id",)]), ["constraint", "mapping"])
        self.assertEqual((kinds(to_users[("assignee_id",)]), to_users[("assignee_id",)]["optional"]), (["mapping"], True))
        self.assertEqual((kinds(to_users[("watcher_id",)]), to_users[("watcher_id",)]["status"]), (["join"], "inferred"))
        composite = relation(report, "tickets", "queues")
        self.assertEqual((composite["from"]["columns"], composite["to"]["columns"]), (["queue_region", "queue_code"], ["region", "code"]))
        self.assertEqual(relation(report, "tickets", "labels", via="ticket_labels")["cardinality"], "many-to-many")
        self.assertEqual(relation(report, "ticket_labels", "tickets")["status"], "declared")
        users = next(item for item in report["tables"] if item["key"] == "users")
        self.assertEqual([item["name"] for item in users["columns"]], ["id", "email_address"])
        self.assertTrue(any("broken.py" in note for note in report["notes"]))
        self.assertEqual(len(report["relations"]), 7)


class AssociationTests(unittest.TestCase):
    def test_association_table_with_foreign_keys_carries_the_many_to_many(self):
        ddl = """CREATE TABLE posts (id INT PRIMARY KEY);
CREATE TABLE labels (id INT PRIMARY KEY);
CREATE TABLE post_labels (
  post_id INT NOT NULL REFERENCES posts (id), label_id INT NOT NULL REFERENCES labels (id), PRIMARY KEY (post_id, label_id));
CREATE TABLE pairs (left_id INT, right_id INT, note TEXT,
  CONSTRAINT fk_pair FOREIGN KEY (left_id, right_id) REFERENCES post_labels (post_id, label_id));
"""
        java = """@Entity @Table(name = "posts")
class Post {
    @Id private Long id;
    @ManyToMany @JoinTable(name = "post_labels") private Set<Label> labels;
}
@Entity @Table(name = "labels")
class Label { @Id private Long id; }
"""
        sql = "SELECT 1 FROM pairs p JOIN post_labels pl\n  ON pl.post_id = p.left_id\n AND pl.label_id = p.right_id;"
        with project({"schema.sql": ddl, "src/Post.java": java, "queries/pairs.sql": sql}) as folder:
            report = tool.build(Path(folder))
        many = relation(report, "posts", "labels", via="post_labels")
        self.assertEqual((many["through"], many["status"], kinds(many)), (True, "enforced", ["constraint", "mapping"]))
        composite = relation(report, "pairs", "post_labels")
        self.assertEqual((composite["from"]["columns"], kinds(composite), composite["join_count"]),
                         (["left_id", "right_id"], ["constraint", "join"], 2))
        self.assertEqual(len(report["relations"]), 4)
        diagram = tool.render_mermaid(report)
        self.assertNotIn("via post_labels", diagram)
        self.assertIn('posts ||--o{ post_labels : "post_id"', diagram)
        self.assertFalse([item for item in report["differences"] if item["kind"] == "relation_without_constraint"])

    def test_association_table_without_foreign_keys_is_a_difference(self):
        ddl = "CREATE TABLE posts (id INT PRIMARY KEY);\nCREATE TABLE post_labels (post_id INT, label_id INT);\n"
        java = '@Entity @Table(name = "posts")\nclass Post {\n    @Id private Long id;\n' \
               '    @ManyToMany @JoinTable(name = "post_labels") private Set<Label> labels;\n}\n' \
               '@Entity @Table(name = "labels")\nclass Label { @Id private Long id; }\n'
        with project({"schema.sql": ddl, "src/Post.java": java}) as folder:
            report = tool.build(Path(folder))
        found = {(item["kind"], item.get("relation") or item.get("table")) for item in report["differences"]}
        self.assertIn(("relation_without_constraint", "posts <-> labels via post_labels"), found)
        self.assertIn(("model_without_table", "labels"), found)

    def test_association_table_from_another_module_and_annotated_target(self):
        tables = 'from sqlalchemy import Column, ForeignKey, Table\n' \
                 'post_labels = Table("post_label_link", metadata, Column("post_id", ForeignKey("posts.id")))\n'
        models = 'class Post(Base):\n    __tablename__ = "posts"\n    id = Column(Integer, primary_key=True)\n' \
                 '    labels: Mapped[list["Label"]] = relationship(secondary=post_labels, back_populates="posts")\n' \
                 '    owners = relationship("Owner", secondary=owner_links)\n\n' \
                 'class Label(Base):\n    __tablename__ = "labels"\n    id = Column(Integer, primary_key=True)\n\n' \
                 'class Owner(Base):\n    __tablename__ = "owners"\n    id = Column(Integer, primary_key=True)\n'
        with project({"app/a_models.py": models, "app/tables.py": tables}) as folder:
            report = tool.build(Path(folder))
        self.assertEqual(relation(report, "posts", "labels", via="post_label_link")["cardinality"], "many-to-many")
        self.assertEqual(relation(report, "posts", "owners", via="owner_links")["cardinality"], "many-to-many")
        self.assertTrue(any("owner_links" in note and "assumed" in note for note in report["notes"]))


class RenameTests(unittest.TestCase):
    def test_a_model_keeps_its_table_when_a_migration_renames_into_that_name(self):
        files = {
            "db/V1__init.sql": "CREATE TABLE customer_orders (id BIGINT PRIMARY KEY, total NUMERIC(12, 2));\n",
            "db/V2__rename.sql": "ALTER TABLE customer_orders RENAME TO orders;\n",
            "src/main/java/shop/Order.java": "@Entity\n@Table(name = \"orders\")\nclass Order {\n"
                                              "    @Id private Long id;\n    private String note;\n}\n",
        }
        with project(files) as folder:
            report = tool.build(Path(folder))
        orders = next(item for item in report["tables"] if item["key"] == "orders")
        self.assertEqual({item["kind"] for item in orders["sources"]}, {"ddl", "model"})
        self.assertTrue({"id", "total"} <= {item["name"] for item in orders["columns"]})
        self.assertEqual([item for item in report["differences"] if item["kind"] == "table_without_model"], [])
        self.assertNotIn("customer_orders", [item["key"] for item in report["tables"]])


class QueryAndCliTests(unittest.TestCase):
    def read(self, sql, origin="sql"):
        model = tool.Model()
        tool.read_query(model, "q.sql", 1, sql, origin)
        return model

    def test_query_reader_ignores_function_from_and_local_names(self):
        model = self.read("SELECT v_total INTO v_x FROM invoices i WHERE i.paid IS DISTINCT FROM true FOR UPDATE")
        self.assertEqual({(item["table"], item["access"]) for item in model.usage.values()}, {("invoices", "read")})
        model = self.read("INSERT INTO totals (id) SELECT a.id FROM accounts a LEFT JOIN owners o ON a.owner_id = o.id(+)")
        self.assertEqual({(item["table"], item["access"]) for item in model.usage.values()},
                         {("totals", "write"), ("accounts", "read"), ("owners", "read")})
        self.assertEqual([(item["left"], item["left_column"], item["right"], item["right_column"]) for item in model.joins],
                         [("accounts", "owner_id", "owners", "id")])
        model = self.read("SELECT * FROM invoices JOIN payments USING (invoice_id)")
        self.assertEqual(len(model.joins), 1)
        model = self.read("INSERT INTO t (x) VALUES (1) ON CONFLICT (x) DO UPDATE SET x = 2; TRUNCATE TABLE staging")
        self.assertEqual({(item["table"], item["access"]) for item in model.usage.values()}, {("t", "write"), ("staging", "write")})

    def test_prose_strings_do_not_become_tables(self):
        with project({"ui.js": 'const a = "Select a row from the table";\nconst b = "Delete from cart";\n'
                               'const c = "update profile set by admin";\n'}) as folder:
            report = tool.build(Path(folder))
        self.assertEqual((report["tables"], report["usage"], report["relations"]), ([], [], []))

    def test_cli_modes_paths_and_test_filter(self):
        with project(dict(SHOP, **{"tests/fixtures/extra.sql": "CREATE TABLE only_in_tests (id INT PRIMARY KEY);"})) as folder:
            def run(*args):
                output = io.StringIO()
                with redirect_stdout(output):
                    code = tool.main(["--root", folder] + list(args))
                return code, output.getvalue()

            code, text = run()
            self.assertEqual(code, 0)
            self.assertIn("data model: 9 tables, 7 relations (4 with a foreign key, 2 declared in code only, 1 seen in joins only)", text)
            self.assertIn("orders.coupon_code -> coupons.code  [many-to-one, optional; declared]  mapping src/main/java/shop/Order.java:16", text)
            self.assertNotIn("only_in_tests", text)
            self.assertIn("only_in_tests", run("--include-tests", "--json")[1])
            report = json.loads(run("--json", "--path", "db")[1])
            self.assertEqual(report["files"]["model"], [])
            self.assertEqual(report["counts"]["declared"], 0)
            self.assertTrue(run("--mermaid", "--columns", "none")[1].startswith("erDiagram"))
            self.assertEqual(tool.main(["--root", str(Path(folder) / "missing")]), 2)

    def test_no_source_text_or_literals_leak_into_the_report(self):
        with project(SHOP) as folder:
            report = tool.build(Path(folder))
        self.assertNotIn("a; b, (c)", json.dumps(report))
        self.assertNotIn("EXTRACT", json.dumps(report))


if __name__ == "__main__":
    unittest.main()
