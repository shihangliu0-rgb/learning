#!/usr/bin/env python3
"""hook e0 输出缓冲 MEM_WRITE → (pc, off, size, value); 前 N 元素"""
import sys, struct, time, pickle
sys.path.insert(0, '/home/user/learning')
from unicorn import UC_PROT_ALL, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UcError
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

writes = []
state = {'buf': 0, 'n': 0, 'installed': False, 'cap': 4000}

def on_mem_write(mu, access, address, size, value, ud):
    if not state['buf']: return
    b = state['buf']
    if not (b <= address < b + 32*400): return
    if len(writes) >= state['cap']: return
    pc = mu.reg_read(UC_ARM64_REG_PC)
    writes.append((pc, address - b, size, value))

def on_mem_set(mu, access, address, size, value, ud):
    # memset hook at 0x236770: x0 = buf (before exec)
    pass

def on_enter(mu, ad, sz, ud):
    if state['n'] >= N_ELEM: return
    # 捕获 memset 目的: 在 0x236770 前 x0
    state['pend'] = True
APool = 0x24a526b0  # run_emu FINISHED x0, 确定性
state['buf'] = APool
e.mu.hook_add(UC_HOOK_MEM_WRITE, on_mem_write, begin=APool, end=APool+32*4000-1)
def on_236770(mu, ad, sz, ud):
    pass
def on_exit(mu, ad, sz, ud):
    if state['n'] >= N_ELEM or not state.get('pend'): return
    state['n'] += 1
    state['pend'] = False
    writes.append(('ELEM', state['n'], len(writes), 0))
    print(f'elem {state["n"]}: writes={len(writes)}', flush=True)
    if state['n'] >= N_ELEM:
        mu.emu_stop()

e.mu.hook_add(UC_HOOK_CODE, on_enter, begin=0x2389ec, end=0x2389f0)
e.mu.hook_add(UC_HOOK_CODE, on_236770, begin=0x236770, end=0x236774)
e.mu.hook_add(UC_HOOK_CODE, on_exit, begin=0x239088, end=0x23908c)

t0 = time.time()
try:
    e.mu.emu_start(0x2307f4, eg.SENTINEL, timeout=600*1000000, count=3_000_000_000)
except UcError as ex:
    print(f'EXC {ex} pc={e.mu.reg_read(UC_ARM64_REG_PC):#x} n={state["n"]}')
print(f'{time.time()-t0:.1f}s elems={state["n"]} writes={len(writes)}', flush=True)
pickle.dump({'buf': state['buf'], 'writes': writes}, open('/tmp/write_seq.pkl','wb'))
# 分析: PC 直方图
from collections import Counter
pcs = Counter(w[0] for w in writes if w[0] != 'ELEM')
print('top write PCs:')
for pc, c in pcs.most_common(20):
    print(f'  {pc:#x}: {c}')
# 每顶点写入 offset 分布 (e0)
offs = Counter()
for w in writes:
    if w[0] == 'ELEM': break
    offs[w[1] % 32] += 1
print('e0 write offsets mod32:', dict(sorted(offs.items())))
