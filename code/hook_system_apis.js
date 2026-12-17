/*
 * hook_system_apis.js
 * ---------------------------------------------------------------------------
 * System-interface tracing + return-value override for the Superstar Xuexitong
 * (学习通) Android app — LOCAL LAB USE ONLY (rooted test device).
 *
 * Goal (Module 2 of the analysis report):
 *   1. Observe every call the app makes into Android system managers
 *      (LocationManager, TelephonyManager, Settings, ActivityManager,
 *      PowerManager, WifiManager, UsageStatsManager, SensorManager ...).
 *   2. Print arguments, return values and Java call stacks for each call.
 *   3. Optionally FORGE return values so we can test whether the app accepts
 *      our custom data and whether it uploads it to the backend.
 *
 * Override channel (Option A driver sets these via rpc):
 *   rpc.exports.setoverrides({ location: {lat: 31.2304, lon: 121.4737},
 *                              android_id: 'deadbeefdeadbeef',
 *                              device: {imei:'...', imsi:'...'},
 *                              screen: {interactive: false},
 *                              hide_other_processes: true,
 *                              time_offset_ms: 0,
 *                              disable_pinning: true })
 *   rpc.exports.ping() -> 'ready'
 *
 * Every hook is installed defensively (try/catch): a class/method that does
 * not exist in this APK version is reported in the `failed` list instead of
 * crashing the script.
 * ---------------------------------------------------------------------------
 */
'use strict';

// ------------------------------------------------------------------ config --
const OVERRIDES = {
  location: null,            // {lat, lon, provider}  -> fake Location
  android_id: null,          // string                -> Settings.Secure.ANDROID_ID
  device: {},                // {imei, imsi, imei2, meid, sim_serial, line1, serial}
  screen: null,              // {interactive: bool}   -> PowerManager.isInteractive
  hide_other_processes: false, // true -> filter getRunningAppProcesses to own pid
  usage_stats_empty: false,   // true -> queryUsageStats returns empty list
  wifi: null,                // {ssid, bssid, mac}
  time_offset_ms: 0,         // added to currentTimeMillis / elapsedRealtime
  disable_pinning: false,    // no-op okhttp3.CertificatePinner.check
  observe_only: false,       // true -> log everything, never mutate
};

// Logging budget so a chatty app cannot flood the host.
const MAX_LOGS_PER_HOOK = 60;
const logCounts = {};
function allowLog(key) {
  logCounts[key] = (logCounts[key] || 0) + 1;
  return logCounts[key] <= MAX_LOGS_PER_HOOK;
}

const installed = [];
const failed = [];

function emit(rec) { send(rec); }

/** Capture a Java call stack (trimmed) for "who called this API?" questions. */
function dumpStack(maxFrames) {
  const out = [];
  try {
    const Exception = Java.use('java.lang.Exception');
    const frames = Exception.$new().getStackTrace();
    for (let i = 0; i < frames.length && out.length < maxFrames; i++) {
      const line = frames[i].toString();
      if (line.indexOf('java.lang.Exception') === 0) continue;
      if (line.indexOf('com.android.internal.os') === 0) continue;
      out.push(line);
    }
  } catch (e) {
    out.push('<stack unavailable: ' + e + '>');
  }
  return out;
}

function hex(buf) {
  try {
    const B = Java.use('java.lang.StringBuilder');
    const H = Java.use('java.lang.Character');
    const bytes = Java.array('byte', buf);
    const sb = B.$new();
    for (let i = 0; i < bytes.length && i < 64; i++) {
      const v = bytes[i] & 0xff;
      sb.append(('0' + v.toString(16)).slice(-2));
    }
    if (bytes.length > 64) sb.append('...(len=' + bytes.length + ')');
    return sb.toString();
  } catch (e) { return '<hex err>'; }
}

/** Try to use a class; return null if absent (SDK/version differences). */
function tryUse(name) {
  try { return Java.use(name); } catch (e) { return null; }
}

/**
 * Generic "hook every overload of cls.method" helper.
 * handler(ctx) may return a value -> replaces the original return value.
 * ctx = { self, args:[...], ret, name, overloads }
 */
function hookAll(className, methodName, handler, tag) {
  const cls = tryUse(className);
  if (!cls) { failed.push(className + ' (class missing)'); return; }
  const target = cls[methodName];
  if (!target || !target.overloads) { failed.push(className + '.' + methodName); return; }
  target.overloads.forEach((ov) => {
    ov.implementation = function () {
      const args = Array.prototype.slice.call(arguments);
      const ret = ov.apply(this, args);
      try {
        const replacement = handler({
          self: this, args: args, ret: ret,
          className: className, methodName: methodName,
        });
        if (replacement !== undefined && !OVERRIDES.observe_only) {
          emit({ type: 'override', hook: tag || (className + '.' + methodName), value: String(replacement) });
          return replacement;
        }
      } catch (e) {
        emit({ type: 'hook_error', hook: tag || (className + '.' + methodName), error: String(e) });
      }
      return ret;
    };
  });
  installed.push(className + '.' + methodName + ' [' + target.overloads.length + ' overloads]');
}

