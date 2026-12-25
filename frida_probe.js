// Frida 17.x probe for the GCV1 VehicleVertData mod check.
// Usage: frida -U -n <process> -l hello.js

const FILTER = /VehicleVertData|Additional|\.dat$/;

function exportOf(modName, sym) {
  const m = Process.findModuleByName(modName);
  return m ? m.findExportByName(sym) : null;
}

// 1) Filesystem opens
for (const [name, argIdx] of [['open', 0], ['openat', 1], ['fopen', 0]]) {
  const p = exportOf('libc.so', name);
  if (!p) continue;
  Interceptor.attach(p, {
    onEnter(args) {
      const path = args[argIdx].readCString();
      if (path && FILTER.test(path)) console.log(`[open:${name}] ${path}`);
    }
  });
}

// 2) APK assets
const aopen = exportOf('libandroid.so', 'AAssetManager_open');
if (aopen) {
  Interceptor.attach(aopen, {
    onEnter(args) {
      const path = args[1].readCString();
      if (path && FILTER.test(path)) console.log(`[asset] ${path}`);
    }
  });
}

// 3) LZMA decoder in libpayback3.so (LzmaDec_DecodeReal_3 = 0x554cc0)
const LZMA_OFF = 0x554cc0;
let tries = 0;
const timer = setInterval(() => {
  tries++;
  const m = Process.findModuleByName('libpayback3.so');
  if (m) {
    console.log(`[mod] libpayback3.so base=${m.base} size=${m.size}`);
    Interceptor.attach(m.base.add(LZMA_OFF), {
      onEnter() { this.t = Date.now(); }
    });
    clearInterval(timer);
  } else if (tries > 60) {
    clearInterval(timer);
    console.log('[mod] libpayback3.so not loaded after 60s');
  }
}, 1000);

console.log('[probe] loaded');
