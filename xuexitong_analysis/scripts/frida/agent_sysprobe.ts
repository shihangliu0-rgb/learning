import Java from "frida-java-bridge";

type Config = {
  mode: "observe" | "lab";
  latitude?: number;
  longitude?: number;
};

let config: Config = { mode: "observe" };
const LAB_PACKAGE = "org.example.locationlab";

function safeString(value: any): string {
  try {
    if (value === null || value === undefined) return String(value);
    return String(value);
  } catch (_) {
    return "<unprintable>";
  }
}

function currentPackage(): string {
  try {
    const ActivityThread = Java.use("android.app.ActivityThread");
    const app = ActivityThread.currentApplication();
    return app ? String(app.getPackageName()) : "<application-unavailable>";
  } catch (_) {
    return "<package-unavailable>";
  }
}

function stack(): string {
  try {
    const Log = Java.use("android.util.Log");
    const Throwable = Java.use("java.lang.Throwable");
    return String(Log.getStackTraceString(Throwable.$new()));
  } catch (_) {
    return "<stack-unavailable>";
  }
}

function locationSummary(loc: any): any {
  if (!loc) return null;
  try {
    return {
      provider: safeString(loc.getProvider()),
      latitude: Number(loc.getLatitude()),
      longitude: Number(loc.getLongitude()),
      accuracy: Number(loc.getAccuracy()),
      time: Number(loc.getTime()),
      elapsedRealtimeNanos: Number(loc.getElapsedRealtimeNanos())
    };
  } catch (e) {
    return { value: safeString(loc), error: safeString(e) };
  }
}

function newLabLocation(provider: string, latitude: number, longitude: number): any {
  const Location = Java.use("android.location.Location");
  const System = Java.use("java.lang.System");
  const SystemClock = Java.use("android.os.SystemClock");
  const loc = Location.$new(provider || "gps");
  loc.setLatitude(latitude);
  loc.setLongitude(longitude);
  loc.setAccuracy(5.0);
  loc.setTime(System.currentTimeMillis());
  loc.setElapsedRealtimeNanos(SystemClock.elapsedRealtimeNanos());
  return loc;
}

function emit(event: any): void {
  send({ ts: Date.now(), packageName: currentPackage(), ...event });
}

function installLocationHooks(): void {
  try {
    const LocationManager = Java.use("android.location.LocationManager");
    const method = LocationManager.getLastKnownLocation.overload("java.lang.String");
    method.implementation = function (provider: any): any {
      const result = method.call(this, provider);
      const summary = locationSummary(result);
      const event: any = {
        event: "LocationManager.getLastKnownLocation",
        provider: safeString(provider),
        result: summary,
        stack: stack()
      };
      if (config.mode === "lab" && currentPackage() === LAB_PACKAGE &&
          Number.isFinite(config.latitude) && Number.isFinite(config.longitude)) {
        const replacement = newLabLocation(String(provider), Number(config.latitude), Number(config.longitude));
        event.labReplacement = locationSummary(replacement);
        emit(event);
        return replacement;
      }
      emit(event);
      return result;
    };
    emit({ event: "hook-installed", target: "LocationManager.getLastKnownLocation(String)" });
  } catch (e) {
    emit({ event: "hook-error", target: "LocationManager", error: safeString(e) });
  }

  try {
    const LocationManager = Java.use("android.location.LocationManager");
    const method = LocationManager.isProviderEnabled.overload("java.lang.String");
    method.implementation = function (provider: any): boolean {
      const result = method.call(this, provider);
      emit({ event: "LocationManager.isProviderEnabled", provider: safeString(provider), result, stack: stack() });
      return result;
    };
    emit({ event: "hook-installed", target: "LocationManager.isProviderEnabled(String)" });
  } catch (e) {
    emit({ event: "hook-error", target: "LocationManager.isProviderEnabled", error: safeString(e) });
  }
}

