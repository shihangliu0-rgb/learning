# Payback 3 载具数据逆向笔记（GCV1 提取器）

## 工具链
- `/home/user/learning/.venv/bin/python` + capstone/pyelftools/lz4
- `re_xref.py`（字符串→ADRP xref）、`re_sym.py`（原型符号表 re_symbols.pkl）、`re_disasm.py <start> <end>`（带字符串标注反汇编）
- so: extracted/lib/arm64-v8a/libpayback3.so（stripped，靠 assert 的 __PRETTY_FUNCTION__ 定位函数）

## 加载架构（0x39bxxx 主加载函数 = 载具资产加载链）
1. `LoadAdditional("Data/Additional/VehicleTriData.dat", out)` @0x2e57a4 → parser sub_18279c（计数前缀文件通用）
2. `LoadReducedLods("ReducedLodData.dat")` @0x2e5b40 → GCL1 parser sub_2333cc
3. `LoadAdditional("VehicleEmissiveVertData.dat", out)`
4. thunk @0x2e587c → `_LoadCodedVerts("VehicleVertData.dat", data, size, flag=0, out)` @0x2e5888 → **GCV1 decoder sub_2307f4**（flag≠0 → sub_2313c4 = GCS1）
- `LoadRecords` @0x2e5c40 → GCR1 parser sub_231f98（字段表 TGCField，调用方 0x39c524）
- `LoadVehicleMorphs` → GCM1 parser sub_232650
- OBJ_LoadStructures @0x34a8c4（结构文件，TObjRecordHeader 断言 @0x33cce4）

## GC* 通用头
magic(4) | version(4) | u32 A | u32 B | ...
- GCR1 v1: A=解码总大小(3011583), B=numFields(3), @0x10 起 (tag,len)×3，字段数据在0x10+8n 后连续；sub_231f98 校验 tag==TGCField.u16_B, tag+u16_A<=arg

## GCV1（VehicleVertData/EnvVertData）容器 —— 已完全确认
```
[0x00] 'GCV1'  [0x04] ver=3
[0x08] u32 A=3,772,281（总量参数，解码校验上界 x5）
[0x0c] u32 numElements=3,257（=输出元素数，×24B=78,168）
[0x10] u32 numRecords=33
[0x14] u8 flags（bit0/1/2 = 3 个属性开关）
[0x18] u32 numTable=20
[0x1c] u32[40] = 20×(even, odd) 对；**odd = 段压缩大小**（odd 总和 + 0xbc + 33*84 = 文件大小 8,897,176 精确匹配 ✓）；even 语义未明（[12][14][16]=A 值，[26][27]=0）
[0xbc] 33 × 84B 记录（21×u32，rec0 全零）
       记录字段：f0=累计顶点偏移(0,362,798,1405...) f1..f6,f10..f13=各流累计字节偏移 f7,f8,f9=三流等长累计 f14=0 f15..19=LOD链计数(递减) f20=0
[0xbc+33*84=2960] 20 段连续排列（大小=odd）
```
- 熵跳变点 3072 ≈ 0xbc+33*84=2960 ✓

## GCV1 元素 varint 解码（sub_2307f4 主循环 @0x230c38）
- varint: 最多5字节, 每字节7bit（byte0 bits0-6, byte1 bits7-13... byte4 只用低4位→bits28-31）, bit7=续读, 第5字节<0 → 溢出=0
- zigzag: `sbfx bit0; eor (v>>1)` = 标准 zigzag
- 每元素 24B（stride 0x18，add x10,#0x18）:
  ```
  +0x00 u32 链A累加（zz(v1) 累加 w13）
  +0x04 u32 裸varint v2（w14）
  +0x08 u32 链B累加（zz(v3) 累加 w17）
  +0x0c u32 裸varint v4
  +0x10 u32 裸varint×3（w2*3）
  +0x14 u8  裸varint 低字节（strb）
  ```
- 循环尾: w13 += w14(v2); w17 += w0(v4); i++; 上限 x8；校验 v2+w13 <= A(3772281)
- 元素缓冲 = sub_2366f4(ctx,3257) → malloc(3n×8=24n) ✓
- 输出后 sub_236790(buf, 3257, ...) 再 malloc(A<<5 = 3772281×32!!) @0x23110c —— A×32 = 最终顶点缓冲？3772281×32=120MB?? 可疑，待查

## 记录（33×84B）解读假设
- f0 累计顶点偏移：362,798,1405... 末值+末差 应=3257
- f15..f19 递减 = LOD 链索引计数

