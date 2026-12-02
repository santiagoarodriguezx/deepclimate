import concurrent.futures
import datetime as dt
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database.models import Base, JobLease
from backend.services.scheduler import _claim_lease, _release_lease, _renew_lease


class SchedulerLeaseTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.engine = create_engine(f"sqlite:///{Path(self.directory.name) / 'leases.db'}")
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine)

        @contextmanager
        def get_test_db():
            with self.sessions() as db:
                try:
                    yield db
                    db.commit()
                except Exception:
                    db.rollback()
                    raise

        self.patcher = patch("backend.services.scheduler.get_db", get_test_db)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.engine.dispose()
        self.directory.cleanup()

    def test_only_one_concurrent_owner_claims_expired_lease(self):
        now = dt.datetime.utcnow()
        with self.sessions.begin() as db:
            db.add(JobLease(job_id="job", owner_id="old", locked_until=now - dt.timedelta(seconds=1), updated_at=now))
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            claims = list(pool.map(lambda i: _claim_lease("job", f"owner-{i}", 300), range(8)))
        self.assertEqual(sum(claims), 1)

    def test_expired_lease_cannot_be_renewed_and_can_be_reclaimed(self):
        now = dt.datetime.utcnow()
        with self.sessions.begin() as db:
            db.add(JobLease(job_id="job", owner_id="old", locked_until=now - dt.timedelta(seconds=1), updated_at=now))
        self.assertFalse(_renew_lease("job", "old", 300))
        self.assertTrue(_claim_lease("job", "new", 300))
        _release_lease("job", "old")
        self.assertTrue(_renew_lease("job", "new", 300))
        self.assertFalse(_claim_lease("job", "new", 300))


if __name__ == "__main__":
    unittest.main()