function installPowerHooks(): void {
  try {
    const PowerManager = Java.use("android.os.PowerManager");
    const method = PowerManager.isInteractive.overload();
    method.implementation = function (): boolean {
      const result = method.call(this);
      emit({ event: "PowerManager.isInteractive", result, stack: stack() });
      return result;
    };
    emit({ event: "hook-installed", target: "PowerManager.isInteractive()" });
  } catch (e) {
    emit({ event: "hook-error", target: "PowerManager.isInteractive", error: safeString(e) });
  }
}

function installTelephonyHooks(): void {
  try {
    const TelephonyManager = Java.use("android.telephony.TelephonyManager");
    ["getDeviceId", "getImei", "getMeid", "getNetworkType", "getSimState", "getCallState"].forEach((name) => {
      try {
        const overloads = TelephonyManager[name].overloads;
        overloads.forEach((ov: any) => {
          ov.implementation = function (...args: any[]): any {
            let result: any;
            try {
              result = ov.apply(this, args);
              emit({ event: `TelephonyManager.${name}`, args: args.map(safeString), result: safeString(result), stack: stack() });
              return result;
            } catch (e) {
              emit({ event: `TelephonyManager.${name}`, args: args.map(safeString), error: safeString(e), stack: stack() });
              throw e;
            }
          };
        });
        emit({ event: "hook-installed", target: `TelephonyManager.${name}`, overloads: overloads.length });
      } catch (_) {
        // Method absent on this Android/API version.
      }
    });
  } catch (e) {
    emit({ event: "hook-error", target: "TelephonyManager", error: safeString(e) });
  }
}

function installSettingsHooks(): void {
  try {
    const Secure = Java.use("android.provider.Settings$Secure");
    const method = Secure.getString.overload("android.content.ContentResolver", "java.lang.String");
    method.implementation = function (resolver: any, name: any): any {
      const result = method.call(this, resolver, name);
      // Avoid logging arbitrary Settings keys/values. Only report the Android ID read.
      if (String(name) === "android_id") {
        emit({ event: "Settings.Secure.getString", key: "android_id", valuePresent: result !== null, stack: stack() });
      }
      return result;
    };
    emit({ event: "hook-installed", target: "Settings.Secure.getString(ContentResolver,String) [android_id only]" });
  } catch (e) {
    emit({ event: "hook-error", target: "Settings.Secure.getString", error: safeString(e) });
  }
}

function installConnectivityHooks(): void {
  try {
    const ConnectivityManager = Java.use("android.net.ConnectivityManager");
    const method = ConnectivityManager.getActiveNetworkInfo.overload();
    method.implementation = function (): any {
      const result = method.call(this);
      let summary: any = null;
      try {
        summary = result ? {
          connected: Boolean(result.isConnected()),
          type: Number(result.getType()),
          typeName: safeString(result.getTypeName()),
          detailedState: safeString(result.getDetailedState())
        } : null;
      } catch (e) {
        summary = { error: safeString(e) };
      }
      emit({ event: "ConnectivityManager.getActiveNetworkInfo", result: summary, stack: stack() });
      return result;
    };
    emit({ event: "hook-installed", target: "ConnectivityManager.getActiveNetworkInfo()" });
  } catch (e) {
    emit({ event: "hook-error", target: "ConnectivityManager.getActiveNetworkInfo", error: safeString(e) });
  }
}

rpc.exports = {
  setconfig(json: string): string {
    const next = JSON.parse(json) as Config;
    if (next.mode !== "observe" && next.mode !== "lab") throw new Error("mode must be observe or lab");
    if (next.mode === "lab" && currentPackage() !== LAB_PACKAGE) {
      config = { mode: "observe" };
      return `lab mode refused; process package is ${currentPackage()}`;
    }
    config = next;
    return `config applied: ${config.mode}`;
  },
  status(): string {
    return JSON.stringify({ config, packageName: currentPackage(), labPackage: LAB_PACKAGE });
  }
};

Java.perform(() => {
  emit({ event: "agent-ready", mode: config.mode, labPackage: LAB_PACKAGE });
  installLocationHooks();
  installPowerHooks();
  installTelephonyHooks();
  installSettingsHooks();
  installConnectivityHooks();
});