## 下一步
1. [ ] 实验：对 [2960:] 段区跑6块varint解码（含/不含循环尾累加两版），看元素数/值域
2. [ ] 确认 even 表项语义 & 段独立解码（20段=并行分块？每段累加器清零？）
3. [ ] 记录 f0..f20 字段映射 + 属性流（pos/norm/uv 格式 TGeoFormat._Unpack @0x247ed8）
4. [ ] VehicleTriData 解码（sub_18279c）
5. [ ] ObjStructureVehicle（对象→chunk 引用，109对象）
6. [ ] 导出 glTF

## 文件事实
- VehicleVertData.dat 8,897,176B GCV1v3: A=3772281 B=3257 rec=33 flags=1 ntab=20
- EnvVertData.dat GCV1v3: A=4914667 B=30872 rec=33 flags=3
- ObjSkinnedVertData GCS1v3: A=292834 B=360 rec=9 flags=2
- VehicleTriData 768,088B 计数前缀 6
- ObjStructureVehicle 13,101B 计数109
- ReducedLodData GCL1v1 A=61 B=6
- VehicleMorphData GCM1v2 A=2261804 B=299

---

# 2026-12-24 破解进展（第13轮后）

## ★段格式全破：LZMA
- 每段 = 13B 头 + LZMA 流：`[0]=lc/lp/pb props | [1:5]=u32 dictSize(=0x1000000) | [5:13]=u64 uncompSize(==表 even 项) | [13:]=LZMA raw`
- Python liblzma 硬限 lc+lp<=4 不适配 → 用 7zip LzmaDec.c（CommitteeOfZero/lzma-sdk）编译 `lzma_sdk/gcv1dec`
- **19/19 段解压成功** → `gcv1_out/seg{0..19}.bin`（seg13 空）
- VehicleTriData 同款：768,088B → **3,980,227B**（`gcv1dec` 0x00 → /tmp/tri_out.bin），0xE0 标记 441/100KB 吻合

## ★phase1 varint 破解（6514 varint → 3257 元素）
- 源 = seg19 解压缓冲 [0, 26181)，上限 = GCV1 头[0x0c]=3257
- 每元素 6 块：v0=accA(单增 0→3,852,011) v1 v2(accB 非单增) v3 v4 v5(u8)
- zigzag u32=(v>>1)^-(v&1)；v4=3×(某 raw)；accA/v2 = run 起始（store 后才累加）
- Python 复刻 26,181 字节全消费、恰 3257 元素 ✅ → /tmp/seg19_elems.npy

## ★记录表 33×84B 解读（代码实证）
- f0=元素段起点（[0,362,798,...] 末记录哨兵=3257）
- f1..f20=20 条属性流的累计字节偏移（相邻对=[start,end)；f20 恒0 为哨兵）
- f14 恒0；f15..f19 = LOD 链计数（362,271,256,243,13）
- 解码链：worker 0x238944 → sub_236e54(元素i) → 每元素 bl 0x2389ec（解 run）→ 写 A×32 缓冲；sub_4236f0(out, 3×v5, {2,4}, tri+accB, v4) 校验 0xE0 表头

## ★入参（loader 0x39bdd0-0x39c030）
- x2=x3=**VehicleTriData 解码缓冲**（`ldr x1,[x19]`，x19=*0x5cf238）；x5=*(0x5ce1c0)=0x1827f8=wrapper 地址（GOT 直接调用，无 PLT）
- sub_18279c = 同款 13B+LZMA wrapper（GCV1/Additional 路径共用）；返回 1 = 解码 OK（sub_2362d4 `cbnz w0` 清零路径）
- 出口 x0 = A×32 = **120,712,992B** 顶点缓冲

## ★模拟器（emu_gcv1.py + run_emu.py）
- LZMA wrapper 不模拟：code hook @0x18279c → 直接 memcpy 预解码段；sincosf→D0 写 [x1],[x2]；pthread→cave 内联调度（33 worker 同线程）；未处理 PLT 静默计数
- cave=0x61000000（x19+栈存 LR v3）；HEAP 0x20000000/768MB、TRI 0x79000000/64MB、TLS 0x75000000（__thread_local_data→TLS 页修 TPIDR 崩）
- 已跑通：phase1 全过（wrap=19、varint=6514、sub_236b1c=2、mallocA32=2）→ phase2 元素解码中；已知崩溃点：pc=0x23e7b8（TPIDR 曾被 clobber）、accB max 4,058,059 > tri 3,980,227（尾部零区 0xE0 校验失败 → err_p2，流程继续=疑似跳过）
- 速度瓶颈：~1-3 MIPS（1314 PLT 钩 + NEON 解码），全程估 1-3h；进度 /tmp/emu_progress.log

