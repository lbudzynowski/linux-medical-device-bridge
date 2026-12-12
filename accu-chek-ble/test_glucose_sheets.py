# SPDX-License-Identifier: MIT
"""Synthetic fake Sheets API: no device, credential, network or real record."""
import csv
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import glucose_sheets as g

class Reply:
    ok=True
    status_code=200
    def __init__(self,data): self.data=data
    def json(self): return self.data

class FakeSession:
    def __init__(self,rows=(),fail_after_post=False,drop_post=False,grid_rows=100,grid_columns=4):
        self.rows=list(rows)
        self.calls=[]
        self.fail_after_post=fail_after_post
        self.drop_post=drop_post
        self.grid_rows=grid_rows
        self.grid_columns=grid_columns
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def request(self,method,url,**kwargs):
        self.calls.append(method)
        if method=="POST":
            if not self.drop_post:
                cells=kwargs["json"]["requests"][1]["updateCells"]["rows"]
                self.rows[:0]=[[next(iter(v["userEnteredValue"].values())) for v in row["values"]] for row in cells]
            if self.fail_after_post: raise TimeoutError("synthetic uncertain POST")
            return Reply({})
        if "/values/" not in url:
            return Reply({"sheets":[{"properties":{"sheetId":g.SID,"title":g.TAB,
                "gridProperties":{"rowCount":self.grid_rows+len(self.rows),"columnCount":self.grid_columns,"frozenRowCount":1}}}]})
        if "A1%3AD1" in url: return Reply({"values":[g.HEADER]})
        return Reply({"values":self.rows})

class TestExport(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)
        self.csv=root/"synthetic.csv"
        self.ledger=root/"confirmed.txt"
        buf=io.StringIO()
        out=csv.writer(buf)
        out.writerow(g.FIELDS)
        out.writerow(["2001-02-03T04:05:06","2001-02-03T04:05:07+00:00","2001-02-03T04:05:07+00:00","7","137"])
        raw=buf.getvalue().encode()
        self.csv.write_bytes(raw)
        self.expected=g.parse_csv(raw)[0][1]
    def run_export(self,session,check=False):
        with patch.multiple(g,CSV=self.csv,LEDGER=self.ledger,ID="synthetic_example_not_real_id"), patch.dict(os.environ,{"GOOGLE_APPLICATION_CREDENTIALS":"synthetic-unused"}), patch("google.auth.default",return_value=(object(),None)), patch.object(g,"AuthorizedSession",return_value=session):
            g.main(check)
    def test_success(self):
        session=FakeSession()
        self.run_export(session)
        self.assertEqual(session.rows,[self.expected])
        self.assertEqual(session.calls.count("POST"),1)
        self.assertTrue(self.ledger.exists())
    def test_collision(self):
        for row in (self.expected[:3],self.expected[:3]+[999]):
            with self.subTest(row=row):
                session=FakeSession([row])
                with self.assertRaises(g.Stop): self.run_export(session)
                self.assertNotIn("POST",session.calls)
                self.assertFalse(self.ledger.exists())
    def test_duplicate_utc(self):
        session=FakeSession([self.expected,self.expected])
        with self.assertRaisesRegex(g.Stop,"SHEET_DUPLICATE_UTC"): self.run_export(session)
        self.assertFalse(self.ledger.exists())
    def test_uncertain_post_then_retry(self):
        session=FakeSession(fail_after_post=True)
        with self.assertRaises(TimeoutError): self.run_export(session)
        self.assertFalse(self.ledger.exists())
        self.run_export(session)
        self.assertEqual(session.calls.count("POST"),1)
        self.assertTrue(self.ledger.exists())
    def test_post_without_record(self):
        with self.assertRaisesRegex(g.Stop,"SHEET_READBACK"):
            self.run_export(FakeSession(drop_post=True))
        self.assertFalse(self.ledger.exists())
    def test_invalid_grid_in_both_modes(self):
        for rows,columns in ((1,4),(20006,4),(100,3)):
            for check in (True,False):
                with self.subTest(rows=rows,columns=columns,check=check):
                    session=FakeSession(grid_rows=rows,grid_columns=columns)
                    with self.assertRaisesRegex(g.Stop,"SHEET_GRID_LIMIT"):
                        self.run_export(session,check)
                    self.assertEqual(session.calls,["GET"])
                    self.assertFalse(self.ledger.exists())
    def test_check_without_csv(self):
        self.csv.unlink()
        session=FakeSession()
        self.run_export(session,True)
        self.assertNotIn("POST",session.calls)
        self.assertFalse(self.ledger.exists())

if __name__=="__main__": unittest.main()
