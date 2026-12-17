import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import analysis, importer
from src.clean import load_data, read_tickets

HEAD = "Number,State,Assignment Group,Opened,Short Description,Closed,Assigned to,Environment\n"
MOVED = "Incident Number,Description,To Service,Reassign Group,Assignment Group,Impact,Date\n"
OCTOBER = HEAD + """INC1,Closed,Output Team,03/10/2026 09:15,Printer offline (JANE DOE),04/10/2026 09:15,Staff One,PROD
INC2,Closed,Output Team,05/10/2026 10:00,Statement missing,05/10/2026 12:00,Staff Two,PROD
INC3,Closed,Batch Team,05/10/2026 10:00,JOBA47Z' ABENDED IN 'EA-TEST': REFER TO X,05/10/2026 12:00,,PROD
INC4,In Progress,Output Team,30/10/2026 10:00,Card not received,,,PROD
INC5,Closed,Output Team,06/10/2026 10:00,Fee query,07/10/2026 10:00,,PROD
"""
# INC1 is listed newest first, to check that the date decides and not the row order.
OCTOBER_MOVED = MOVED + """INC1,Printer offline,x,Remote Support,Output Team,user,04/10/2026
INC1,Printer offline,x,Fees Team,Output Team,user,03/10/2026
INC5,Fee query,x,Fees Team,Output Team,user,06/10/2026
"""
# INC4 is moved a month later and is only in the second file; INC1 appears again, unmoved.
NOVEMBER = HEAD + "INC1,Closed,Output Team,03/10/2026 09:15,Printer offline,04/10/2026 09:15,,PROD\n"
NOVEMBER_MOVED = MOVED + "INC4,Card not received,x,Card Team,Output Team,user,02/11/2026\n"


def files(incidents, moved):
    return (incidents.encode(), "a.csv"), (moved.encode(), "b.csv")


class ImporterTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for module in (importer, analysis):
            patcher = patch.object(module, "DATA_DIR", self.folder)
            patcher.start()
            self.addCleanup(patcher.stop)

    def teams(self):
        return read_tickets(self.folder).set_index("incident_number")["final_group"].to_dict()

    def test_correct_team_is_kept_across_months(self):
        data, summary = importer.prepare(*files(OCTOBER, OCTOBER_MOVED))
        self.assertEqual((summary["kept"], summary["reassigned"], summary["open"]), (4, 2, 1))
        self.assertEqual(summary["removed"][0]["reason"], "Automated alert")
        self.assertNotIn("STAFF", data.to_csv().upper())
        self.assertNotIn("jane", data.to_csv())
        with patch.object(importer, "datetime") as clock:
            clock.now.return_value = importer.pd.Timestamp("2026-11-01")
            importer.save(data)
        october = {
            "INC1": "REMOTE SUPPORT", "INC2": "OUTPUT TEAM", "INC4": "OUTPUT TEAM", "INC5": "FEES TEAM"
        }
        self.assertEqual(self.teams(), october)
        # INC4 is still open, so its team may yet change: not used for training.
        self.assertNotIn("card not received", set(load_data(self.folder, 1)["description"]))

        data, summary = importer.prepare(*files(NOVEMBER, NOVEMBER_MOVED))
        self.assertEqual((summary["updated"], summary["unmatched"]), (2, 1))
        importer.save(data)
        self.assertEqual(self.teams(), october | {"INC4": "CARD TEAM"})

        result = analysis.overview()
        json.dumps([result, analysis.issues()], allow_nan=False)  # must be sendable
        self.assertEqual((result["tracked"], result["wrong"]), (4, 3))
        self.assertEqual([row["month"] for row in result["months"]], ["2026-10"])
        self.assertEqual(result["closing"]["right"]["median_hours"], 2)
        self.assertEqual(result["closing"]["wrong"]["median_hours"], 24)

    def test_wrong_files_are_explained(self):
        with self.assertRaisesRegex(ValueError, "Swap"):
            importer.prepare(*files(OCTOBER_MOVED, OCTOBER))
        with self.assertRaisesRegex(ValueError, "Reassign Group"):
            importer.prepare(*files(OCTOBER, NOVEMBER))

    def test_dates_are_read_day_first(self):
        dates = importer.parse_dates(
            importer.pd.Series(["03/10/2026 09:15", "2026-10-03 09:15:00", "", "soon"])
        )
        self.assertEqual(dates.dt.strftime("%d %m").tolist()[:2], ["03 10", "03 10"])
        self.assertTrue(dates[2:].isna().all())


if __name__ == "__main__":
    unittest.main()