## 下一步（更新）
1. [ ] 长跑至 SENTINEL → 存 /tmp/verts_A_x32.bin（A×32）
2. [ ] 解读 A×32 布局（32B/顶点：pos?norm?uv?）+ 与 seg 流对应
3. [ ] glTF 导出（顶点+三角索引 —— 索引在 tri 缓冲 sub_4236f0 输出？）
4. [ ] VehicleMorph/ReducedLod（GCM1/GCL1 同法）
5. [ ] ObjStructureVehicle 对象→chunk 映射 → 单车网格提取 → glTF 验证

---

# 2026-12-24 第14轮：三角索引破解 + GLTF 导出成功（B路线第一步完成）

## ★sub_4236f0 = 三角索引解码器（挂钩捕获）
- 入参：x0=out 缓冲、**x1=索引个数(cnt, u32 计数)**、w2=4(u32/元素)、**x3=TRIBUF+accB(tri 偏移)**、**x4=压缩字节数(len)**；返回点 0x237288
- 输出 = **u32 局部三角索引**（(0,1,2),(0,2,3) 条带式），每元素 1 次调用（3257 次；进度计数 6514 = 每次 2 个 hook 位点）
- `/tmp/f0_idx.pkl` = 3257×(src,cnt,len,bytes)，共 45,397,464B

## ★真值元素缓冲（不再依赖 Python 复刻）
- hook 0x236770（memset 目的）n==3257 → `/tmp/elems_real.bin` 78,168B = 3257×24B
- 字段：**col0=accA(run起点, 单调 0→3,772,139)、col1=run长(v2, accA[i+1]=accA[i]+col1[i])、col2=tri偏移、col3=压缩长(==捕获len 3257/3257)、col4=索引数(==捕获cnt 3257/3257)、col5=v5(0..12)**
- 尾元素 accA+run = **3,772,281 = A 恰好** ✓；(cnt+len+src) 三重对齐 **3257/3257**
- **教训：seg19_elems.npy 是 Python 复刻，col0 漂移 +79,872、col2/3/4 有错（834 位不符）→ 弃用**，一切以 emu 真值为准

## ★A×32 顶点布局（32B/顶点，实测）
```
0-1   s16 posX   2-3 s16 posY  4-5 s16 posZ   (单位≈mm, /1000=米)
6-7   u16 clusterId(0..43)      8-13 s16×3 normal(snorm16)
14    u8 material(0..255)  15  u8 flag(0/1)
16-17 u16 sectionIdx(3..9855)   18-19 恒0
20-23 u16×2 UV(unorm16)   24-27 权重对(早段a+b=1024)   28-31 未定
```

## ★导出成果
- **`vehicle_pool.glb` 166,111,484B**：全池 3,772,281 顶点 / 3,783,122 三角 / POSITION+NORMAL+TEXCOORD_0+u32 索引；GLB 结构回读验证 ✓、索引 0 违例 ✓、边长中位 0.064m ✓（4.6%>2m = 机翼/大件合理）
- **`vehicle_demo.glb` 13,279,276B**：record0-2 切片 354,728 顶点 / 321,162 三角
- 导出器 `export_gltf.py`；渲染脚本内联（/tmp/run_pos.png、tri_view.png 目检通过）
- 头 A 打丁：emu 内 patch SRC[8]=3,852,224 扩缓冲（防 npy 版 accA 溢出——真值其实不溢出，但扩展无害）

## 性能与坑（延续）
- **1314 个独立 PLT 钩 → 单区间钩（min~max plt_map）= 20× 提速**（1.57→32 MIPS），全程 457-580s
- hook 点对齐：entry/ret 成对抓实参；0x23677c 时 x19 已不可靠 → 用 memset(0x236770) 的 x0

## 下一步
1. [ ] 单车切分：ObjStructureVehicle(109对象) → 记录/元素子集 → 单车 GLB
2. [ ] 字段28-31、UV2(24-27) 语义；材质/贴图(bf_sdk archive.zip)关联
3. [ ] GCM1 morph / GCL1 LOD / GCS1 skinned 同管线复用
4. [ ] 换模型路线：保留注册表+物理，替换网格数据段

