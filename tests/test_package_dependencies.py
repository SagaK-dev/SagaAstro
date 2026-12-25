import tomllib
import unittest
from pathlib import Path


class PackageDependencyTests(unittest.TestCase):
    def test_full_includes_satellite_requirements(self):
        project = tomllib.loads((Path(__file__).resolve().parents[1] / "pyproject.toml").read_text())
        extras = project["project"]["optional-dependencies"]
        self.assertTrue(set(extras["satellite"]) <= set(extras["full"]))


if __name__ == "__main__":
    unittest.main()
