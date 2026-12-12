# SPDX-License-Identifier: MIT
import struct, unittest
from decimal import Decimal
from accu_ble import decode, parse_result, Stop
# Generated fixture: arbitrary synthetic sequence, date, concentration and sample type.
def data(flags=2,value=None):
    if value is None: value=((-5 & 15)<<12) | 137
    return struct.pack("<BHHBBBBB",flags,42,2001,3,4,5,6,7)+struct.pack("<HB",value,0x11)
class Test(unittest.TestCase):
    def test_synthetic_wire_layout(self):
        _,d,mg,_=decode(data())
        self.assertEqual(mg,Decimal(137))
        self.assertEqual(d.isoformat(),"2001-03-04T05:06:07")
    def test_unexpected_mol(self):
        with self.assertRaises(Stop):decode(data(6))
    def test_non_numeric(self):
        for v in (0x7fe,0x7ff,0x800,0x801,0x802):
            with self.assertRaises(Stop):decode(data(value=v))
    def test_time_offset(self):
        x=data(3);x=x[:10]+struct.pack("<h",60)+x[10:]
        self.assertEqual(decode(x)[1].hour,6)
    def test_trailing_fields(self):
        self.assertEqual(decode(data(10)+bytes([1,0]))[-1],1)
        with self.assertRaises(Stop):decode(data()+b'x')
    def test_racp(self):
        self.assertEqual(parse_result(bytes([6,0,1,1])),1)
        with self.assertRaises(Stop):parse_result(bytes([6,0,2,1]))
if __name__=="__main__":unittest.main()
