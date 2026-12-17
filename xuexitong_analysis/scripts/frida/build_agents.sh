#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

if ! command -v frida-compile >/dev/null 2>&1; then
  echo "frida-compile not found; install frida-tools in the active Python environment." >&2
  exit 1
fi
if [ ! -d node_modules/frida-java-bridge ]; then
  echo "Missing node_modules/frida-java-bridge. Run: npm install frida-java-bridge" >&2
  exit 1
fi
mkdir -p dist
frida-compile agent_sysprobe.ts -o dist/agent_sysprobe.js
frida-compile agent_bridge.ts -o dist/agent_bridge.js
echo "Built dist/agent_sysprobe.js and dist/agent_bridge.js"
