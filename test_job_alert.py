import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import job_alert as app


class Alerts(unittest.TestCase):
    @patch("job_alert.send_telegram")
    def test_full_repeat(self, send):
        app.search_all.return_value = [dict(self.job, url=f"https://example.org/job?id={i}")
                                       for i in range(12)] + [self.job]
        app.run_search(False, False)
        self.assertEqual(send.call_count, 10)
        send.reset_mock()
        app.run_search(True, False)
        self.assertEqual(send.call_count, 13)
        self.assertIn("12/12", send.call_args.args[0])
        send.reset_mock()
        app.run_search(False, False)
        send.assert_not_called()

    @patch("job_alert.updates")
    @patch("job_alert.send_telegram")
    def test_poll(self, send, updates):
        chat = {"type": "private", "id": "other"}
        updates.return_value = [{"update_id": 9, "message": {"chat": chat, "text": "/run"}}]
        with patch("sys.argv", ["job_alert.py", "--poll"]):
            app.main()
            app.search_all.assert_not_called()
            chat["id"] = "dummy"
            app.search_all.return_value = []
            app.main()
            updates.assert_called_with(offset=10, limit=1)
            self.assertIn("No matching", send.call_args.args[0])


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


class DirectoryTests(unittest.TestCase):
    def test_locations(self):
        from companies import directory
        self.assertIn("Graviton", directory("giftcity Gujarat")[0])
        self.assertIn("Futures First", directory("SG Road")[0])
        self.assertNotIn("Upstox", directory("Gujarat", True)[0])
        self.assertEqual("".join(directory("India")).count("Graviton Research Capital"), 1)
        self.assertIn("Coverage", directory("Missing Place")[0])
        self.assertIn("&lt;", directory("<area>")[0])

    @patch.object(app, "CHAT_ID", "42")
    @patch.object(app, "BOT_TOKEN", "dummy")
    @patch("sys.argv", ["job_alert.py", "--poll"])
    @patch("time.sleep")
    @patch("job_alert.run_search")
    @patch("job_alert.send_telegram")
    @patch("job_alert.updates")
    def test_company_poll(self, updates, send, search, sleep):
        updates.return_value = [
            {"update_id": i, "message": {"chat": {"type": "private", "id": i},
                                         "text": "/prop GIFT City"}} for i in (41, 42)]
        with patch("job_alert.live", return_value=["web leads"]):
            app.main()
        self.assertEqual(send.call_count, 2)
        self.assertIn("Jainam", send.call_args_list[0].args[0])
        search.assert_not_called()
        updates.assert_called_with(offset=43, limit=1)


class LiveTests(unittest.TestCase):
    def test_web_filters(self):
        from discovery import leads
        row = dict(title="A & B", body="Prop trading desk Ahmedabad", href="https://example.org/a")
        self.assertEqual(len(leads([row, row], "Ahmedabad", True)), 1)
        self.assertFalse(leads([row], "Mumbai", True))
        self.assertFalse(leads([dict(row, body="Ahmedabad stock broker")], "Ahmedabad", True))
        self.assertFalse(leads([dict(row, href="javascript:test")], "Ahmedabad", True))

    @patch("discovery.search", return_value=None)
    def test_offline(self, search):
        from discovery import live
        self.assertIn("unavailable", next(live("Gujarat", True)))

    @patch.object(app, "CHAT_ID", "42")
    def test_listener(self):
        import instant
        from unittest.mock import Mock
        pool = Mock()
        batch = [{"update_id": 4, "message": {"chat": {"id": 42, "type": "private"},
                                             "text": "/companies GIFT City"}}]
        with patch.object(app, "updates", side_effect=[batch, KeyboardInterrupt]) as poll:
            with self.assertRaises(KeyboardInterrupt):
                instant.listen(pool)
            poll.assert_called_with(timeout=25, offset=5)
        pool.submit.assert_any_call(instant.work, "/companies", "GIFT City")

