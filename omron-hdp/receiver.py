#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Receive the supported Omron HDP measurement format. Local CSV only."""
import re
import socket
import time
import tempfile
import os
import io
import csv
from pathlib import Path
from datetime import datetime, timezone
from decimal import Decimal
import sys
import signal
import fcntl

BLUEZ = "org.bluez"
MANAGER = "org.bluez.HealthManager1"
DEVICE = "org.bluez.Device1"
HEALTH_DEVICE = "org.bluez.HealthDevice1"
CHANNEL = "org.bluez.HealthChannel1"
PROPERTIES = "org.freedesktop.DBus.Properties"
OBJECTS = "org.freedesktop.DBus.ObjectManager"
WINDOW_SECONDS = 60

def eligible(props):
    names = (str(props.get(k, "")).upper() for k in ("Name", "Alias"))
    return (any(re.sub(r"[^A-Z0-9]", "", x) in {"HEM7081IT", "OMRONHEM7081IT"} for x in names)
            and bool(props.get("Paired")) and bool(props.get("Bonded")) and not bool(props.get("Blocked", True)))

def channel_matches(props, device, application):
    return str(props.get("Device", "")) == str(device) and str(props.get("Application", "")) == str(application)


# One HDP/MDER session; deliberately never ACK a measurement or set the clock.
class ReceiveError(Exception):
    pass

def require(ok, label):
    if not ok:
        raise ReceiveError(label)

def u16(b, i=0):
    require(i >= 0 and i + 2 <= len(b), "truncated field")
    return int.from_bytes(b[i:i+2], "big")

def sized(b, i):
    n = u16(b, i)
    require(i + 2 + n <= len(b), "invalid field length")
    return b[i+2:i+2+n], i+2+n

def apdu(packet):
    require(len(packet) >= 4 and len(packet) == 4 + u16(packet, 2), "invalid APDU length")
    return u16(packet), packet[4:]

def association(body):
    require(len(body) >= 8 and int.from_bytes(body[:4], "big") & 0x80000000,
            "unsupported association version")
    count = u16(body, 4)
    offers, end = sized(body, 6)
    require(end == len(body) and 1 <= count <= 16, "invalid protocol list")
    i = 0
    valid = []
    for _ in range(count):
        proto = u16(offers, i)
        info, i = sized(offers, i+2)
        if proto != 0x5079:
            continue
        if not (len(info) >= 38 and int.from_bytes(info[:4], "big") & 0x80000000
                and u16(info, 4) & 0x8000
                and int.from_bytes(info[6:10], "big") & 0x80000000
                and int.from_bytes(info[14:18], "big") == 0x00800000
                and u16(info, 18) == 8):
            continue
        cfg = u16(info, 28)
        if cfg in (0x02bc, 0x4000):
            valid.append(cfg)
    require(i == len(offers), "invalid protocol list boundary")
    require(len(valid) == 1, "unsupported BP association (expected MDER 0x02bc or 0x4000)")
    return valid[0]

def accept(config):
    manager_id = bytes.fromhex("02 68 64 70 70 69 6c 01")
    info = bytes.fromhex("80000000 8000 80000000 00000000 80000000 0008") + manager_id + bytes(10)
    result = 3 if config == 0x4000 else 0
    body = result.to_bytes(2, "big") + bytes.fromhex("5079") + len(info).to_bytes(2, "big") + info
    return bytes.fromhex("e300") + len(body).to_bytes(2, "big") + body

def event_report(body):
    op, n = sized(body, 0)
    require(n == len(body) and len(op) >= 6, "invalid presentation")
    require(u16(op, 2) in (0x0100, 0x0101), "not an unsolicited event report")
    event, n = sized(op, 4)
    require(n == len(op) and len(event) >= 10 and u16(event) == 0, "invalid event envelope")
    payload, n = sized(event, 8)
    require(n == len(event), "invalid event payload")
    return u16(event, 6), payload

def sfloat(word):
    if word in (0x07fe, 0x07ff, 0x0800, 0x0801, 0x0802):
        return None
    exp, mantissa = word >> 12, word & 0xfff
    exp = exp - 16 if exp >= 8 else exp
    mantissa = mantissa - 4096 if mantissa >= 2048 else mantissa
    return Decimal(mantissa).scaleb(exp)

def date(value):
    if len(value) != 8 or any((x >> 4) > 9 or (x & 15) > 9 for x in value):
        return ""
    a = [(x >> 4) * 10 + (x & 15) for x in value]
    try:
        return datetime(a[0]*100+a[1], *a[2:7], a[7]*10000).isoformat()
    except ValueError:
        return ""

