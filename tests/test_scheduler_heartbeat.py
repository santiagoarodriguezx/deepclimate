import asyncio
import threading
import unittest
from unittest.mock import patch

from backend.services.scheduler import _lease_heartbeat, periodic_worker


class HeartbeatTests(unittest.IsolatedAsyncioTestCase):
    async def test_renewal_error_signals_lost_lease(self):
        lost = asyncio.Event()
        with patch("backend.services.scheduler._renew_lease", side_effect=RuntimeError("database unavailable")):
            await _lease_heartbeat("job", "owner", 300, 0, lost)
        self.assertTrue(lost.is_set())

    async def test_worker_waits_for_thread_after_lease_loss(self):
        started = threading.Event()
        finish = threading.Event()
        lost = asyncio.Event()

        def job():
            started.set()
            finish.wait(5)
            return {"status": "success"}

        async def fail_heartbeat(source, owner, lease_seconds, renew_seconds, event):
            await asyncio.to_thread(started.wait, 5)
            event.set()
            lost.set()

        with patch("backend.services.scheduler._seconds_until_due", return_value=0), patch(
            "backend.services.scheduler._claim_lease", return_value=True
        ) as claim, patch("backend.services.scheduler._release_lease") as release, patch(
            "backend.services.scheduler._lease_heartbeat", side_effect=fail_heartbeat
        ):
            worker = asyncio.create_task(periodic_worker("test", 60, job))
            try:
                await asyncio.wait_for(lost.wait(), 5)
                await asyncio.sleep(0.05)
                self.assertEqual(claim.call_count, 1)
                release.assert_not_called()
            finally:
                finish.set()
                worker.cancel()
                await asyncio.gather(worker, return_exceptions=True)


if __name__ == "__main__":
    unittest.main()
