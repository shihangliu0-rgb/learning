/*
 * dump_dex.js — SecNeo/DexHelper unpack helper (Module 0.2)
 *
 * SecNeo decrypts the real classes.dex into memory after attachBaseContext.
 * Strategy:
 *   1. wait for the packer to finish decrypting,
 *   2. scan the process's readable memory ranges for DEX images ("dex\n" magic),
 *   3. copy each image (header file_size at offset 32) to
 *      /data/local/tmp/dexdump/dump_<n>_<addr>.dex,
 *   4. pull them with:  adb pull /data/local/tmp/dexdump
 *      then load into REA:  rea inspect-android-package <dumped.dex>
 *
 * Usage (with REA):
 *   rea instrument-with-frida --script-file scripts/dump_dex.js
 * or plain Frida:
 *   frida -U -f com.chaoxing.mobile -l scripts/dump_dex.js
 */
'use strict';

function dumpOnce() {
    Java.perform(function () {
        try {
            var File = Java.use('java.io.File');
            var FileOutputStream = Java.use('java.io.FileOutputStream');
            var outDir = '/data/local/tmp/dexdump/';
            var dir = File.$new(outDir);
            if (!dir.exists()) { dir.mkdirs(); }

            // --- info: list the ClassLoader's dex elements (shell + dumped) ---
            try {
                var ActivityThread = Java.use('android.app.ActivityThread');
                var at = ActivityThread.currentActivityThread();
                var app = at.getApplication().value;
                var cl = app.getClassLoader();
                var o = cl, pathList = null;
                while (o !== null) {
                    try {
                        var f = o.getClass().getDeclaredField('pathList');
                        f.setAccessible(true);
                        pathList = f.get(o);
                        break;
                    } catch (e) { o = o.getParent(); }
                }
                if (pathList !== null) {
                    var pf = pathList.getClass().getDeclaredField('dexElements');
                    pf.setAccessible(true);
                    var elems = pf.get(pathList);
                    for (var i = 0; i < elems.length; i++) {
                        var p = null;
                        try {
                            var lf = elems[i].getClass().getDeclaredField('path');
                            lf.setAccessible(true);
                            p = String(lf.get(elems[i]));
                        } catch (e) {}
                        send({ type: 'info', msg: 'dexElement[' + i + '] path=' + p });
                    }
                }
            } catch (e) { send({ type: 'info', msg: 'elements: ' + e }); }

            // --- dump: scan readable ranges for DEX magic ---
            var seen = {};
            var dumped = 0;
            var ranges = Process.enumerateRanges({ protection: 'r--', coalesce: true });
            ranges.forEach(function (r) {
                if (r.size < 0x70) { return; }
                try {
                    if (Memory.readUtf8String(r.base, 4) !== 'dex\n') { return; }
                    var fileSize = Memory.readU32(r.base.add(32));
                    if (fileSize < 0x70 || fileSize > r.size) { return; }
                    var key = r.base.toString();
                    if (seen[key]) { return; }
                    seen[key] = true;
                    var bytes = new Uint8Array(Memory.readByteArray(r.base, fileSize));
                    var fname = outDir + 'dump_' + dumped + '_' +
                        key.replace('0x', '') + '.dex';
                    var fos = FileOutputStream.$new(fname);
                    var jarr = Java.array('byte', Array.from(bytes, function (b) {
                        return b > 127 ? b - 256 : b;
                    }));
                    fos.write(jarr);
                    fos.close();
                    send({ type: 'dumped', file: fname, size: fileSize });
                    dumped++;
                } catch (e) { /* unreadable region, skip */ }
            });
            send({ type: 'done', count: dumped, dir: outDir });
        } catch (e) {
            send({ type: 'err', msg: String(e) });
        }
    });
}

// Give the packer time to decrypt after spawn
setTimeout(dumpOnce, 4000);
