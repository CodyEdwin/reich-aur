import unittest

from reich_aur import core


class CoreTests(unittest.TestCase):
    def test_dep_name(self):
        self.assertEqual(core.dep_name("foo>=1.2"), "foo")
        self.assertEqual(core.dep_name("bar<2"), "bar")
        self.assertEqual(core.dep_name("lib.so=1-64"), "lib.so")

    def test_vercmp(self):
        self.assertLess(core.vercmp("1.0-1", "1.1-1"), 0)
        self.assertEqual(core.vercmp("1.1-1", "1.1-1"), 0)

    def test_srcinfo(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".SRCINFO", delete=False) as f:
            f.write("pkgbase = demo\n")
            f.write("pkgver = 1.0\n")
            f.write("\tdepends = bash\n")
            f.write("\tmakedepends = git\n")
            f.write("\tarch = any\n")
            f.write("pkgname = demo\n")
            path = f.name
        info = core.parse_srcinfo(path)
        self.assertEqual(info["pkgbase"], "demo")
        self.assertIn("bash", info["depends"])
        self.assertIn("git", info["makedepends"])
        self.assertIn("any", info["arch"])


if __name__ == "__main__":
    unittest.main()
