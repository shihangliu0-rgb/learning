/*
 * hook_okhttp.js — 动态验证 ChaoxingSignFaker 真实发出的签到请求
 *
 * 配合 REA 使用：
 *   rea instrument-with-frida --script-file hook_okhttp.js
 * 或普通 Frida：
 *   frida -U -f org.aquamarine5.brainspark.chaoxingsignfaker -l hook_okhttp.js
 *
 * 目标：把运行时真实请求与 README §2/§3 的静态接口表逐条对照
 * （RE 证据闭环：源码里写的接口 = 运行时实际发出的请求）。
 *
 * 捕获点：
 *   ① RealCall.execute / enqueue 入口 → 请求 URL + 可重放 body（FormBody）
 *   ② RealCall.execute 出口         → HTTP 状态 + 响应体（success/errorLocation_/validate…）
 */
'use strict';

var WATCH = /stuSign|preSign|preStuSign|fanyalogin|userLogin4Uname|activelist|getPPTActiveInfo|captcha|check-face|signDetail|checkSignCode|checkGesture|upload|uservalid/;

function safeStr(v) {
    try { return String(v); } catch (e) { return '<unprintable>'; }
}

function readBody(request) {
    try {
        var body = request.body();
        if (body === null) { return ''; }
        var Buffer = Java.use('okio.Buffer');
        var buf = Buffer.$new();
        body.writeTo(buf);                 // FormBody/multipart 可重放，读两次无害
        return buf.readUtf8();
    } catch (e) { return '<body unreadable: ' + e + '>'; }
}

function emit(kind, request, extra) {
    var url = safeStr(request.url());
    if (!WATCH.test(url)) { return; }
    var lines = [kind + ' ' + url];
    var body = readBody(request);
    if (body) { lines.push('  body: ' + body); }
    try {
        var h = request.headers();
        ['Referer', 'Origin', 'X-Requested-With', 'Content-Type'].forEach(function (n) {
            var v = h.get(n);
            if (v) { lines.push('  ' + n + ': ' + v); }
        });
    } catch (e) {}
    if (extra) { lines.push(extra); }
    send({ type: 'call', tag: 'okhttp', detail: lines.join('\n') });
}

Java.perform(function () {
    var hooked = 0;

    // ① 同步请求：execute 入口 + 出口
    try {
        var RealCall = Java.use('okhttp3.RealCall');
        RealCall.execute.overload().implementation = function () {
            emit('→ REQ', this.request(), null);
            var resp = this.execute();
            try {
                var peek = resp.peekBody(8192);
                var text = peek ? peek.string() : '';
                emit('← RESP', resp.request(),
                    '  HTTP ' + resp.code() + ' body: ' + text.substring(0, 600));
            } catch (e) {}
            return resp;
        };
        hooked++;
    } catch (e) { send({ type: 'info', msg: 'RealCall.execute skipped: ' + e }); }

    // ② 异步请求：enqueue 入口
    try {
        var RealCall2 = Java.use('okhttp3.RealCall');
        RealCall2.enqueue.overload('okhttp3.Callback').implementation = function (cb) {
            emit('→ REQ(async)', this.request(), null);
            return this.enqueue(cb);
        };
        hooked++;
    } catch (e) { send({ type: 'info', msg: 'RealCall.enqueue skipped: ' + e }); }

    // ③ OkHttp 4.x 类名不同（internal.connection.RealCall），同样尝试
    ['okhttp3.internal.connection.RealCall'].forEach(function (cn) {
        try {
            var C = Java.use(cn);
            if (C.execute) {
                C.execute.overload().implementation = function () {
                    emit('→ REQ', this.request(), null);
                    var resp = this.execute();
                    try {
                        var peek = resp.peekBody(8192);
                        emit('← RESP', resp.request(),
                            '  HTTP ' + resp.code() + ' body: ' +
                            (peek ? peek.string() : '').substring(0, 600));
                    } catch (e) {}
                    return resp;
                };
                hooked++;
            }
        } catch (e) {}
    });

    send({ type: 'info', msg: 'hook_okhttp.js loaded (' + hooked + ' hooks) — 触发一次签到即可对照 §3 参数表' });
});
