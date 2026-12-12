# SPDX-License-Identifier: MIT
import unittest
from sheets_push import HEADER, SOURCE, SID, parse, requests_for, Stop

BASE="2026-01-02T03:04:05+01:00,2026-01-02T02:04:05+00:00,,1,121,78,,66"
def csv(*rows): return (",".join(SOURCE)+"\n"+"\n".join(rows)+"\n").encode()
class Test(unittest.TestCase):
    def test_validation(self):
        for line in (BASE.replace("+01:00","+02:00"),BASE.replace("121","=1"),BASE.replace(",,1",",not-a-date,1")):
            with self.assertRaises((ValueError, Stop)): parse(csv(line))
    def test_insert(self):
        r=parse(csv(BASE))
        x=requests_for(r,[HEADER])
        self.assertEqual(len(x),2)
        self.assertEqual(x[1]["updateCells"]["start"],{"sheetId":SID,"rowIndex":1,"columnIndex":0})
        self.assertEqual(x[1]["updateCells"]["rows"][0]["values"][4]["userEnteredValue"],{"numberValue":121.0})
    def test_dedup(self):
        r=parse(csv(BASE))[0]
        self.assertEqual(requests_for([r],[HEADER,r]),[])
        self.assertEqual(len(requests_for([r,r],[HEADER])[1]["updateCells"]["rows"]),1)
    def test_multiple(self):
        r=parse(csv(BASE,BASE.replace("04:05","14:05")))
        x=requests_for(r,[HEADER])
        self.assertEqual(x[2]["sortRange"]["sortSpecs"][0]["dimensionIndex"],2)
        self.assertIn("14:05",x[1]["updateCells"]["rows"][0]["values"][2]["userEnteredValue"]["stringValue"])
    def test_wrong_header(self):
        with self.assertRaises(Stop): requests_for([], [["wrong"]])
class TestPreflight(unittest.TestCase):
    def test_check_without_csv(self):
        import os, tempfile, types, sys
        from pathlib import Path
        from unittest.mock import patch
        import sheets_push as module
        calls=[]
        class Reply:
            ok=True
            def __init__(self,data): self.data=data
            def json(self): return self.data
        class Session:
            def request(self,method,url,**kwargs):
                calls.append(method)
                if "/values/" in url: return Reply({"values":[HEADER]})
                return Reply({"sheets":[{"properties":{"sheetId":SID,"title":module.TAB,
                    "gridProperties":{"rowCount":100,"columnCount":8,"frozenRowCount":1}}}]})
        # Replace Google modules entirely; no actual credentials or network.
        google=types.ModuleType("google");google.__path__=[]
        auth=types.ModuleType("google.auth");auth.__path__=[]
        transport=types.ModuleType("google.auth.transport");transport.__path__=[]
        requests=types.ModuleType("google.auth.transport.requests")
        google.auth=auth;auth.transport=transport;transport.requests=requests
        auth.default=lambda **kwargs: (object(),None)
        requests.AuthorizedSession=lambda credentials: Session()
        modules={"google":google,"google.auth":auth,"google.auth.transport":transport,"google.auth.transport.requests":requests}
        with tempfile.TemporaryDirectory() as d, patch.dict(sys.modules,modules), patch.dict(os.environ,{"GOOGLE_APPLICATION_CREDENTIALS":"synthetic-unused"}), patch.multiple(module,ID="synthetic_example_not_real_id",CSV=Path(d)/"missing.csv",CACHE=Path(d)/"cache"):
            module.execute(True)
            self.assertEqual(calls,["GET","GET"])
            self.assertFalse(module.CACHE.exists())
            self.assertFalse(module.CSV.exists())
if __name__=="__main__": unittest.main()
