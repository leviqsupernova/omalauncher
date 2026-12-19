"""Temporary check of settings > style > "opens on page" on an emulator. Not part of the pull request."""
import re, subprocess, sys, time, xml.etree.ElementTree as ET
PKG = "dev.omalauncher"
OUT = "e2e-out"

def adb(*a, inp=None, check=True):
    r = subprocess.run(["adb", *a], input=inp, capture_output=True, text=True, timeout=90)
    if check and r.returncode: sys.exit(f"adb {a}: {r.stdout}{r.stderr}")
    return r.stdout

def put(path, text): adb("shell", f"run-as {PKG} sh -c 'mkdir -p $(dirname {path}) && cat > {path}'", inp=text)
def style(): return adb("shell", f"run-as {PKG} cat files/style/style.toml")
def shot(name):
    with open(f"{OUT}/{name}.png", "wb") as f: subprocess.run(["adb", "exec-out", "screencap", "-p"], stdout=f, check=True)

def nodes():
    adb("shell", "uiautomator dump /sdcard/ui.xml", check=False)
    raw = adb("shell", "cat /sdcard/ui.xml", check=False)
    if "<hierarchy" not in raw: return []
    found = [(n.get("text"), tuple(map(int, re.findall(r"-?\d+", n.get("bounds"))))) for n in ET.fromstring(raw[raw.index("<?xml"):]).iter("node") if n.get("text")]
    return [(t, b) for t, b in found if b[0] >= 0 and b[2] <= 1080 and b[2] > b[0] and b[3] > b[1]]

def fail(why):
    shot("failed"); print(f"FAILED: {why}\non screen: {[t for t, _ in nodes()]}")
    print(adb("shell", f"run-as {PKG} sh -c 'ls -A files/widgets files/home; cat files/home/*.toml files/home/errors.txt files/style/style.toml; ls files/widgets/.errors && cat files/widgets/.errors/*' 2>&1", check=False))
    sys.exit(1)

def wait(text, secs=40):
    end = time.time() + secs
    while time.time() < end:
        for t, b in nodes():
            if t == text: return b
        time.sleep(1)
    fail(f"never saw {text!r}")

def start(): adb("shell", f"am start -W -n {PKG}/.MainActivity")
def stop(): adb("shell", f"am force-stop {PKG}")
def home(): adb("shell", f"am start -a android.intent.action.MAIN -c android.intent.category.HOME -n {PKG}/.MainActivity")

def open_option():
    adb("shell", f"am start -W -n {PKG}/.SettingsActivity --es page Style")
    time.sleep(3)
    for _ in range(12):
        for t, b in nodes():
            if t == "opens on page" and b[3] < 2000: return b
        adb("shell", "input swipe 540 1500 540 1000 400"); time.sleep(1)
    fail("no 'opens on page' in settings > style")

def options(row):
    mid = (row[1] + row[3]) / 2
    return {t: b for t, b in nodes() if b[1] <= mid <= b[3] and b[0] >= row[2] - 5}

def pick(page, shown=("-1", "0", "1", "2", "3")):
    row = open_option(); opts = options(row)
    print("options:", sorted(opts)); assert set(opts) == set(shown), opts
    b = opts[str(page)]; adb("shell", f"input tap {(b[0]+b[2])//2} {(b[1]+b[3])//2}"); time.sleep(2)
    # The launcher leaves a setting at its default (page 1) out of style.toml.
    saved = re.search(r"^home-page = (-?\d+)$", style(), re.M)
    assert (int(saved[1]) if saved else 1) == page, style()
    shot(f"style-{page}")
    adb("shell", "input keyevent BACK"); time.sleep(1)

subprocess.run(["mkdir", "-p", OUT]); adb("root"); time.sleep(3); adb("wait-for-device")
adb("shell", "settings put system font_scale 1.0")
put("shared_prefs/launcher.xml", "<?xml version='1.0' encoding='utf-8' standalone='yes' ?>\n<map><boolean name=\"setup_done\" value=\"true\" /><boolean name=\"home_role_asked\" value=\"true\" /></map>\n")
# A fresh install brings its stock widgets once; deleted ones don't come back.
start(); wait("needs Linux", 60); time.sleep(5); stop()
adb("shell", f"run-as {PKG} sh -c 'cd files/widgets && for f in [0-9]*.owl; do rm $f; done; rm -f ../home/layout.toml'")
for kind, name in (("face", "f2"), ("face", "f1"), ("widget", "w1"), ("widget", "w2"), ("widget", "w3")):
    size = "" if kind == "face" else "size: 6x3\n"
    put(f"files/widgets/{name}.owl", f'{kind} "{name}" {{\n{size}meta {{ owl: 10 }}\nColumn {{ Text {{ text: "PAGE-{name}" }} }}\n}}\n')
put("files/home/layout.toml", 'version = 1\ncolumns = 6\n[[page]]\nface = "f2.owl"\n[[page]]\nface = "f1.owl"\n' + "".join(f'[[page]]\ntiles = [ {{ widget = "{w}.owl", x = 0, y = 0, w = 6, h = 3 }} ]\n' for w in ("w1", "w2", "w3")))
adb("logcat", "-c")
start(); wait("PAGE-w1"); shot("default-home"); print("ok: default opens on page 1")
for page, text in ((2, "PAGE-w2"), (0, "PAGE-f1"), (-1, "PAGE-f2"), (3, "PAGE-w3"), (1, "PAGE-w1")):
    pick(page)
    stop(); start(); wait(text); shot(f"home-{page}"); print(f"ok: {page} saved, a fresh start opens on it")
    if page == 2:
        x1, x2 = (900, 100); adb("shell", f"input swipe {x1} 1700 {x2} 1700 150"); wait("PAGE-w3"); time.sleep(1)
        home(); wait("PAGE-w2"); print("ok: Home returns to it from another page")
adb("shell", f"run-as {PKG} rm files/widgets/w2.owl"); time.sleep(5)
pick(2, ("-1", "0", "1", "2")); home(); home(); wait("PAGE-w3"); stop(); start(); wait("PAGE-w3")
print("ok: with page 2 gone while running, the next page is 2, before and after a restart")
crash = adb("logcat", "-d", "-b", "crash"); assert PKG not in crash, crash
print("ALL OK")
