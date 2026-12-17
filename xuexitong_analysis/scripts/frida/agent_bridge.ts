import Java from "frida-java-bridge";

function emit(event: any): void { send({ ts: Date.now(), ...event }); }

function install(): void {
  const protocolClass = "com.chaoxing.mobile.webapp.table.ProtocolTable_Impl";
  try {
    const Table = Java.use(protocolClass);
    const fields = Table.class.getDeclaredFields();
    const summary: string[] = [];
    for (let i = 0; i < fields.length; i++) {
      try {
        fields[i].setAccessible(true);
        const value = fields[i].get(null);
        if (value && String(value.getClass().getName()).indexOf("Map") >= 0) {
          const entrySet = value.entrySet();
          const iterator = entrySet.iterator();
          while (iterator.hasNext()) {
            const entry = iterator.next();
            summary.push(`${String(entry.getKey())} -> ${String(entry.getValue())}`);
          }
        }
      } catch (_) { /* static/non-map fields ignored */ }
    }
    emit({ event: "protocol-table", className: protocolClass, entries: summary });
  } catch (e) {
    emit({ event: "protocol-table-unavailable", className: protocolClass, error: String(e), hint: "Update protocolClass from this APK's REA results; class names vary by version/obfuscation." });
  }

  // Attach only after the exact handler class is established from the local APK's REA output.
  // Set this to an observed class name before compiling; no guessed obfuscated name is installed.
  const handlerClass = "REPLACE_WITH_REA_CONFIRMED_HANDLER_CLASS";
  if (handlerClass.startsWith("REPLACE_")) {
    emit({ event: "handler-hook-skipped", reason: "Set handlerClass to a class confirmed in this APK." });
    return;
  }
  try {
    const Handler = Java.use(handlerClass);
    const execute = Handler.execute.overload("java.lang.String");
    execute.implementation = function (raw: string): any {
      // Redact potentially sensitive values; emit only length and protocol-name hints.
      const text = String(raw);
      const protocolHints = ["CLIENT_USER_LOCATION", "LOCATION_INFO", "CLIENT_DEVICE_FLAG", "CLIENT_WEB_LIFECYCLE"];
      emit({ event: "bridge-execute", className: handlerClass, payloadLength: text.length,
        protocolHint: protocolHints.find((p) => text.includes(p)) || "unknown" });
      return execute.call(this, raw);
    };
    emit({ event: "bridge-hook-installed", className: handlerClass, method: "execute(String)" });
  } catch (e) {
    emit({ event: "bridge-hook-error", className: handlerClass, error: String(e) });
  }
}

Java.perform(install);
