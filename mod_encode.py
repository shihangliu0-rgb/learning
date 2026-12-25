#!/usr/bin/env python3
"""GCV1 直写流编码器 (A 路线 mod).

修改 VehicleVertData.dat 的直写流:
  seg5 = u32 RGBA @ A+28 (顶点色, 4B/顶点)
  seg6 = u8 @ A+16 (sectionIdx 低字节, 1B/顶点)
  seg8 = u8 @ A+17 (sectionIdx 高字节, 1B/顶点)
解压尺寸不变 -> 33x84 记录表 (f 列累计偏移) 零改动, 只更新段表 comp 长度.

用法:
  mod_encode.py <out.dat> [--recolor REC R G B [A]] [--section REC LO HI] [--all-color R G B [A]]
  mod_encode.py <out.dat> --identity   # 不改内容, 仅重压缩验证 roundtrip
"""
import struct, sys, lzma, os

SRC = 'extracted/assets/Data/Additional/VehicleVertData.dat'
DATA0 = 0xbc + 33 * 84
NSEG = 20

def parse_dat(path):
    dat = open(path, 'rb').read()
    assert dat[:4] == b'GCV1', 'bad magic'
    tbl = list(struct.unpack_from('<40I', dat, 0x1c))
    segs, pos = [], DATA0
    for k in range(NSEG):
        comp = tbl[k * 2 + 1]
        segs.append(dat[pos:pos + comp])
        pos += comp
    assert pos == len(dat), f'trailing {len(dat)-pos} bytes'
    return dat, tbl, segs

def record_vrange(dat, rec):
    """record r 的顶点范围 [start, end) — f7 列累计偏移"""
    f7 = lambda r: struct.unpack_from('<I', dat, 0xbc + r * 84 + 7 * 4)[0]
    return f7(rec), f7(rec + 1)

def lzma_compress(data):
    """标准 LZMA1 (lc=3,lp=0,pb=2, dict=16MB) + 13B 头, 与游戏解码器兼容"""
    filters = [{'id': lzma.FILTER_LZMA1, 'dict_size': 16 * 1024 * 1024,
                'lc': 3, 'lp': 0, 'pb': 2}]
    out = lzma.compress(data, format=lzma.FORMAT_ALONE, filters=filters)
    # FORMAT_ALONE 头: [props u8][dict u32][usize u64]; 确保 usize 正确
    assert out[0] == 0x5d, f'props={out[0]:#x}'
    usize = struct.unpack_from('<Q', out, 5)[0]
    if usize != len(data):
        out = out[:5] + struct.pack('<Q', len(data)) + out[13:]
    return out

def build_dat(orig_dat, tbl, segs):
    """segs = 20 段压缩字节; 重建 .dat (更新 comp 长度)"""
    new_tbl = list(tbl)
    for k in range(NSEG):
        new_tbl[k * 2 + 1] = len(segs[k])
    out = bytearray(orig_dat[:DATA0])
    struct.pack_into('<40I', out, 0x1c, *new_tbl)
    for s in segs:
        out += s
    return bytes(out)

def main():
    args = sys.argv[1:]
    out_path = args[0]
    dat, tbl, segs = parse_dat(SRC)
    A = struct.unpack_from('<I', dat, 8)[0]
    print(f'A={A:,}  records=33  segs=20')

    # 解压 seg5/6/8 (gcv1dec 预解码产物)
    seg5 = bytearray(open('gcv1_out/seg5.bin', 'rb').read())
    seg6 = bytearray(open('gcv1_out/seg6.bin', 'rb').read())
    seg8 = bytearray(open('gcv1_out/seg8.bin', 'rb').read())
    assert len(seg5) == 4 * A and len(seg6) == A and len(seg8) == A

    i = 1
    while i < len(args):
        a = args[i]
        if a == '--identity':
            print('identity: 不改内容')
            i += 1
        elif a == '--recolor':
            rec, r, g, b = int(args[i+1]), *map(int, args[i+2:i+5])
            av = int(args[i+5]) if i + 5 < len(args) and not args[i+5].startswith('--') else 255
            s, e = record_vrange(dat, rec)
            px = bytes((r, g, b, av))
            for v in range(s, e):
                seg5[v*4:v*4+4] = px
            print(f'recolor rec{rec}: verts [{s:,},{e:,}) -> RGBA({r},{g},{b},{av})')
            i += 6 if (i + 5 < len(args) and not args[i+5].startswith('--')) else 5
        elif a == '--all-color':
            r, g, b = map(int, args[i+1:i+4])
            av = int(args[i+4]) if i + 4 < len(args) and not args[i+4].startswith('--') else 255
            seg5[:] = bytes((r, g, b, av)) * A
            print(f'all-color: RGBA({r},{g},{b},{av}) x {A:,}')
            i += 5 if (i + 4 < len(args) and not args[i+4].startswith('--')) else 4
        elif a == '--section':
            rec, lo, hi = int(args[i+1]), int(args[i+2]), int(args[i+3])
            s, e = record_vrange(dat, rec)
            seg6[s:e] = bytes([lo]) * (e - s)
            seg8[s:e] = bytes([hi]) * (e - s)
            print(f'section rec{rec}: [{s:,},{e:,}) -> lo={lo} hi={hi}')
            i += 4
        else:
            print(f'unknown arg: {a}'); sys.exit(2)

    # 重压缩并重建
    for k, data in ((5, bytes(seg5)), (6, bytes(seg6)), (8, bytes(seg8))):
        old = len(segs[k])
        segs[k] = lzma_compress(data)
        print(f'seg{k}: comp {old:,} -> {len(segs[k]):,} (uncomp {len(data):,})')

    new_dat = build_dat(dat, tbl, segs)
    open(out_path, 'wb').write(new_dat)
    print(f'wrote {out_path} ({len(new_dat):,} bytes)')

    # 自校验: 切出新段 -> gcv1dec 解码 -> 逐字节比对
    _, tbl2, segs2 = parse_dat(out_path)
    os.makedirs('/tmp/modcheck', exist_ok=True)
    for k, expect in ((5, bytes(seg5)), (6, bytes(seg6)), (8, bytes(seg8))):
        p = f'/tmp/modcheck/seg{k}.bin'
        open(p, 'wb').write(segs2[k])
        o = f'/tmp/modcheck/seg{k}.out'
        rc = os.system(f'./lzma_sdk/gcv1dec {p} {o} > /tmp/modcheck/dec{k}.log 2>&1')
        got = open(o, 'rb').read()
        ok = (rc == 0 and got == expect)
        print(f'  verify seg{k}: gcv1dec rc={rc} byte-exact={ok}')
        assert ok, f'seg{k} roundtrip FAILED'
    print('ROUNDTRIP OK')

if __name__ == '__main__':
    main()
