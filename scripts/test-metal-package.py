#!/usr/bin/env python3
"""Exercise the public archive checks without signing or launching an app."""
import importlib
import io
import unittest
import zipfile

package = importlib.import_module("check-metal-package")


class ArchivePermissions(unittest.TestCase):
    def check_mode(self, name, mode):
        with zipfile.ZipFile(io.BytesIO(), "w") as archive:
            entry = zipfile.ZipInfo(name)
            entry.external_attr = mode << 16
            archive.writestr(entry, b"")
            package.verify_permissions(archive)

    def test_shared_modes(self):
        for name, mode in (("Licenses/", 0o755), ("Licenses/README.md", 0o644),
                           ("Contents/MacOS/eduke32", 0o755),
                           ("Contents/Resources/metal-deps/angle/libEGL.dylib", 0o644)):
            with self.subTest(path=name):
                self.check_mode(name, mode)

    def test_restricted_outer_and_repair_entries(self):
        for name, mode in ((package.APP + "/Contents/MacOS/EDuke32 Metal Beta", 0o700),
                           (package.APP + "/Contents/Resources/", 0o744),
                           ("Contents/MacOS/eduke32", 0o644),
                           ("Contents/Frameworks/libogg.0.dylib", 0o600),
                           (package.GUIDE, 0o640)):
            with self.subTest(path=name), self.assertRaisesRegex(SystemExit, "Permissions"):
                self.check_mode(name, mode)


if __name__ == "__main__":
    unittest.main()