def decode_fixed(payload):
    require(len(payload) >= 8 and u16(payload, 4) == 2, "different observation count")
    obs, end = sized(payload, 6)
    require(end == len(payload), "invalid observation list")
    fields, i = {}, 0
    for _ in range(2):
        handle = u16(obs, i)
        field, i = sized(obs, i+2)
        require(handle not in fields, "duplicate metric")
        fields[handle] = field
    require(i == len(obs) and set(fields) == {1, 2}, "different metric handles")
    bp, p = fields[1], fields[2]
    require(len(bp) == 18 and len(p) == 10 and u16(bp) == 3 and u16(bp, 2) == 6,
            "different BP field layout")
    systolic, diastolic, mean, pulse = [sfloat(word) for word in
                                      (u16(bp, 4), u16(bp, 6), u16(bp, 8), u16(p))]
    require(all(x is not None and x > 0 for x in (systolic, diastolic, pulse)),
            "incomplete measurement")
    t1, t2 = date(bp[10:]), date(p[2:])
    require(not (t1 and t2 and t1 != t2), "metric timestamps differ")
    return (t1 or t2, systolic, diastolic, mean, pulse)

def save_local(home, file_name, data):
    directory = Path(tempfile.mkdtemp(prefix="omron-hdp-private-", dir=home))
    p = directory / file_name
    try:
        with os.fdopen(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        for base in (directory, home):
            fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    except BaseException:
        p.unlink(missing_ok=True)
        directory.rmdir()
        raise
    return p


def configuration_reply(body, payload, config):
    require(u16(body, 4) == 0x0101, "config must be a confirmed event")
    require(u16(payload) == config, "configuration ID does not match association")
    num = u16(payload, 2)
    objects, end = sized(payload, 4)
    require(end == len(payload) and 1 <= num <= 64, "invalid config object list")
    i, handles = 0, set()
    for _ in range(num):
        handle, count = u16(objects, i+2), u16(objects, i+4)
        attrs, i = sized(objects, i+6)
        require(handle not in handles and count <= 64, "invalid config object")
        handles.add(handle)
        j = 0
        for _ in range(count):
            u16(attrs, j)
            _, j = sized(attrs, j+2)
        require(j == len(attrs), "invalid config attributes")
    require(i == len(objects), "invalid config list boundary")
    return bytes.fromhex("e7000016 0014") + body[2:4] + bytes.fromhex(
        "0201000e 0000 00000000 0d1c0004") + config.to_bytes(2, "big") + bytes(2), num


STATE = Path("/var/lib/omron-hdp")
FIELDS = ("received_host","received_utc","device_time_local","person_id","systolic_mmHg",
          "diastolic_mmHg","mean_mmHg","pulse_bpm")

def identify_metrics(cfg):
    objects, end = sized(cfg, 4)
    require(end == len(cfg), "invalid configuration object list")
    i, result = 0, {}
    for _ in range(u16(cfg, 2)):
        cls, handle, count = u16(objects,i), u16(objects,i+2), u16(objects,i+4)
        attrs, i = sized(objects,i+6)
        a, j = {}, 0
        for _ in range(count):
            tag = u16(attrs,j)
            require(tag not in a, "duplicate attribute")
            a[tag], j = sized(attrs,j+2)
        require(j == len(attrs), "invalid attribute list")
        if cls != 6:
            continue
        if a.get(0x092f) == bytes.fromhex("00024a04"):
            require("bp" not in result and a.get(0x0996) == bytes.fromhex("0f20")
                    and a.get(0x0a76) == bytes.fromhex("000300064a054a064a07")
                    and a.get(0x0a55) == bytes.fromhex("000200080a75000a09900008"),
                    "unverified pressure layout/units")
            result["bp"] = handle
        elif a.get(0x092f) == bytes.fromhex("0002482a"):
            require("pulse" not in result and a.get(0x0996) == bytes.fromhex("0aa0")
                    and a.get(0x0a55) == bytes.fromhex("000200080a4c000209900008"),
                    "unverified pulse layout/units")
            result["pulse"] = handle
    require(i == len(objects) and len(result) == 2, "pressure or pulse object missing")
    return result

def decode_multi(payload, metrics):
    require(len(payload) >= 8 and 1 <= u16(payload,4) <= 64, "invalid person count")
    people, end = sized(payload,6)
    require(end == len(payload), "invalid person list")
    i, rows = 0, []
    for _ in range(u16(payload,4)):
        person, count = u16(people,i), u16(people,i+2)
        require(1 <= count <= 256, "invalid observation count")
        items, i = sized(people,i+4)
        j, current = 0, {}
        for _ in range(count):
            h = u16(items,j)
            v, j = sized(items,j+2)
            if h == metrics["bp"]:
                require("bp" not in current and len(v) == 18 and u16(v) == 3
                        and u16(v,2) == 6, "invalid pressure observation")
                current["bp"] = v
            if h == metrics["pulse"]:
                require("pulse" not in current and len(v) == 10, "invalid pulse observation")
                current["pulse"] = v
            if len(current) == 2:
                bp, p = current.pop("bp"), current.pop("pulse")
                t1, t2 = date(bp[10:]), date(p[2:])
                require(not (t1 and t2 and t1 != t2), "pressure and pulse time differ")
                sys_bp, dia, mean, pulse = [sfloat(x) for x in
                                            (u16(bp,4), u16(bp,6), u16(bp,8),u16(p))]
                require(all(x is not None and x > 0 for x in (sys_bp,dia,pulse)),
                        "incomplete measurement")
                rows.append((t1 or t2, str(person), format(sys_bp,"f"),
                             format(dia,"f"), "" if mean is None else format(mean,"f"),
                             format(pulse,"f")))
        require(j == len(items) and not current, "incomplete observation list")
    require(i == len(people) and rows, "no complete measurement in report")
    return rows

def save_csv(state, rows):
    path = state / "measurements.csv"
    present = []
    if path.exists():
        require(path.stat().st_size <= 16_000_000, "CSV size limit reached")
        with path.open(newline="") as file:
            reader = csv.reader(file)
            require(tuple(next(reader, ())) == FIELDS, "unrecognized existing CSV header")
            present = list(reader)
        require(all(len(row)==len(FIELDS) for row in present), "damaged existing CSV")
    known = {tuple(row[2:]) for row in present if row[2]}
    add = []
    stamp = datetime.now(timezone.utc)
    local = stamp.astimezone().isoformat(timespec="seconds")
    utc = stamp.isoformat(timespec="seconds")
    for row in rows:
        if row[0] and row in known:
            continue
        add.append((local,utc,*row))
        if row[0]:
            known.add(row)
    if not add:
        return 0
    fd, temp = tempfile.mkstemp(prefix=".measurements.", dir=state)
    try:
        with os.fdopen(fd,"w",newline="",encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(FIELDS)
            writer.writerows(present)
            writer.writerows(add)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp,path)
        fd = os.open(state,os.O_RDONLY|os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        Path(temp).unlink(missing_ok=True)
    return len(add)

def receive_session(sock,state):
    require(sock.getsockopt(socket.SOL_SOCKET,socket.SO_TYPE) == socket.SOCK_SEQPACKET,
            "unexpected socket type")
    deadline = time.monotonic()+25
    def read_packet():
        left = deadline-time.monotonic()
        if left <= 0:
            raise TimeoutError
        sock.settimeout(left)
        data, _, flags, _ = sock.recvmsg(16384)
        require(data and not (flags & socket.MSG_TRUNC),"EOF or oversized APDU")
        return apdu(data)
    def send(data):
        require(sock.send(data) == len(data), "short protocol send")
    kind, body = read_packet()
    require(kind == 0xe200, "expected association request")
    config = association(body)
    require(config == 0x4000,"only observed custom Omron configuration is enabled")
    send(accept(config))
    kind, body = read_packet()
    require(kind == 0xe700,"expected configuration APDU")
    event, payload = event_report(body)
    require(event == 0x0d1c,"expected configuration event")
    ack, count = configuration_reply(body,payload,config)
    metrics = identify_metrics(payload)
    send(ack)
    kind, body = read_packet()
    if kind == 0xe400:
        require(len(body)==2,"bad release request")
        send(bytes.fromhex("e50000020000"))
        return "NO_MEASUREMENT: normal release after configuration"
    require(kind == 0xe700,"expected measurement APDU")
    event, payload = event_report(body)
    require(event == 0x0d1f, f"unsupported measurement event 0x{event:04x}")
    rows = decode_multi(payload,metrics)
    n = save_csv(state,rows)
    # No measurement ACK, settings or clock commands.
    return f"CSV_SAVED: new={n}; duplicates={len(rows)-n}; measurement_ack=no"

def main():
    if len(sys.argv)!=2 or sys.argv[1] not in ("--serve","--check"):
        return 2
    checking = sys.argv[1]=="--check"
    exit_code = 0
    lock, bus, app = None, None, None
    try:
        import dbus
        from dbus.mainloop.glib import DBusGMainLoop
        from gi.repository import GLib
        DBusGMainLoop(set_as_default=True)
        loop = GLib.MainLoop()
        bus = dbus.SystemBus(private=True)
        owner = bus.get_name_owner(BLUEZ)
        root = dbus.Interface(bus.get_object(owner,"/"),OBJECTS)
        objs = root.GetManagedObjects(timeout=4)
        devices = [(path,ifaces[DEVICE]) for path,ifaces in objs.items()
                   if eligible(ifaces.get(DEVICE,{}))]
        require(len(devices)==1,"expected one paired, bonded, unblocked HEM-7081-IT")
        device, props = devices[0]
        adapter = props.get("Adapter")
        require(bool(objs.get(adapter,{}).get("org.bluez.Adapter1",{}).get("Powered")),
                "Omron adapter is not powered")
        mgr_obj = bus.get_object(owner,"/org/bluez")
        dbus.Interface(mgr_obj,"org.freedesktop.DBus.Introspectable").Introspect(timeout=4)
        manager = dbus.Interface(mgr_obj,MANAGER)
        if checking:
            print("PREFLIGHT_OK: one paired Omron, adapter powered")
            return 0
        fd = os.open(STATE / ".receiver.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        lock = fd
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        active = False
        def stop():
            loop.quit()
            return False
        def owner_changed(_name,before,after):
            if str(before)==str(owner) and before!=after:
                print("BLUEZ_CHANGED: service will reconnect",flush=True)
                stop()
        def connected(ch):
            nonlocal active
            if active:
                return
            active = True
            try:
                current = dbus.Interface(bus.get_object(owner,device),PROPERTIES).GetAll(DEVICE,timeout=3)
                obj = bus.get_object(owner,ch)
                props = dbus.Interface(obj,PROPERTIES).GetAll(CHANNEL,timeout=3)
                if app is None or not eligible(current) or not channel_matches(props,device,app):
                    return
                require(str(props.get("Type","")).lower()=="reliable","unexpected HDP channel type")
                fd = dbus.Interface(obj,CHANNEL).Acquire(timeout=4).take()
                try:
                    sock = socket.socket(fileno=fd)
                except BaseException:
                    os.close(fd)
                    raise
                with sock:
                    print(receive_session(sock,STATE),flush=True)
            except ReceiveError as e:
                print("SESSION_STOPPED: "+str(e),flush=True)
            except (TimeoutError,socket.timeout):
                print("SESSION_STOPPED: timeout",flush=True)
            except dbus.DBusException as e:
                print("SESSION_STOPPED: "+e.get_dbus_name(),flush=True)
            except OSError as e:
                print(f"SESSION_STOPPED: system errno={e.errno}",flush=True)
            finally:
                active = False
        bus.add_signal_receiver(connected,signal_name="ChannelConnected",
                                dbus_interface=HEALTH_DEVICE,bus_name=owner,path=device)
        bus.add_signal_receiver(owner_changed,signal_name="NameOwnerChanged",
                                dbus_interface="org.freedesktop.DBus",
                                bus_name="org.freedesktop.DBus",path="/org/freedesktop/DBus",arg0=BLUEZ)
        for sig in (signal.SIGTERM,signal.SIGINT):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT,sig,stop)
        app = manager.CreateApplication(dbus.Dictionary({
            "Role":"Sink","DataType":dbus.UInt16(0x1007),
            "Description":"Omron 7081 local HDP receiver",
        },signature="sv"),timeout=4)
        print("READY: waiting for Omron UPLOAD",flush=True)
        loop.run()
    except ReceiveError as e:
        print("NOT_STARTED: "+str(e),flush=True)
        exit_code = 1
    except ImportError:
        print("NOT_STARTED: missing Python D-Bus or GLib",flush=True)
        exit_code = 1
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print("NOT_STARTED: "+type(e).__name__,flush=True)
        exit_code = 1
    finally:
        if app is not None:
            try: manager.DestroyApplication(app,timeout=4)
            except Exception: pass
        if bus is not None: bus.close()
        if lock is not None: os.close(lock)
    return exit_code

if __name__=="__main__":
    raise SystemExit(main())

