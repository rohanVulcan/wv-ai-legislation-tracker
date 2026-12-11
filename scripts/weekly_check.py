#!/usr/bin/env python3
"""Weekly check of West Virginia AI bills against the Legislature's bill-status pages.

Run from the repository root. Writes alerts/latest.json, alerts/history.json,
feed.xml, and prints an alert body to alerts/latest.md.
"""
import json, re, urllib.request, urllib.error, datetime, os, sys
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
UA = "WV-AI-bill-tracker/1.0 (state-agency legislative tracker; +https://www.wvlegislature.gov)"
TODAY = datetime.date.today()
# Week starts Monday.
WEEK_OF = TODAY - datetime.timedelta(days=TODAY.weekday())

AI_TITLE = re.compile(
    r"artific|deep[\s-]?fake|synthetic media|chatbot|facial recog|"
    r"\bAI\b|computer-generated|fabricated intimate",
    re.I,
)
AI_TEXT = re.compile(
    r"artificial intelligence|deep[\s-]?fake|synthetic media|\bchatbot\b|"
    r"AI-generated|AI generated|AI tool|AI algorithm|fabricated intimate|"
    r"facial recognition",
    re.I,
)

def fetch(url, timeout=45):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return resp.status, raw.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        return 0, "ERROR " + str(e)

def strip(html):
    text = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.I)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("&nbsp;", " ").replace("&#160;", " ")
    return re.sub(r"\s+", " ", text)

def history_url(item):
    return item["url"]

def parse_last_action(html, item):
    """Return (date YYYY-MM-DD or '', description) from the actions table, latest dated row."""
    # Official pages list actions newest first in the first actions table.
    rows = re.findall(
        r"<tr>\s*<td[^>]*>\s*([HS])\s*</td>\s*<td[^>]*>\s*([^<]+?)\s*</td>\s*<td[^>]*>\s*(\d{2}/\d{2}/\d{2})\s*</td>",
        html, re.I,
    )
    if not rows:
        # resolution pages sometimes omit a chamber cell pattern; fall back to stored value
        return item.get("last_action_date", ""), item.get("last_action", ""), False
    # first dated row is the latest
    chamber, desc, dt = rows[0]
    desc = re.sub(r"\s+", " ", desc).strip()
    mm, dd, yy = dt.split("/")
    year = 2000 + int(yy)
    iso = f"{year:04d}-{int(mm):02d}-{int(dd):02d}"
    changed = iso != item.get("last_action_date") or desc != item.get("last_action")
    return iso, f"{chamber} {desc}", changed

def all_bills_url(year, session):
    return (
        "https://www.wvlegislature.gov/bill_status/Bills_all_bills.cfm"
        f"?year={year}&sessiontype={session}&btype=bill"
    )

def parse_bill_list(html):
    out = []
    for m in re.finditer(
        r'Bills_history\.cfm\?input=(\d+)&year=(\d+)&sessiontype=([^"&]+)&btype=bill"[^>]*>\s*([^<]+)</a>\s*</td>\s*<td[^>]*>\s*([^<]*)',
        html, re.I,
    ):
        num, year, session, label, title = m.groups()
        label = re.sub(r"\s+", " ", label).strip()
        title = re.sub(r"\s+", " ", title).strip()
        out.append({"number": label, "num": num, "year": int(year), "session": session, "title": title})
    return out

