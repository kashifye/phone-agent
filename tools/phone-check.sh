#!/usr/bin/env bash
# §29 checklist for the Realme C53 (RMX3760) phone-agent project.
# Usage:  ./tools/phone-check.sh          (waits up to 90s for a device)
#         ADB=/path/to/adb ./tools/phone-check.sh
set -u

ADB="${ADB:-$HOME/Library/Android/sdk/platform-tools/adb}"
[ -x "$ADB" ] || { echo "adb not found at $ADB (set ADB=...)"; exit 1; }

hr() { printf '\n%s\n' "=== $* ==="; }

# BSD/macOS has no GNU `time -f`; time with python so the command actually runs.
run_timed() {
  local label="$1"; shift
  local t0 t1 st
  t0=$(python3 -c 'import time;print(time.time())')
  "$@" >/tmp/_timed.out 2>&1; st=$?
  t1=$(python3 -c 'import time;print(time.time())')
  python3 -c "print('  %-18s %6.2f s  (exit %s)' % ('$label', $t1-$t0, $st))"
  cat /tmp/_timed.out
}

hr "0. wait for device"
"$ADB" start-server >/dev/null 2>&1
for i in $(seq 1 45); do
  if [ -n "$("$ADB" devices | awk 'NR>1 && $2=="device"{print $1}')" ]; then break; fi
  sleep 2
done
"$ADB" devices -l
SERIAL="$("$ADB" devices | awk 'NR>1 && $2=="device"{print $1; exit}')"
if [ -z "$SERIAL" ]; then
  echo
  echo "NO AUTHORIZED DEVICE."
  echo "  state seen by adb: $("$ADB" devices | awk 'NR>1{print $1" "$2}' | paste -sd, -)"
  echo "  - 'unauthorized' -> unlock the phone and tap Allow on the RSA prompt"
  echo "  - 'offline'      -> unplug/replug, adb kill-server"
  echo "  - nothing at all -> charge-only cable / hub / charge-only USB mode"
  exit 2
fi
echo "using serial: $SERIAL"
# USB and Wi-Fi are often both attached; without this every later adb call dies
# with "more than one device/emulator".
export ANDROID_SERIAL="$SERIAL"

hr "1. identity (RMX3762 on this unit, not RMX3760)"
for p in ro.product.model ro.product.device ro.product.manufacturer \
         ro.build.version.release ro.build.version.sdk \
         ro.build.version.incremental ro.build.type ro.build.tags; do
  printf '%-30s = ' "$p"; "$ADB" shell getprop "$p" 2>&1
done
"$ADB" shell wm size 2>&1
"$ADB" shell wm density 2>&1

hr "2. adb / debugging state"
echo -n "global adb_enabled      = "; "$ADB" shell settings get global adb_enabled 2>&1
echo -n "development_settings    = "; "$ADB" shell settings get global development_settings_enabled 2>&1
echo -n "accessibility services  = "; "$ADB" shell settings get secure enabled_accessibility_services 2>&1

hr "3. target packages"
"$ADB" shell pm list packages 2>&1 \
  | grep -iE 'myntra|swiggy|flipkart|amazon|shizuku|termux|zomato|blinkit' \
  | sort
echo "(empty above = none of the target apps installed)"

# Defaults are Meesho, because it is installed and its https search link is verified working
# when addressed explicitly. For Myntra: PKG=com.myntra.android URL='https://www.myntra.com/kurtis?rawQuery=kurti'
PKG="${PKG:-com.meesho.supply}"
URL="${URL:-https://www.meesho.com/search?q=kurti}"
# Explicit component = no resolution pass = no chooser. This is the reliable mode.
COMPONENT="${COMPONENT:-com.meesho.supply/.main.TrampolineActivity}"

hr "4. GO/NO-GO: deep link into $PKG"
echo "-- resolve-activity for: $URL"
RESOLVED="$("$ADB" shell cmd package resolve-activity --brief -a android.intent.action.VIEW -d "$URL" 2>&1)"
echo "$RESOLVED"
case "$RESOLVED" in
  *ResolverActivity*) echo "  !! CHOOSER on implicit start — send it with an explicit -n component instead" ;;
  *"$PKG"*)          echo "  ok: resolves straight into the app" ;;
  *)                 echo "  !! resolves elsewhere (a browser?) — implicit https is not the fast path here" ;;
esac
echo
if [ -n "$COMPONENT" ]; then
  echo "-- start via explicit component: $COMPONENT  (chooser impossible)"
  TARGET=(-n "$COMPONENT")
else
  echo "-- start implicitly (may hit a chooser)"
  TARGET=()
fi
/usr/bin/time -p "$ADB" shell am start -W -a android.intent.action.VIEW -d "$URL" "${TARGET[@]}" 2>&1 \
  | grep -E "LaunchState|Activity:|TotalTime|WaitTime|Error"
sleep 4
echo -n "  foreground: "
"$ADB" shell dumpsys activity activities 2>&1 | grep -m1 -oE 'topResumedActivity=ActivityRecord\{[^ ]+ [^ ]+ [^}]+' | sed 's/.*u0 //'

hr "5. declared links for $PKG (capability registry seed)"
echo "-- schemes and authorities:"
"$ADB" shell dumpsys package "$PKG" 2>&1 | grep -E 'Scheme: |Authority: ' | sort -u | head -40
echo "-- domain verification (only 'verified' opens https without a chooser):"
"$ADB" shell dumpsys package "$PKG" 2>&1 | grep -A6 -i 'Domain verification state'

hr "6. UiAutomation baseline (3 runs: adb uiautomator dump)"
for n in 1 2 3; do
  run_timed "dump run $n" "$ADB" shell uiautomator dump /sdcard/ui.xml
done
echo "-- tree size:"
"$ADB" shell ls -l /sdcard/ui.xml 2>&1
"$ADB" shell head -c 400 /sdcard/ui.xml 2>&1; echo

hr "7. input injection sanity (no-op tap on empty corner)"
run_timed "input tap" "$ADB" shell input tap 5 5

hr "done"