class GujaratCoverage(unittest.TestCase):
    def test_firms_and_areas(self):
        from companies import directory
        pages = directory("Gujarat")
        self.assertTrue(all(len(p) <= 3500 for p in pages))
        for area, firm in [("Navrangpura", "Mansukh"), ("Bodakdev", "Junomoneta"),
                           ("Anandnagar", "C D Integrated"), ("Ambli", "Arya Fin"),
                           ("Rajkot", "Marwadi"), ("Gandhinagar", "Millennium")]:
            self.assertIn(firm, "".join(directory(area)))
            self.assertEqual("".join(pages).count("<b>" + firm), 1)
        self.assertIn("Arya Fin", "".join(directory("Gujarat", True)))


class SearchHistory(unittest.TestCase):
    def test_district_and_state(self):
        import discovery as d
        rows = [dict(title="Options Trader at Example — Ahmedabad",
                     body="Ashram Road Ahmedabad", href="https://in.linkedin.com/jobs/view/example")]
        with tempfile.TemporaryDirectory() as tmp, patch.object(d, "DB", Path(tmp)/"test.db"):
            with patch.object(d, "search", return_value=rows):
                self.assertIn("1 saved", next(d.live("Gujarat", False)))
            with patch.object(d, "search", return_value=None):
                self.assertIn("Example", next(d.live("Ashram Road", False)))
            with patch.object(d, "search", side_effect=AssertionError):
                self.assertIn("Example", next(d.live("Ahmedabad", False, cached=True)))
                self.assertNotIn("Example", next(d.live("Gujarat", True, cached=True)))
                self.assertNotIn("Example", next(d.live("Maharashtra", False, cached=True)))

    def test_kwikwiz(self):
        from companies import directory
        self.assertIn("Kwikwiz", "".join(directory("Ashram Road")))


class RegistryTests(unittest.TestCase):
    @patch("registry.requests.get")
    def test_pagination_cache(self, get):
        import registry as r
        get.return_value.json.side_effect = [
            {"data": [{"Title": name, "DirSubCategoryName": "Broker Dealers",
                       "PaginationRequest": {"PageNumber": i, "TotalPage": 2}}]}
            for i, name in enumerate(["A & B", "Other"], 1)]
        with tempfile.TemporaryDirectory() as tmp, patch.object(r, "CACHE", Path(tmp)/"cache.json"):
            self.assertIn("2 names", next(r.pages()))
            self.assertIn("A &amp; B", next(r.pages("a &")))
            self.assertEqual(get.call_count, 2)

    @patch("registry.fetch", side_effect=ValueError)
    def test_fallback(self, fetch):
        import registry as r
        with tempfile.TemporaryDirectory() as tmp, patch.object(r, "CACHE", Path(tmp)/"cache.json"):
            self.assertIn("unavailable", next(r.pages()))
            r.CACHE.write_text('{"date":"2025-01-01","names":["Last saved"]}')
            self.assertIn("Last saved", next(r.pages()))


class IfscSummary(unittest.TestCase):
    def test_categories(self):
        import registry as r
        names = [n for _, _, group in r.GROUPS.values() for n in group]
        self.assertEqual(len(names), 107)
        self.assertEqual(len(set(names)), 107)
        with patch.object(r, "dealers", return_value={"names": names + ["New firm"], "date": "today"}):
            self.assertIn("108 names", next(r.pages("summary")))
            self.assertIn("Quadeye", next(r.pages("focus")))
            self.assertIn("New firm", next(r.pages("other")))
            self.assertIn("KOTAK", next(r.pages("kotak")))


