import sys
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools import subset
f=instantiateVariableFont(TTFont(sys.argv[1]),{"wght":400})
u=set(range(0x20,0x250))|set(range(0x370,0x400))|set(range(0x2000,0x2070))|set(range(0x2070,0x20a0))|set(range(0x2100,0x2300))|set(range(0x3000,0x3020))|set(range(0xff00,0xff60))|{0x25cb,0x25cf,0x00d7}
for a in range(0xb0,0xf8):
    for b in range(0xa1,0xff):
        try: u.add(ord(bytes([a,b]).decode('gb2312')))
        except UnicodeDecodeError: pass
o=subset.Options(); o.layout_features=[]; o.hinting=False; o.name_IDs=[0,1,2,3,4,5,6,13,14]
s=subset.Subsetter(o); s.populate(unicodes=u); s.subset(f); f.save(sys.argv[2])
