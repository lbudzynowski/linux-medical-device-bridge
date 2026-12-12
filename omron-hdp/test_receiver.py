# SPDX-License-Identifier: MIT
import csv, socket, tempfile
from pathlib import Path
from queue import Queue
from threading import Thread
from receiver import receive_session, ReceiveError
def w(n): return n.to_bytes(2,"big")
def size(b): return w(len(b))+b
def h(s): return bytes.fromhex(s)
def presentation(ev, value, invoke=0x44):
    return h("e700")+size(size(w(invoke)+h("0101")+size(bytes(6)+w(ev)+size(value))))
def obj(handle, attrs):
    return w(6)+w(handle)+w(len(attrs))+size(b"".join(w(k)+size(h(v)) for k,v in attrs))
# Generated protocol fixtures, not a capture. All identifiers, handles,
# dates and measurement values are invented; attribute codes are protocol constants.
bp_handle,pulse_handle,other_handle=21,22,23
bp=obj(bp_handle,[(0x092f,"00024a04"),(0x0996,"0f20"),(0x0a76,"000300064a054a064a07"),(0x0a55,"000200080a75000a09900008")])
pu=obj(pulse_handle,[(0x092f,"0002482a"),(0x0996,"0aa0"),(0x0a55,"000200080a4c000209900008")])
zz=obj(other_handle,[(0x092f,"0002f012")])
cfg=presentation(0xd1c,w(0x4000)+w(3)+size(bp+pu+zz),0x53)
info=h("80000000 a000 80000000 40000000 00800000")+size(h("0200000000000042"))+w(0x4000)+h("0001 0100 00000000")
aarq=h("e200")+size(h("80000000")+w(1)+size(w(0x5079)+size(info)))
def sample(t="2002030405060700"):
    stamp=h(t)
    bp_value=w(3)+w(6)+w(127)+w(83)+w(97)+stamp
    pulse_value=w((15<<12)|730)+stamp
    samples=w(bp_handle)+size(bp_value)+w(pulse_handle)+size(pulse_value)+w(other_handle)+size(w(0)+stamp)
    person=w(7)+w(3)+size(samples)
    return presentation(0xd1f,w(0xf000)+w(0)+w(1)+size(person))
def drive(state, mode, frame=None):
    a,b=socket.socketpair(type=socket.SOCK_SEQPACKET)
    q=Queue()
    def worker():
        try:
            with a: q.put(receive_session(a,state))
        except BaseException as e: q.put(e)
    t=Thread(target=worker,daemon=True);t.start()
    with b:
        b.settimeout(4)
        b.send(aarq)
        assert b.recv(1024)[:10]==h("e300002c000350790026")
        b.send(cfg if mode!="bad" else cfg.replace(h("0f20"),h("0f21")))
        if mode!="bad":
            assert b.recv(1024)==h("e7000016 0014 0053 0201 000e 0000 00000000 0d1c 0004 4000 0000")
            b.send(h("e40000020000") if mode=="release" else frame)
            if mode=="release": assert b.recv(1024)==h("e50000020000")
        assert b.recv(1024)==b''
    t.join(3)
    return q.get(timeout=3)
with tempfile.TemporaryDirectory() as d:
    p=Path(d)
    assert drive(p,"release").startswith("NO_MEASUREMENT") and not list(p.iterdir())
    assert isinstance(drive(p,"bad"),ReceiveError) and not list(p.iterdir())
    assert "new=1" in drive(p,"normal",sample())
    assert "duplicates=1" in drive(p,"normal",sample())
    assert "new=1" in drive(p,"normal",sample("ffffffffffffffff"))
    f=p/"measurements.csv"
    assert (f.stat().st_mode & 0o777)==0o600
    rows=list(csv.DictReader(f.open()))
    assert len(rows)==2 and rows[0]["device_time_local"]=="2002-03-04T05:06:07" and rows[1]["device_time_local"]==""
    assert rows[0]["systolic_mmHg"]=="127" and rows[0]["diastolic_mmHg"]=="83" and rows[0]["pulse_bpm"]=="73.0"
    assert rows[0]["received_utc"].endswith("+00:00")
    assert rows[0]["received_host"]
print("OK: config validation, CSV/privacy, timestamp, replay, unknown time, release, no measurement ACK")
