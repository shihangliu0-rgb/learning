#!/usr/bin/env python3
"""trace phase2: hook sub_2389ec 进出口 → 流指针轨迹 (前 N 元素)
输出 /tmp/flow_trace.pkl: {'streams': {path: dst}, 'snaps': [(i, enter, exit), ...]}
enter/exit = 寄存器相关内存快照 dict
"""
import sys, struct, time, pickle
sys.path.insert(0, '/home/user/learning')
from unicorn import UC_PROT_ALL, UC_HOOK_CODE, UcError
from unicorn.arm64_const import *

import emu_gcv1 as eg

N_TRACE = 30   # trace 前 N 个元素

e = eg.Emu()
dat = open('extracted/assets/Data/Additional/VehicleVertData.dat','rb').read()
e.mu.mem_map(eg.SRC, (len(dat)+0xFFF)&~0xFFF, UC_PROT_ALL)
e.mu.mem_write(eg.SRC, dat)
TRIBUF = 0x79000000
tri = open('/tmp/tri_out.bin','rb').read()
e.mu.mem_map(TRIBUF, 64*1024*1024, UC_PROT_ALL)
e.mu.mem_write(TRIBUF, tri)

sp = eg.STACK + eg.STACK_SZ - 0x10000
e.mu.reg_write(UC_ARM64_REG_SP, sp)
for r, v in ((UC_ARM64_REG_X0, eg.SRC), (UC_ARM64_REG_X1, len(dat)),
             (UC_ARM64_REG_X2, TRIBUF), (UC_ARM64_REG_X3, TRIBUF),
             (UC_ARM64_REG_X4, eg.FLAGP), (UC_ARM64_REG_X5, 0x1827f8),
             (UC_ARM64_REG_X6, 8), (UC_ARM64_REG_LR, eg.SENTINEL)):
    e.mu.reg_write(r, v)

# 流地址由 emu_gcv1._wrapper_cb 内 flow_dst 记录
streams = {}

# trace hook
snaps = []
state = {'n': 0, 'pend': None}
HEAP_LO, HEAP_HI = 0x20000000, 0x76000000
def _ok(a): return HEAP_LO <= a < HEAP_HI
def _rd(mu, a, n):
    try:
        if not _ok(a): return b''
        return bytes(mu.mem_read(a, n))
    except Exception:
        return b''
def snap_enter(mu):
    ctx = mu.reg_read(UC_ARM64_REG_X6)
    rd = mu.reg_read(UC_ARM64_REG_X0)
    return {'ctx': ctx, 'rd': rd, 'ctx240': _rd(mu, ctx + 0x240, 0x110), 'rd25': _rd(mu, rd, 0x160)}
def snap_exit(mu):
    sp = mu.reg_read(UC_ARM64_REG_SP)
    try:
        ctx = struct.unpack('<Q', bytes(mu.mem_read(sp + 0x70, 8)))[0]
        rd  = struct.unpack('<Q', bytes(mu.mem_read(sp + 0x60, 8)))[0]
    except Exception:
        ctx = rd = 0
    return {'ctx': ctx, 'rd': rd, 'ctx240': _rd(mu, ctx + 0x240, 0x110), 'rd25': _rd(mu, rd, 0x160)}
def on_enter(mu, ad, sz, ud):
    if state['n'] >= N_TRACE: return
    state['pend'] = snap_enter(mu)
def on_exit(mu, ad, sz, ud):
    if state['n'] >= N_TRACE or state['pend'] is None: return
    s2 = snap_exit(mu)
    snaps.append((state['n'], state['pend'], s2))
    state['n'] += 1
    state['pend'] = None
    if state['n'] == N_TRACE:
        mu.emu_stop()
e.mu.hook_add(UC_HOOK_CODE, on_enter, begin=0x2389ec, end=0x2389f0)
e.mu.hook_add(UC_HOOK_CODE, on_exit, begin=0x239088, end=0x23908c)

t0 = time.time()
pc = 0x2307f4
try:
    import time as _t
    _t0 = _t.time()
    while state['n'] < N_TRACE:
        e.mu.emu_start(pc, eg.SENTINEL, timeout=300*1000000, count=50_000_000)
        pc = e.mu.reg_read(UC_ARM64_REG_PC)
        print(f'  wrap pc={pc:#x} n={state["n"]} t={_t.time()-_t0:.1f}s', flush=True)
        if pc == eg.SENTINEL:
            print('reached sentinel before trace done'); break
except UcError as ex:
    print(f'EXC {ex} pc={e.mu.reg_read(UC_ARM64_REG_PC):#x} n={state["n"]}')

print(f'traced {len(snaps)} elements in {time.time()-t0:.1f}s')
streams = getattr(e, 'flow_dst', {})
print('streams (path → dst):')
for p, d in sorted(streams.items()):
    print(f'  {p} → {d:#x}')
pickle.dump({'streams': streams, 'snaps': snaps}, open('/tmp/flow_trace.pkl','wb'))
print('saved /tmp/flow_trace.pkl')

# 快速 diff 分析: enter vs exit 哪些 8B 槽变化
if snaps:
    i, s1, s2 = snaps[0]
    print(f'\nelem{i} ctx240 diff:')
    a, b = s1['ctx240'], s2['ctx240']
    for off in range(0, min(len(a), len(b)), 8):
        va = struct.unpack_from('<Q', a, off)[0]
        vb = struct.unpack_from('<Q', b, off)[0]
        if va != vb:
            print(f'  +{off:#x}: {va:#x} → {vb:#x}  (delta {vb-va if vb>=va else vb-va})')
    p1 = struct.unpack('<Q', s1['rd25'][0x90:0x98])[0] if len(s1['rd25'])>=0x98 else 0
    p2 = struct.unpack('<Q', s2['rd25'][0x90:0x98])[0] if len(s2['rd25'])>=0x98 else 0
    print(f'elem{i} reader[rd+0x90]: {p1:#x} → {p2:#x}  consumed={p2-p1}B')
    # reader 结构 diff
    a, b = s1['rd25'], s2['rd25']
    print('reader diff:')
    for off in range(0, min(len(a), len(b)), 8):
        va = struct.unpack_from('<Q', a, off)[0]
        vb = struct.unpack_from('<Q', b, off)[0]
        if va != vb:
            print(f'  x25+{off:#x}: {va:#x} → {vb:#x} delta={vb-va}')
