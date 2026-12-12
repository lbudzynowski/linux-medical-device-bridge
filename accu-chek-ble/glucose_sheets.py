#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Only owner-selected workbook / Glucose; no separate cloud, no terminal values."""
import csv,hashlib,io,json,os,re,sys,tempfile
from pathlib import Path
from urllib.parse import quote
from datetime import datetime
import google.auth
from google.auth.transport.requests import AuthorizedSession
from glucose_receive import CSV,FIELDS,Stop
ID = os.environ.get("MEDICAL_BRIDGE_SHEET_ID", ""); SID = int(os.environ.get("MEDICAL_BRIDGE_GLUCOSE_TAB_ID", "0"))
TAB="Glucose"; API=f"https://sheets.googleapis.com/v4/spreadsheets/{ID}"
HEADER=["Device time · Accu-Chek","Received · host","Received · UTC","Glucose (mg/dL)"]
LEDGER=Path("/var/lib/accu-glucose-push/confirmed.txt")
def parse_csv(raw):
    a=csv.reader(io.StringIO(raw.decode("utf-8")),strict=True)
    if next(a,None)!=FIELDS:raise Stop("SOURCE_HEADER")
    out=[]
    for r in a:
        if len(r)!=5 or not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,7})?",r[4]):raise Stop("SOURCE_ROW")
        d,l,u=map(datetime.fromisoformat,r[:3])
        if d.tzinfo or not r[2].endswith("+00:00") or l!=u:raise Stop("SOURCE_TIME")
        out.append((hashlib.sha256(json.dumps(r,separators=(",",":")).encode()).hexdigest(),[r[0],r[1],r[2],float(r[4])]))
    if len(out)>20000 or len({r[1][2] for r in out})!=len(out):raise Stop("SOURCE_LIMIT_OR_DUPLICATE_UTC")
    return out
def payload(fresh):
    def cell(x):return {"userEnteredValue":{("stringValue" if isinstance(x,str) else "numberValue"):x}}
    rows=sorted(fresh,key=lambda r:r[2],reverse=True)
    return [{"insertDimension":{"range":{"sheetId":SID,"dimension":"ROWS","startIndex":1,"endIndex":1+len(rows)},"inheritFromBefore":False}},
    {"updateCells":{"start":{"sheetId":SID,"rowIndex":1,"columnIndex":0},"rows":[{"values":[cell(v) for v in r]} for r in rows],"fields":"userEnteredValue"}}]
def index_rows(rows):
    indexed={}
    for row in rows:
        if not row: continue
        if len(row)!=4 or not all(isinstance(x,str) for x in row[:3]) or type(row[3]) not in (int,float):
            raise Stop("SHEET_ROW_SHAPE")
        if row[2] in indexed: raise Stop("SHEET_DUPLICATE_UTC")
        indexed[row[2]]=tuple(row)
    return indexed

def missing_rows(pending,indexed):
    fresh=[]
    for _,v in pending:
        if v[2] not in indexed: fresh.append(v)
        elif indexed[v[2]]!=tuple(v): raise Stop("SHEET_RECORD_CONFLICT")
    return fresh

def main(check):
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,128}", ID): raise Stop("CONFIGURE_WORKBOOK_ID")
    if not check:
        if not CSV.exists(): print("NO_LOCAL_CSV"); return
        with CSV.open("rb") as f:raw=f.read(4_000_001)
        if len(raw)>4_000_000:raise Stop("SIZE_LIMIT")
        records=parse_csv(raw)
        confirmed=set(LEDGER.read_text().splitlines()) if LEDGER.exists() else set()
        if any(not re.fullmatch(r"[0-9a-f]{64}",x) for x in confirmed):raise Stop("INVALID_LEDGER")
        pending=[(k,v) for k,v in records if k not in confirmed]
        if not pending:return
    if not os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):raise Stop("NO_GOOGLE_AUTH")
    c,_=google.auth.default(scopes=["https://www.googleapis.com/auth/drive.file"])
    with AuthorizedSession(c) as s:
        def request(method,url,**kw):
            r=s.request(method,url,timeout=(5,12),**kw)
            if not r.ok:raise Stop("GOOGLE_HTTP_"+str(r.status_code))
            return r.json()
        props=request("GET",API,params={"fields":"sheets(properties(sheetId,title,gridProperties(rowCount,columnCount,frozenRowCount)))"})
        target=[s.get("properties",{}) for s in props.get("sheets",[]) if s.get("properties",{}).get("sheetId")==SID]
        if len(target)!=1 or target[0].get("title")!=TAB or target[0].get("gridProperties",{}).get("frozenRowCount")!=1:raise Stop("WRONG_TAB")
        grid=target[0]["gridProperties"]
        size=grid.get("rowCount")
        columns=grid.get("columnCount")
        if type(size) is not int or not 2 <= size <= 20005 or type(columns) is not int or columns < 4:
            raise Stop("SHEET_GRID_LIMIT")
        def get(cells):
            return request("GET",API+"/values/"+quote(f"'{TAB}'!{cells}",safe=""),params={"valueRenderOption":"UNFORMATTED_VALUE"}).get("values",[])
        if get("A1:D1")!=[HEADER]:raise Stop("WRONG_SHEET_HEADER")
        if check:print("SHEET_PREFLIGHT_OK");return
        def snapshot(n):
            if not 2 <= n <= 20005: raise Stop("SHEET_GRID_LIMIT")
            return index_rows(get(f"A2:D{n}"))
        existing=snapshot(size)
        fresh=missing_rows(pending,existing)
        if len(fresh)>min(300,size-1) or size+len(fresh)>20005:raise Stop("BATCH_LIMIT")
        if fresh:request("POST",API+":batchUpdate",json={"requests":payload(fresh)})
        live=snapshot(size+len(fresh))
        if missing_rows(pending,live):raise Stop("SHEET_READBACK")
        confirmed.update(k for k,_ in pending)
        tmp=None
        try:
            with tempfile.NamedTemporaryFile(mode="w",dir=LEDGER.parent,delete=False) as f:
                tmp=Path(f.name);f.write("\n".join(sorted(confirmed))+"\n");f.flush();os.fsync(f.fileno())
            os.replace(tmp,LEDGER)
        finally:
            if tmp:tmp.unlink(missing_ok=True)
        print("GLUCOSE_SHEET_SAVED")
if __name__=="__main__":
    os.umask(0o077)
    try:
        if sys.argv[1:] not in ([],["--check"]): raise Stop("UNKNOWN_ARGUMENT")
        main(sys.argv[1:]==["--check"])
    except Stop as e:print("STOP:",str(e));sys.exit(2)
    except Exception as e:print("STOP:",type(e).__name__);sys.exit(2)
