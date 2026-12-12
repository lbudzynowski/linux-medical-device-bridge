#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read one stored glucose record. No pairing, history deletion, upload or persistent service."""
import argparse, json, re, struct, time
from datetime import datetime, timedelta
from decimal import Decimal
BLUE="org.bluez"
DEV=BLUE+".Device1"
SVC=BLUE+".GattService1"
CHR=BLUE+".GattCharacteristic1"
MAN="org.freedesktop.DBus.ObjectManager"
PROP="org.freedesktop.DBus.Properties"
def uuid16(n):
    return f"0000{n:04x}-0000-1000-8000-00805f9b34fb"
class Stop(Exception): pass
def signed(v,bits):
    return v-(1<<bits) if v&(1<<(bits-1)) else v
def decode(data):
    if len(data)<10: raise Stop("SHORT_MEASUREMENT")
    flags,seq,year,month,day,h,m,s=struct.unpack_from("<BHHBBBBB",data)
    if flags & 0xE0: raise Stop("UNKNOWN_FLAGS")
    if not flags&2: raise Stop("NO_CONCENTRATION")
    if flags&4: raise Stop("UNEXPECTED_MOL_PER_L")
    i=10
    offset=0
    if flags&1:
        if len(data)<12: raise Stop("SHORT_TIME_OFFSET")
        offset=struct.unpack_from("<h",data,i)[0]
        if offset==-32768: offset=None
        elif not -1440<=offset<=1440: raise Stop("UNVERIFIED_TIME_OFFSET")
        i+=2
    if len(data)!=i+3+(2 if flags&8 else 0): raise Stop("WRONG_MEASUREMENT_LENGTH")
    f=struct.unpack_from("<H",data,i)[0]
    if f in (0x07fe,0x07ff,0x0800,0x0801,0x0802): raise Stop("NON_NUMERIC_GLUCOSE")
    mg=Decimal(signed(f&0xfff,12)).scaleb(signed(f>>12,4)+5)
    if mg<0: raise Stop("NEGATIVE_GLUCOSE")
    try:
        dt=datetime(year,month,day,h,m,s)
        dt=(dt+timedelta(minutes=offset)) if offset is not None else None
    except (ValueError,OverflowError):
        dt=None
    status=struct.unpack_from("<H",data,i+3)[0] if flags&8 else None
    return seq,dt,mg,status
def parse_result(raw):
    if len(raw)==4 and raw[:3]==bytes([6,0,1]):
        return raw[3]
    raise Stop("UNEXPECTED_RACP_RESPONSE")
