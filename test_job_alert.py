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
                   company="Example", location="Ahmedabad", source="example.org", url="https://example.org/job?id=1")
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


class Listings(unittest.TestCase):
    def setUp(self):
        self.row = {"@type": "JobPosting", "title": "F&O Trader",
                    "hiringOrganization": {"name": "A & B"},
                    "jobLocation": {"address": {"addressLocality": "Gandhinagar"}},
                    "description": "3-5 years of experience with Python."}

    def parse(self):
        import json
        from listings import parse_page
        return parse_page('<script type="application/ld+json">' + json.dumps(self.row)
                          + '</script>', "https://in.linkedin.com/jobs/view/123")

    def test_blog_and_search(self):
        from listings import candidate
        self.assertFalse(candidate("https://blog.maplesage.com/daily-options-trading-in-gift-city"))
        self.assertFalse(candidate("https://in.indeed.com/q-derivative-jobs.html"))
        self.row["@type"] = "Article"
        self.assertIsNone(self.parse())

    def test_expired(self):
        self.row["validThrough"] = "2020-01-01"
        self.assertIsNone(self.parse())

    def test_location(self):
        self.row["jobLocation"]["address"] = {"addressLocality": "Mumbai", "addressCountry": "IN"}
        self.assertIsNone(self.parse())
        self.row["jobLocationType"] = "TELECOMMUTE"
        self.assertIsNotNone(self.parse())

    def test_details(self):
        message = app.format_message(self.parse())
        for part in ["3-5 years", "A &amp; B", "in.linkedin.com", "Gandhinagar", "Python"]:
            self.assertIn(part, message)
        self.row["description"] = "Established 20 years ago"
        self.assertEqual(app.experience(self.parse()), "See listing")

    def test_unrelated(self):
        self.row["title"] = "Python Developer"
        self.row["description"] = "Options trading experience"
        self.assertIsNone(self.parse())
