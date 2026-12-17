import tempfile
import unittest
from pathlib import Path

from src.clean import clean_text, load_data, template_key


class CleanTest(unittest.TestCase):
    def test_loads_file_without_incident_numbers(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "t.csv").write_text(
                "Short description,Final Group\nprinter down,Remote\nprinter down,Remote\n"
            )
            data = load_data(Path(folder), min_group_size=1)
        self.assertEqual(len(data), 2)
        self.assertTrue(data["incident_number"].is_unique)

    def test_repeated_job_alerts_share_a_template(self):
        first = template_key(clean_text("JOBA47Z' LATESUB IN 'EA-FTI-0200'"))
        second = template_key(clean_text("JOBB22Z' LATESUB IN 'EA-FTI-0700'"))
        self.assertEqual(first, second)
        self.assertNotEqual(first, template_key(clean_text("printer down")))


if __name__ == "__main__":
    unittest.main()