def main(opts):
    import dbus
    from dbus.mainloop.glib import DBusGMainLoop
    from gi.repository import GLib
    DBusGMainLoop(set_as_default=True)
    bus=dbus.SystemBus()
    root=bus.get_object(BLUE,"/",introspect=False)
    mgr=dbus.Interface(root,MAN)
    def objects():
        return mgr.GetManagedObjects(timeout=4)
    state=objects()
    adapters=[p for p,x in state.items() if x.get(BLUE+".Adapter1",{}).get("Powered")]
    if len(adapters)!=1: raise Stop("EXPECTED_ONE_POWERED_ADAPTER")
    adapter=adapters[0]
    if opts.check:
        hits=[d for x in state.values() if (d:=x.get(DEV,{})) and d.get("Adapter")==adapter and d.get("Paired") and (uuid16(0x1808) in [str(y).lower() for y in d.get("UUIDs",[])] or re.search(r"accu|roche|instant|^meter\b",str(d.get("Name","")),re.I))]
        print(f"BLUEZ_READY: paired glucose candidates={len(hits)}")
        return
    if not re.fullmatch(r"(?:[a-fA-F0-9]{2}:){5}[a-fA-F0-9]{2}",opts.device or ""):
        raise Stop("EXACT_DEVICE_ADDRESS_REQUIRED_LOCALLY")
    matches=[(p,x[DEV]) for p,x in state.items() if DEV in x and x[DEV].get("Adapter")==adapter and x[DEV].get("Address","").upper()==opts.device.upper()]
    if len(matches)!=1: raise Stop("DEVICE_NOT_FOUND")
    path,d=matches[0]
    props=dbus.Interface(bus.get_object(BLUE,path,introspect=False),PROP)
    peer=dbus.Interface(bus.get_object(BLUE,path,introspect=False),DEV)
    if not d.get("Paired") or not d.get("Bonded") or d.get("Blocked"): raise Stop("DEVICE_NOT_PAIRED_BONDED")
    if not d.get("Connected"): raise Stop("DEVICE_NOT_CONNECTED")
    until=time.monotonic()+12
    while not props.Get(DEV,"ServicesResolved",timeout=3):
        if time.monotonic()>until: raise Stop("GATT_NOT_RESOLVED")
        time.sleep(.25)
    state=objects()
    services=[p for p,x in state.items() if (y:=x.get(SVC,{})) and y.get("Device")==path and y.get("UUID")==uuid16(0x1808)]
    if len(services)!=1: raise Stop("EXPECTED_EXACTLY_ONE_GLUCOSE_SERVICE")
    g=services[0]
    def characteristic(n,flags):
        match=[p for p,x in state.items() if (y:=x.get(CHR,{})) and y.get("Service")==g and y.get("UUID")==uuid16(n) and flags<=set(y.get("Flags",[]))]
        if len(match)!=1: raise Stop("MISSING_OR_AMBIGUOUS_CHARACTERISTIC")
        p=match[0]
        if state[p][CHR].get("Notifying"):
            raise Stop("ANOTHER_NOTIFICATION_CLIENT")
        return p,dbus.Interface(bus.get_object(BLUE,p,introspect=False),CHR)
    mpath,mchar=characteristic(0x2a18,{"notify"})
    rpath,rchar=characteristic(0x2a52,{"indicate","write"})
    values=[]; reports=[]; armed=False
    def changed(interface,changes,invalid,path=None):
        if armed and interface==CHR and "Value" in changes:
            if path==mpath: values.append(bytes(changes["Value"]))
            if path==rpath: reports.append(bytes(changes["Value"]))
    h=bus.add_signal_receiver(changed,signal_name="PropertiesChanged",dbus_interface=PROP,bus_name=BLUE,path_keyword="path")
    enabled=[]
    try:
        for char in (mchar,rchar):
            char.StartNotify(timeout=5);enabled.append(char)
        context=GLib.MainContext.default()
        while context.pending(): context.iteration(False)
        armed=True
        # SIG Report Stored Records / Last Record. No delete, no clock set, no other write.
        rchar.WriteValue(dbus.Array([1,6],signature='y'),dbus.Dictionary({"type":dbus.String("request")},signature='sv'),timeout=5)
        until=time.monotonic()+18
        while not reports and time.monotonic()<until:
            while context.pending():context.iteration(False)
            if len(values)>1:raise Stop("MULTIPLE_RECORDS_NOT_ACCEPTED")
            time.sleep(.05)
        if len(reports)!=1: raise Stop("NO_SINGLE_RACP_CONFIRMATION")
        result=parse_result(reports[0])
        if result!=1: raise Stop("RACP_NOT_SUCCESS_"+str(result))
        if len(values)!=1: raise Stop("NO_SINGLE_MEASUREMENT")
        seq,dt,mg,status=decode(values[0])
        if status not in (0,None): raise Stop("METER_STATUS_FLAGS_PRESENT")
        if opts.json:
            print(json.dumps({"sequence":seq,"time":dt.isoformat() if dt else None,"mg_dl":format(mg,"f")}));return
        print("READ_OK: one mg/dL measurement; local output only")
        if opts.display:
            print("mg/dL:",format(mg,"f"),"| Device time:",dt.isoformat() if dt else "unavailable")
    finally:
        armed=False
        for char in reversed(enabled):
            try: char.StopNotify(timeout=3)
            except dbus.DBusException: pass
        h.remove()
if __name__=="__main__":
    p=argparse.ArgumentParser()
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check",action="store_true")
    mode.add_argument("--read-last",action="store_true")
    p.add_argument("--device")
    p.add_argument("--json",action="store_true",help=argparse.SUPPRESS)
    p.add_argument("--display",action="store_true",help="show the measurement only in the local terminal")
    try:
        main(p.parse_args())
    except Stop as e:
        print("STOP:",str(e));raise SystemExit(2)
    except Exception as e:
        code=getattr(e,"get_dbus_name",lambda:None)()
        print("STOP:",code or type(e).__name__);raise SystemExit(2)
