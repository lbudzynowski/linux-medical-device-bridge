#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Push the private Omron CSV to its single approved Sheets tab."""
import csv, hashlib, io, json, os, re, sys, tempfile
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

ID = os.environ.get("MEDICAL_BRIDGE_SHEET_ID", "")
TAB, SID = "Blood pressure", int(os.environ.get("MEDICAL_BRIDGE_BP_TAB_ID", "0"))
CSV = Path("/var/lib/omron-hdp/measurements.csv")
CACHE = Path("/var/lib/omron-sheets/confirmed.sha256")
SCOPES = ["https://www.googleapis.com/auth/drive.file"]
SOURCE = ["received_host","received_utc","device_time_local","person_id","systolic_mmHg","diastolic_mmHg","mean_mmHg","pulse_bpm"]
HEADER = ["Device time · Omron","Received · host","Received · UTC","Device person ID","Systolic (mmHg)","Diastolic (mmHg)","Mean (mmHg)","Pulse (bpm)"]
BASE = f"https://sheets.googleapis.com/v4/spreadsheets/{ID}"
class Stop(Exception): pass
def parse(data):
    src = csv.reader(io.StringIO(data.decode("utf-8")), strict=True)
    if next(src, None) != SOURCE:
        raise Stop("CSV_HEADER")
    rows = []
    for r in src:
        if not r:
            continue
        if len(r) != 8 or not re.fullmatch(r"[0-9]{1,5}",r[3]):
            raise Stop("CSV_FIELDS")
        for t in r[:2]:
            if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d",t):
                raise Stop("CSV_TIME")
        if not r[1].endswith("+00:00") or datetime.fromisoformat(r[0]) != datetime.fromisoformat(r[1]):
            raise Stop("CSV_TIME_MISMATCH")
        if r[2]:
            if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?",r[2]):
                raise Stop("OMRON_TIME")
            datetime.fromisoformat(r[2])
        vals=[]
        for i,v in enumerate(r[4:]):
            if i==2 and v=="":
                vals.append("")
            elif len(v)>20 or not re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?",v):
                raise Stop("CSV_VALUE")
            else:
                vals.append(float(v))
        rows.append([r[2],r[0],r[1],int(r[3]),*vals])
    if len(rows)>20000:
        raise Stop("TOO_MANY_ROWS")
    return rows
def key(r):
    r=list(r)+[""]*(8-len(r))
    return (r[0],r[2],*r[3:8])
def requests_for(rows, existing):
    if not existing or existing[0]!=HEADER:
        raise Stop("SHEET_HEADER")
    if len(existing)>20001 or any(len(row)!=8 for row in existing[1:] if row):
        raise Stop("SHEET_STRUCTURE")
    seen={key(r) for r in existing[1:] if r}
    fresh=[]
    for r in rows:
        k=key(r)
        if k not in seen:
            seen.add(k)
            fresh.append(r)
    if not fresh:
        return []
    fresh.sort(key=lambda r:(datetime.fromisoformat(r[2]),r[0]),reverse=True)
    def cell(x):
        return {"userEnteredValue":{("stringValue" if isinstance(x,str) else "numberValue"):x}}
    out=[
      {"insertDimension":{"range":{"sheetId":SID,"dimension":"ROWS","startIndex":1,"endIndex":1+len(fresh)},"inheritFromBefore":False}},
      {"updateCells":{"start":{"sheetId":SID,"rowIndex":1,"columnIndex":0},"rows":[{"values":[cell(v) for v in r]} for r in fresh],"fields":"userEnteredValue"}},
    ]
    n=len(existing)-1+len(fresh)
    if n>1:
        out.append({"sortRange":{"range":{"sheetId":SID,"startRowIndex":1,"endRowIndex":n+1,"startColumnIndex":0,"endColumnIndex":8},"sortSpecs":[{"dimensionIndex":2,"sortOrder":"DESCENDING"},{"dimensionIndex":0,"sortOrder":"DESCENDING"}]}})
    return out
