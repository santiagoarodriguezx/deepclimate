import datetime as dt
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.api.routes import get_scheduler_status, readiness_check
from backend.database.models import Base, JobLease, SourceRun
from backend.main import app


class HealthAndSchedulerTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine)()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_liveness_does_not_require_the_database(self):
        response = TestClient(app).get("/api/health/live")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "alive")

    def test_readiness_reports_ok_against_a_reachable_database(self):
        result = readiness_check(self.db)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["database"], "ok")

    def test_scheduler_status_merges_leases_and_last_runs(self):
        now = dt.datetime.utcnow()
        self.db.add_all([
            JobLease(job_id="siata", owner_id="test-owner", locked_until=now + dt.timedelta(minutes=5), updated_at=now),
            SourceRun(
                source_id="siata", started_at=now, finished_at=now,
                status="success", records_count=42,
            ),
        ])
        self.db.commit()

        status = get_scheduler_status(self.db)
        worker = next(item for item in status["workers"] if item["source_id"] == "siata")

        self.assertTrue(worker["active_lease"])
        self.assertIsNotNone(worker["lease"])
        self.assertEqual(worker["last_run"]["records_count"], 42)
        self.assertFalse(status["embedded_workers"])

    def test_expired_lease_is_not_reported_as_active(self):
        now = dt.datetime.utcnow()
        self.db.add(JobLease(
            job_id="siata", owner_id="dead-owner",
            locked_until=now - dt.timedelta(minutes=5), updated_at=now,
        ))
        self.db.commit()

        status = get_scheduler_status(self.db)
        worker = next(item for item in status["workers"] if item["source_id"] == "siata")
        self.assertFalse(worker["active_lease"])


if __name__ == "__main__":
    unittest.main()
