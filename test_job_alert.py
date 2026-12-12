import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import job_alert as app


class Alerts(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        job = dict(title="Derivatives trader Ahmedabad", body="Python options 4 years",
                   source="example.org", url="https://example.org/job?id=1")
        self.job = job
        for mock in (patch.object(app, "SEEN_FILE", Path(temp.name) / "seen.json"),
                     patch.object(app, "BOT_TOKEN", "dummy"),
                     patch.object(app, "CHAT_ID", "dummy"),
                     patch.object(app, "search_all", return_value=[job, job]),
                     patch("time.sleep"), patch("sys.argv", ["job_alert.py"])):
            mock.start()
            self.addCleanup(mock.stop)

    @patch("job_alert.send_telegram")
    def test_repeat_runs(self, send):
        app.main()
        app.main()
        send.assert_called_once()

    @patch("job_alert.requests.post")
    def test_rejected(self, post):
        post.return_value.json.return_value = {"ok": False}
        with self.assertRaises(SystemExit):
            app.main()
        self.assertFalse(app.load_seen())

    @patch("job_alert.send_telegram")
    def test_preview(self, send):
        with patch("sys.argv", ["job_alert.py", "--dry-run"]):
            app.main()
        send.assert_not_called()
        self.assertFalse(app.SEEN_FILE.exists())

    def test_job_ids(self):
        key = app.make_key(self.job)
        self.assertEqual(key, app.make_key(dict(self.job, url=self.job["url"] + "&utm_source=x")))
        self.assertNotEqual(key, app.make_key(dict(self.job, url=self.job["url"] + "2")))
