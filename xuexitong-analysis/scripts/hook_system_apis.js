/*
 * hook_system_apis.js — Module 2.1 full hook set for Xuexitong system interfaces
 *
 * Covers every interface listed in Module 3 of ../README.md:
 *   telephony, settings(ANDROID_ID), location, wifi, activity, power, battery,
 *   connectivity, package, sensors, clipboard, clock, bluetooth,
 *   hidden ServiceManager / IPackageManager, crypto (Cipher/Mac/Signature),
 *   OkHttp uploads, MQTT.
 *
 * Every hook: logs args + return + (optionally) caller stack via send().
 * Forging: set/clear forged return values at runtime over RPC.
 *
 * RPC (called from scripts/option_a_driver.py or frida REPL):
 *   rpc.exports.setforged("telephony.getDeviceId", "FAKE-IMEI-…")
 *   rpc.exports.setforged("location.lastKnown", "31.2304,121.4737")
 *   rpc.exports.clearforged("telephony.getDeviceId")
 *   rpc.exports.listforged()
 *
 * Load:  frida -U -f com.chaoxing.mobile -l hook_system_apis.js
 *    or: rea instrument-with-frida --script-file hook_system_apis.js
 */
'use strict';

var FORGED = {};          // key -> string value (interpreted per hook)
var PAUSED = false;       // global log switch

function log(tag, detail) {
    if (PAUSED) { return; }
    send({ type: 'call', tag: tag, detail: detail });
}

function callerStack() {
    // Java stack, frames only from the app / risk SDK / okhttp / retrofit
    var Log = Java.use('android.util.Log');
    var Thread = Java.use('java.lang.Thread');
    var full = Log.getStackTraceString(Thread.currentThread().getStackTrace());
    return full.split('\n').filter(function (l) {
        return /chaoxing|coralline|riskstub|okhttp|retrofit|baidu|umeng|agora|hyphenate/i.test(l);
    }).join('\n');
}

function show(v) {
    if (v === null || v === undefined) { return 'null'; }
    try { return String(v); } catch (e) { return '<unprintable>'; }
}

/*
 * Generic hooker.
 *  className  – Java class to hook
 *  methodName – method name (overloads all hooked)
 *  key        – forge key, e.g. 'telephony.getDeviceId' (null = log only)
 *  opts.stack – include caller stack (default false, noisy)
 *  opts.make  – function(forgedString) -> return value (default: string)
 *  opts.filter– optional arg predicate: only log when true (args)
 */
function hook(className, methodName, key, opts) {
    opts = opts || {};
    Java.perform(function () {
        try {
            var C = Java.use(className);
            C[methodName].overloads.forEach(function (ov) {
                ov.implementation = function () {
                    var args = Array.prototype.slice.call(arguments);
                    var ret = ov.apply(this, args);
                    var forged = (key !== null && FORGED[key] !== undefined);
                    var out = ret;
                    if (forged) {
                        out = opts.make ? opts.make(FORGED[key], args, this)
                                        : FORGED[key];
                        log(className + '#' + methodName + ' [FORGED]',
                            'key=' + key + ' value=' + FORGED[key] +
                            (opts.stack ? '\n' + callerStack() : ''));
                        return out;
                    }
                    if (!opts.filter || opts.filter(args)) {
                        log(className + '#' + methodName,
                            'args=' + JSON.stringify(args.map(show)) +
                            ' ret=' + show(ret) +
                            (opts.stack ? '\n' + callerStack() : ''));
                    }
                    return ret;
                };
            });
        } catch (e) {
            log('hook-error', className + '#' + methodName + ': ' + e);
        }
    });
}

