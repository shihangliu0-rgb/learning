import sys, struct, time, pickle
sys.path.insert(0, '/home/user/learning')
from unicorn import UC_PROT_ALL, UC_HOOK_CODE, UcError
from unicorn.arm64_const import *
import emu_gcv1 as eg
N = 720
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
rows = []
def on_add(mu, ad, sz, ud):
    if len(rows) >= N: return
    w1 = mu.reg_read(UC_ARM64_REG_W1)
    w9 = mu.reg_read(UC_ARM64_REG_W9)
    w3 = mu.reg_read(UC_ARM64_REG_W3)
    w0 = mu.reg_read(UC_ARM64_REG_W0)
    # w9 是 zigzag 后? 0x23e334 前 eor 已做 → w9 = zz 值
    rows.append((w1, w9, w3, w0))
    if len(rows) >= N: mu.emu_stop()
e.mu.hook_add(UC_HOOK_CODE, on_add, begin=0x23e334, end=0x23e338)
t0=time.time()
try:
    e.mu.emu_start(0x2307f4, eg.SENTINEL, timeout=600*1000000, count=3_000_000_000)
except UcError as ex:
    print(f'EXC {ex} pc={e.mu.reg_read(UC_ARM64_REG_PC):#x}')
print(f'{time.time()-t0:.1f}s rows={len(rows)}')
# w1: 属性 slot; w9: zigzag 值; w3: base; w0: result
import pickle
pickle.dump(rows, open('/tmp/w3_rows.pkl','wb'))
def s32(v): return v - (1<<32) if v >= (1<<31) else v
print('saved', len(rows), 'rows')
