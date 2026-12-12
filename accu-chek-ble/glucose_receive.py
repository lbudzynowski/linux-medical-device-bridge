#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Linux BLE listener. Only the already bonded target may be read."""
import argparse,csv,fcntl,io,json,os,re,subprocess,sys,tempfile,time
from pathlib import Path
from datetime import datetime,timezone
from decimal import Decimal
from accu_ble import Stop,BLUE,DEV,MAN,PROP
BASE=Path("/var/lib/accu-glucose")
CSV=BASE/"measurements.csv"
FIELDS=["measured","received_host","received_utc","sequence","glucose_mg_dl"]
ADDR=Path("/etc/accu-glucose/address")
def persist(path,row):
    seen=[]
    if path.exists():
        with path.open(newline="") as src:
            r=csv.reader(src)
            if next(r,None)!=FIELDS:raise Stop("LOCAL_HEADER_MISMATCH")
            seen=list(r)
    if any(len(r)!=5 for r in seen):raise Stop("LOCAL_RECORD_SHAPE")
    if any((r[0],r[3],r[4])==(row[0],row[3],row[4]) for r in seen):return False
    if len(seen)>=20000:raise Stop("LOCAL_LIMIT")
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",dir=path.parent,newline="",delete=False) as f:
            tmp=Path(f.name);w=csv.writer(f);w.writerow(FIELDS);w.writerows(seen);w.writerow(row)
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
        return True
    finally:
        if tmp:tmp.unlink(missing_ok=True)
def row_for(sample):
    raw=sample.get("time")
    if not isinstance(raw,str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}",raw):raise Stop("MISSING_OR_INVALID_DEVICE_TIME")
    datetime.fromisoformat(raw)
    val=sample.get("mg_dl");seq=sample.get("sequence")
    if not isinstance(val,str) or not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,7})?",val) or type(seq) is not int or not 0<=seq<=65535:raise Stop("INVALID_SAMPLE")
    val=format(Decimal(val).normalize(),"f")
    now=datetime.now(timezone.utc)
    return [raw,now.astimezone().isoformat(timespec="microseconds"),now.isoformat(timespec="microseconds"),str(seq),val]
def run(once,check):
    import dbus
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib
    DBusGMainLoop(set_as_default=True)
    addr=ADDR.read_text().strip().upper()
    if not re.fullmatch(r"(?:[A-F0-9]{2}:){5}[A-F0-9]{2}",addr):raise Stop("CONFIG_ADDRESS")
    bus=dbus.SystemBus()
    def iface(p,i):return dbus.Interface(bus.get_object(BLUE,p,introspect=False),i)
    mgr=iface("/",MAN);A=BLUE+".Adapter1"
    def state():return mgr.GetManagedObjects(timeout=4)
    candidates=[(p,x[DEV]) for p,x in state().items() if DEV in x and x[DEV].get("Address","").upper()==addr and x[DEV].get("Paired") and x[DEV].get("Bonded") and not x[DEV].get("Blocked")]
    if len(candidates)!=1:raise Stop("EXPECTED_ONE_BONDED_ACCU")
    path,peer=candidates[0]; adapter=peer.get("Adapter")
    if not state().get(adapter,{}).get(A,{}).get("Powered"):raise Stop("ADAPTER_OFF")
    if check:print("BLE_PREFLIGHT_OK");return
    if not BASE.is_dir():raise Stop("STATE_DIR_MISSING")
    with (BASE/"receiver.lock").open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise Stop("OTHER_RECEIVER_ACTIVE")
        ctl=iface(adapter,A);dev=iface(path,DEV);ctx=GLib.MainContext.default()
        events=[]
        def changed(i,q,x):
            if i==DEV and (("RSSI" in q) or ("ServiceData" in q) or ("ManufacturerData" in q) or q.get("Connected")):events.append(True)
        hook=bus.add_signal_receiver(changed,signal_name="PropertiesChanged",dbus_interface=PROP,bus_name=BLUE,path=path)
        ctl.SetDiscoveryFilter(dbus.Dictionary({"Transport":dbus.String("le"),"Pattern":dbus.String(addr),"DuplicateData":dbus.Boolean(False)},signature="sv"),timeout=4)
        ctl.StartDiscovery(timeout=6)
        try:
            print("ACCU_READY: listening for the configured bonded meter.",flush=True)
            until=time.monotonic()+35; last=0
            immediate=bool(peer.get("Connected"))
            while not once or time.monotonic()<until:
                for _ in range(35):
                    if not ctx.pending():break
                    ctx.iteration(False)
                if (events or immediate) and time.monotonic()-last>13:
                    events.clear();immediate=False;last=time.monotonic()
                    made=False
                    paused=False
                    try:
                        if not state().get(path,{}).get(DEV,{}).get("Connected"):
                            ctl.StopDiscovery(timeout=4);paused=True
                            conn=subprocess.run(["/usr/bin/bluetoothctl","--timeout","12","connect",addr],capture_output=True,timeout=16,text=True)
                            if not state().get(path,{}).get(DEV,{}).get("Connected"):
                                label=re.search(r"org\.bluez\.Error\.[A-Za-z]+|le-connection-[a-z-]+",conn.stdout+conn.stderr)
                                print("ACCU_CONNECT_STOP:",label.group() if label else "not confirmed",flush=True)
                                continue
                            made=True
                        child=subprocess.run([sys.executable,str(Path(__file__).with_name("accu_ble.py")),"--read-last","--device",addr,"--json"],capture_output=True,timeout=40,check=False,text=True)
                        if child.returncode:
                            first=child.stdout.strip().splitlines()[:1]
                            tag=first[0] if first and re.fullmatch(r"STOP: [A-Za-z0-9_.-]+",first[0]) else "STOP: READ_FAILED"
                            print(tag,flush=True)
                            if once:return
                        else:
                            print("GLUCOSE_LOCAL_SAVED" if persist(CSV,row_for(json.loads(child.stdout))) else "GLUCOSE_ALREADY_LOCAL",flush=True)
                            if once:return
                    except (dbus.DBusException,subprocess.TimeoutExpired):
                        print("ACCU_RETRY: meter unavailable",flush=True)
                    finally:
                        if made:
                            try:dev.Disconnect(timeout=4)
                            except dbus.DBusException:pass
                        if paused:ctl.StartDiscovery(timeout=6)
                time.sleep(.15)
            print("STOP: NO_METER_EVENT")
        finally:
            hook.remove()
            try:ctl.StopDiscovery(timeout=4)
            except dbus.DBusException:pass
if __name__=="__main__":
    os.umask(0o077)
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True)
    for mode in ("once","watch","check"):g.add_argument("--"+mode,action="store_true")
    x=p.parse_args()
    try:run(x.once,x.check)
    except Stop as e:print("STOP:",str(e));sys.exit(2)
    except Exception as e:print("STOP:",type(e).__name__);sys.exit(2)
