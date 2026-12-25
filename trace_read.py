#!/usr/bin/env python3
"""hook 流缓冲 MEM_READ → (stream, off, size) 读取序列, 前 N 元素"""
import sys, struct, time, pickle, bisect
sys.path.insert(0, '/home/user/learning')
from unicorn import UC_PROT_ALL, UC_HOOK_CODE, UC_HOOK_MEM_READ, UcError
from unicorn.arm64_const import *
import emu_gcv1 as eg

N_ELEM = 3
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

reads = []
state = {'armed': False, 'n': 0, 'bases': [], 'lens': [], 'installed': False}

def install(mu):
    bases, lens = [], []
    for k in range(20):
        p = f'gcv1_out/seg{k}.bin'
        if p in getattr(e, 'flow_dst', {}):
            import os
            bases.append(e.flow_dst[p]); lens.append(os.path.getsize(p))
    order = sorted(range(len(bases)), key=lambda i: bases[i])
    state['bases'] = [bases[i] for i in order]
    state['lens'] = [lens[i] for i in order]
    state['kmap'] = {bases[i]: k for i, k in enumerate(range(20)) if False}
    # 记录 base→k
    state['b2k'] = {}
    for k in range(20):
        p = f'gcv1_out/seg{k}.bin'
        if p in e.flow_dst:
            state['b2k'][e.flow_dst[p]] = k
    def on_read(mu, access, address, size, value, ud):
        bs = state['bases']
        i = bisect.bisect_right(bs, address) - 1
        if i < 0: return
        base = bs[i]
        if address + size > base + state['lens'][i]: return
        k = state['b2k'][base]
        reads.append((k, address - base, size))
    for b, L in zip(state['bases'], state['lens']):
        if L: mu.hook_add(UC_HOOK_MEM_READ, on_read, begin=b, end=b + L - 1)
    state['installed'] = True
    print(f'installed {len(state["bases"])} read hooks', flush=True)

def on_enter(mu, ad, sz, ud):
    if state['n'] >= N_ELEM: return
    if not state['installed']:
        install(mu)
    state['pend'] = True
def on_exit(mu, ad, sz, ud):
    if state['n'] >= N_ELEM or not state.get('pend'): return
    state['n'] += 1
    state['pend'] = False
    reads.append(('ELEM', state['n'], len(reads)))
    print(f'  elem {state["n"]} done, reads={len(reads)}', flush=True)
    if state['n'] >= N_ELEM:
        mu.emu_stop()

e.mu.hook_add(UC_HOOK_CODE, on_enter, begin=0x2389ec, end=0x2389f0)
e.mu.hook_add(UC_HOOK_CODE, on_exit, begin=0x239088, end=0x23908c)

t0 = time.time()
try:
    e.mu.emu_start(0x2307f4, eg.SENTINEL, timeout=600*1000000, count=3_000_000_000)
except UcError as ex:
    print(f'EXC {ex} pc={e.mu.reg_read(UC_ARM64_REG_PC):#x} n={state["n"]}')
print(f'{time.time()-t0:.1f}s elems={state["n"]} reads={len(reads)}', flush=True)
pickle.dump(reads, open('/tmp/read_seq.pkl','wb'))
from collections import Counter
c = Counter(r[0] for r in reads if r[0] != 'ELEM')
print('reads per stream:', dict(sorted((k, v) for k, v in c.items() if isinstance(k, int))))
# e0 各流读取序列
for k in [18, 1, 0, 2, 6]:
    seq = [(o, sz) for kk, o, sz in reads if kk == k]
    print(f'seg{k}: {len(seq)} reads, first 30: {seq[:30]}')
