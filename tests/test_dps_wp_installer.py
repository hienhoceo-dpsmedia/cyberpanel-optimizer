import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "reference_cyberpanel"
sys.path.insert(0, str(ROOT))

# Allow running pure unit checks even outside the Django virtualenv if needed.
try:
    import django  # noqa: F401
    from django.conf import settings
    if not settings.configured:
        settings.configure(SECRET_KEY="test-secret-key")
    django.setup()
    HAS_DJANGO = True
except ImportError:
    HAS_DJANGO = False
    fake_django = types.ModuleType("django")
    fake_http = types.ModuleType("django.http")
    fake_http.JsonResponse = lambda data, status=200: (status, data)
    fake_shortcuts = types.ModuleType("django.shortcuts")
    fake_shortcuts.redirect = lambda target: ("redirect", target)
    fake_views = types.ModuleType("django.views")
    fake_decorators = types.ModuleType("django.views.decorators")
    fake_dec_http = types.ModuleType("django.views.decorators.http")
    fake_dec_http.require_POST = lambda fn: fn
    sys.modules.setdefault("django", fake_django)
    sys.modules.setdefault("django.http", fake_http)
    sys.modules.setdefault("django.shortcuts", fake_shortcuts)
    sys.modules.setdefault("django.views", fake_views)
    sys.modules.setdefault("django.views.decorators", fake_decorators)
    sys.modules.setdefault("django.views.decorators.http", fake_dec_http)

import apply_design
import dps_wp_installer


