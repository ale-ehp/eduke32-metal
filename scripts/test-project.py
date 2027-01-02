#!/usr/bin/env python3
"""Check active release links independently of the current beta number."""
import importlib
import unittest

project = importlib.import_module("check-project")
RELEASES = "https://github.com/ale-ehp/eduke32-metal/releases"
VERSION = "0.1.99"
NOTES = f"{RELEASES}/tag/v{VERSION}-beta"
APP = f"{RELEASES}/download/v{VERSION}-beta/EDuke32-Metal-{VERSION}-beta-macOS-app.zip"
OLD = APP.replace(VERSION, "0.1.98")


class Downloads(unittest.TestCase):
    def quickstart(self, target, checksum=APP + ".sha256"):
        text = f"[Release]({NOTES}) [Checksum]({checksum})\n{target}"
        project.check_downloads("docs/QUICKSTART.md", text, VERSION)

    def test_exact_urls(self):
        self.quickstart(f"[Mac ZIP]({APP})")
        self.quickstart(f'<a href="{APP}"><img src="download.svg"></a>')
        self.quickstart(f"<{APP}>")

    def test_stale_app_with_current_checksum(self):
        with self.assertRaisesRegex(SystemExit, "Missing download"):
            self.quickstart(f"[Mac ZIP]({OLD})")

    def test_stale_checksum_with_current_app(self):
        with self.assertRaisesRegex(SystemExit, "Missing download"):
            self.quickstart(f"[Mac ZIP]({APP})", OLD + ".sha256")

    def test_two_app_versions(self):
        with self.assertRaisesRegex(SystemExit, "Conflicting download"):
            self.quickstart(f"[Mac ZIP]({APP}) [other]({OLD})")

    def test_release_history_has_a_current_checksum(self):
        source = APP.replace("macOS-app.zip", "source.tar.gz")
        sums = APP.rsplit("/", 1)[0] + "/SHA256SUMS"
        index = f"[Release]({NOTES}) [App]({APP}) [Source]({source}) [Sums]({sums}) [Older]({OLD})"
        with self.assertRaisesRegex(SystemExit, "Missing download"):
            project.check_downloads("docs/RELEASES.md", index + f" [Check]({OLD}.sha256)", VERSION)
        project.check_downloads("docs/RELEASES.md", index + f" [Check]({APP}.sha256)", VERSION)

    def test_inactive_or_wrong_destinations(self):
        for target in (f"<!-- [Mac ZIP]({APP}) -->", f"`[ZIP]({APP})`", f"```\n[ZIP]({APP})\n```",
                       f"[ZIP]({APP}.sha256)", f"[ZIP]({APP.replace('github.com', 'example.com')})",
                       f"[ZIP]({APP}?other)", f"![Image]({APP})", APP):
            with self.subTest(target=target), self.assertRaisesRegex(SystemExit, "Missing download"):
                self.quickstart(target)


if __name__ == "__main__":
    unittest.main()
