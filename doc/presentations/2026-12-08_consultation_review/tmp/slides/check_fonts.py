from pathlib import Path
import struct
for f in Path('/System/Library/Fonts').glob('*W3.ttc'):
    print(str(f))
    b=f.read_bytes()
    offsets=struct.unpack_from('>'+str(struct.unpack_from('>I',b,8)[0])+'I',b,12) if b[:4]==b'ttcf' else [0]
    seen=set()
    for off in offsets:
        n=struct.unpack_from('>H',b,off+4)[0]
        for i in range(n):
            tag,_,start,size=struct.unpack_from('>4sIII',b,off+12+i*16)
            if tag!=b'name': continue
            _,cnt,strings=struct.unpack_from('>HHH',b,start)
            for j in range(cnt):
                platform,encoding,lang,nid,length,pos=struct.unpack_from('>6H',b,start+6+j*12)
                if nid in (1,2,4,6) and platform in (0,3):
                    name=b[start+strings+pos:start+strings+pos+length].decode('utf-16-be')
                    if (nid,name) not in seen: print(nid,name);seen.add((nid,name))