def main():
    data = json.load(open("bills.json"))
    actions = []
    errors = []
    tracked = data["bills"] + data.get("resolutions", [])
    for item in tracked:
        status, html = fetch(item["url"])
        if status != 200 or not html or html.startswith("ERROR"):
            errors.append(f"{item['bill_number']}: could not read official page (HTTP {status})")
            continue
        iso, desc, _changed = parse_last_action(html, item)
        stored = item.get("last_action_date") or ""
        # Alert only when the official page shows a later dated action than the tracker.
        if iso and stored and iso > stored:
            actions.append(
                f"{item['bill_number']} ({item['session']}): {desc} on {iso} "
                f"(tracker previously showed {stored} — {item.get('last_action')}). "
                f"{item['url']}"
            )
            item["last_action_date"] = iso
            item["last_action"] = desc
            item["status_detail"] = (item.get("status_detail") or "") + f" Updated by weekly check on {TODAY.isoformat()}: {desc}."

    # New bills: 2027 regular, and any special-session lists, plus current year if a new regular list appears.
    known = {b["bill_number"].replace(" ", "") + "|" + str(b["year"]) for b in tracked}
    # also known from a scanned file
    scanned_path = "data/seen_bills.json"
    os.makedirs("data", exist_ok=True)
    seen = set(json.load(open(scanned_path))) if os.path.exists(scanned_path) else set()
    new_ai = []
    sessions_checked = []
    years = sorted({TODAY.year, TODAY.year + 1, 2027})
    session_types = ["RS", "1X", "2X", "3X"]
    for year in years:
        for st in session_types:
            if st != "RS" and year < TODAY.year:
                continue
            url = all_bills_url(year, st)
            status, html = fetch(url)
            label = f"{year} {st}"
            if status != 200:
                sessions_checked.append(f"{label}: HTTP {status}")
                continue
            bills = parse_bill_list(html)
            if not bills:
                sessions_checked.append(f"{label}: no bill list posted")
                continue
            sessions_checked.append(f"{label}: {len(bills)} bills posted")
            for b in bills:
                key = b["number"].replace(" ", "") + "|" + str(b["year"]) + "|" + b["session"]
                already = key in seen or any(
                    x["bill_number"].replace(" ", "") == b["number"].replace(" ", "") and int(x["year"]) == int(b["year"])
                    for x in tracked
                )
                seen.add(key)
                if already:
                    continue
                # A 2025 or 2026 regular-session bill that is not already tracked is still
                # worth a look, but only if it was not in the baseline list. The seen file
                # is that baseline. New alerts are for bills absent from it: 2027 filings,
                # special-session bills, and anything introduced after this tracker was built.
                title_hit = bool(AI_TITLE.search(b["title"]))
                text_hit = False
                snippet = ""
                # Text-scan only bills whose titles do not already settle the question,
                # and only for 2027+ or special sessions, to keep the weekly job short.
                if (not title_hit) and (b["year"] >= 2027 or b["session"] != "RS"):
                    kind = "sb" if b["number"].upper().startswith("SB") else "hb"
                    turl = (
                        "https://www.wvlegislature.gov/bill_status/bills_text.cfm"
                        f"?billdoc={kind}{b['num']}%20intr.htm&yr={b['year']}&sesstype={b['session']}&i={b['num']}"
                    )
                    ts, thtml = fetch(turl)
                    if ts == 200:
                        plain = strip(thtml)
                        m = AI_TEXT.search(plain)
                        if m:
                            text_hit = True
                            snippet = plain[max(0, m.start()-60):m.end()+80]
                if title_hit or text_hit:
                    page = (
                        "https://www.wvlegislature.gov/Bill_Status/Bills_history.cfm"
                        f"?input={b['num']}&year={b['year']}&sessiontype={b['session']}&btype=bill"
                    )
                    why = "title" if title_hit else "bill text"
                    new_ai.append(f"{b['number']} ({b['year']} {b['session']}) — {b['title']} [{why}] {page}")

    json.dump(sorted(seen), open(scanned_path, "w"), indent=2)
    json.dump(data, open("bills.json", "w"), indent=2)

    if actions:
        action_line = "; ".join(actions)
    else:
        action_line = "None."
    if new_ai:
        new_line = "; ".join(new_ai)
    else:
        new_line = "None."
    summary = (
        f"Checked {len(tracked)} tracked measures on {TODAY.isoformat()}. "
        + " ".join(sessions_checked)
    )
    if errors:
        summary += " Read errors: " + "; ".join(errors)

    alert = {
        "week_of": WEEK_OF.isoformat(),
        "checked": TODAY.isoformat(),
        "actions": actions,
        "new_bills": new_ai,
        "sessions_checked": sessions_checked,
        "errors": errors,
        "summary": summary,
    }
    os.makedirs("alerts", exist_ok=True)
    json.dump(alert, open("alerts/latest.json", "w"), indent=2)
    hist_path = "alerts/history.json"
    hist = json.load(open(hist_path)) if os.path.exists(hist_path) else []
    hist = [h for h in hist if h.get("week_of") != alert["week_of"]]
    hist.append(alert)
    json.dump(hist, open(hist_path, "w"), indent=2)

    md = []
    md.append(f"# West Virginia AI bill alert — week of {WEEK_OF.isoformat()}")
    md.append("")
    md.append(f"Checked {TODAY.isoformat()} against the West Virginia Legislature bill-status system.")
    md.append("")
    md.append("## Tracked bills with a new action")
    md.append(action_line if actions else "None.")
    md.append("")
    md.append("## New AI bills filed")
    md.append("Includes any new AI bill for the 2027 regular session and any special session.")
    md.append("")
    if new_ai:
        for line in new_ai:
            md.append(f"- {line}")
    else:
        md.append("None.")
    md.append("")
    md.append("## Sessions checked")
    for line in sessions_checked:
        md.append(f"- {line}")
    if errors:
        md.append("")
        md.append("## Pages that could not be read")
        for line in errors:
            md.append(f"- {line}")
    md.append("")
    md.append("Dashboard: https://rohanvulcan.github.io/wv-ai-legislation-tracker/")
    md.append("Official source: https://www.wvlegislature.gov/bill_status/bill_status.cfm")
    body = "\n".join(md) + "\n"
    open("alerts/latest.md", "w").write(body)
    open(f"alerts/{WEEK_OF.isoformat()}.md", "w").write(body)

    # RSS
    items = []
    for h in reversed(hist[-12:]):
        title = "WV AI bill alert — week of " + h["week_of"]
        if h.get("actions") or h.get("new_bills"):
            title += " — updates"
        else:
            title += " — no new actions"
        desc = "New actions: " + ("; ".join(h.get("actions") or []) or "None.")
        desc += " New AI bills: " + ("; ".join(h.get("new_bills") or []) or "None.")
        items.append((title, h["checked"], desc))
    rss_items = []
    for title, checked, desc in items:
        rss_items.append(
            "<item><title>" + _xml(title) + "</title>"
            "<pubDate>" + checked + "</pubDate>"
            "<description>" + _xml(desc) + "</description></item>"
        )
    rss = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0"><channel>'
        '<title>West Virginia AI legislation weekly alert</title>'
        '<description>New actions on tracked AI bills, and any new AI bill filed for the 2027 regular session.</description>'
        '<link>https://www.wvlegislature.gov/bill_status/bill_status.cfm</link>'
        + "".join(rss_items) +
        '</channel></rss>\n'
    )
    open("feed.xml", "w").write(rss)
    open("alerts/LAST_CHECKED.txt", "w").write(TODAY.isoformat() + "\n")
    print(body)
    return 0

def _xml(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


if __name__ == "__main__":
    sys.exit(main())
