
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import database as db


class RFQMigrationTests(unittest.TestCase):
    def test_legacy_sqlite_rfq_and_quote_survive_repeatable_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.db"

            # Close the SQLite connection explicitly after creating
            # the legacy database, including on Windows.
            with closing(sqlite3.connect(path)) as c:
                with c:
                    c.executescript(
                        db.SCHEMA.replace(
                            ",description TEXT NOT NULL DEFAULT ''",
                            ""
                        )
                    )

                    for uid, role in [
                        ("e", "employer"),
                        ("v", "vendor")
                    ]:
                        c.execute(
                            "INSERT INTO users("
                            "id,email,password_hash,full_name,"
                            "role,status,created_at"
                            ") VALUES(?,?,?,?,?,?,?)",
                            (
                                uid,
                                uid + "@example.test",
                                "test-only",
                                uid,
                                role,
                                "active",
                                "2026"
                            )
                        )

                    c.execute(
                        "INSERT INTO rfqs("
                        "id,owner_id,title,category,"
                        "units,budget,created_at"
                        ") VALUES(1,?,?,?,?,?,?)",
                        (
                            "e",
                            "Existing request",
                            "Training",
                            2,
                            500,
                            "2026"
                        )
                    )

                    c.execute(
                        "INSERT INTO quotes("
                        "id,rfq_id,vendor_id,amount,notes,created_at"
                        ") VALUES(1,1,?,?,?,?)",
                        ("v", 400, "Existing quote", "2026")
                    )

            # Migration must be repeatable.
            db.init_db(path)
            db.init_db(path)

            # Verify that the new field exists and old data survives.
            with db.connect(path) as c:
                row = c.execute(
                    "SELECT * FROM rfqs WHERE id=1"
                ).fetchone()

                self.assertEqual(row["description"], "")
                self.assertEqual(row["title"], "Existing request")

                quote = c.execute(
                    "SELECT notes FROM quotes WHERE id=1"
                ).fetchone()

                self.assertEqual(quote["notes"], "Existing quote")


if __name__ == "__main__":
    unittest.main()
