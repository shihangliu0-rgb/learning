import sys, struct, time, pickle
sys.path.insert(0, '/home/user/learning')
from unicorn import UC_PROT_ALL, UC_HOOK_CODE, UcError
from unicorn.arm64_const import *
import emu_gcv1 as eg
N = 120
e = eg.Emu()
dat = open('extracted/assets/Data/Additional/VehicleVertData.dat','rb').read()
e.mu.mem_map(eg.SRC, (len(dat)+0xFFF)&~0xFFF, UC_PROT_ALL)
e.mu.mem_write(eg.SRC, dat)
TRIBUF = 0x79000000
tri = open('/tmp/tri_out.bin','rb').read()
e.mu.mem_map(TRIBUF, 64*1024*1024, UC_PROT_ALL)
e.mu.mem_write(TRIBUF, tri)
SP0 = eg.STACK + eg.STACK_SZ - 0x10000
e.mu.reg_write(UC_ARM64_REG_SP, SP0)
for r, v in ((UC_ARM64_REG_X0, eg.SRC), (UC_ARM64_REG_X1, len(dat)),
             (UC_ARM64_REG_X2, TRIBUF), (UC_ARM64_REG_X3, TRIBUF),
             (UC_ARM64_REG_X4, eg.FLAGP), (UC_ARM64_REG_X5, 0x1827f8),
             (UC_ARM64_REG_X6, 8), (UC_ARM64_REG_LR, eg.SENTINEL)):
    e.mu.reg_write(r, v)
rows = []
def on_w3y(mu, ad, sz, ud):
    if len(rows) >= N: return
    v0s1 = struct.unpack('<f', struct.pack('<I', mu.reg_read(UC_ARM64_REG_V0)))  # wrong
    # V0 s1: read via v0 reg — unicorn: UC_ARM64_REG_V0 gives q
    w3 = mu.reg_read(UC_ARM64_REG_W3)
    # w3 = v0.s[1] after mov? hook at 0x23a484 BEFORE exec → w3 old; hook after
    rows.append(('pre', w3))
def on_after(mu, ad, sz, ud):
    if len(rows) >= N: return
    w3 = mu.reg_read(UC_ARM64_REG_W3)
    rows.append(w3)
# hook 0x23a488 (after 0x23a484 mov w3, v0.s[1])
e.mu.hook_add(UC_HOOK_CODE, lambda mu, ad, sz, ud: rows.append(mu.reg_read(UC_ARM64_REG_W3)) if len(rows)<N else None,
              begin=0x23a488, end=0x23a48c)
t0=time.time()
try:
    e.mu.emu_start(0x2307f4, eg.SENTINEL, timeout=600*1000000, count=3_000_000_000)
except UcError as ex:
    print(f'EXC {ex} pc={e.mu.reg_read(UC_ARM64_REG_PC):#x}')
print(f'{time.time()-t0:.1f}s rows={len(rows)}')
def s32(v): return v-(1<<32) if v>=(1<<31) else v
print('w3y (v0.s[1]) sequence:', [s32(r) if isinstance(r,int) else r for r in rows[:60]])
pickle.dump(rows, open('/tmp/w3y.pkl','wb'))
