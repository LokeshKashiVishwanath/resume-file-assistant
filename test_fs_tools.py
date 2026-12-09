import tempfile
import unittest
from pathlib import Path

import fs_tools

ROOT = Path(__file__).resolve().parent
RESUMES = ROOT / "resumes"


class FileToolTests(unittest.TestCase):
    def test_reads_txt_pdf_docx(self):
        for filename in (
            "resume_priya_sharma.txt",
            "resume_john_doe.pdf",
            "resume_carlos_mendez.docx",
        ):
            with self.subTest(filename=filename):
                result = fs_tools.read_file(str(RESUMES / filename))
                self.assertTrue(result["success"], result)
                self.assertTrue(result["content"].strip())
                self.assertIn("size_bytes", result["metadata"])

    def test_missing_file_returns_error(self):
        result = fs_tools.read_file(str(RESUMES / "missing.txt"))
        self.assertFalse(result["success"])
        self.assertIn("error", result)

    def test_list_extension_filter(self):
        result = fs_tools.list_files(str(RESUMES), "pdf")
        self.assertTrue(result)
        self.assertTrue(all(item["name"].endswith(".pdf") for item in result))

    def test_search_is_case_insensitive(self):
        result = fs_tools.search_in_file(
            str(RESUMES / "resume_priya_sharma.txt"), "PYTHON"
        )
        self.assertTrue(result["success"])
        self.assertGreater(result["match_count"], 0)
        self.assertIn("context", result["matches"][0])

    def test_write_creates_parent_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "nested" / "summary.txt"
            result = fs_tools.write_file(str(target), "Test summary")
            self.assertTrue(result["success"])
            self.assertEqual(target.read_text(encoding="utf-8"), "Test summary")


if __name__ == "__main__":
    unittest.main()