class PersonalTests(unittest.TestCase):
    def setUp(self):
        import assistant_bot as a
        self.a = a
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        mock = patch.object(a, "DB", Path(temp.name)/"personal.db")
        mock.start()
        self.addCleanup(mock.stop)
        self.job = dict(company="=1+1", title="Options Trader", location="GIFT City",
                        body="Python, 3-5 years of experience", url="https://example.org/job", source="example.org")

    def test_tracker_and_export(self):
        import zipfile
        from io import BytesIO
        a = self.a
        self.assertEqual(a.remember("one",self.job),1)
        a.track("/save","1")
        a.track("/applied","1")
        a.track("/interview","1 "+str(a.now().date()))
        a.track("/followup","1 2025-01-01")
        self.assertEqual(a.remember("one",self.job),1)
        self.assertIn("Interview · 1", a.report())
        self.assertIn("followup 2025-01-01", a.report())
        with zipfile.ZipFile(BytesIO(a.workbook())) as file:
            self.assertIsNone(file.testzip())
            self.assertNotIn(b"<f>",file.read("xl/worksheets/sheet1.xml"))
            self.assertIn(b"=1+1",file.read("xl/sharedStrings.xml"))
        a.track("/rejected","1")
        self.assertNotIn("followup 2025",a.report())

    @patch("job_alert.deliver")
    @patch("time.sleep")
    def test_search(self, sleep, send):
        a = self.a
        a.action(app,"/set","years 2")
        with patch.object(app,"search_all",return_value=[self.job]):
            a.action(app,"/options","")
            self.assertIn("Job #1", send.call_args.args[0])
            self.assertIn("below stated experience",send.call_args.args[0])
        self.assertIn("career@quadeye.com",a.company("Quadeye"))

    @patch("job_alert.send_telegram")
    def test_menu(self, send):
        self.a.action(app,"/menu","")
        self.assertEqual(len(send.call_args.args[1]["keyboard"]),6)
        with patch.object(app,"CHAT_ID","123"):
            msg = dict(chat=dict(type="private",id=123),text="📥 Excel")
            self.assertEqual(list(app.commands([dict(message=msg)])),[("/excel","")])

    @patch("time.sleep")
    @patch("job_alert.deliver")
    def test_daily_once(self, send, sleep):
        a = self.a
        with patch.object(a,"now",return_value=a.datetime(2026,12,12,9)), patch.object(
                a.discovery,"store_matches",return_value={}), patch.object(a.discovery,"live",return_value=[]) as live:
            a.daily(app)
            a.daily(app)
            live.assert_called_once()
            self.assertEqual(send.call_count,2)


class AnyFieldTests(unittest.TestCase):
    def test_inputs(self):
        from fields import request,match
        for cmd,args,expected in [
            ("sales","releted",("sales","Gujarat")),("sales","related",("sales","Gujarat")),
            ("hr","in Surat",("hr","Surat")),("/find","Mechanical Engineer | Rajkot",("mechanical engineer","Rajkot")),
            ("digital","marketing jobs Ahmedabad",("digital marketing","Ahmedabad")),
            ("/jobs","Ahmedabad",None),("/companies","Gujarat",None),
            ("/prop","Gujarat",None),("/find","sales @private",None)]:
            self.assertEqual(request(cmd,args,"Gujarat"),expected)
        self.assertFalse(match("sales","Salesforce engineer"))
        self.assertTrue(match("sales","Business Development Executive"))

    def test_page(self):
        import fields
        from unittest.mock import Mock
        html="""<h1 class="topcard__title">Sales Manager</h1>
        <div class="topcard__flavor-row"><span class="topcard__flavor">Test</span>
        <span class="topcard__flavor--bullet">Ahmedabad</span></div>
        <div class="description__text">B2B Sales</div>"""
        with patch.object(fields.requests,"get",return_value=Mock(status_code=200,text=html)) as get:
            url="https://in.linkedin.com/jobs/view/1"
            self.assertEqual(fields.page(url,"sales","Gujarat")["company"],"Test")
            self.assertIsNone(fields.page(url,"hr","Gujarat"))
            self.assertIsNone(fields.page(url,"sales","Mumbai"))
            get.return_value.text+=" No longer accepting applications"
            self.assertIsNone(fields.page(url,"sales","Ahmedabad"))

    @patch("time.sleep")
    @patch("job_alert.deliver")
    @patch("fields.company_leads",return_value=[])
    @patch("fields.search")
    def test_saved(self,search,leads,send,sleep):
        import assistant_bot as a
        job=dict(company="Sample",title="Sales Manager",location="Surat",body="CRM",source="example.org",url="https://example.org/open")
        search.return_value=([job,job],[],10)
        with tempfile.TemporaryDirectory() as tmp, patch.object(a,"DB",Path(tmp)/"tracker.db"):
            a.action(app,"sales","related")
            self.assertIn("Job #1",send.call_args.args[0])
            a.action(app,"/saved","sales | Gujarat")
            self.assertIn("Sample",send.call_args.args[0])
            a.action(app,"/saved","hr | Gujarat")
            self.assertNotIn("Sample",send.call_args.args[0])
            self.assertEqual(search.call_count,1)
            self.assertIn("Applied",a.track("/applied","1"))
            self.assertGreater(len(a.workbook()),1000)