class DPSWPInstallerUnitTests(unittest.TestCase):
    def test_sanitize_sub_path_accepts_valid_and_rejects_traversal(self):
        self.assertEqual(dps_wp_installer.sanitize_sub_path(""), "")
        self.assertEqual(dps_wp_installer.sanitize_sub_path("/blog/"), "blog")
        self.assertEqual(dps_wp_installer.sanitize_sub_path("shop/v2_site"), "shop/v2_site")
        for bad in ("../etc", "a/../b", "blog\\test", "a/b/c/d/e/f", "my site", "sub;rm"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    dps_wp_installer.sanitize_sub_path(bad)

    def test_build_target_paths_prevents_docroot_escape(self):
        install_dir, rewrite_base = dps_wp_installer.build_target_paths(
            "/home/example.com/public_html", "blog"
        )
        self.assertEqual(install_dir.replace("\\", "/"), "/home/example.com/public_html/blog/")
        self.assertEqual(rewrite_base, "/blog/")

        root_dir, root_base = dps_wp_installer.build_target_paths(
            "/home/example.com/public_html", ""
        )
        self.assertEqual(root_dir.replace("\\", "/"), "/home/example.com/public_html/")
        self.assertEqual(root_base, "/")

    def test_validate_install_payload_enforces_field_contracts(self):
        valid = dps_wp_installer.validate_install_payload({
            "domain": "Example.COM",
            "subPath": "blog",
            "blogTitle": "My Awesome Site",
            "adminUser": "dps_admin",
            "passwordByPass": "StrongPass!$123",
            "adminEmail": "admin@example.com",
            "locale": "vi",
            "useHttps": True,
        })
        self.assertEqual(valid["domain"], "example.com")
        self.assertEqual(valid["locale"], "vi")
        self.assertEqual(
            dps_wp_installer.build_site_url(valid["domain"], valid["sub_path"], valid["use_https"]),
            "https://example.com/blog",
        )

        invalid_cases = [
            {"domain": "../evil", "blogTitle": "x", "adminUser": "abc", "passwordByPass": "12345678", "adminEmail": "a@b.c"},
            {"domain": "a.com", "blogTitle": "", "adminUser": "abc", "passwordByPass": "12345678", "adminEmail": "a@b.c"},
            {"domain": "a.com", "blogTitle": "Site", "adminUser": "bad user!", "passwordByPass": "12345678", "adminEmail": "a@b.c"},
            {"domain": "a.com", "blogTitle": "Site", "adminUser": "validuser", "passwordByPass": "short", "adminEmail": "a@b.c"},
            {"domain": "a.com", "blogTitle": "Site", "adminUser": "validuser", "passwordByPass": "12345678", "adminEmail": "not-an-email"},
        ]
        for bad in invalid_cases:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    dps_wp_installer.validate_install_payload(bad)

    def test_is_valid_status_path_allows_only_dps_wp_json(self):
        self.assertTrue(dps_wp_installer.is_valid_status_path("/home/cyberpanel/dps_wp_0123456789abcdef.json"))
        for bad in (
            "/etc/passwd",
            "/home/cyberpanel/.my.cnf",
            "/home/cyberpanel/dps_wp_../evil.json",
            "/tmp/dps_wp_0123456789abcdef.json",
        ):
            self.assertFalse(dps_wp_installer.is_valid_status_path(bad))

    def test_wp_cli_cmd_quotes_special_characters_safely(self):
        cmd = dps_wp_installer.wp_cli_cmd(
            "/usr/local/lsws/lsphp83/bin/php",
            "/usr/bin/wp",
            "/home/example.com/public_html/",
            ["config", "set", "DB_PASSWORD", "p@ss'; rm -rf / #", "--type=constant"],
        )
        self.assertIn("'p@ss'\"'\"'; rm -rf / #'", cmd)

    def test_check_directory_readiness_guards_existing_files_and_placeholder(self):
        # 1. Existing wp-config.php aborts immediately
        with self.assertRaises(ValueError):
            dps_wp_installer.check_directory_readiness(
                "/home/a.com/public_html/",
                "acom123",
                True,
                lambda cmd, user=None: (True, "HAS_WP") if "wp-config.php" in cmd else (True, ""),
            )

        # 2. Non-empty directory aborts before deleting index.html
        with self.assertRaises(ValueError):
            def non_empty_runner(cmd, user=None):
                if "wp-config.php" in cmd:
                    return (False, "")
                if "find " in cmd:
                    return (True, "x")
                return (True, "")

            dps_wp_installer.check_directory_readiness(
                "/home/a.com/public_html/", "acom123", True, non_empty_runner
            )

        # 3. Clean directory removes placeholder index.html when permitted
        calls = []
        def placeholder_runner(cmd, user=None):
            calls.append((cmd, user))
            if "wp-config.php" in cmd:
                return (False, "")
            if "HAS_INDEX" in cmd:
                return (True, "HAS_INDEX")
            return (True, "")

        dps_wp_installer.check_directory_readiness(
            "/home/a.com/public_html/", "acom123", True, placeholder_runner
        )
        self.assertTrue(any(c[0].startswith("rm -f ") and c[1] == "acom123" for c in calls))

    def test_run_wp_install_job_happy_path_and_rollback_on_failure(self):
        # Mock CyberPanel packages dynamically
        fake_plogical = types.ModuleType("plogical")
        fake_log_mod = types.ModuleType("plogical.CyberCPLogFileWriter")
        fake_log_cls = mock.MagicMock()
        fake_log_mod.CyberCPLogFileWriter = fake_log_cls

        fake_mysql_mod = types.ModuleType("plogical.mysqlUtilities")
        fake_mysql_cls = mock.MagicMock()
        fake_mysql_cls.submitDBCreation.return_value = (1, "None")
        fake_mysql_mod.mysqlUtilities = fake_mysql_cls

        fake_proc_mod = types.ModuleType("plogical.processUtilities")
        fake_proc_cls = mock.MagicMock()
        fake_proc_mod.ProcessUtilities = fake_proc_cls

        fake_db_pkg = types.ModuleType("databases")
        fake_db_models = types.ModuleType("databases.models")
        fake_db_models.Databases = mock.MagicMock()

        modules_patch = {
            "plogical": fake_plogical,
            "plogical.CyberCPLogFileWriter": fake_log_mod,
            "plogical.mysqlUtilities": fake_mysql_mod,
            "plogical.processUtilities": fake_proc_mod,
            "databases": fake_db_pkg,
            "databases.models": fake_db_models,
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            status_path = "/home/cyberpanel/dps_wp_0123456789abcdef.json"
            written_payloads = []

            def fake_write(path, payload):
                written_payloads.append(payload)
                with open(Path(tmpdir) / "status.json", "w", encoding="utf-8") as f:
                    json.dump(payload, f)

            params = dps_wp_installer.validate_install_payload({
                "domain": "example.com",
                "subPath": "",
                "blogTitle": "DPS Blog",
                "adminUser": "dpsadmin",
                "passwordByPass": "MyStrongPass123",
                "adminEmail": "admin@example.com",
                "locale": "vi",
                "useHttps": True,
                "installLSCache": True,
                "setupPermalinks": True,
                "removePlaceholder": True,
            })
            site_meta = {
                "master_domain": "example.com",
                "external_app": "examp123",
                "php_selection": "PHP 8.3",
                "install_dir": "/home/example.com/public_html/",
                "rewrite_base": "/",
            }

            def ok_exec(cmd, user=None, shell=True, retRequired=True):
                recorded_cmds.append((cmd, user))
                if "wp-config.php" in cmd:
                    return (0, "")
                if "find " in cmd:
                    return (1, "")
                if "HAS_INDEX" in cmd:
                    return (0, "")
                if "HAS_RULE" in cmd:
                    return (0, "")
                return (1, "Success")

            recorded_cmds = []
            fake_proc_cls.outputExecutioner.side_effect = ok_exec

            with mock.patch.dict(sys.modules, modules_patch), \
                 mock.patch.object(dps_wp_installer, "ensure_wp_cli", return_value="/usr/bin/wp"), \
                 mock.patch.object(dps_wp_installer, "resolve_php_binary", return_value="/usr/local/lsws/lsphp83/bin/php"), \
                 mock.patch.object(dps_wp_installer, "write_status_file", side_effect=fake_write):
                dps_wp_installer.run_wp_install_job(status_path, params, site_meta)

            self.assertEqual(written_payloads[-1]["status"], "done", written_payloads[-1])
            self.assertEqual(written_payloads[-1]["result"]["siteUrl"], "https://example.com")
            self.assertEqual(written_payloads[-1]["result"]["adminUrl"], "https://example.com/wp-admin/")
            htaccess_cmds = [c[0] for c in recorded_cmds if "BEGIN WordPress" in c[0] and "RewriteBase /" in c[0]]
            self.assertTrue(htaccess_cmds)
            self.assertIn("%{HTTP:Authorization}", htaccess_cmds[0])
            fake_mysql_cls.submitDBCreation.assert_called_once()
            fake_mysql_cls.submitDBDeletion.assert_not_called()

            # Now simulate wp core download failure and verify DB rollback!
            written_payloads.clear()
            fake_mysql_cls.reset_mock()
            fake_mysql_cls.submitDBCreation.return_value = (1, "None")

            def fail_download(cmd, user=None, shell=True, retRequired=True):
                if "core" in cmd and "download" in cmd:
                    return (0, "Network error")
                if "wp-config.php" in cmd or "HAS_INDEX" in cmd:
                    return (0, "")
                if "find " in cmd:
                    return (1, "")
                return (1, "")

            fake_proc_cls.outputExecutioner.side_effect = fail_download

            with mock.patch.dict(sys.modules, modules_patch), \
                 mock.patch.object(dps_wp_installer, "ensure_wp_cli", return_value="/usr/bin/wp"), \
                 mock.patch.object(dps_wp_installer, "resolve_php_binary", return_value="/usr/local/lsws/lsphp83/bin/php"), \
                 mock.patch.object(dps_wp_installer, "write_status_file", side_effect=fake_write):
                dps_wp_installer.run_wp_install_job(status_path, params, site_meta)

            self.assertEqual(written_payloads[-1]["status"], "error")
            fake_mysql_cls.submitDBDeletion.assert_called_once()

    @unittest.skipUnless(HAS_DJANGO, "Django required for RequestFactory endpoint boundary test")
    def test_endpoints_reject_unauthenticated_requests_and_bad_status_paths(self):
        from django.test import RequestFactory

        rf = RequestFactory()
        req = rf.post("/base/dps-wp-install-run", data=b"{}", content_type="application/json")
        req.session = {}
        resp = dps_wp_installer.dps_wp_install_run(req)
        self.assertEqual(resp.status_code, 401)

        req2 = rf.post(
            "/base/dps-wp-install-status",
            data=json.dumps({"statusFile": "/etc/passwd"}).encode("utf-8"),
            content_type="application/json",
        )
        req2.session = {"userID": 1}
        resp2 = dps_wp_installer.dps_wp_install_status(req2)
        payload2 = json.loads(resp2.content.decode("utf-8"))
        self.assertEqual(payload2["abort"], 1)
        self.assertEqual(payload2["status"], "error")


class ApplyDesignPatchTests(unittest.TestCase):
    def test_patches_match_real_cyberpanel_308_files_and_are_idempotent(self):
        self.assertTrue(REF.exists(), "reference_cyberpanel must exist")

        # 1. baseTemplate/urls.py
        urls_src = (REF / "baseTemplate/urls.py").read_text(encoding="utf-8")
        urls_patched, changed = apply_design.patch_base_urls_content(urls_src)
        self.assertTrue(changed)
        self.assertIn("dps_wp_installer.dps_wp_installer_page", urls_patched)
        self.assertIn("dps-wp-install-run", urls_patched)
        _, changed_again = apply_design.patch_base_urls_content(urls_patched)
        self.assertFalse(changed_again)

        # 2. baseTemplate/index.html
        idx_src = (REF / "baseTemplate/templates/baseTemplate/index.html").read_text(encoding="utf-8")
        idx_patched, changed = apply_design.patch_index_template_content(idx_src)
        self.assertTrue(changed)
        self.assertNotIn("{% url 'ListWPSites' %}", idx_patched)
        self.assertIn('/base/dps-wp-installer" class="menu-item dps-wp-installer-link"', idx_patched)
        self.assertIn("{l:'WP Quick Install by DPS.MEDIA', h:'/base/dps-wp-installer'", idx_patched)
        _, changed_again = apply_design.patch_index_template_content(idx_patched)
        self.assertFalse(changed_again)

        # 3. baseTemplate/homePage.html
        home_src = (REF / "baseTemplate/templates/baseTemplate/homePage.html").read_text(encoding="utf-8")
        home_patched, changed = apply_design.patch_homepage_template_content(home_src)
        self.assertTrue(changed)
        self.assertNotIn('id="tab-ssh-logs"', home_patched)
        _, changed_again = apply_design.patch_homepage_template_content(home_patched)
        self.assertFalse(changed_again)

        # 4. baseTemplate/siteWorkspace.html
        ws_src = (REF / "baseTemplate/templates/baseTemplate/siteWorkspace.html").read_text(encoding="utf-8")
        ws_patched, changed = apply_design.patch_site_workspace_content(ws_src)
        self.assertTrue(changed)
        self.assertIn('/base/dps-wp-installer?domain={{ domain }}', ws_patched)
        _, changed_again = apply_design.patch_site_workspace_content(ws_patched)
        self.assertFalse(changed_again)

        # 5. websiteFunctions/website.html
        web_src = (REF / "websiteFunctions/templates/websiteFunctions/website.html").read_text(encoding="utf-8")
        web_patched, changed = apply_design.patch_website_settings_content(web_src)
        self.assertTrue(changed)
        self.assertIn('href="/base/dps-wp-installer?domain={{ domain }}" class="app-card wordpress dps-wp-card"', web_patched)
        _, changed_again = apply_design.patch_website_settings_content(web_patched)
        self.assertFalse(changed_again)

        # 6. websiteFunctions/listWebsites.html
        lw_src = (REF / "websiteFunctions/templates/websiteFunctions/listWebsites.html").read_text(encoding="utf-8")
        lw_patched, changed = apply_design.patch_list_websites_content(lw_src)
        self.assertTrue(changed)
        self.assertIn('href="/base/dps-wp-installer?domain={$ web.domain $}" class="btn btn-outline btn-sm dps-wp-btn"', lw_patched)
        _, changed_again = apply_design.patch_list_websites_content(lw_patched)
        self.assertFalse(changed_again)

    def test_css_keeps_custom_wp_installer_visible_and_hides_upsells(self):
        css = (ROOT / "dps_design.css").read_text(encoding="utf-8")
        self.assertIn("#sidebar a.menu-item:not(.dps-wp-installer-link):has(i.fa-wordpress)", css)
        self.assertIn('#sidebar a[href*="ListWPSites"]', css)
        self.assertIn("#tab-ssh-logs", css)

    def test_default_page_is_dps_branded_with_zero_cyberpanel_links(self):
        default_html = (ROOT / "default_page.html").read_text(encoding="utf-8")
        self.assertIn("<!-- DPS-DEFAULT-LANDING-PAGE -->", default_html)
        self.assertIn("DPS.MEDIA", default_html)
        self.assertIn("https://dps.media/", default_html)
        self.assertNotIn("cyberpanel", default_html.lower())

        stock_cp_html = (REF / "index.html").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            stock_dir = root / "h266"
            stock_dir.mkdir()
            (stock_dir / "index.html").write_text(stock_cp_html, encoding="utf-8")

            custom_dir = root / "client_site"
            custom_dir.mkdir()
            (custom_dir / "index.html").write_text("<html><body><h1>My Client Site</h1></body></html>", encoding="utf-8")

            wp_dir = root / "wp_site"
            wp_dir.mkdir()
            (wp_dir / "index.html").write_text(stock_cp_html, encoding="utf-8")
            (wp_dir / "index.php").write_text("<?php // wp", encoding="utf-8")

            updated = apply_design.update_unmodified_default_sites(
                default_html, [str(stock_dir), str(custom_dir), str(wp_dir)]
            )
            self.assertEqual(len(updated), 1)
            self.assertEqual((stock_dir / "index.html").read_text(encoding="utf-8"), default_html)
            self.assertIn("My Client Site", (custom_dir / "index.html").read_text(encoding="utf-8"))
            self.assertIn("CyberPanel Installed", (wp_dir / "index.html").read_text(encoding="utf-8"))

            # Idempotent on second run
            updated_again = apply_design.update_unmodified_default_sites(
                default_html, [str(stock_dir), str(custom_dir), str(wp_dir)]
            )
            self.assertEqual(updated_again, [])


if __name__ == "__main__":
    unittest.main()