// ============================================================ install hooks ==
Java.perform(function () {

  // ---- 1. LocationManager -------------------------------------------------
  // AIDL end-point: android.location.ILocationManager @ servicemanager "location".
  hookAll('android.location.LocationManager', 'getLastKnownLocation', function (c) {
    const info = {
      type: 'call', api: 'LocationManager.getLastKnownLocation',
      args: c.args.map(String), ret: c.ret ? ('Location(' + c.ret.getLatitude() + ',' + c.ret.getLongitude() + ')') : 'null',
      stack: dumpStack(6),
    };
    emit(info);
    if (OVERRIDES.location) {
      const Location = Java.use('android.location.Location');
      const fake = Location.$new(OVERRIDES.location.provider || 'gps');
      fake.setLatitude(OVERRIDES.location.lat);
      fake.setLongitude(OVERRIDES.location.lon);
      fake.setTime(Date.now());
      return fake;
    }
    return undefined;
  }, 'location');

  // Log location update registrations (shows *how often* the app polls GPS).
  hookAll('android.location.LocationManager', 'requestLocationUpdates', function (c) {
    if (allowLog('requestLocationUpdates')) {
      emit({ type: 'call', api: 'LocationManager.requestLocationUpdates',
             args: c.args.map(String), stack: dumpStack(5) });
    }
    return undefined;
  }, 'location');

  // ---- 2. Settings.Secure (android_id) ------------------------------------
  // Path: Settings.Secure.getString -> ContentResolver -> "settings" provider
  //       (binder transaction to the settings ContentService/Provider).
  hookAll('android.provider.Settings$Secure', 'getString', function (c) {
    const name = c.args.length > 1 ? String(c.args[1]) : '';
    if (name === 'android_id' || name === 'adb_enabled' || name.includes('bluetooth_address')) {
      emit({ type: 'call', api: 'Settings.Secure.getString', arg: name, ret: String(c.ret),
             stack: dumpStack(6) });
      if (name === 'android_id' && OVERRIDES.android_id && !OVERRIDES.observe_only) {
        return OVERRIDES.android_id;
      }
    }
    return undefined;
  }, 'settings');

  // ---- 3. TelephonyManager (device identifiers) ---------------------------
  // AIDL: com.android.internal.telephony.ITelephony @ "phone";
  //       IPhoneSubInfo @ "iphonesubinfo".
  const tele = OVERRIDES.device || {};
  const teleMethods = {
    getDeviceId: tele.imei || null,
    getImei: tele.imei || null,
    getImei2: tele.imei2 || null,
    getMeid: tele.meid || null,
    getSubscriberId: tele.imsi || null,          // IMSI
    getSimSerialNumber: tele.sim_serial || null, // ICCID
    getLine1Number: tele.line1 || null,
    getDeviceSoftwareVersion: tele.sw || null,
  };
  Object.keys(teleMethods).forEach((m) => {
    if (!teleMethods[m]) {
      // still observe
      hookAll('android.telephony.TelephonyManager', m, function (c) {
        if (allowLog('tele.' + m)) {
          emit({ type: 'call', api: 'TelephonyManager.' + m, ret: String(c.ret), stack: dumpStack(5) });
        }
        return undefined;
      }, 'telephony');
      return;
    }
    hookAll('android.telephony.TelephonyManager', m, function (c) {
      emit({ type: 'call', api: 'TelephonyManager.' + m, ret: String(c.ret), stack: dumpStack(6) });
      return teleMethods[m];
    }, 'telephony');
  });

  // Build.getSerial() (API 26+); Build.SERIAL static field read separately.
  if (tele.serial) {
    hookAll('android.os.Build', 'getSerial', function (c) {
      emit({ type: 'call', api: 'Build.getSerial', ret: String(c.ret), stack: dumpStack(5) });
      return tele.serial;
    }, 'build');
  }

  // ---- 4. Screen / power state -------------------------------------------
  // AIDL: android.os.IPowerManager @ "power".
  hookAll('android.os.PowerManager', 'isInteractive', function (c) {
    emit({ type: 'call', api: 'PowerManager.isInteractive', ret: String(c.ret), stack: dumpStack(5) });
    if (OVERRIDES.screen && typeof OVERRIDES.screen.interactive === 'boolean') {
      return OVERRIDES.screen.interactive;
    }
    return undefined;
  }, 'power');
  hookAll('android.os.PowerManager', 'isScreenOn', function (c) { // legacy alias
    if (OVERRIDES.screen && typeof OVERRIDES.screen.interactive === 'boolean') {
      return OVERRIDES.screen.interactive;
    }
    return undefined;
  }, 'power');

  // ---- 5. Foreground / running apps ---------------------------------------
  // AIDL: android.app.IActivityManager @ "activity".
  hookAll('android.app.ActivityManager', 'getRunningAppProcesses', function (c) {
    const list = c.ret; // java.util.List<RunningAppProcessInfo>
    let summary = [];
    try {
      const it = list.iterator();
      while (it.hasNext()) {
        const p = it.next();
        summary.push(p.processName.value + '(' + p.pid.value + ')');
      }
    } catch (e) { summary = ['<list read err>']; }
    emit({ type: 'call', api: 'ActivityManager.getRunningAppProcesses',
           ret: summary, stack: dumpStack(6) });
    if (OVERRIDES.hide_other_processes && !OVERRIDES.observe_only) {
      try {
        const Process = Java.use('android.os.Process');
        const myPid = Process.myPid();
        list.removeIf ? list.removeIf(function (p) { return p.pid.value !== myPid; })
                      : list.clear(); // API < 24 fallback: return only empty/own
      } catch (e) { emit({ type: 'hook_error', api: 'hide_other_processes', error: String(e) }); }
      return list;
    }
    return undefined;
  }, 'activity');

  // UsageStats (screen/app history) — AIDL: IUsageStatsManager @ "usagestats".
  // PackageUsageStats requires PACKAGE_USAGE_STATS (grant via adb below).
  hookAll('android.app.usage.UsageStatsManager', 'queryUsageStats', function (c) {
    emit({ type: 'call', api: 'UsageStatsManager.queryUsageStats',
           args: c.args.map(String), stack: dumpStack(6) });
    if (OVERRIDES.usage_stats_empty && !OVERRIDES.observe_only) {
      const ArrayList = Java.use('java.util.ArrayList');
      return ArrayList.$new();
    }
    return undefined;
  }, 'usagestats');

  // ---- 6. Wi-Fi / network -------------------------------------------------
  // AIDL: android.net.wifi.IWifiManager @ "wifi";
  //       android.net.IConnectivityManager @ "connectivity".
  const wifi = OVERRIDES.wifi || {};
  hookAll('android.net.wifi.WifiInfo', 'getSSID', function (c) {
    emit({ type: 'call', api: 'WifiInfo.getSSID', ret: String(c.ret) });
    if (wifi.ssid) return '"' + wifi.ssid + '"';
    return undefined;
  }, 'wifi');
  hookAll('android.net.wifi.WifiInfo', 'getBSSID', function (c) {
    if (wifi.bssid) return wifi.bssid;
    return undefined;
  }, 'wifi');
  hookAll('android.net.wifi.WifiInfo', 'getMacAddress', function (c) {
    emit({ type: 'call', api: 'WifiInfo.getMacAddress', ret: String(c.ret), stack: dumpStack(5) });
    if (wifi.mac) return wifi.mac;
    return undefined;
  }, 'wifi');

  // ---- 7. Sensors ---------------------------------------------------------
  // AIDL: android.gui.ISensorServer @ "sensorservice" (register/unregister).
  hookAll('android.hardware.SensorManager', 'getDefaultSensor', function (c) {
    if (allowLog('sensor')) {
      emit({ type: 'call', api: 'SensorManager.getDefaultSensor',
             args: c.args.map(String), stack: dumpStack(5) });
    }
    return undefined;
  }, 'sensor');
  hookAll('android.hardware.SensorManager', 'registerListener', function (c) {
    if (allowLog('sensor')) {
      emit({ type: 'call', api: 'SensorManager.registerListener', args: c.args.map(String) });
    }
    return undefined;
  }, 'sensor');

  // ---- 8. Package visibility ---------------------------------------------
  // AIDL: android.content.pm.IPackageManager @ "package".
  hookAll('android.app.ApplicationPackageManager', 'getInstalledPackages', function (c) {
    const n = c.ret ? c.ret.size() : -1;
    emit({ type: 'call', api: 'PackageManager.getInstalledPackages',
           args: c.args.map(String), ret_count: n, stack: dumpStack(6) });
    return undefined;
  }, 'package');

  // ---- 9. Clock (timestamp-forging experiments) ---------------------------
  // Local read, NO IPC: java.lang.System.currentTimeMillis() -> vDSO clock.
  // Shifting it locally tests whether the server validates reported timestamps.
  const System = Java.use('java.lang.System');
  const offset = function () { return OVERRIDES.time_offset_ms | 0; };
  try {
    System.currentTimeMillis.implementation = function () {
      const v = this.currentTimeMillis();
      if (allowLog('clock')) {
        emit({ type: 'call', api: 'System.currentTimeMillis', ret: v,
               modified: v + offset(), stack: dumpStack(4) });
      }
      return v + offset();
    };
    installed.push('java.lang.System.currentTimeMillis (offset)');
  } catch (e) { failed.push('System.currentTimeMillis: ' + e); }

  // ---- 10. Upload pipeline visibility (OkHttp / Retrofit) -----------------
  // Whatever the app eventually sends must pass through okhttp3.Request.
  const ReqBuilder = tryUse('okhttp3.Request$Builder');
  if (ReqBuilder) {
    try {
      ReqBuilder.build.implementation = function () {
        const req = this.build();
        try {
          emit({ type: 'net', method: req.method(), url: req.url().toString(),
                 headers: req.headers().toString().slice(0, 1500) });
        } catch (e) { emit({ type: 'net', error: String(e) }); }
        return req;
      };
      installed.push('okhttp3.Request$Builder.build (upload visibility)');
    } catch (e) { failed.push('okhttp3.Request$Builder.build: ' + e); }
  } else {
    failed.push('okhttp3.Request$Builder (OkHttp not present or shaded)');
  }

  // Certificate pinning — disable ONLY in the local lab to allow MITM capture.
  const Pin = tryUse('okhttp3.CertificatePinner');
  if (Pin) {
    try {
      Pin.check.overloads.forEach((ov) => {
        ov.implementation = function () {
          if (OVERRIDES.disable_pinning && !OVERRIDES.observe_only) return;
          return ov.apply(this, arguments);
        };
      });
      installed.push('okhttp3.CertificatePinner.check');
    } catch (e) { failed.push('CertificatePinner: ' + e); }
  }

  // ---- 11. Crypto visibility (AES/RSA/HMAC for upload packaging) ----------
  const Cipher = tryUse('javax.crypto.Cipher');
  if (Cipher) {
    try {
      Cipher.doFinal.overloads.forEach((ov) => {
        ov.implementation = function () {
          const ret = ov.apply(this, arguments);
          if (allowLog('cipher')) {
            const algo = 'unknown';
            let a = '';
            try { a = String(this.getAlgorithm()); } catch (e) {}
            emit({ type: 'crypto', api: 'Cipher.doFinal', algorithm: a,
                   in: (arguments.length && arguments[0] && arguments[0].length !== undefined)
                        ? hex(arguments[0]) : '<non-byte[]>',
                   out: (ret && ret.length !== undefined) ? hex(ret) : '<non-byte[]>' });
          }
          return ret;
        };
      });
      installed.push('javax.crypto.Cipher.doFinal');
    } catch (e) { failed.push('Cipher.doFinal: ' + e); }
  }
  // Capture symmetric keys at construction time (AES key for upload payload).
  const SKS = tryUse('javax.crypto.spec.SecretKeySpec');
  if (SKS) {
    try {
      SKS.$init.overloads.forEach((ov) => {
        ov.implementation = function () {
          if (allowLog('key')) {
            emit({ type: 'crypto', api: 'SecretKeySpec.<init>',
                   key: (arguments[0] && arguments[0].length) ? hex(arguments[0]) : '?',
                   algo: arguments.length > 1 ? String(arguments[arguments.length - 1]) : '?' });
          }
          return ov.apply(this, arguments);
        };
      });
      installed.push('javax.crypto.spec.SecretKeySpec.<init>');
    } catch (e) { failed.push('SecretKeySpec: ' + e); }
  }
  // HMAC signatures: javax.crypto.Mac.doFinal
  const Mac = tryUse('javax.crypto.Mac');
  if (Mac) {
    try {
      Mac.doFinal.overloads.forEach((ov) => {
        ov.implementation = function () {
          const ret = ov.apply(this, arguments);
          if (allowLog('mac')) {
            let algo = '?';
            try { algo = String(this.getAlgorithm()); } catch (e) {}
            emit({ type: 'crypto', api: 'Mac.doFinal', algorithm: algo,
                   in: (arguments.length && arguments[0] && arguments[0].length) ? hex(arguments[0]) : '?',
                   out: ret ? hex(ret) : '?' });
          }
          return ret;
        };
      });
      installed.push('javax.crypto.Mac.doFinal');
    } catch (e) { failed.push('Mac.doFinal: ' + e); }
  }

  // ---- announce readiness --------------------------------------------------
  emit({ type: 'ready', installed: installed, failed: failed,
         overrides: JSON.stringify(OVERRIDES) });
});

// ============================================================ rpc interface ==
rpc.exports = {
  ping: function () { return 'ready'; },
  getoverrides: function () { return JSON.stringify(OVERRIDES); },
  setoverrides: function (obj) {
    Object.keys(obj).forEach(function (k) { OVERRIDES[k] = obj[k]; });
    emit({ type: 'overrides_updated', overrides: JSON.stringify(OVERRIDES) });
    return JSON.stringify(OVERRIDES);
  },
};
