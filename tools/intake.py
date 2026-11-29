#!/usr/bin/env python3
"""intake.py - save the tablet survey made by tools/adb/intake.sh INTO THE PROJECT, redacted, with a FACTS.md digest.

    python3 -I tools/intake.py <optimizer-report.txt | ->  [--date YYYY-MM-DD] [--out research/tablet]
    (use tools/intake.sh: it adds the -I)

Why: the report is the only way Claude sees the real tablet, and the repository is PUBLIC. So the text is redacted first (serial / IMEI-like values, MAC and IP
addresses, e-mail addresses, Wi-Fi names, any 14-19 digit number), and the WHOLE intake is refused, saving nothing, if a credential-shaped string is left.
Output (in <out>/<date>/, a second intake on the same day gets -2): optimizer-report.txt (redacted), FACTS.md (red flags first, then the numbers), INTAKE.txt;
and <out>/LATEST.md = the newest FACTS.md. The input is untrusted data: nothing in it is ever executed, and Python runs isolated (-I).
"""
import argparse
import collections
import datetime
import json
import os
import re
import sys

MAX_BYTES = 12 * 1024 * 1024

# ---------------------------------------------------------------- redaction
REDACTIONS = [
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"), "<email>"),
    ("mac", re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b"), "<mac>"),
    ("ipv4", re.compile(r"\b(?!127\.0\.0\.1\b)(?!0\.0\.0\.0\b)(?:\d{1,3}\.){3}\d{1,3}\b"), "<ip>"),
    ("ssid", re.compile(r"(?i)(\bSSID\b\s*[:=]\s*)\"?[^\"\n]+\"?"), r"\1<redacted>"),
    ("serial", re.compile(r"(?im)(\b(?:ro\.serialno|ro\.boot\.serialno|serialno|serial number|imei|meid|android_id|bluetooth_address|bdaddr|wifi_mac)\b[\]\[: =]+)([^\s\]\[]+)"), r"\1<redacted>"),
    ("digits", re.compile(r"\b\d{14,19}\b"), "<digits>"),
]
CREDENTIALS = re.compile(
    r"sk-ant-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9_-]{32,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AIza[0-9A-Za-z_-]{30,}|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
)


def redact(text):
    """-> (text, {kind: count})."""
    counts = {}
    for kind, rx, repl in REDACTIONS:
        text, n = rx.subn(repl, text)
        if n:
            counts[kind] = n
    return text, counts


SAFE_INSTALLER = re.compile(r"^(kestrel|optimizer|launcher|linkmeter|portfolio)", re.I)


def mask_download_names(text):
    """In the `download-apks` section keep sizes and dates but replace every installer file name that is not one of the owner's own app builds with <file>.apk.
    -> (text, number of names masked)."""
    out, section, masked = [], None, 0
    for line in text.split("\n"):
        if line.startswith("##### "):
            section = line[6:].strip()
        elif section == "download-apks":
            m = re.match(r"^(.*?)(/sdcard/Download/)([^/\s].*?)(\.apk)\s*$", line, re.I)
            if m and not SAFE_INSTALLER.match(m.group(3)):
                line = m.group(1) + m.group(2) + "<file>" + m.group(4)
                masked += 1
        out.append(line)
    return "\n".join(out), masked


# ---------------------------------------------------------------- parsing
def sections(text):
    """The report is `##### label` followed by that command's output. -> {label: text}."""
    out, label, buf = {}, None, []
    for line in text.split("\n"):
        if line.startswith("##### "):
            if label is not None:
                out[label] = "\n".join(buf).strip("\n")
            label, buf = line[6:].strip(), []
        elif label is not None:
            buf.append(line)
    if label is not None:
        out[label] = "\n".join(buf).strip("\n")
    out.pop("end", None)
    return out


def to_int(s):
    try:
        return int(str(s).replace(",", "").strip())
    except (ValueError, TypeError):
        return None


def kb_fields(text):
    d = {}
    for line in text.split("\n"):
        m = re.match(r"^([A-Za-z_()0-9]+):\s+(\d+)", line)
        if m:
            d[m.group(1)] = int(m.group(2))
    return d


def kv_lines(text):
    """`path:value` lines from grep -H . -> {basename: value}."""
    d = {}
    for line in text.split("\n"):
        m = re.match(r"^(\S+?):(.*)$", line)
        if m and "/" in m.group(1):
            d[os.path.basename(m.group(1)) if "thermal_zone" not in m.group(1) else m.group(1).split("/")[-2] + "/" + os.path.basename(m.group(1))] = m.group(2).strip()
    return d


def props(text):
    return dict(re.findall(r"^\[([^\]]+)\]: \[(.*)\]$", text, re.M))


def human_kb(kb):
    if kb is None:
        return "n/a"
    if kb >= 1024 * 1024:
        return "%.2f GB" % (kb / 1024.0 / 1024.0)
    if kb >= 1024:
        return "%d MB" % round(kb / 1024.0)
    return "%d kB" % kb


def human_secs(s):
    if s is None:
        return "n/a"
    s = int(s)
    d, h, m = s // 86400, (s // 3600) % 24, (s // 60) % 60
    return ("%d d %d h %d min" % (d, h, m)) if d else (("%d h %d min" % (h, m)) if h else ("%d min" % m))


def guard(fn, *a):
    try:
        return fn(*a)
    except Exception:  # a fact that cannot be read is simply left out
        return None


# ---------------------------------------------------------------- lag-time view
# Developer-option toggles that slow a tablet when left on: key -> (the value that means ON, "*" = any value but empty/null; what it does).
SLOW_TOGGLES = {
    "always_finish_activities": ("1", "Don't keep activities (every screen you leave is destroyed)"),
    "pointer_location": ("1", "Pointer location (a debug overlay redrawn on every touch)"),
    "show_touches": ("1", "Show taps (an extra draw on every touch)"),
    "wait_for_debugger": ("1", "Wait for debugger"),
    "debug_view_attributes": ("1", "View attribute debugging"),
    "enable_gpu_debug_layers": ("1", "GPU debug layers"),
    "force_resizable_activities": ("1", "Force activities to be resizable"),
    "enable_freeform_support": ("1", "Freeform windows"),
    "debug_app": ("*", "a debug app is selected"),
    "overlay_display_devices": ("*", "simulated secondary displays"),
}


def parse_vmstat(text):
    """/proc/vmstat -> {name: count}."""
    d = {}
    for line in text.split("\n"):
        m = re.match(r"^(\S+)\s+(\d+)$", line)
        if m:
            d[m.group(1)] = int(m.group(2))
    return d


def psi(text):
    """Pressure-stall files read with `grep -H .` -> {(resource, some|full): (avg10, avg60, avg300)}; empty when the kernel has none."""
    d = {}
    for m in re.finditer(r"^/proc/pressure/(\w+):(some|full) avg10=([\d.]+) avg60=([\d.]+) avg300=([\d.]+)", text, re.M):
        d[(m.group(1), m.group(2))] = (float(m.group(3)), float(m.group(4)), float(m.group(5)))
    return d


def right_now(sec, flags):
    """The lag-time view: what the tablet was doing DURING the survey, from the survey's own data (two memory samples a minute or two apart, pressure files,
    battery, recent CPU users, leftover toggles). Missing sections are skipped. Adds to `flags`; returns the lines."""
    out = []
    a, b = parse_vmstat(sec.get("vmstat", "")), parse_vmstat(sec.get("vmstat-late", ""))
    ua = guard(lambda: float(sec["uptime-b"].split()[0]))
    ub = guard(lambda: float(sec["uptime-late"].split()[0]))
    if a and b and ua is not None and ub is not None:
        dt = ub - ua
        if dt >= 20:
            def one(name):
                return (b.get(name, 0) - a.get(name, 0)) / dt

            def many(prefix):
                return (sum(v for k, v in b.items() if k.startswith(prefix)) - sum(v for k, v in a.items() if k.startswith(prefix))) / dt
            swin, swout, major = one("pswpin"), one("pswpout"), one("pgmajfault")
            refault = one("workingset_refault") if "workingset_refault" in b else many("workingset_refault")
            stalls = many("allocstall")
            out.append("- Rates over the %d s between the survey's two memory samples: swap-in %.0f pages/s (%.1f MB/s), swap-out %.0f pages/s (%.1f MB/s), major page faults %.0f/s, refaults %.0f/s, direct-reclaim stalls %.1f/s" % (
                dt, swin, swin * 4 / 1024.0, swout, swout * 4 / 1024.0, major, refault, stalls))
            out.append("  (a page is 4 KB; a healthy tablet is near zero; compare with the same survey right after a restart)")
            if swin + swout >= 250 or refault >= 500 or stalls >= 1:
                flags.append("The tablet was short of memory DURING the survey: swap %.0f pages/s in+out (%.1f MB/s), refaults %.0f/s, reclaim stalls %.1f/s over %d s. Rule of thumb, not a verdict: near zero is healthy." % (
                    swin + swout, (swin + swout) * 4 / 1024.0, refault, stalls, dt))
        else:
            out.append("- The two memory samples were only %d s apart: too short for rates (the survey normally takes 1-2 minutes)." % dt)
    cur = psi(sec.get("pressure-late", "")) or psi(sec.get("pressure", ""))
    if cur:
        parts = ["%s %s %.1f / %.1f / %.1f%%" % ((res, kind) + cur[(res, kind)]) for res in ("memory", "io", "cpu") for kind in ("some", "full") if (res, kind) in cur]
        out.append("- Pressure stall, share of time tasks waited (last 10 s / 1 min / 5 min): " + "; ".join(parts))
        for res, what in (("memory", "memory"), ("io", "storage")):
            v = cur.get((res, "some"))
            if v and v[1] >= 20:
                flags.append("Tasks waited for %s %.0f%% of the last minute (pressure stall). Rule of thumb: above about 20%% the tablet feels slow." % (what, v[1]))
    bat = sec.get("battery", "")
    lvl = re.search(r"^\s*level:\s*(\d+)", bat, re.M)
    tmp = re.search(r"^\s*temperature:\s*(-?\d+)", bat, re.M)
    if lvl or tmp:
        ac, usb, wl = (re.search(r"%s powered:\s*true" % k, bat) for k in ("AC", "USB", "Wireless"))
        src = "charging on AC" if ac else ("charging on USB" if usb else ("charging wirelessly" if wl else "not charging"))
        t10 = int(tmp.group(1)) if tmp else None
        out.append("- Battery: %s%%, %s, %s" % (lvl.group(1) if lvl else "?", ("%.1f C" % (t10 / 10.0)) if t10 is not None else "temperature n/a", src))
        if t10 is not None and t10 >= 400:
            flags.append("The battery reads %.1f C at survey time: a warm tablet may throttle its CPU (the in-app report shows the thermal status too)." % (t10 / 10.0))
    pw = [l.strip() for l in sec.get("power", "").split("\n") if l.strip() and not l.startswith("grep:")]
    if pw:
        out.append("- Power manager (filtered lines): " + " | ".join(pw[:12])[:600])
    ci = sec.get("cpuinfo-recent", "")
    ld = re.search(r"^Load:\s*([\d.]+)\s*/\s*([\d.]+)\s*/\s*([\d.]+)", ci, re.M)
    rows = [(float(m.group(1)), m.group(3)) for m in re.finditer(r"^\s*([\d.]+)%\s+(\d+)/(\S+?):\s+[\d.]+%\s+user", ci, re.M)]
    tot = re.search(r"^\s*([\d.]+)%\s+TOTAL:\s+([\d.]+)%\s+user\s+\+\s+([\d.]+)%\s+kernel(?:\s+\+\s+([\d.]+)%\s+iowait)?", ci, re.M)
    if ld:
        out.append("- Load average (1 / 5 / 15 min): %s / %s / %s" % ld.groups())
    if rows:
        out.append("- Busiest recently (dumpsys cpuinfo, % as it prints them): " + "; ".join("%s %s%%" % (n, p) for p, n in sorted(rows, reverse=True)[:8]))
    if tot:
        out.append("- CPU total in that window: %s%% (user %s%%, kernel %s%%%s)" % (tot.group(1), tot.group(2), tot.group(3), (", waiting for storage %s%%" % tot.group(4)) if tot.group(4) else ""))
    tg = {}
    for label in ("dev-toggles-global", "dev-toggles-system"):
        for line in sec.get(label, "").split("\n"):
            m = re.match(r"^([A-Za-z0-9_.]+)=(.*)$", line.strip())
            if m:
                tg[m.group(1)] = m.group(2).strip()
    if tg:
        on = [txt for key, (want, txt) in SLOW_TOGGLES.items() if key in tg and ((want == "*" and tg[key] not in ("", "null")) or tg[key] == want)]
        if on:
            flags.append("Developer-option toggles are ON and slow the tablet: " + "; ".join(on) + ". Switch them off in Settings > Developer options (the owner decides).")
        if tg.get("low_power") == "1":
            flags.append("Battery Saver was ON during the survey (low_power=1): it restricts background work and may slow the CPU on this ROM [unverified]; see research/VERDICT_2026-11-29.md section 2.")
        shown = [k for k in sorted(tg) if k in SLOW_TOGGLES or k in ("low_power", "low_power_sticky", "stay_on_while_plugged_in")]
        out.append("- Toggles read: " + (", ".join("%s=%s" % (k, tg[k]) for k in shown) if shown else "none of the watched ones exist"))
    acc, ime = sec.get("accessibility", "").strip(), sec.get("keyboard", "").strip()
    if acc or ime:
        out.append("- Accessibility services enabled: %s; default keyboard: %s" % (acc.replace("\n", " ") or "n/a", ime.replace("\n", " ") or "n/a"))
    caps = []
    for name, txt, words in (("sm", sec.get("sm-usage", ""), ("idle-maint", "fstrim")), ("cmd package", sec.get("cmd-package-usage", ""), ("compile", "bg-dexopt-job", "--reset"))):
        if txt.strip():
            have = [w for w in words if w in txt]
            caps.append("%s lists: %s" % (name, ", ".join(have) if have else "none of " + "/".join(words)))
    if caps:
        out.append("- What this ROM's shell tools offer: " + "; ".join(caps))
    return out


# ---------------------------------------------------------------- facts
def build_facts(sec, source, date, counts):
    flags, lines = [], []
    P = props(sec.get("props", ""))
    meminfo = kb_fields(sec.get("meminfo", ""))
    vm = {}
    for line in sec.get("vmstat", "").split("\n"):
        m = re.match(r"^(\S+)\s+(\d+)$", line)
        if m:
            vm[m.group(1)] = int(m.group(2))
    uptime = guard(lambda: float(sec["uptime"].split()[0]))
    hours = (uptime / 3600.0) if uptime and uptime > 60 else None

    def per_hour(n):
        return ("%d/h" % (n / hours)) if (hours and n is not None) else "n/a"

    # ---- identity
    ident = "%s, Android %s (API %s), %s" % (P.get("ro.product.model", "?"), P.get("ro.build.version.release", "?"), P.get("ro.build.version.sdk", "?"), P.get("ro.build.fingerprint", "?"))
    lines += ["## Identity and time", "- %s" % ident, "- Up since boot: %s (uptime file: %s)" % (human_secs(uptime), (sec.get("uptime", "") or "n/a").split("\n")[0])]

    # ---- memory
    total, avail, free = meminfo.get("MemTotal"), meminfo.get("MemAvailable"), meminfo.get("MemFree")
    swap_t, swap_f = meminfo.get("SwapTotal"), meminfo.get("SwapFree")
    lines += ["", "## Memory"]
    if total:
        pct = (100.0 * avail / total) if avail is not None else None
        lines.append("- RAM total %s, available %s%s, free %s, file cache %s" % (human_kb(total), human_kb(avail), (" (%d%%)" % pct) if pct is not None else "", human_kb(free), human_kb(meminfo.get("Cached"))))
        if pct is not None and pct < 20:
            flags.append("Only %d%% of RAM is available at the time of the survey (%s of %s): the tablet was already short of memory." % (pct, human_kb(avail), human_kb(total)))
        if swap_t is not None:
            lines.append("- Swap %s used of %s" % (human_kb(swap_t - swap_f) if swap_f is not None else "n/a", human_kb(swap_t)))
            if swap_t == 0:
                flags.append("No swap / zram is configured: under pressure the memory killer is the only relief.")
    zram = kv_lines(sec.get("zram", ""))
    if zram:
        ms = (zram.get("mm_stat") or "").split()
        zl = "- zram: disksize %s, algorithm %s" % (human_kb(to_int(zram.get("disksize")) // 1024) if to_int(zram.get("disksize")) else "n/a", zram.get("comp_algorithm", "n/a"))
        if len(ms) >= 3 and to_int(ms[0]) and to_int(ms[1]):
            zl += ", %s of data stored in %s (ratio %.1f:1), %s of RAM used" % (human_kb(to_int(ms[0]) // 1024), human_kb(to_int(ms[1]) // 1024), to_int(ms[0]) / float(to_int(ms[1])), human_kb(to_int(ms[2]) // 1024))
        lines.append(zl)
    sysctl = kv_lines(sec.get("vm-sysctl", ""))
    if sysctl:
        lines.append("- vm settings: " + ", ".join("%s=%s" % (k, v) for k, v in sorted(sysctl.items())))
    pr = sec.get("pressure", "")
    lines.append("- Pressure-stall files (/proc/pressure): " + ("present" if re.search(r"^/proc/pressure/memory:", pr, re.M) else "not available on this kernel (lmkd then uses its older minfree mode)"))
    if vm:
        stalls = sum(v for k, v in vm.items() if k.startswith("allocstall"))
        refault = vm.get("workingset_refault", sum(v for k, v in vm.items() if k.startswith("workingset_refault")))
        lines.append("- Since boot (%s): major page faults %s (%s), refaults %s (%s), swapped in %s / out %s pages, direct-reclaim stalls %s (%s)" % (
            human_secs(uptime), vm.get("pgmajfault", "n/a"), per_hour(vm.get("pgmajfault")), refault, per_hour(refault), vm.get("pswpin", "n/a"), vm.get("pswpout", "n/a"), stalls, per_hour(stalls)))

    # ---- what the tablet was doing during the survey itself (run the survey while it is laggy)
    rn = right_now(sec, flags)
    if rn:
        lines += ["", "## Right now (lag-time view: the survey's two memory samples, battery, CPU users, toggles)"] + rn

    # ---- who uses the memory
    dm = sec.get("dumpsys-meminfo", "")
    blk = re.search(r"Total PSS by process:(.*?)(?:\n\s*Total PSS by OOM adjustment:|\Z)", dm, re.S)
    procs = [(to_int(m.group(1)), m.group(2).strip()) for m in re.finditer(r"^\s+([\d,]+)K: (.+?) \(pid \d+", blk.group(1) if blk else dm, re.M)]
    totals = {}
    for key in ("Total RAM", "Free RAM", "Used RAM", "Lost RAM", "ZRAM"):
        m = re.search(r"^\s*%s:\s+(.*)$" % re.escape(key), dm, re.M)
        if m:
            totals[key] = m.group(1).strip()
    if procs or totals:
        lines += ["", "## Who uses the memory (dumpsys meminfo)"]
        for k, v in totals.items():
            lines.append("- %s: %s" % (k, v))
        top = sorted([p for p in procs if p[0] is not None], reverse=True)[:15]
        if top:
            lines.append("- Top processes by PSS: " + "; ".join("%s %s" % (name, human_kb(kb)) for kb, name in top))
        m = re.search(r"Total PSS by OOM adjustment:(.*?)(?:\nTotal PSS by category:|\Z)", dm, re.S)
        if m:
            groups = re.findall(r"^\s{1,6}([\d,]+)K: ([A-Za-z ]+)$", m.group(1), re.M)
            if groups:
                lines.append("- By importance: " + ", ".join("%s %s" % (g.strip(), human_kb(to_int(k))) for k, g in groups))
    lru = sec.get("activity-lru", "")
    adj = collections.Counter(m.group(1) for m in re.finditer(r"^\s*#\d+:\s+(\S+)\s", lru, re.M))
    if adj:
        lines.append("- Processes in the LRU list by state: " + ", ".join("%s %d" % (k, v) for k, v in adj.most_common()))

    # ---- cpu / thermal / storage / display
    lines += ["", "## CPU, heat, storage, screen"]
    cf = kv_lines(sec.get("cpufreq-cpu0", ""))
    if cf:
        lines.append("- cpu0: governor %s, now %s kHz (min %s, max %s); steps %s" % (cf.get("scaling_governor", "n/a"), cf.get("scaling_cur_freq", "n/a"), cf.get("scaling_min_freq", "n/a"), cf.get("scaling_max_freq", "n/a"), cf.get("scaling_available_frequencies", "n/a")))
    tz = kv_lines(sec.get("thermal-zones", ""))
    temps = []
    for k, v in tz.items():
        if k.endswith("/temp") and to_int(v) is not None:
            zone = k.split("/")[0]
            temps.append((to_int(v), tz.get(zone + "/type", zone)))
    if temps:
        lines.append("- Temperatures: " + ", ".join("%s %.1f C" % (name, t / 1000.0) for t, name in sorted(temps, reverse=True)[:8]))
        if max(t for t, _ in temps) >= 70000:
            flags.append("A thermal zone reads %.0f C or more at survey time: the CPU may be throttling." % (max(t for t, _ in temps) / 1000.0))
    th = sec.get("thermalservice", "")
    m = re.search(r"Thermal Status:\s*(\d+)", th)
    if m:
        lines.append("- ThermalService status %s (0 = none)" % m.group(1))
    for line in sec.get("df", "").split("\n"):
        if re.search(r"\s/data$", line):
            lines.append("- /data: " + " ".join(line.split()))
            m = re.search(r"(\d+)%", line)
            if m and int(m.group(1)) >= 85:
                flags.append("/data is %s%% full: little room for updates, caches and temporary files, and nearly full flash is known to slow writes (the Browser repo's UPDATE_STORAGE.md has the install-space rule)." % m.group(1))
    for line in sec.get("mounts", "").split("\n"):
        if re.search(r"\s/data\s", line):
            lines.append("- /data mount: " + " ".join(line.split()[:4]))
    eq = kv_lines(sec.get("emmc-queue", ""))
    if eq:
        lines.append("- eMMC queue: " + ", ".join("%s=%s" % (k, v) for k, v in sorted(eq.items())))
    disp = "; ".join(x for x in (sec.get("wm-size", "").strip(), sec.get("wm-density", "").strip()) if x)
    if disp:
        lines.append("- Screen: " + disp.replace("\n", " "))
    gpu = [l.strip() for l in sec.get("gpu", "").split("\n") if re.search(r"GLES|Mali|PowerVR", l)]
    if gpu:
        lines.append("- GPU: " + " | ".join(gpu[:2]))

    # ---- what fills the storage
    ds = sec.get("diskstats", "")
    st = []
    m = re.search(r"Data-Free:\s*(\d+)K\s*/\s*(\d+)K total\s*=\s*(\d+)% free", ds)
    if m:
        st.append("- diskstats says /data: %s free of %s (%s%%)" % (human_kb(int(m.group(1))), human_kb(int(m.group(2))), m.group(3)))
    kinds = []
    for key in ("App Size", "App Data Size", "App Cache Size", "Photos Size", "Videos Size", "Audio Size", "Downloads Size", "System Size", "Other Size"):
        m = re.search(r"^%s:\s*(\d+)" % re.escape(key), ds, re.M)
        if m and int(m.group(1)) > 0:
            kinds.append("%s %s" % (key.replace(" Size", ""), human_kb(int(m.group(1)) // 1024)))
    if kinds:
        st.append("- By kind: " + ", ".join(kinds))
    arr = {}
    for key in ("Package Names", "App Sizes", "App Data Sizes", "Cache Sizes"):
        m = re.search(r"^%s:\s*(\[.*\])\s*$" % re.escape(key), ds, re.M)
        arr[key] = guard(json.loads, m.group(1)) if m else None
    names_ = arr.get("Package Names")
    if names_ and all(arr.get(k) and len(arr[k]) == len(names_) for k in ("App Sizes", "App Data Sizes", "Cache Sizes")):
        rows = sorted(((to_int(a) or 0) + (to_int(d) or 0) + (to_int(c) or 0), n, to_int(d) or 0, to_int(c) or 0)
                      for n, a, d, c in zip(names_, arr["App Sizes"], arr["App Data Sizes"], arr["Cache Sizes"]))[::-1][:15]
        st.append("- Biggest apps (code + data + cache): " + "; ".join("%s %s (data %s, cache %s)" % (n, human_kb(t // 1024), human_kb(d // 1024), human_kb(c // 1024)) for t, n, d, c in rows))
    folders = []
    for line in sec.get("du-shared", "").split("\n"):
        m = re.match(r"^(\d+)\s+/sdcard/(\S+)$", line.strip())
        if m:
            folders.append((int(m.group(1)), m.group(2)))
    if folders:
        st.append("- Shared folders: " + ", ".join("%s %s" % (n, human_kb(kb)) for kb, n in sorted(folders, reverse=True)))
    apks = []
    for line in sec.get("download-apks", "").split("\n"):
        m = re.match(r"^\S+\s+\d+\s+\S+\s+\S+\s+(\d+)\s+\S+\s+\S+\s+/sdcard/Download/(.+?)\.apk\s*$", line.strip(), re.I)
        if m:
            apks.append((int(m.group(1)), m.group(2)))
    if apks:
        total_apk = sum(sz for sz, _ in apks)
        own = [(sz, nm) for sz, nm in apks if SAFE_INSTALLER.match(nm)]
        st.append("- Installer files (.apk) in Downloads: %d files, %s; the owner's own app builds among them: %d files, %s" % (len(apks), human_kb(total_apk // 1024), len(own), human_kb(sum(sz for sz, _ in own) // 1024)))
        if total_apk >= 300 * 1024 * 1024:
            flags.append("%s of installer files (.apk) sit in Downloads (%d files): usually safe to delete once the app is installed (the owner decides)." % (human_kb(total_apk // 1024), len(apks)))
    f2 = [l.strip() for l in sec.get("f2fs", "").split("\n") if l.strip().startswith("/sys/")]
    if f2:
        st.append("- F2FS counters: " + "; ".join(f2[:6]))
    em = [l.strip() for l in sec.get("emmc-health", "").split("\n") if l.strip().startswith("/sys/")]
    if em:
        st.append("- eMMC health: " + "; ".join(em[:8]))
    if st:
        lines += ["", "## What fills the storage (diskstats, folder sizes, installers)"] + st

    # ---- compile state
    dex = sec.get("dexopt", "")
    status = {}
    cur = None
    for line in dex.split("\n"):
        m = re.match(r"^\s*\[([A-Za-z0-9_.]+)\]\s*$", line)
        if m:
            cur = m.group(1)
            continue
        m = re.search(r"\[status=([a-z-]+)\]", line)
        if m and cur:
            status.setdefault(cur, m.group(1))
    if status:
        lines += ["", "## Ahead-of-time compile state (dumpsys package dexopt)"]
        counts_by = collections.Counter(status.values())
        lines.append("- Packages by status: " + ", ".join("%s %d" % (k, v) for k, v in counts_by.most_common()))
        key = [p for p in status if p in ("com.tj.launcher", "com.tj.optimizer", "com.android.settings", "com.android.systemui") or p.startswith("app.kestrel.browser")]
        if key:
            lines.append("- Key apps: " + ", ".join("%s=%s" % (p, status[p]) for p in sorted(key)))
        third = [l for l in sec.get("packages-third-party", "").split("\n") if l.startswith("package:")]
        names = [l.rsplit("=", 1)[-1].strip() for l in third]
        names = [n for n in names if n in status]
        if names:
            bad = [n for n in names if status[n] in ("verify", "quicken", "extract", "run-from-apk", "run-from-vdex-fallback")]
            lines.append("- Added (third-party) apps: %d, of which %d are not compiled ahead of time (%s)" % (len(names), len(bad), ", ".join(sorted(bad)[:12])))
            if names and len(bad) * 100 >= 60 * len(names):
                flags.append("Most added apps (%d of %d) are not compiled ahead of time, so they start half-optimised: a candidate for `cmd package compile` (research/BOUNDARIES.md section 4)." % (len(bad), len(names)))

    # ---- packages / background rules / settings
    lines += ["", "## Packages, background rules, settings"]
    sysn = len([l for l in sec.get("packages-system", "").split("\n") if l.startswith("package:")])
    thirdn = len([l for l in sec.get("packages-third-party", "").split("\n") if l.startswith("package:")])
    dis = [l[8:] for l in sec.get("packages-disabled", "").split("\n") if l.startswith("package:")]
    lines.append("- Packages: %d system, %d added, %d disabled%s" % (sysn, thirdn, len(dis), (" (" + ", ".join(sorted(dis)[:15]) + ")") if dis else ""))
    for label, title in (("appops-bg-ignore", "Apps with background running IGNORED"), ("appops-bg-deny", "Apps with background running DENIED")):
        txt = sec.get(label, "").strip()
        lines.append("- %s: %s" % (title, txt.replace("\n", " | ")[:300] if txt else "none listed"))
    lines.append("- Device-idle whitelist (first lines): " + " | ".join(l.strip() for l in sec.get("deviceidle-whitelist", "").split("\n")[:8] if l.strip())[:400])
    a = [sec.get(k, "?").strip() for k in ("anim-window", "anim-transition", "anim-animator")]
    lines.append("- Animation scales (window/transition/animator): %s / %s / %s  (the Launcher owns these)" % tuple(a))
    ds_g, ds_s = sec.get("duraspeed-global", "?").strip(), sec.get("duraspeed-system", "?").strip()
    lines.append("- MediaTek DuraSpeed (setting.duraspeed.enabled): global=%s, system=%s" % (ds_g, ds_s))
    if ds_g == "1" or ds_s == "1":
        flags.append("DuraSpeed (the ROM's own background-app manager) is ON: its effect on speed is unmeasured; see research/BOUNDARIES.md section 3.")
    lines.append("- activity_manager_constants: %s" % sec.get("activity-manager-constants", "?").strip())
    for label in ("speed-keys-global", "speed-keys-system"):
        t = [l.strip() for l in sec.get(label, "").split("\n") if l.strip()]
        if t:
            lines.append("- %s: %s" % (label, "; ".join(t)[:600]))

    out = ["# Tablet survey %s" % date, "", "Saved by `tools/intake.py` from `%s`; private details were redacted before saving (%s). **Read this first, then the raw report beside it.**" % (source, ", ".join("%s x%d" % kv for kv in sorted(counts.items())) or "nothing needed redacting"), ""]
    out += ["## Red flags (read first)"] + (["- " + f for f in flags] if flags else ["- none detected by the automatic rules (that is not the same as no problem: read the numbers)"]) + [""]
    return "\n".join(out + lines) + "\n"


# ---------------------------------------------------------------- main
def next_dir(base, date):
    d = os.path.join(base, date)
    n = 2
    while os.path.exists(d):
        d = os.path.join(base, "%s-%d" % (date, n))
        n += 1
    return d


def main(argv):
    ap = argparse.ArgumentParser(description="Save the tablet survey into the project, redacted.")
    ap.add_argument("report", help="optimizer-report.txt, or - for standard input")
    ap.add_argument("--date", default=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"))
    ap.add_argument("--out", default=os.path.join("research", "tablet"))
    args = ap.parse_args(argv)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date):
        print("refused: --date must look like 2026-11-11")
        return 2
    raw = sys.stdin.buffer.read(MAX_BYTES + 1) if args.report == "-" else open(args.report, "rb").read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        print("refused: the report is over %d MB" % (MAX_BYTES // 1024 // 1024))
        return 2
    text = raw.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")
    if "##### " not in text:
        print("refused: this does not look like an optimizer-report.txt (no '##### label' sections)")
        return 2
    text, counts = redact(text)
    text, masked = mask_download_names(text)
    if masked:
        counts["file names"] = masked
    leak = CREDENTIALS.search(text)
    if leak:
        print("REFUSED, nothing saved: something shaped like a live credential is in the report (%s...). Remove it and run again." % leak.group(0)[:6])
        return 3
    sec = sections(text)
    source = os.path.basename(args.report) if args.report != "-" else "standard input"
    dest = next_dir(args.out, args.date)
    os.makedirs(dest)
    try:
        facts = build_facts(sec, source, os.path.basename(dest), counts)
    except Exception as e:  # the redacted report is still saved; only the digest is missing
        facts = "# Tablet survey %s\n\nThe FACTS digest could not be built (%s: %s). Read optimizer-report.txt beside this file.\n" % (os.path.basename(dest), type(e).__name__, e)
    with open(os.path.join(dest, "optimizer-report.txt"), "w", encoding="utf-8") as f:
        f.write(text)
    with open(os.path.join(dest, "FACTS.md"), "w", encoding="utf-8") as f:
        f.write(facts)
    with open(os.path.join(dest, "INTAKE.txt"), "w", encoding="utf-8") as f:
        f.write("source: %s\ndate: %s\nbytes read: %d\nsections: %d\nredactions: %s\n" % (source, args.date, len(raw), len(sec), counts or "none"))
    with open(os.path.join(args.out, "LATEST.md"), "w", encoding="utf-8") as f:
        f.write("# Latest tablet survey: %s\n\nSaved in the folder `%s/` next to this file. Older surveys stay in their own folders.\n\n" % (os.path.basename(dest), os.path.basename(dest)) + facts)
    flags = [l for l in facts.split("\n") if l.startswith("- ") and facts.index(l) < facts.index("## Identity")]
    print("saved %s (%d sections; redactions: %s; %d red flag line(s))" % (dest, len(sec), counts or "none", len([f for f in flags if "none detected" not in f])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
