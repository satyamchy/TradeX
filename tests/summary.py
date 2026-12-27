from collections import defaultdict
from html import escape
import json
import xml.etree.ElementTree as ET


def write(out, mode, errors, seconds):
    modules = defaultdict(lambda: [0, 0, 0])
    details = []
    setup_errors = 0
    for file in out.glob("*.xml"):
        for t in ET.parse(file).iter("testcase"):
            key = file.stem + " / " + t.get("classname", "")
            bad = t.findall("failure") + t.findall("error")
            setup_errors += int(t.find("error") is not None)
            modules[key][1 if bad else 2 if t.find("skipped") is not None else 0] += 1
            for item in bad:
                details.append(
                    f"<details><summary>{escape(t.get('name', ''))}</summary><pre>{escape(item.text or item.get('message', ''))}</pre></details>"
                )
    p, f, s = map(sum, zip([0, 0, 0], *modules.values()))
    page = f"""<!doctype html><meta charset=utf-8><title>TradeX regression</title>
<style>body{{font:16px system-ui;margin:4% auto;width:90%;color:#17304b}}td,th{{padding:6px;border-bottom:1px solid #ddd;text-align:left}}pre{{white-space:pre-wrap}}img{{width:40%}}a{{margin-right:1em}}</style>
<h1>TradeX / {mode}</h1>{seconds:.1f}s · {p + f + s} total · {p} passed · {f} failed (including {setup_errors} errors) · {s} skipped
<p>Failed commands: {", ".join(errors) or "none"}</p>
<table><tr><th>Module<th>Passed<th>Failed<th>Skipped"""
    for key, (a, b, c) in sorted(modules.items()):
        page += f"<tr><td>{escape(key)}<td>{a}<td>{b}<td>{c}"
    page += "</table><h2>Line coverage</h2>"
    for name, file in [
        ("Python", "python.json"),
        ("Frontend", "coverage/coverage-summary.json"),
    ]:
        value = "unavailable"
        if (out / file).exists():
            data = json.loads((out / file).read_text(encoding="utf8"))
            value = (
                str(
                    round(data["totals"]["percent_covered"], 2)
                    if name == "Python"
                    else data["total"]["lines"]["pct"]
                )
                + "%"
            )
        page += f"<p>{name} {value}</p>"
    page += "<h2>API coverage</h2>"
    if (out / "api.json").exists():
        api = json.loads((out / "api.json").read_text())
        successful = sum(any(x == 101 or 200 <= x < 400 for x in v) for v in api.values())
        page += f"{sum(bool(v) for v in api.values())}/{len(api)} observed · {successful} with HTTP success, redirect or socket handshake"
        timings=json.loads((out/"timings.json").read_text()) if (out/"timings.json").exists() else {}
        page += "<table><tr><th>Endpoint<th>Observed statuses<th>Coverage<th>HTTP requests<th>Max ms"
        for key, status in sorted(api.items(), key=lambda pair: pair[1]):
            label = "UNTESTED" if not status else "ERROR OBSERVED" if any(x>=500 for x in status) else (
                "SUCCESS OBSERVED" if any(x==101 or 200<=x<400 for x in status) else "REJECTION ONLY")
            timing=timings.get(key,{})
            page += f"<tr><td>{escape(key)}<td>{status}<td>{label}<td>{timing.get('requests','-')}<td>{timing.get('max_ms') or '-'}"
        page += "</table>"
    else:
        page += "Unavailable"
    page += (
        "<h2>Gaps</h2>Rejection alone leaves business behavior unverified. Navigation does not exercise every form. The DEMO journey uses both browser and API steps. Automated entry approval is tested separately. Live integrations excluded.<h2>Diagnostics</h2>"
        + "".join(details)
    )
    for path in out.rglob("*"):
        if path.suffix in (".png", ".zip", ".log", ".xml"):
            link = escape(path.relative_to(out).as_posix())
            page += f'<a href="{link}">{link}</a>'
            if path.suffix == ".png":
                page += f'<img src="{link}">'
    (out / "index.html").write_text(page, encoding="utf8")
    print(out / "index.html")
