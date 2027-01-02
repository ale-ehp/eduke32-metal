#!/usr/bin/env python3
"""Check engine-specific library search paths without launching a process."""
import importlib
from pathlib import Path
import tempfile
import unittest

package = importlib.import_module("check-metal-package")


class BundleRunpaths(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve() / "App with spaces.app" / "Contents"
        self.duke = self.root / "MacOS/eduke32"
        self.sw = self.root / "MacOS/voidsw"
        self.flac = self.root / "Frameworks/libFLAC.14.dylib"
        self.ogg = self.root / "Frameworks/libogg.0.dylib"
        self.images = {
            self.duke: (["@loader_path/Frameworks", "@loader_path/../Frameworks"], ["@rpath/" + self.flac.name]),
            self.sw: (["@executable_path/../Frameworks"], ["@rpath/" + self.flac.name]),
            self.flac: ([], ["@rpath/" + self.ogg.name]),
            self.ogg: ([], []),
        }
        for image in self.images:
            image.parent.mkdir(parents=True, exist_ok=True)
            image.touch()

    def test_inherited_paths(self):
        package.verify_runpaths(self.root, self.images)

    def test_one_engine_only_has_the_build_path(self):
        self.images[self.sw][0][:] = ["@loader_path/Frameworks"]
        with self.assertRaisesRegex(SystemExit, "Unresolved .*libFLAC.*voidsw"):
            package.verify_runpaths(self.root, self.images)

    def test_missing_transitive_image(self):
        del self.images[self.ogg]
        with self.assertRaisesRegex(SystemExit, "Unresolved .*libogg.*libFLAC"):
            package.verify_runpaths(self.root, self.images)

    def test_build_machine_directory_before_frameworks(self):
        self.images[self.duke][0].insert(0, "/opt/homebrew/lib")
        with self.assertRaisesRegex(SystemExit, "Non-portable run path"):
            package.verify_runpaths(self.root, self.images)

    def test_parent_outside_bundle(self):
        self.images[self.flac][0].append("@loader_path/../../lib")
        with self.assertRaisesRegex(SystemExit, "Run path outside"):
            package.verify_runpaths(self.root, self.images)


if __name__ == "__main__":
    unittest.main()
