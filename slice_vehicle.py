#!/usr/bin/env python3
"""GCV1 单车切片: record → GLB  用法: python slice_vehicle.py <record_id> [out.glb]
前置: /tmp/verts_A_x32.bin + /tmp/elems_real.bin + /tmp/f0_idx.pkl (emu 产出)
record = VehicleVertData 记录表 33 行的 [0..31] (row32=哨兵), 每条 = 一辆车/部件组
"""
import struct, json, pickle, sys
import numpy as np

def load_all():
    dat = open('extracted/assets/Data/Additional/VehicleVertData.dat','rb').read()
    recs = np.array([struct.unpack_from('<21I', dat, 0xbc + i*84) for i in range(33)])
    raw = np.fromfile('/tmp/verts_A_x32.bin', dtype=np.uint8).reshape(-1,32)
    elems = np.frombuffer(open('/tmp/elems_real.bin','rb').read(), dtype='<u4').reshape(-1,6).astype(np.int64)
    cap = pickle.load(open('/tmp/f0_idx.pkl','rb'))
    return recs, raw, elems, cap

def export_record(r, outpath, recs=None, raw=None, elems=None, cap=None):
    if recs is None: recs, raw, elems, cap = load_all()
    f0 = recs[:,0]
    e0, e1 = int(f0[r]), int(f0[r+1])
    v0 = int(elems[e0,0]); v1 = int(elems[e1-1,0]+elems[e1-1,1])
    sub = raw[v0:v1].copy()
    pos = sub[:,0:6].copy().view(np.int16).reshape(-1,3).astype(np.float32)/1000
    nrm = sub[:,8:14].copy().view(np.int16).reshape(-1,3).astype(np.float32)/32767
    uv  = sub[:,20:24].copy().view(np.uint16).reshape(-1,2).astype(np.float32)/65535
    tris = []
    for i in range(e0, e1):
        loc = (np.frombuffer(cap[i][3], dtype=np.uint32).reshape(-1,3).astype(np.int64)
               + int(elems[i,0]) - v0)
        assert loc.min() >= 0 and loc.max() < v1-v0, (i, loc.min(), loc.max())
        tris.append(loc)
    tri = np.concatenate(tris)
    pos_b = pos.astype('<f4').tobytes(); nrm_b = nrm.astype('<f4').tobytes(); uv_b = uv.astype('<f4').tobytes()
    if tri.max() < 65536:
        idx_b = tri.astype('<u2').tobytes(); icomp = 5123
    else:
        idx_b = tri.astype('<u4').tobytes(); icomp = 5125
    blob = b''; views = []
    def add(d, tgt):
        nonlocal blob
        blob += b'\x00' * ((4-len(blob)%4)%4)
        off = len(blob); blob += d
        views.append({'buffer':0,'byteOffset':off,'byteLength':len(d),'target':tgt})
        return len(views)-1
    vp, vn, vu, vi = add(pos_b,34962), add(nrm_b,34962), add(uv_b,34962), add(idx_b,34963)
    acc = [
     {'bufferView':vp,'componentType':5126,'count':len(pos),'type':'VEC3','min':pos.min(0).tolist(),'max':pos.max(0).tolist()},
     {'bufferView':vn,'componentType':5126,'count':len(nrm),'type':'VEC3'},
     {'bufferView':vu,'componentType':5126,'count':len(uv),'type':'VEC2'},
     {'bufferView':vi,'componentType':icomp,'count':len(tri),'type':'SCALAR'},
    ]
    g = {'asset':{'version':'2.0','generator':'gcv1-extract'},
         'buffers':[{'byteLength':len(blob)}],'bufferViews':views,'accessors':acc,
         'meshes':[{'primitives':[{'attributes':{'POSITION':0,'NORMAL':1,'TEXCOORD_0':2},'indices':3,'mode':4}]}],
         'nodes':[{'mesh':0,'name':f'record{r}'}],'scenes':[{'nodes':[0]}],'scene':0}
    js = json.dumps(g, separators=(',',':')).encode(); js += b' '*((4-len(js)%4)%4)
    blob += b'\x00'*((4-len(blob)%4)%4)
    tot = 12+8+len(js)+8+len(blob)
    out = b'glTF'+struct.pack('<II',2,tot)+struct.pack('<I',len(js))+b'JSON'+js+struct.pack('<I',len(blob))+b'BIN\x00'+blob
    open(outpath,'wb').write(out)
    print(f'record{r} -> {outpath}: {len(out):,}B  {len(pos):,}v {len(tri)//3:,}t  bbox={np.round(pos.max(0)-pos.min(0),2).tolist()}')

if __name__ == '__main__':
    r = int(sys.argv[1])
    out = sys.argv[2] if len(sys.argv) > 2 else f'vehicle_record{r}.glb'
    export_record(r, out)
