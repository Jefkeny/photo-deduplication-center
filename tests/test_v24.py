"""Synthetic photo imports only. Dockerfile runs these as an unprivileged user."""

import os
import re
import shutil
import unittest
from unittest.mock import patch

from PIL import Image
from test_pdc import PDC as Base

from pdc import core as C
from pdc import reviewed as R
from pdc import scanner, service_log, transfer, web, writer


class V24(Base):
    def setUp(self):
        super().setUp()
        self.dest = self.data.parent / "reviewed"
        self.dest.mkdir()
        for ctx in (
            patch.object(R, "ROOT", self.dest),
            patch.dict(
                os.environ,
                {
                    "REVIEWED_ENABLED": "true",
                    "CHECK_MOUNTS": "false",
                    "DATA_ROOT": str(self.data),
                    "MIN_FREE_MB": "16",
                    "SCAN_DELAY_MS": "0",
                },
            ),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)
        writer.prepare()

    def scan(self, close=True):
        self.assertEqual(scanner.scan("full"), "done")
        if close:
            with C.db() as c:
                c.execute("UPDATE pairs SET decision='ignored' WHERE active=1")
                self.assertEqual(R.blockers(c), [])

    def form(self, *folders):
        return [("csrf", self.csrf()), ("mode", "folders" if folders else "all")] + [
            ("folder", name) for name in folders
        ]

    def preview(self, *folders):
        form = self.form(*folders)
        r = self.wsgi("/reviewed/preview", "POST", form)
        self.assertEqual(r["status"], "200 OK", r["body"][-500:])
        self.assertIn(R.HOST.encode(), r["body"])
        return form + [
            ("confirm", re.search(rb'name="confirm" value="([^"]+)"', r["body"])[1].decode())
        ]

    def queue(self, *folders):
        before = {p: p.read_bytes() for p in self.dest.rglob("*") if p.is_file()}
        f = self.preview(*folders)
        r = self.wsgi("/reviewed/commit", "POST", f)
        self.assertEqual(r["status"], "303 See Other")
        self.assertEqual(r["headers"]["Location"], "/reviewed")
        self.assertEqual(before, {p: p.read_bytes() for p in self.dest.rglob("*") if p.is_file()})
        return f

    def execute_job(self, status="done"):
        self.assertTrue(writer.process_one())
        with C.db() as c:
            r = c.execute(
                "SELECT * FROM jobs WHERE action='export' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            self.assertEqual(r["status"], status, r["message"])
            self.assertEqual(c.execute("PRAGMA quick_check").fetchone()[0], "ok")
            return r["message"]

    def v24_full_delivery_preserves_bytes_and_mtime(self):
        before = {x.name: (x.read_bytes(), x.stat().st_mtime_ns) for x in (self.a, self.b)}
        self.scan()
        self.queue()
        self.execute_job()
        for name, (payload, ts) in before.items():
            dest = self.dest / "Import" / name
            self.assertEqual(payload, dest.read_bytes())
            self.assertEqual(ts, dest.stat().st_mtime_ns)
            self.assertFalse((self.p / name).exists())
        self.assertEqual(list((self.photos / transfer.PRIVATE).iterdir()), [])
        with C.db() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM files WHERE present=1").fetchone()[0], 0
            )
            self.assertEqual(
                c.execute("SELECT count(*) FROM transfers WHERE state='done'").fetchone()[0], 2
            )

    def v24_multiple_nested_folders_and_protected(self):
        folders = ["2026/A & B", "2026/A & B/Küste", "C", "Geheim", "C2"]
        for name in folders:
            d = self.p / name
            d.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.b, d / "x.jpg")
        with patch.dict(os.environ, {"PROTECTED_DIRS": "Import/Geheim"}):
            self.scan()
            self.queue(*["Import/" + v for v in folders[:3]])
            self.execute_job()
            for n in folders[:3]:
                self.assertTrue((self.dest / "Import" / n / "x.jpg").exists())
            for n in folders[3:]:
                self.assertTrue((self.p / n / "x.jpg").exists())
            self.assertTrue(self.a.exists())
            self.scan()
            self.queue()
            self.execute_job()
            self.assertTrue((self.p / "Geheim" / "x.jpg").exists())

    def v24_quarantine_then_refresh_then_export(self):
        self.scan(False)
        self.assertEqual(self.job("move", self.pair()["id"], "b")["status"], "done")
        with C.db() as c:
            self.assertTrue(R.blockers(c))
            backup = c.execute("SELECT stored FROM moves").fetchone()[0]
        self.scan()
        self.queue()
        self.execute_job()
        self.assertTrue((self.dest / "Import" / "a.jpg").exists())
        self.assertFalse((self.dest / "Import" / "b.jpg").exists())
        self.assertTrue((self.q / backup).is_file())
        self.assertEqual(len(list((self.photos / writer.HOLD).iterdir())), 1)

    def v24_only_full_no_open_pairs(self):
        self.assertEqual(scanner.scan("exact"), "done")
        self.assertIn("Vollscan", self.wsgi("/reviewed")["body"].decode())
        self.scan(False)
        for k in ("exact", "similar", "review"):
            with C.db() as c:
                c.execute("UPDATE pairs SET kind=?", (k,))
            self.assertIn("400", self.wsgi("/reviewed/preview", "POST", self.form())["status"])
        self.assertFalse(writer.process_one())

    def v24_no_export_from_managed_or_without_optin(self):
        self.scan()
        for env in (
            {"LIBRARY_MODE": "managed"},
            {"WRITE_ENABLED": "false"},
            {"REVIEWED_ENABLED": "false"},
        ):
            with patch.dict(os.environ, env):
                self.assertIn("403", self.wsgi("/reviewed/preview", "POST", self.form())["status"])
                if env.get("LIBRARY_MODE") == "managed":
                    self.assertIn("404", self.wsgi("/reviewed")["status"])
                    self.assertNotIn(b'href="/reviewed"', self.wsgi()["body"])
                with C.db() as c, self.assertRaises(ValueError):
                    R.check_destination(c)

    def v24_block_stale_or_partial_or_error(self):
        self.scan()
        for cmd in (
            "UPDATE runs SET status='partial'",
            "UPDATE files SET error='test'",
            "UPDATE settings SET value='0' WHERE key='visual_complete'",
            "UPDATE visual_queue SET done=0",
            "INSERT INTO jobs(action,target,status) VALUES('scan','exact','queued')",
            "INSERT INTO transfers VALUES(1,'x','y','z','attention',0)",
        ):
            with C.db() as c:
                c.execute(cmd)
                self.assertTrue(R.blockers(c))
                c.rollback()
        with patch.object(C, "writer_ready", return_value=False):
            self.assertIn("400", self.wsgi("/reviewed/preview", "POST", self.form())["status"])

    def v24_session_csrf_and_selection(self):
        self.scan()
        self.assertIn(
            "403", self.wsgi("/reviewed/commit", "POST", self.form(), auth=False)["status"]
        )
        self.assertIn(
            "403", self.wsgi("/reviewed/preview", "POST", {"csrf": "bad", "mode": "all"})["status"]
        )
        form = self.preview("Import")
        for changed in (self.form() + form[-1:], self.form("Import"), form + [("mode", "all")]):
            self.assertIn("400", self.wsgi("/reviewed/commit", "POST", changed)["status"])
        with patch.object(C, "now", return_value=C.now() + 305):
            self.assertIn("400", self.wsgi("/reviewed/commit", "POST", form)["status"])
        del self._session_cookie
        self.assertIn(
            "400", self.wsgi("/reviewed/commit", "POST", self.form("Import") + form[-1:])["status"]
        )
        self.assertFalse(writer.process_one())

    def v24_confirmation_one_use_and_tamper(self):
        self.scan()
        f = self.queue()
        self.assertIn(
            "400",
            self.wsgi("/action", "POST", {"action": "scan", "target": "full", "csrf": self.csrf()})[
                "status"
            ],
        )
        with C.db() as c:
            c.execute("UPDATE jobs SET choice='{}' WHERE action='export'")
        self.execute_job("failed")
        self.assertIn("400", self.wsgi("/reviewed/commit", "POST", f)["status"])
        self.assertTrue(self.a.exists())

    def v24_reject_invalid_folders(self):
        self.scan()
        for name in (
            "../../Import",
            "Import/../Private",
            "/Import",
            "Import/.pdc-holding",
            "NotAllowed",
            "Import/Nothing",
            "",
            "Import/@eaDir",
        ):
            self.assertIn("400", self.wsgi("/reviewed/preview", "POST", self.form(name))["status"])
        self.assertFalse(writer.process_one())

    def v24_refuse_collision_before_first_file(self):
        self.scan()
        self.queue()
        (self.dest / "Import").mkdir()
        other = self.dest / "Import" / "b.jpg"
        other.write_bytes(b"existing")
        self.assertIn("belegt", self.execute_job("failed"))
        self.assertEqual(other.read_bytes(), b"existing")
        self.assertTrue(self.a.exists() and self.b.exists())
        self.assertFalse((self.dest / "Import" / "a.jpg").exists())

    def v24_collision_during_publish(self):
        self.scan()
        self.queue()
        real = writer.rename_noreplace

        def race(s, name, d, leaf):
            (self.dest / "Import" / leaf).write_bytes(b"new")
            return real(s, name, d, leaf)

        with patch.object(writer, "rename_noreplace", side_effect=race):
            self.execute_job("failed")
        self.assertTrue(self.a.exists())
        self.assertEqual((self.dest / "Import" / "a.jpg").read_bytes(), b"new")
        writer.prepare()
        self.assertIn(b"attention", self.wsgi("/reviewed")["body"])

    def v24_symlink_destination_denied(self):
        self.scan()
        self.queue()
        (self.dest / "Import").symlink_to(self.q, target_is_directory=True)
        self.execute_job("failed")
        self.assertTrue(self.a.exists())
        self.assertEqual(list(self.q.iterdir()), [])

    def v24_reject_new_files_or_changed_source(self):
        self.scan()
        self.queue()
        shutil.copyfile(self.a, self.p / "new.jpg")
        self.execute_job("failed")
        self.scan()
        self.queue()
        self.b.write_bytes(b"new")
        self.execute_job("failed")
        self.assertEqual(self.b.read_bytes(), b"new")
        self.assertEqual(list(self.dest.iterdir()), [])

    def v24_reject_changed_target(self):
        self.scan()
        self.queue()
        self.dest.rename(self.dest.with_name("old"))
        self.dest.mkdir()
        self.execute_job("failed")
        self.assertTrue(self.a.exists())

    def v24_staging_marker_and_age(self):
        self.scan()
        self.queue()
        with patch.dict(os.environ, {"STAGING_MIN_AGE": "300"}):
            self.execute_job("failed")
            self.queue()
            self.assertIn("zu neu", self.execute_job("failed"))
        self.queue()
        (self.photos / "pdc-isolated-import").write_text("different")
        self.execute_job("failed")
        self.assertTrue(self.a.exists())

    def v24_sidecar_and_space(self):
        self.scan()
        self.queue()
        with patch.object(transfer, "space", side_effect=ValueError("Speicher")):
            self.execute_job("failed")
        self.queue()
        (self.p / "b.jpg.xmp").write_bytes(b"data")
        self.assertIn("Begleitdatei", self.execute_job("failed"))
        self.assertTrue(self.a.exists() and self.b.exists())

    def v24_png_and_webp(self):
        Image.new("RGB", (256, 256), "#3583b9").save(self.p / "test.png")
        self.im.save(self.p / "test.webp")
        self.scan()
        self.queue()
        self.execute_job()
        self.assertTrue((self.dest / "Import" / "test.png").is_file())
        self.assertTrue((self.dest / "Import" / "test.webp").is_file())

    def v24_interruption_after_publish(self):
        self.scan()
        self.queue()
        with patch.object(transfer.os, "unlink", side_effect=OSError("interrupted")):
            self.execute_job("failed")
        self.assertTrue(self.a.is_file())
        self.assertEqual(self.a.read_bytes(), (self.dest / "Import" / "a.jpg").read_bytes())
        writer.prepare()
        self.assertIn(b"attention", self.wsgi("/reviewed")["body"])

    def v24_restart_rechecks_finished_without_repeating(self):
        self.scan()
        self.queue()
        self.execute_job()
        with C.db() as c:
            c.execute("UPDATE transfers SET state='moving'")
            c.execute("UPDATE jobs SET status='running' WHERE action='export'")
        writer.prepare()
        self.assertFalse(writer.process_one())
        with C.db() as c:
            self.assertEqual(
                c.execute("SELECT count(*) FROM transfers WHERE state='done'").fetchone()[0], 2
            )

    def v24_preview_and_color_rules(self):
        self.scan(False)
        pid = self.pair()["id"]
        page = self.wsgi("/pairs?kind=exact")["body"].decode()
        self.assertIn("Qualitätsvorschlag", page)
        self.assertIn('class="photo keep"', page)
        self.assertIn('class="photo other"', page)
        self.assertIn('href="/compare?pair=' + pid, page)
        self.assertEqual(self.wsgi("/compare?pair=" + pid)["body"].count(b"large=1"), 4)
        self.assertIn("303", self.wsgi("/compare?pair=" + pid, auth=False)["status"])
        self.assertIn("400", self.wsgi("/compare?pair=missing")["status"])
        with patch.dict(os.environ, {"HOVER_ZOOM": "2,1"}):
            self.assertIn(b'data-zoom="2.1"', self.wsgi("/pairs")["body"])
        for bad in ("nan", "0.1", "4", "4px"):
            with patch.dict(os.environ, {"HOVER_ZOOM": bad}), self.assertRaises(ValueError):
                C.hover_zoom()

    def v24_ambiguous_similar_neutral(self):
        same = {"width": 400, "height": 300, "quality": 10, "exif": 0, "sha": "A"}
        other = {**same, "sha": "B"}
        self.assertIn("Unklar", web.recommend(same, other))
        self.assertTrue(web.recommend(same, {**other, "width": 2000, "exif": 1}).startswith("B:"))

    def v24_logging_and_rotation(self):
        for service in ("web", "writer", "scanner"):
            service_log.append(service, "<test>")
            self.assertIn(b"&lt;test&gt;", self.wsgi("/logs?service=" + service)["body"])
        self.assertIn("303", self.wsgi("/logs", auth=False)["status"])
        self.assertIn("400", self.wsgi("/logs?service=../secret")["status"])
        with patch.object(service_log, "CAP", 14):
            service_log.append("web", "old-entry")
            service_log.append("web", "new-entry")
        self.assertIn("new-entry", service_log.tail("web"))
        self.assertTrue((self.data / "pdc-web.log.1").exists())

    def v24_pause_at_checkpoint(self):
        self.scan()
        self.queue()
        real = transfer.copy_to

        def stop(*args):
            result = real(*args)
            with C.db() as c:
                C.set_setting(c, "paused", 1)
            return result

        with patch.object(transfer, "copy_to", side_effect=stop):
            self.assertIn("Gestoppt nach 1", self.execute_job("failed"))
        self.assertTrue(self.b.exists())
        self.assertFalse(self.a.exists())
        self.assertTrue((self.dest / "Import" / "a.jpg").is_file())
        self.assertFalse(list(self.dest.rglob("*.part")))

    def v24_hide_secret_from_log(self):
        import contextlib
        import io

        from pdc.startup import Startup

        (self.data / "short").write_text("not-a-real-secret")

        with (
            patch.dict(os.environ, {"JOB_SECRET_FILE": str(self.data / "short")}),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit),
            Startup("writer") as boot,
        ):
            C.validate_runtime("writer", step=boot.step)
        content = service_log.tail("writer")
        self.assertIn("JOB_SECRET", content)
        self.assertNotIn("not-a-real-secret", content)

    def v24_completed_library_and_transfer_details(self):
        self.scan()
        self.queue()
        self.execute_job()
        page = self.wsgi("/reviewed?job=1")["body"].decode()
        self.assertIn("Import/a.jpg", page)
        self.assertIn("keine Bilder mehr", page)
        self.assertEqual(scanner.scan("full"), "done")

    def v24_marker_during_copy(self):
        self.scan()
        self.queue()
        original = transfer.copy_to

        def removed(*args):
            result = original(*args)
            (self.photos / "pdc-isolated-import").write_text("different")
            return result

        with patch.object(transfer, "copy_to", side_effect=removed):
            self.execute_job("failed")
        self.assertTrue(self.a.exists())
        self.assertEqual([], list(self.dest.rglob("*.jpg")))

    def v24_confirm_rescan_invalidates(self):
        self.scan()
        form = self.preview()
        self.scan()
        self.assertIn("400", self.wsgi("/reviewed/commit", "POST", form)["status"])
        self.assertFalse(writer.process_one())

    def v24_export_complete_set_vs_managed(self):
        self.scan()
        self.queue()
        with patch.dict(os.environ, {"LIBRARY_MODE": "managed", "REVIEWED_ENABLED": "false"}):
            self.execute_job("failed")
        self.assertTrue(self.a.exists())
        self.assertFalse(list(self.dest.iterdir()))

    def v24_reject_target_changed_after_publishing(self):
        self.scan()
        self.queue()
        real = writer.rename_noreplace

        def change(s, name, d, leaf):
            real(s, name, d, leaf)
            if name == "a.jpg":
                (self.dest / "Import" / "a.jpg").write_bytes(b"other")

        with patch.object(writer, "rename_noreplace", side_effect=change):
            self.execute_job("failed")
        self.assertEqual(self.a.read_bytes(), self.b.read_bytes())
        self.assertEqual((self.dest / "Import" / "a.jpg").read_bytes(), b"other")


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(V24(n) for n in dir(V24) if n.startswith("v24_"))