def execute(check=False):
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,128}", ID): raise Stop("CONFIGURE_WORKBOOK_ID")
    if not check:
        if not CSV.exists():
            print("NO_LOCAL_CSV"); return
        with CSV.open("rb") as f:
            data=f.read(5_000_001)
        if len(data)>5_000_000: raise Stop("CSV_TOO_LARGE")
        sig=hashlib.sha256(data).hexdigest()
        if CACHE.exists() and CACHE.read_text().strip()==sig:
            return
        rows=parse(data)
    import google.auth
    from google.auth.transport.requests import AuthorizedSession
    if not os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
        raise Stop("GOOGLE_CREDENTIAL_NOT_SET")
    credentials,_=google.auth.default(scopes=SCOPES)
    session=AuthorizedSession(credentials)
    def request(method,url,**kwargs):
        out=session.request(method,url,timeout=(5,15),**kwargs)
        if not out.ok:
            reason=None
            try:
                for detail in out.json().get("error",{}).get("details",[]):
                    reason=detail.get("reason")
                    if reason: break
            except (ValueError,TypeError,AttributeError): pass
            safe=reason if isinstance(reason,str) and re.fullmatch(r"[A-Z0-9_]{1,64}",reason) else ""
            raise Stop(f"GOOGLE_HTTP_{out.status_code} {safe}".rstrip())
        return out.json()
    meta=request("GET",BASE,params={"fields":"sheets(properties(sheetId,title,gridProperties(rowCount,columnCount,frozenRowCount)))"})
    target=[x.get("properties",{}) for x in meta.get("sheets",[]) if x.get("properties",{}).get("sheetId")==SID]
    if len(target)!=1 or target[0].get("title")!=TAB:
        raise Stop("SHEET_ID")
    grid=target[0].get("gridProperties",{})
    if grid.get("frozenRowCount")!=1 or grid.get("columnCount",0)<8 or not 2<=grid.get("rowCount",0)<=100000:
        raise Stop("SHEET_GRID")
    end=min(grid["rowCount"],20002)
    def current(limit=end):
        path=BASE+"/values/"+quote(f"'{TAB}'!A1:H{limit}",safe="")
        return request("GET",path,params={"valueRenderOption":"UNFORMATTED_VALUE"}).get("values",[])
    if check:
        header=request("GET",BASE+"/values/"+quote(f"'{TAB}'!A1:H1",safe=""),params={"valueRenderOption":"UNFORMATTED_VALUE"}).get("values",[])
        if header!=[HEADER]: raise Stop("SHEET_HEADER")
        print("PREFLIGHT_OK: target tab checked; no write"); return
    old=current()
    changes=requests_for(rows,old)
    if changes and changes[0]["insertDimension"]["range"]["endIndex"] > grid["rowCount"]:
        raise Stop("SHEET_GRID_TOO_SMALL")
    if changes:
        request("POST",BASE+":batchUpdate",json={"requests":changes})
        have={key(row) for row in current(end+changes[0]["insertDimension"]["range"]["endIndex"]-1)[1:] if row}
        if not {key(row) for row in rows}.issubset(have):
            raise Stop("SHEET_READBACK")
        print("SHEET_SAVED: confirmed write without logging data")
    with tempfile.NamedTemporaryFile(mode="w",dir=CACHE.parent,delete=False) as f:
        f.write(sig+"\n")
    try:
        os.replace(f.name,CACHE)
    finally:
        if os.path.exists(f.name): os.unlink(f.name)
if __name__=="__main__":
    try:
        if sys.argv[1:] not in ([],["--check"]): raise Stop("UNKNOWN_ARGUMENT")
        execute(sys.argv[1:]==["--check"])
    except Stop as e:
        print("SYNC_STOP:",str(e)); sys.exit(1)
    except Exception as e:
        print("SYNC_STOP:",type(e).__name__); sys.exit(1)

