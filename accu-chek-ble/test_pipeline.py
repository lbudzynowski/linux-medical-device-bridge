# SPDX-License-Identifier: MIT
import os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from glucose_receive import row_for,persist,Stop
class Test(unittest.TestCase):
    def test_persist_dedup(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.csv"
            r=row_for({"time":"2026-01-02T03:04:05","sequence":1,"mg_dl":"105"})
            self.assertTrue(persist(p,r))
            self.assertFalse(persist(p,r))
            self.assertEqual(len(p.read_text().splitlines()),2)
            self.assertEqual(os.stat(p).st_mode&0o777,0o600)
    def test_missing_time(self):
        with self.assertRaises(Stop):row_for({"time":None,"sequence":1,"mg_dl":"105"})
    def test_numeric_only(self):
        with self.assertRaises(Stop):row_for({"time":"2026-01-02T03:04:05","sequence":1,"mg_dl":"=x"})
if __name__=="__main__":unittest.main()
