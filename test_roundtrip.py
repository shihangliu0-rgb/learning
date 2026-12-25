#!/usr/bin/env python3
"""A 路线端到端 roundtrip 验证:
1. mod_encode: record22 改红 -> /tmp/mod_red.dat (内含 gcv1dec 自校验)
2. emu: 用改后 .dat + 改后段解码数据跑完整解析
3. 断言: A 池 record22 行 @28 == 红, 其余行与原始捕获一致
"""
import sys, struct, time, os
sys.path.insert(0, '/home/user/learning')
import mod_encode as me

# ---- 1. 构建改色 .dat ----
RED = (255, 30, 30, 255)
os.system(f"{sys.executable} mod_encode.py /tmp/mod_red.dat --recolor 22 {RED[0]} {RED[1]} {RED[2]} {RED[3]} > /tmp/mod_red.log 2>&1")
print(open('/tmp/mod_red.log').read())

dat, tbl, segs = me.parse_dat('/tmp/mod_red.dat')
A = struct.unpack_from('<I', dat, 8)[0]
s22, e22 = me.record_vrange(dat, 22)
print(f'A={A:,} rec22 verts [{s22:,},{e22:,}) n={e22-s22:,}')

# ---- 2. emu ----
import importlib.util
spec = importlib.util.spec_from_file_location('eg', 'emu_gcv1.py')
eg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eg)
from unicorn import UC_PROT_ALL, UcError
from unicorn.arm64_const import *

e = eg.Emu()
# 用改后布局重建 segs 映射 (offset 随 comp 尺寸漂移)
new_segs = {}
off = me.DATA0
for k in range(20):
    comp = tbl[k * 2 + 1]
    if comp:
        new_segs[off] = f'/tmp/modcheck/seg{k}.out' if k in (5, 6, 8) else f'gcv1_out/seg{k}.bin'
    off += comp
e.segs = new_segs
print(f'segs remapped: {len(new_segs)} entries')

e.mu.mem_map(eg.SRC, (len(dat) + 0xFFF) & ~0xFFF, UC_PROT_ALL)
e.mu.mem_write(eg.SRC, dat)
TRIBUF = 0x79000000
tri = open('/tmp/tri_out.bin', 'rb').read()
e.mu.mem_map(TRIBUF, 64 * 1024 * 1024, UC_PROT_ALL)
e.mu.mem_write(TRIBUF, tri)

sp = eg.STACK + eg.STACK_SZ - 0x10000
e.mu.reg_write(UC_ARM64_REG_SP, sp)
for r, v in ((UC_ARM64_REG_X0, eg.SRC), (UC_ARM64_REG_X1, len(dat)),
             (UC_ARM64_REG_X2, TRIBUF), (UC_ARM64_REG_X3, TRIBUF),
             (UC_ARM64_REG_X4, eg.FLAGP), (UC_ARM64_REG_X5, 0x1827f8),
             (UC_ARM64_REG_X6, 8), (UC_ARM64_REG_LR, eg.SENTINEL)):
    e.mu.reg_write(r, v)

t0 = time.time()
try:
    e.mu.emu_start(0x2307f4, eg.SENTINEL, timeout=900 * 1000000, count=20_000_000_000)
    pc = e.mu.reg_read(UC_ARM64_REG_PC)
    print(f'emu done in {time.time()-t0:.1f}s pc={pc:#x} wrap={e.wrapper_hits}')
except UcError as ex:
    print(f'EXC {ex} pc={e.mu.reg_read(UC_ARM64_REG_PC):#x}')
    sys.exit(1)

x0 = e.mu.reg_read(UC_ARM64_REG_X0)
assert x0 and x0 > 0x10000, f'bad x0={x0:#x}'
pool = bytes(e.mu.mem_read(x0, A * 32))
print(f'A pool @ {x0:#x} ({len(pool):,}B)')

# ---- 3. 断言 ----
import numpy as np
arr = np.frombuffer(pool, dtype=np.uint8).reshape(A, 32)
red = np.array(RED, dtype=np.uint8)
seg_in = arr[s22:e22, 28:32]
n_red = int((seg_in == red).all(axis=1).sum())
print(f'rec22 red rows: {n_red:,}/{e22-s22:,}')
assert n_red == e22 - s22, 'rec22 recolor FAILED'

# 其余行与原始捕获一致 (verts_A_x32.bin 前 A 行)
orig = np.frombuffer(open('/tmp/verts_A_x32.bin', 'rb').read()[:A * 32], dtype=np.uint8).reshape(A, 32)
mask = np.ones(A, bool); mask[s22:e22] = False
same = (arr[mask] == orig[mask]).all(axis=1).sum()
print(f'outside rec22 identical: {same:,}/{mask.sum():,}')
assert same == mask.sum(), 'collateral damage outside rec22!'

# 抽查: rec22 首行 pos 与原始一致 (只改了颜色)
print('rec22[0] pos orig:', orig[s22, 0:6].tolist(), 'mod:', arr[s22, 0:6].tolist())
assert (arr[s22, 0:28] == orig[s22, 0:28]).all()
print('END-TO-END ROUNDTRIP OK ✅')
