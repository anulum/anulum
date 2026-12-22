# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# ANULUM — Form of a commit subject, checked through the command Git calls

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "check_commit_subject.py"


class CommitSubjectTests(unittest.TestCase):
    def check(self, message: str) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "COMMIT_EDITMSG"
            path.write_text(message, encoding="utf-8")
            return subprocess.run([sys.executable, str(TOOL), str(path)], capture_output=True, text=True, check=False)

    def test_accepted_subjects(self) -> None:
        for subject in ("fix(tools): read web sources", "docs: name the contact", "feat(atlas)!: new route\n\nBody."):
            with self.subTest(subject=subject):
                self.assertEqual(self.check(f"\n# a comment\n{subject}\n").returncode, 0)

    def test_subjects_without_the_form_are_refused(self) -> None:
        for subject in ("update files", "fix(tools):no space", "fix(tools): ", "fix(Tools): capital scope"):
            with self.subTest(subject=subject):
                result = self.check(f"{subject}\n\nfix(tools): a later line does not count\n")
                self.assertEqual(result.returncode, 1)
                self.assertIn("expected 'type(scope): summary'", result.stderr)

    def test_unknown_types_are_refused_by_name(self) -> None:
        for kind in ("Fix", "feature", "wip"):
            with self.subTest(kind=kind):
                result = self.check(f"{kind}(tools): read web sources\n")
                self.assertEqual(result.returncode, 1)
                self.assertIn(f"unknown type '{kind}'", result.stderr)

    def test_a_message_of_comments_only_is_refused(self) -> None:
        self.assertEqual(self.check("# only\n\n").returncode, 1)

    def test_a_call_without_a_message_file_is_an_error(self) -> None:
        result = subprocess.run([sys.executable, str(TOOL)], capture_output=True, text=True, check=False)
        self.assertEqual((result.returncode, result.stdout), (2, ""))
        self.assertIn("usage", result.stderr)


if __name__ == "__main__":
    unittest.main()