Java.perform(function () {

    /* ---------- 1. Telephony (service: "phone" / "iphonesubinfo") ---------- */
    ['getDeviceId', 'getImei', 'getMeid', 'getSubscriberId',
     'getSimSerialNumber', 'getLine1Number', 'getNetworkOperator',
     'getNetworkOperatorName', 'getSimOperator', 'getDeviceSoftwareVersion'
    ].forEach(function (m) {
        hook('android.telephony.TelephonyManager', m,
             'telephony.' + m, { stack: (m === 'getDeviceId' || m === 'getSubscriberId') });
    });
    // cell info: log-only (forging CellLocation objects is possible but heavy)
    hook('android.telephony.TelephonyManager', 'getCellLocation', null, { stack: true });
    hook('android.telephony.TelephonyManager', 'getNeighboringCellInfo', null, { stack: true });

    /* ---------- 2. Settings.Secure.ANDROID_ID (service: "settings") ------- */
    (function () {
        var S = Java.use('android.provider.Settings$Secure');
        var orig = S.getString.overload(
            'android.content.ContentResolver', 'java.lang.String');
        orig.implementation = function (cr, name) {
            var ret = orig.call(S, cr, name);
            if (name === 'android_id' && FORGED['settings.androidId'] !== undefined) {
                log('Settings.Secure#getString [FORGED]',
                    'android_id=' + FORGED['settings.androidId'] + '\n' + callerStack());
                return FORGED['settings.androidId'];
            }
            log('Settings.Secure#getString',
                'name=' + name + ' ret=' + show(ret) +
                (name === 'android_id' ? '\n' + callerStack() : ''));
            return ret;
        };
    })();

    /* ---------- 3. Location (service: "location") ------------------------- */
    hook('android.location.LocationManager', 'getLastKnownLocation',
         'location.lastKnown', {
             stack: true,
             make: function (v) {
                 var p = v.split(',');
                 var Location = Java.use('android.location.Location');
                 var l = Location.$new('gps');
                 l.setLatitude(parseFloat(p[0]));
                 l.setLongitude(parseFloat(p[1]));
                 l.setAccuracy(5.0);
                 l.setTime(Java.use('java.lang.System').currentTimeMillis());
                 return l;
             }
         });
    hook('android.location.LocationManager', 'requestLocationUpdates', null, { stack: true });
    hook('android.location.LocationManager', 'requestSingleUpdate', null, { stack: true });
    hook('android.location.LocationManager', 'getGpsStatus', null, {});
    // Baidu LBS path (third-party SDK, native): log its Java entry points
    ['getLocation', 'onReceiveLocation'].forEach(function (m) {
        try { hook('com.baidu.location.LocationClient', m, null, { stack: true }); }
        catch (e) {}
    });

    /* ---------- 4. Wifi (service: "wifi") --------------------------------- */
    hook('android.net.wifi.WifiManager', 'getConnectionInfo', null, { stack: true });
    hook('android.net.wifi.WifiManager', 'getScanResults', null, {});
    hook('android.net.wifi.WifiInfo', 'getSSID', 'wifi.ssid', { stack: true });
    hook('android.net.wifi.WifiInfo', 'getBSSID', 'wifi.bssid', { stack: true });
    hook('android.net.wifi.WifiInfo', 'getMacAddress', 'wifi.mac', {});

    /* ---------- 5. Activity (service: "activity") ------------------------- */
    hook('android.app.ActivityManager', 'getRunningAppProcesses',
         'activity.runningProcesses', {
             stack: true,
             make: function (v) {
                 var list = Java.use('java.util.ArrayList').$new();
                 var Info = Java.use(
                     'android.app.ActivityManager$RunningAppProcessInfo');
                 var pi = Info.$new();
                 pi.processName.value = 'com.chaoxing.mobile';
                 pi.pid.value = Java.use('android.os.Process').myPid();
                 pi.importance.value = 100;           // IMPORTANCE_FOREGROUND
                 pi.importanceReasonCode.value = 0;
                 list.add(pi);
                 return list;
             }
         });
    hook('android.app.ActivityManager', 'getRunningTasks', null, { stack: true });

    /* ---------- 6. Power (service: "power") ------------------------------ */
    hook('android.os.PowerManager', 'isInteractive', 'power.isInteractive', { stack: true });
    hook('android.os.PowerManager', 'isScreenOn', 'power.isInteractive', {});

    /* ---------- 7. Battery (sticky broadcast, no direct Binder) ---------- */
    hook('android.os.BatteryManager', 'getIntProperty', null, {});

    /* ---------- 8. Connectivity (service: "connectivity") --------------- */
    hook('android.net.ConnectivityManager', 'getActiveNetworkInfo',
         'network.activeInfo', { stack: true });
    hook('android.net.ConnectivityManager', 'getNetworkCapabilities', null, {});

    /* ---------- 9. Package (public wrapper + hidden IPackageManager) ----- */
    ['getInstalledPackages', 'getInstalledApplications',
     'getPackageInfo', 'getApplicationInfo', 'getPackageArchiveInfo'
    ].forEach(function (m) {
        // PackageManager is abstract; the runtime instance is ApplicationPackageManager
        hook('android.content.pm.PackageManager', m, null, { stack: true });
        try {
            hook('android.app.ApplicationPackageManager', m, null, { stack: true });
        } catch (e) {}
    });
    // Hidden direct-Binder path found in RiskStub:
    try {
        var IPM = Java.use('android.content.pm.IPackageManager$Stub$Proxy');
        ['getInstalledPackages', 'getPackageInfo', 'getPackageUid'].forEach(function (m) {
            if (IPM[m]) { hook('android.content.pm.IPackageManager$Stub$Proxy', m, null, { stack: true }); }
        });
    } catch (e) { log('info', 'IPackageManager proxy not hookable yet: ' + e); }

    /* ---------- 10. Sensors (native sensorservice path) ----------------- */
    hook('android.hardware.SensorManager', 'registerListener', null, { stack: true });

    /* ---------- 11. Clipboard (service: "clipboard") -------------------- */
    hook('android.content.ClipboardManager', 'getPrimaryClip',
         'clipboard.primary', { stack: true });

    /* ---------- 12. Clock (no Binder — kernel) -------------------------- */
    hook('java.lang.System', 'currentTimeMillis', 'system.currentTimeMillis', {});
    hook('android.os.SystemClock', 'elapsedRealtime', 'system.elapsedRealtime', {});
    hook('android.os.SystemClock', 'uptimeMillis', null, {});

    /* ---------- 13. Bluetooth ------------------------------------------- */
    hook('android.bluetooth.BluetoothAdapter', 'getAddress', 'bluetooth.mac', {});

    /* ---------- 14. Hidden service lookup (meta-interface) -------------- */
    try {
        var SM = Java.use('android.os.ServiceManager');
        var getService = SM.getService.overload('java.lang.String');
        getService.implementation = function (name) {
            var ret = getService.call(SM, name);
            log('ServiceManager#getService', 'name=' + name + ' -> ' + show(ret));
            return ret;
        };
    } catch (e) { log('info', 'ServiceManager hook skipped: ' + e); }

    /* ---------- 15. Crypto observation (upload pipeline) ---------------- */
    // Filtered to the app's own stacks to keep noise manageable.
    try {
        var Cipher = Java.use('javax.crypto.Cipher');
        Cipher.doFinal.overloads.forEach(function (ov) {
            ov.implementation = function () {
                var r = ov.apply(this, arguments);
                var st = callerStack();
                if (st.length > 0) {
                    log('Cipher#doFinal',
                        'algo=' + show(this.getAlgorithm()) +
                        ' inLen=' + (arguments.length && arguments[0] && arguments[0].length !== undefined
                                    ? arguments[0].length : '?') +
                        ' outLen=' + (r ? r.length : 0) + '\n' + st);
                }
                return r;
            };
        });
    } catch (e) {}
    try {
        var Mac = Java.use('javax.crypto.Mac');
        Mac.doFinal.overloads.forEach(function (ov) {
            ov.implementation = function () {
                var r = ov.apply(this, arguments);
                if (callerStack().length > 0) {
                    log('Mac#doFinal', 'algo=' + show(this.getAlgorithm()) +
                        '\n' + callerStack());
                }
                return r;
            };
        });
    } catch (e) {}
    try {
        var Sig = Java.use('java.security.Signature');
        ['sign', 'verify'].forEach(function (m) {
            Sig[m].overloads.forEach(function (ov) {
                ov.implementation = function () {
                    var r = ov.apply(this, arguments);
                    if (callerStack().length > 0) {
                        log('Signature#' + m, 'alg=' + show(this.getAlgorithm()) +
                            '\n' + callerStack());
                    }
                    return r;
                };
            });
        });
    } catch (e) {}

    /* ---------- 16. Upload observation: OkHttp + MQTT ------------------- */
    // OkHttp 3.x: okhttp3.RealCall ; OkHttp 4.x: okhttp3.internal.connection.RealCall
    ['okhttp3.RealCall', 'okhttp3.internal.connection.RealCall'].forEach(function (cn) {
        try {
            var RC = Java.use(cn);
            ['execute', 'enqueue'].forEach(function (m) {
                if (!RC[m]) { return; }
                RC[m].overloads.forEach(function (ov) {
                    ov.implementation = function () {
                        try {
                            var req = (this.originalRequest || this.request).value;
                            log('HTTP ' + m,
                                show(req.method()) + ' ' + show(req.url()) +
                                '\n' + callerStack());
                        } catch (e) {
                            log('HTTP ' + m, '(url parse failed: ' + e + ')');
                        }
                        return ov.apply(this, arguments);
                    };
                });
            });
        } catch (e) {}
    });
    // MQTT (paho) — topics + payload sizes
    ['org.eclipse.paho.client.mqttv3.MqttClient',
     'org.eclipse.paho.client.mqttv3.MqttAsyncClient'].forEach(function (cn) {
        try {
            var M = Java.use(cn);
            M.publish.overloads.forEach(function (ov) {
                ov.implementation = function () {
                    var a = Array.prototype.slice.call(arguments);
                    log('MQTT publish', a.map(show).join(' | ') + '\n' + callerStack());
                    return ov.apply(this, arguments);
                };
            });
        } catch (e) {}
    });

    /* ---------- 17. RiskStub upload hooks (the actual risk pipeline) ----- */
    ['uploadRiskInfo', 'checkAndUploadData', 'ccbUpload'].forEach(function (m) {
        // class name varies inside RiskStub; try the known namespaces
        ['com.coralline.sea.RiskStub', 'com.coralline.sea.RiskManager',
         'com.bangcle.everisk.core.c'].forEach(function (cn) {
            try {
                var C = Java.use(cn);
                if (C[m]) {
                    hook(cn, m, null, { stack: true });
                }
            } catch (e) {}
        });
    });

    log('info', 'hook_system_apis.js loaded — ' + Object.keys(FORGED).length +
        ' forged keys active');
});

/* ---------------------------- RPC surface ------------------------------ */
rpc.exports = {
    setforged: function (key, value) {
        FORGED[key] = String(value);
        log('rpc', 'forged ' + key + ' = ' + value);
        return true;
    },
    clearforged: function (key) {
        if (key) { delete FORGED[key]; } else { FORGED = {}; }
        log('rpc', 'cleared ' + (key || 'ALL'));
        return true;
    },
    listforged: function () { return FORGED; },
    pause: function () { PAUSED = true; return true; },
    resume: function () { PAUSED = false; return true; }
};
