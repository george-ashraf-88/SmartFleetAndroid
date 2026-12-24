#!/usr/bin/env python3
"""phone_test.py - installs the real APK on a (virtual) Android phone and plays a drive.

    python3 tools/phone_test.py app-debug.apk        needs adb and a running emulator with Google apps

It turns the switches on, presses Start, drives with invented GPS, opens Maps and Messages, looks at the report, locks the
phone, takes a permission back, and checks after every step that the app is alive. Screenshots go to the folder shots/.
"""
import os, re, subprocess, sys, threading, time
import xml.etree.ElementTree as ET

APP = "com.smartfleet.driver"
failed = []
os.makedirs("shots", exist_ok=True)


def adb(*args, timeout=60):
    return subprocess.run(["adb", *args], capture_output=True, timeout=timeout).stdout


def sh(command):
    return adb("shell", command).decode("utf-8", "ignore")


def check(name, ok, info=""):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else "   [%s]" % str(info)[:900]), flush=True)
    if not ok:
        failed.append(name)


def shot(name):
    with open("shots/%s.png" % name, "wb") as f:
        f.write(adb("exec-out", "screencap", "-p"))


def screen():
    """[(text, (x1, y1, x2, y2))] of everything on the screen."""
    for _ in range(4):
        sh("rm -f /sdcard/ui.xml; uiautomator dump /sdcard/ui.xml")
        raw = adb("exec-out", "cat", "/sdcard/ui.xml").decode("utf-8", "ignore")
        if "<hierarchy" in raw:
            nodes = []
            for n in ET.fromstring(raw[raw.index("<?xml"):] if "<?xml" in raw else raw).iter("node"):
                label = n.get("text") or n.get("content-desc")
                if label:
                    nodes.append((label, tuple(int(v) for v in re.findall(r"\d+", n.get("bounds")))))
            return nodes
        time.sleep(1)
    return []


def swipe(up=True):
    a, b = (1500, 700) if up else (700, 1500)
    sh("input swipe 500 %d 500 %d 400" % (a, b))
    time.sleep(0.7)


def tap(label):
    """Scrolls until the text is there and taps it."""
    for step in range(16):
        for text, (x1, y1, x2, y2) in screen():
            if text == label and y2 - y1 > 20 and y1 > 80 and y2 < 2250:
                sh("input tap %d %d" % ((x1 + x2) // 2, (y1 + y2) // 2))
                time.sleep(1)
                return True
        swipe(up=step < 8)
    check("found on the screen: " + label, False, [t for t, _ in screen()])
    return False


def top():
    for _ in range(6):
        swipe(up=False)


def texts():
    return "\n".join(t for t, _ in screen())


def log():
    return sh("run-as %s cat files/driving_log.txt files/driving_log_open.txt 2>/dev/null" % APP)


def open_app(package):
    sh("monkey -p %s -c android.intent.category.LAUNCHER 1" % package)


def alive():
    return "isForeground=true" in sh("dumpsys activity services " + APP)


class Car(threading.Thread):
    """Invented GPS: one position per second, 54 km/h to the north, or standing."""
    def __init__(self):
        super().__init__(daemon=True)
        self.kmh, self.lat = 0.0, 30.0105

    def run(self):
        while True:
            self.lat += self.kmh / 3.6 / 111195.0
            adb("emu", "geo", "fix", "30.986700", "%.6f" % self.lat, "30", "10", "%.2f" % (self.kmh / 1.852))
            time.sleep(1)


print(adb("install", "-r", "-g", sys.argv[1], timeout=240).decode())
sh("appops set %s GET_USAGE_STATS allow" % APP)
sh("settings put secure location_mode 3; svc bluetooth enable; svc power stayon true; input keyevent 82")
car = Car(); car.start()
adb("logcat", "-c")

print("-- start")
open_app(APP); time.sleep(5)
first = texts()
check("the app opens and does not say Connected", "Not connected" in first and "SMART FLEET" in first, first)
shot("1_first_start")
for name in ("Share GPS location", "Share app usage", "Share OpenStreetMap road speed-limit context"):
    tap(name)
shot("2_switches")
tap("Start sharing"); time.sleep(4)
check("the service runs in the foreground", alive(), sh("dumpsys activity services " + APP)[:600])
time.sleep(10); top(); shot("3_parked")
print(texts())
check("standing car: not driving", "Not driving" in texts(), texts())

print("-- drive")
car.kmh = 54.0; time.sleep(12)
now = texts(); shot("4_driving")
check("speed is shown", re.search(r"5\d km/h", now) is not None, now)
check("driving is noticed", "Driving, phone use is OK" in now, now)
installed = sh("pm list packages")
chat = "com.google.android.apps.messaging" if "com.google.android.apps.messaging" in installed else "com.android.messaging"
print("maps installed:", "com.google.android.apps.maps" in installed, " chat app:", chat)
open_app("com.google.android.apps.maps"); time.sleep(9); shot("5_maps")
notes = sh("dumpsys notification --noredact")
check("Maps: no warning", "Put the phone away" not in notes)
open_app(chat); time.sleep(6); shot("6_chat_warning")
notes = sh("dumpsys notification --noredact")
check("Messages: the warning is there", "Put the phone away" in notes, notes[-600:])
time.sleep(6)
sh("input keyevent 3"); time.sleep(4)
lines = log(); print(lines)
check("Messages is in the log as chat", re.search(r"^use\t.*messaging\t.*\tCHAT\t", lines, re.M) is not None, lines)
if "com.google.android.apps.maps" in installed:
    check("Maps is in the log as maps", re.search(r"^use\t.*maps\t.*\tMAPS\t", lines, re.M) is not None, lines)

print("-- report")
open_app(APP); time.sleep(3); top(); shot("7_main_after")
check("the main screen counts it", "Not allowed today: 1 time" in texts(), texts())
tap("Open the report"); time.sleep(2); shot("8_report")
report = texts(); print(report)
check("the report names it", "not allowed while driving" in report and "(chat)" in report, report)
swipe(); swipe(); shot("9_report_end")
tap("Send the report"); time.sleep(3); shot("10_send")
sh("input keyevent 4"); time.sleep(1); tap("Back"); time.sleep(1); top()
tap("☀ Day"); time.sleep(2); shot("11_day")
tap("☾ Night"); time.sleep(1)

print("-- locked phone")
sh("svc power stayon false; input keyevent 223"); time.sleep(60)
check("still running after a minute with the screen off", alive())
sh("input keyevent 224; input keyevent 82"); time.sleep(2)

print("-- permission taken back (Android ends the app then)")
sh("pm revoke %s android.permission.BLUETOOTH_CONNECT" % APP); time.sleep(4)
open_app(APP); time.sleep(5); shot("12_permission_removed")
check("it opens again and explains", "SMART FLEET" in texts(), texts())
sh("pm grant %s android.permission.BLUETOOTH_CONNECT" % APP)
check("the drive is still in the log", "drive\t" in log(), log())

crash = adb("logcat", "-d", "-b", "crash").decode("utf-8", "ignore")
mine = [part for part in crash.split("FATAL EXCEPTION") if APP in part]
check("no crash", not mine, "".join(mine)[:3000])
with open("shots/log.txt", "w") as f:
    f.write(log() + "\n\n" + adb("logcat", "-d", "-s", "SmartFleet", "AndroidRuntime").decode("utf-8", "ignore"))
print("\nALL OK" if not failed else "\nFAILED: " + "; ".join(failed))
sys.exit(1 if failed else 0)
