#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise BlueZ HDP's actual check_channel_conf with synthetic socket options."""
import pathlib
import re
import subprocess
import sys
import tempfile

root = pathlib.Path(sys.argv[1])
state = sys.argv[2]
assert state in ("before", "after")
hdp = (root / "profiles/health/hdp.c").read_text()
fn = re.search(r"static gboolean check_channel_conf\([^\n]*\)\n\{.*?^\}", hdp, re.S | re.M)
assert fn
headers = "\n".join((root / p).read_text() for p in (
    "lib/bluetooth/l2cap.h", "btio/btio.h", "profiles/health/hdp_types.h"))
defs = []
for k in ("L2CAP_MODE_BASIC", "L2CAP_MODE_ERTM", "L2CAP_MODE_STREAMING",
          "HDP_RELIABLE_DC", "HDP_STREAMING_DC"):
    m = re.search(r"^#define\s+" + k + r"\s+0x[0-9a-fA-F]+", headers, re.M)
    assert m, k
    defs.append(m[0])
b = re.search(r"typedef enum \{\n\s*BT_IO_MODE_BASIC.*?\} BtIOMode;", headers, re.S)
assert b
prelude = r"""
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <assert.h>
#include <stdarg.h>
typedef int gboolean;
typedef struct { int unused; } GError;
typedef struct { int unused; } GIOChannel;
#define TRUE 1
#define FALSE 0
#define error(...) ((void)0)
#define DBG(...) ((void)0)
enum { BT_IO_OPT_MODE=1, BT_IO_OPT_IMTU, BT_IO_OPT_OMTU, BT_IO_OPT_INVALID };
struct hdp_channel { uint8_t config; uint16_t imtu, omtu; void *mdl; };
static int fd = 32, read_ok = 1;
static uint8_t kernel_mode;
static uint16_t in_mtu = 65535, out_mtu = 672;
static int mcap_mdl_get_fd(void *m) { (void)m; return fd; }
static GIOChannel *g_io_channel_unix_new(int f) { assert(f == fd); return NULL; }
static void g_io_channel_unref(GIOChannel *io) { (void)io; }
static void g_error_free(GError *err) { (void)err; }
static int bt_io_get(GIOChannel *io, GError **err, int opt, ...) {
    va_list ap; (void)io; (void)err;
    if (!read_ok) return FALSE;
    va_start(ap, opt);
    assert(opt == BT_IO_OPT_MODE);
    *va_arg(ap, uint8_t *) = kernel_mode;
    assert(va_arg(ap, int) == BT_IO_OPT_IMTU);
    *va_arg(ap, uint16_t *) = in_mtu;
    assert(va_arg(ap, int) == BT_IO_OPT_OMTU);
    *va_arg(ap, uint16_t *) = out_mtu;
    assert(va_arg(ap, int) == BT_IO_OPT_INVALID);
    va_end(ap);
    return TRUE;
}
"""
suite = r"""
static int run(uint8_t config, uint8_t mode, uint16_t old_i, uint16_t old_o) {
    struct hdp_channel c = {.config=config, .imtu=old_i, .omtu=old_o};
    kernel_mode = mode;
    int result = check_channel_conf(&c);
    if (result) assert(c.imtu == in_mtu && c.omtu == out_mtu);
    return result;
}
int main(void) {
    assert(BT_IO_MODE_ERTM != L2CAP_MODE_ERTM);
    assert(BT_IO_MODE_STREAMING != L2CAP_MODE_STREAMING);
    assert(run(HDP_RELIABLE_DC,L2CAP_MODE_ERTM,0,0) == EXPECT_PATCH);
    assert(run(HDP_STREAMING_DC,L2CAP_MODE_STREAMING,0,0) == EXPECT_PATCH);
    assert(!run(HDP_RELIABLE_DC,L2CAP_MODE_BASIC,0,0));
    assert(!run(HDP_RELIABLE_DC,L2CAP_MODE_STREAMING,0,0));
    assert(!run(HDP_STREAMING_DC,L2CAP_MODE_ERTM,0,0));
    assert(!run(HDP_RELIABLE_DC,L2CAP_MODE_ERTM,100,672));
    assert(!run(HDP_RELIABLE_DC,L2CAP_MODE_ERTM,65535,671));
    assert(!run(255,L2CAP_MODE_ERTM,0,0));
    fd = -1;
    assert(!run(HDP_RELIABLE_DC,L2CAP_MODE_ERTM,0,0));
    fd = 32; read_ok = 0;
    assert(!run(HDP_RELIABLE_DC,L2CAP_MODE_ERTM,0,0));
    return 0;
}
"""
with tempfile.TemporaryDirectory() as d:
    p = pathlib.Path(d)
    source = "\n".join([*defs, b[0], prelude, fn[0], suite])
    (p / "test.c").write_text(source)
    subprocess.run(["cc", "-std=c99", "-Wall", "-Wextra", "-Werror",
                    "-DEXPECT_PATCH=" + str(int(state == "after")),
                    str(p / "test.c"), "-o", str(p / "test")], check=True)
    subprocess.run([str(p / "test")], check=True)
print(state + ": 10 conditions passed")
