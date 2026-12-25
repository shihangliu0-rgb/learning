// Frida 17.x probe v2 for the GCV1 VehicleVertData mod check.
// Usage: frida -U -n <process> -l hello.js
// Prints: every open of an APK/asset/obb/.dat-like path (broad filter),
// and a running count of LzmaDec_DecodeReal_3 calls (summary every 2s).

const FILTER = /assets|\.apk|\.obb|Additional|Vehicle|\.dat|\.gcv|GCV/i;

function exportOf(modName, sym) {
  const m = Process.findModuleByName(modName);
  return m ? m.findExportByName(sym) : null;
}

function logPath(tag, path) {
  if (path && FILTER.test(path)) console.log(`[${tag}] ${path}`);
}

// 1) libc file opens
for (const [name, idx] of [['open', 0], ['openat', 1], ['fopen', 0]]) {
  const p = exportOf('libc.so', name);
  if (!p) continue;
  Interceptor.attach(p, {
    onEnter(args) { logPath(`open:${name}`, args[idx].readCString()); }
  });
}

// 2) AAssetManager (APK assets)
for (const sym of ['AAssetManager_open', 'AAssetManager_openDir']) {
  const p = exportOf('libandroid.so', sym);
  if (p) Interceptor.attach(p, {
    onEnter(args) { logPath(sym, args[1].readCString()); }
  });
}

// 3) LZMA decoder in libpayback3.so: count calls
const LZMA_OFF = 0x554cc0;
let lzmaCalls = 0;
let attached = false;
const timer = setInterval(() => {
  const m = Process.findModuleByName('libpayback3.so');
  if (m && !attached) {
    attached = true;
    console.log(`[mod] libpayback3.so base=${m.base}`);
    Interceptor.attach(m.base.add(LZMA_OFF), {
      onEnter() { lzmaCalls++; }
    });
  }
}, 500);
setInterval(() => {
  if (attached) console.log(`[lzma] calls so far: ${lzmaCalls}`);
}, 2000);

console.log('[probe v2] loaded; now open the car selection / vehicle screen');