---

# 2026-12-24 第15轮：单车切分完成（32 record = 32 辆车）

## ★记录表语义定案
- 33 行 = **32 段 + row32 哨兵**（f0[32]=3257, f7[32]=A）
- **f7=f8=f9 = 每段累计顶点偏移**（f7[r] == 元素段 accA 起点，32/32 校验 ✓）
- f0 = 累计元素偏移；其余列 = 各属性流累计字节偏移（相邻差 = 段范围）
- **每 record = 一辆车/部件组**（渲染四连确认：record22=轿车、record12=赛车、record9=卡车/底盘、record3=车+架）

## ★新解压文件（同款 13B+LZMA，gcv1dec 直接可用）
- `ObjGeoData.dat` → 1,962,000B = **109 对象 × 18,000B**（109 质因子实锤；稀疏 4.1% 非零）
- `ObjMeshEnvParts.dat` → 1,523,600B
- `ObjStructureVehicleRotatingParts.dat` → 121,776B
- `ObjStructureVehicle.dat` → 97,256B（OREC 魔数+ver4 头；**97,256/109 不整除 → 非定长**；注意 u32[0]=109 是 LZMA props 0x6d 被误读成 count）
- 断言线索：`TObjRecordHeader + recordBytes + TMeshLine×numLines + TMorphLo…`、`numVehicle <= MAX_VEHICLES`

## ★单车切片工具
- **`slice_vehicle.py <record> [out.glb]`**（前置三件套 /tmp/verts_A_x32.bin、elems_real.bin、f0_idx.pkl）
- 已产出：**`vehicle_record22.glb` 4.9MB（轿车 104,296v/43,693t，bbox 4.8×4.8×5.8m）**、`vehicle_record12.glb` 5.4MB（赛车）
- 索引换算：`全局 = 局部idx + elems[i,0]`，record 内 = 全局 - v0；断言 loc∈[0, v1-v0)
- 三角数=索引数/3；render 里曾把索引数误标为 tris（131,080 实为索引数）

## 顶点池布局复核（32B）
- 已用字段：pos s16@0-5(/1000=m)、nrm snorm16@8-13、uv unorm16@20-23、mat u8@14、flag u8@15、section u16@16-17
- 单 record 内三角仅引用段内部分顶点（104K 顶点 vs 43K 三角）→ 池含 morph/备份顶点，正常

## 下一步
1. [ ] record → 车名映射（ObjGeoData 109×18000 解析 or DEX/配置车名表）→ 挑名车出 GLB
2. [ ] 材质/贴图（bf_sdk archive.zip）挂到 sectionIdx@16-17
3. [ ] 24-27 权重对、28-31 字段语义
4. [ ] GCM1/GCL1/GCS1 同管线

## 第16轮：流内编码破解（进行中）

### 已定案
- **段↔流映射**：段表 40×u32@0x1c（even=解压长/odd=压缩长）；f 列 c(1..20)↔seg(c-1)，末值==even 19/19；f14=seg13=0 空；f20=0、seg19=26,181=phase1 元素表。
- **reader 结构（x25）**：+0x00..0x98 = 20 槽**当前读指针**（槽 k = seg k，+0x000 逐元素前进）；+0xa0..0x138 = 20 槽 **end 指针**；+0x90 = 元素头 LEB cursor（=seg18 槽）；+0x140/0x148 = bit 状态字节；+0x40/0xe0（另一 reader x0）= 位流 cursor/end。
- **每元素消费字节**（trace 相邻 enter 差分）：e0=376 顶点，s0=423、s1=1152、s2=192、s3=s5=1504、s6=s7=s8=376、s18=4；**s18=4B/元素头（3-4 个 LEB：w10≤15、LEB2≤1、w10≤3 才继续）**。
- **直映射流（100%）**：seg5=u32@28 RGBA、seg6=u8@16 sectionIdx.lo、seg8=u8@17 sectionIdx.hi；seg7={0,1,3} 独立通道。
- **写入 PC→字段**：0x23a5ec/f4/f8/fc=4×strh（z,x,y,clusterId）、0x23ed64=str w8<<30@8（nrm 高位标志）、0x23ed10=@16、0x23eda8=@17、0x23edac=strh 0@18-19、0x23a954=@20 uv.u、0x23a984=@22 uv.v、0x23ecd0=@28 RGBA、0x239678-690=查表复制 8B（引用顶点）。
- **核心解码器 sub_23e14c(reader, attr, ?, base)**：w1=属性 slot、`tst (1<<w1), #0x81a`（0x81a=bits{1,3,4,11}）→ 字节路径（读 u16 LE、0xffff 特例转 LEB）否则 LEB 路径；**zigzag 解码 sbfx/eor；返回 = zz + w3(base)**。
- **pos/uv 读取**：每分量一次 bl sub_23e14c；**slot1=seg1=pos、slot3=seg3=uv**；e0 s1=1152B=192 顶点×3 分量×2B（192 独立解析 + 172 查表复制 + 12 其他，0x23a5ec 写 192 次 ✓）；s0=9bit/v（423×8/376=9 精确）。
- **base 规则（未完）**：w3y=v0.s[1] 序列 `0,-89,0,277,109,-81,-284,-108,...`；x/z base≈前顶点（delta 累加）、**y/uv base 来自表查+clamp（0x239988 ldr d0,[ctx+0x108+idx*16] → smax/smin → q1 → [sp+0x160]）**；277/-81/-284 不在 A.y = 中间态；idx 来自 [sp+0x40]（初始 -1）。
- **clusterId（seg2）**：slot2 LEB zigzag delta 累加（0x23a50c-0x23a5fc），e0 cl=0。

