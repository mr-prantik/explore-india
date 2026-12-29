
import unittest
import uuid

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier, Event
from unittest.mock import patch

from sqlalchemy import text, select
from sqlalchemy.exc import IntegrityError

import app.models

from app.test_database import (
    TestSessionLocal,
    test_engine,
    verify_test_database,
)

from app.models.destination import Destination
from app.models.learning_category import LearningCategory
from app.models.knowledge_source import KnowledgeSource
from app.models.knowledge_fact import KnowledgeFact

from app.services.knowledge_extraction import (
    ExtractedFact,
)

from app.services.knowledge_persistence import (
    persist_knowledge_facts,
)


from app.services.source_permissions import SourcePermissionError

SOURCE_URL = "https://example.com/integration-test"

SOURCE_TEXT = (
    "Jaipur is the capital of Rajasthan. "
    "Rajasthan is located in northwestern India."
)

FACT_TEXT = "Jaipur is the capital of Rajasthan."


class TestKnowledgePostgres(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        database_name = verify_test_database()

        if database_name != "explore_india_test":
            raise RuntimeError(
                "Unsafe database target."
            )

        print("\nIntegration database:", database_name)

    def setUp(self):

        self.destination_id = uuid.uuid4()
        self.category_id = uuid.uuid4()
        self.source_id = uuid.uuid4()

        self.addCleanup(self.cleanup_records)

        self.fact = ExtractedFact(
            fact_text=FACT_TEXT,
            evidence_excerpt=FACT_TEXT,
            source_locator=SOURCE_URL,
        )

        # Only the URL allowlist is mocked.
        # All database operations use real PostgreSQL.

        url_patcher = patch(
            "app.services.knowledge_persistence."
            "validate_source_url",
            return_value=True,
        )

        url_patcher.start()

        self.addCleanup(url_patcher.stop)

        self.create_fixtures()

    def create_fixtures(self):

        with TestSessionLocal() as db:

            destination = Destination(
                id=self.destination_id,
                name=f"Test Rajasthan {self.destination_id}",
                slug=f"test-{self.destination_id}",
                destination_type="state",
                is_playable=True,
                is_active=True,
            )

            category = LearningCategory(
                id=self.category_id,
                name=f"Test Geography {self.category_id}",
                slug=f"test-{self.category_id}",
                description="Integration testing category.",
                icon="map",
            )

            source = KnowledgeSource(
                id=self.source_id,
                publisher="Integration Test Publisher",
                source_title="Simulated Educational Source",
                source_url=SOURCE_URL,
                verification_status="approved",
                license_name="Simulated Test License",
                automated_retrieval_allowed=True,
                ai_processing_allowed=True,
                evidence_storage_allowed=True,
                educational_adaptation_allowed=True,
                commercial_use_allowed=True,
                attribution_required=True,
                attribution_text="Integration Test Publisher",
                permission_reviewed_at=datetime.now(timezone.utc),
                permission_expires_at=datetime.now(timezone.utc) + timedelta(days=30),
                license_info="Simulated test permission only.",
                policy_url="https://example.com/policy",
                robots_allowed=True,
                robots_checked_at=datetime.now(timezone.utc),
                reviewed_at=datetime.now(timezone.utc),
                review_notes="Isolated test fixture only.",
            )

            db.add_all([
                destination,
                category,
                source,
            ])

            db.commit()

    def cleanup_records(self):

        with TestSessionLocal() as db:

            db.query(KnowledgeFact).filter_by(
                knowledge_source_id=self.source_id
            ).delete(synchronize_session=False)

            db.query(KnowledgeSource).filter_by(
                id=self.source_id
            ).delete(synchronize_session=False)

            db.query(LearningCategory).filter_by(
                id=self.category_id
            ).delete(synchronize_session=False)

            db.query(Destination).filter_by(
                id=self.destination_id
            ).delete(synchronize_session=False)

            db.commit()

    def persist(self, facts=None):

        with TestSessionLocal() as db:

            return persist_knowledge_facts(
                db=db,
                knowledge_source_id=self.source_id,
                destination_id=self.destination_id,
                category_id=self.category_id,
                source_url=SOURCE_URL,
                source_text=SOURCE_TEXT,
                facts=(
                    [self.fact]
                    if facts is None
                    else facts
                ),
            )

    def count_facts(self):

        with TestSessionLocal() as db:

            return db.query(KnowledgeFact).filter_by(
                knowledge_source_id=self.source_id
            ).count()

    def test_actual_postgres_insertion(self):

        result = self.persist()

        self.assertEqual(
            result["inserted_count"], 1
        )

        self.assertEqual(
            self.count_facts(), 1
        )

    def test_fact_relationships(self):

        self.persist()

        with TestSessionLocal() as db:

            fact = db.query(KnowledgeFact).filter_by(
                knowledge_source_id=self.source_id
            ).one()

            self.assertEqual(
                fact.destination_id,
                self.destination_id,
            )

            self.assertEqual(
                fact.category_id,
                self.category_id,
            )

            self.assertEqual(
                fact.knowledge_source_id,
                self.source_id,
            )

            self.assertEqual(
                fact.destination.id,
                self.destination_id,
            )

            self.assertEqual(
                fact.category.id,
                self.category_id,
            )

            self.assertEqual(
                fact.knowledge_source.id,
                self.source_id,
            )

    def test_pending_review_status(self):

        self.persist()

        with TestSessionLocal() as db:

            fact = db.query(KnowledgeFact).filter_by(
                knowledge_source_id=self.source_id
            ).one()

            self.assertEqual(
                fact.review_status, "pending"
            )

            self.assertIsNone(fact.reviewed_at)
            self.assertIsNone(fact.review_notes)

    def test_duplicate_across_transactions(self):

        first_result = self.persist()
        second_result = self.persist()

        self.assertEqual(
            first_result["inserted_count"], 1
        )

        self.assertEqual(
            second_result["inserted_count"], 0
        )

        self.assertEqual(
            second_result["skipped_duplicates"], 1
        )

        self.assertEqual(
            self.count_facts(), 1
        )

    def test_case_insensitive_duplicate(self):

        self.persist()

        duplicate = ExtractedFact(
            fact_text=FACT_TEXT.upper(),
            evidence_excerpt=FACT_TEXT,
            source_locator=SOURCE_URL,
        )

        result = self.persist([duplicate])

        self.assertEqual(
            result["skipped_duplicates"], 1
        )

        self.assertEqual(
            self.count_facts(), 1
        )

    def test_pending_source_rejected(self):

        with TestSessionLocal() as db:

            source = db.get(
                KnowledgeSource,
                self.source_id,
            )

            source.verification_status = "pending"

            db.commit()

        with self.assertRaises(ValueError):

            self.persist()

        self.assertEqual(
            self.count_facts(), 0
        )

    def test_rejected_source_blocked(self):

        with TestSessionLocal() as db:

            source = db.get(
                KnowledgeSource,
                self.source_id,
            )

            source.verification_status = "rejected"

            db.commit()

        with self.assertRaises(ValueError):

            self.persist()

        self.assertEqual(
            self.count_facts(), 0
        )

    def test_fabricated_evidence_blocked(self):

        invalid_fact = ExtractedFact(
            fact_text="Unsupported statement.",
            evidence_excerpt="Fabricated evidence.",
            source_locator=SOURCE_URL,
        )

        with self.assertRaises(ValueError):

            self.persist([invalid_fact])

        self.assertEqual(
            self.count_facts(), 0
        )

    def test_foreign_key_constraint(self):

        with TestSessionLocal() as db:

            invalid_record = KnowledgeFact(
                id=uuid.uuid4(),
                destination_id=uuid.uuid4(),
                category_id=self.category_id,
                knowledge_source_id=self.source_id,
                fact_text=FACT_TEXT,
                evidence_excerpt=FACT_TEXT,
                source_locator=SOURCE_URL,
                review_status="pending",
            )

            db.add(invalid_record)

            with self.assertRaises(IntegrityError) as error:

                db.commit()

            self.assertEqual(
                error.exception.orig.sqlstate,
                "23503",
            )

            db.rollback()

        self.assertEqual(
            self.count_facts(), 0
        )

    def test_invalid_review_status_constraint(self):

        with TestSessionLocal() as db:

            invalid_record = KnowledgeFact(
                id=uuid.uuid4(),
                destination_id=self.destination_id,
                category_id=self.category_id,
                knowledge_source_id=self.source_id,
                fact_text=FACT_TEXT,
                evidence_excerpt=FACT_TEXT,
                source_locator=SOURCE_URL,
                review_status="invalid_status",
            )

            db.add(invalid_record)

            with self.assertRaises(IntegrityError) as error:

                db.commit()

            self.assertEqual(
                error.exception.orig.sqlstate,
                "23514",
            )

            db.rollback()

        self.assertEqual(
            self.count_facts(), 0
        )

    def test_actual_transaction_rollback(self):

        with TestSessionLocal() as db:

            valid_record = KnowledgeFact(
                id=uuid.uuid4(),
                destination_id=self.destination_id,
                category_id=self.category_id,
                knowledge_source_id=self.source_id,
                fact_text=FACT_TEXT,
                evidence_excerpt=FACT_TEXT,
                source_locator=SOURCE_URL,
                review_status="pending",
            )

            db.add(valid_record)

            # Send the valid INSERT to PostgreSQL.

            db.flush()

            count = db.query(KnowledgeFact).filter_by(
                knowledge_source_id=self.source_id
            ).count()

            self.assertEqual(count, 1)

            invalid_record = KnowledgeFact(
                id=uuid.uuid4(),
                destination_id=self.destination_id,
                category_id=self.category_id,
                knowledge_source_id=self.source_id,
                fact_text="Invalid transaction record.",
                evidence_excerpt=FACT_TEXT,
                source_locator=SOURCE_URL,
                review_status="invalid_status",
            )

            db.add(invalid_record)

            with self.assertRaises(IntegrityError):

                db.commit()

            db.rollback()

        # Both records must be absent after rollback.

        self.assertEqual(
            self.count_facts(), 0
        )

    def test_concurrent_duplicate_prevention(self):

        barrier = Barrier(2)

        def worker():

            with TestSessionLocal() as db:

                db.execute(
                    text(
                        "SET LOCAL lock_timeout = '10s'"
                    )
                )

                barrier.wait(timeout=10)

                return persist_knowledge_facts(
                    db=db,
                    knowledge_source_id=self.source_id,
                    destination_id=self.destination_id,
                    category_id=self.category_id,
                    source_url=SOURCE_URL,
                    source_text=SOURCE_TEXT,
                    facts=[self.fact],
                )

        with ThreadPoolExecutor(max_workers=2) as executor:

            first = executor.submit(worker)
            second = executor.submit(worker)

            results = [
                first.result(timeout=30),
                second.result(timeout=30),
            ]

        total_inserted = sum(
            result["inserted_count"]
            for result in results
        )

        total_duplicates = sum(
            result["skipped_duplicates"]
            for result in results
        )

        self.assertEqual(total_inserted, 1)
        self.assertEqual(total_duplicates, 1)

        self.assertEqual(
            self.count_facts(), 1
        )


    def update_source(self, **changes):
        with TestSessionLocal() as db:
            source = db.get(KnowledgeSource, self.source_id)
            for field, value in changes.items():
                setattr(source, field, value)
            db.commit()

    def test_storage_denied(self):
        self.update_source(evidence_storage_allowed=False)
        with self.assertRaises(SourcePermissionError):
            self.persist()
        self.assertEqual(self.count_facts(), 0)

    def test_storage_unknown(self):
        self.update_source(evidence_storage_allowed=None)
        with self.assertRaises(SourcePermissionError):
            self.persist()
        self.assertEqual(self.count_facts(), 0)

    def test_storage_expired(self):
        self.update_source(permission_expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
        with self.assertRaises(SourcePermissionError):
            self.persist()
        self.assertEqual(self.count_facts(), 0)

    def test_storage_stale_identity_map(self):
        with TestSessionLocal() as db:
            cached = db.get(KnowledgeSource, self.source_id)
            self.assertIs(cached.evidence_storage_allowed, True)
            self.update_source(evidence_storage_allowed=False)
            self.assertIs(cached.evidence_storage_allowed, True)
            with self.assertRaises(SourcePermissionError):
                persist_knowledge_facts(db, self.source_id, self.destination_id,
                                        self.category_id, SOURCE_URL, SOURCE_TEXT, [self.fact])
        self.assertEqual(self.count_facts(), 0)

    def test_storage_expiry_after_real_flush(self):
        from app.services import knowledge_persistence as service
        from app.services.source_permissions import validate_source_permissions
        calls = 0
        def validate(source, operation):
            nonlocal calls
            calls += 1
            now = datetime.now(timezone.utc)
            if calls == 3:
                now = source.permission_expires_at
            return validate_source_permissions(source, operation, now=now)
        with patch.object(service, "validate_source_permissions", side_effect=validate):
            with self.assertRaises(SourcePermissionError):
                self.persist()
        self.assertEqual(calls, 3)
        self.assertEqual(self.count_facts(), 0)

    def test_storage_revocation_commits_before_insert(self):
        started = Event()
        def worker():
            with TestSessionLocal() as db:
                db.execute(text("SET LOCAL lock_timeout = '10s'"))
                started.set()
                return persist_knowledge_facts(db, self.source_id, self.destination_id,
                                               self.category_id, SOURCE_URL, SOURCE_TEXT, [self.fact])
        with ThreadPoolExecutor(max_workers=1) as executor:
            with TestSessionLocal() as db:
                source = db.execute(select(KnowledgeSource).where(
                    KnowledgeSource.id == self.source_id).with_for_update()).scalar_one()
                source.evidence_storage_allowed = False
                db.flush()
                future = executor.submit(worker)
                self.assertTrue(started.wait(timeout=5))
                db.commit()
            with self.assertRaises(SourcePermissionError):
                future.result(timeout=15)
        self.assertEqual(self.count_facts(), 0)


if __name__ == "__main__":

    try:

        unittest.main(verbosity=2)

    finally:

        test_engine.dispose()
