"""Keep local registry access and remote GPU spending distinct."""
from pathlib import Path
import unittest

class RegistryContract(unittest.TestCase):
    def test_import_before_quote(self):
        skill = (Path(__file__).resolve().parents[1] / "skills/nan-gpu/SKILL.md").read_text()
        for term in ("nan gpu jobs pull-image ghcr.io/", "docker.io/", "--auth-file",
                     "0600", "8 MiB", "2 MiB", "app-v1", "pytorch_only", "LFM2-1.2B"):
            self.assertIn(term, skill)
        self.assertNotIn("Docker bundles are also at most 2 MiB", skill)
        self.assertNotRegex(skill, r"isolated quote --image (?:docker|ghcr)\.io/")

if __name__ == "__main__":
    unittest.main()