### 工具
- `trace_emu.py`：hook 0x2389ec 入/0x239088 出，dump reader 指针 → /tmp/flow_trace.pkl。
- `trace_read.py`：19 流 MEM_READ → /tmp/read_seq.pkl（全顺序 1B 步进）。
- `trace_write.py`：A池 0x24a526b0 MEM_WRITE → /tmp/write_seq.pkl（PC→字段）。
- `trace_w3.py`：hook 0x23e334 dump (slot,zz,base,result) → /tmp/w3_rows.pkl。
- `trace_base.py`：hook 0x23a488 dump w3y → /tmp/w3y.pkl。

### 下一步
1. 追 [sp+0x160] q1 更新链（0x2399c8 前的 q1 赋值）→ base 状态机完整化。
2. seg0（9bit）、s7/s9..s17 各流编码确认。
3. **编码器最小可行路径**：只改直写流（seg5 颜色/seg6+8 section）→ 颜色 mod 不需完整 pos 编码器。
4. roundtrip 自校验、record→车名映射、ObjGeoData 字段语义。

## 第16轮（续）：A 路线编码器完成 ✅

### 文件布局（定案）
- `0x00` 头：`GCV1` + ver=3 + A=3772281 + 元素=3257 + 记录=33 + ?=1 + 段数=20
- `0x1c` 段表 40×u32（20×{uncomp, comp}）
- `0xbc` 记录表 33×84（f7=顶点累计偏移，record r 顶点范围=[f7(r),f7(r+1))，rec32 哨兵 f7=A）
- `0xb90` 段数据顺序排，每段=13B LZMA 头{props,dict=16MB,usize}+数据；19/19 usize==uncomp，end==filesize 精确

### 编码器 `mod_encode.py`（直写流）
- seg5=RGBA@28、seg6=u8@16、seg8=u8@17：改解压数据 → Python lzma FORMAT_ALONE（lc3/lp0/pb2/dict16MB，标准 props 0x5d，游戏解码器兼容）→ 重建 .dat（只更新段表 comp）
- 解压尺寸不变 → 记录表零改动；`--recolor REC R G B [A]` / `--section REC LO HI` / `--all-color` / `--identity`
- 自校验：切新段 → gcv1dec → 逐字节比对

### 端到端验证 `test_roundtrip.py`（运行时间戳以沙箱时钟为准）
- record22（轿车 104,296v）改红 (255,30,30,255) → emu 全解析 336s → A 池 0x24a526b0
- **rec22 104,296/104,296 行变红；其余 3,667,985 行与原始 verts_A_x32.bin 逐字节一致；pos 未动**
- 交付物：`VehicleVertData_mod_red.dat`（8,919,906B）
- 残余风险（未在真机验证）：emu 走 wrapper 预解码钩，未经过游戏原生 LZMA 解码路径；新流 props=0x5d（lc3/lp0/pb2，标准参数）且 gcv1dec（7zip SDK 同族）可解；真机接受性未证；装包需用户本机 apksigner 重签 + 实测

### 下一步（排队）
1. B 路线 pos 编码器（base 状态机：去重 sub_23e530 + 表查 clamp）— 大工程
2. record→车名映射、ObjGeoData 字段语义
