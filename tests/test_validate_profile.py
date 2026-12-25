# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# ANULUM — Tests of the inventory check

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ProfileValidationTests(unittest.TestCase):
    def test_checked_in_profile_passes(self) -> None:
        result = subprocess.run(
            [sys.executable, "tools/validate_profile.py"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_manifest_counts_are_consistent(self) -> None:
        data = json.loads((ROOT / "profile-data.json").read_text(encoding="utf-8"))
        repositories = [repo for group in data["portfolios"] for repo in group["repositories"]]
        self.assertEqual(len(repositories), data["stats"]["portfolio_repositories"])
        self.assertEqual(len(data["pypi_projects"]), data["stats"]["pypi_projects"])


if __name__ == "__main__":
    unittest.main()
