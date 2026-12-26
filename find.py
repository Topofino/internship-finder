#!/usr/bin/env python3
"""Searches public internship lists on GitHub every morning and writes what's new.
No installs needed. To change what it looks for, edit the lists in settings.json."""
import csv, datetime, html, io, json, os, re, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
S = json.load(open(os.path.join(HERE, "settings.json"), encoding="utf-8"))
TODAY = datetime.date.today()
P, broken = [], []

def get(repo, path):
    url = f"https://raw.githubusercontent.com/{repo}/HEAD/{path}"
    for _ in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "internship-finder"}), timeout=60) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            err = e
    broken.append(f"{repo}/{path} ({err})")
    return ""

def add(src, company, title, loc="", url="", posted="", cls="", deadline="", area=""):
    clean = lambda x: re.sub(r"\s+", " ", html.unescape(str(x or ""))).strip(" *")
    title = clean(title); m = re.search(r"\s*[·|,-]?\s*closes ([A-Z][a-z]{2,8} \d{1,2})\s*$", title)
    if m: title, deadline = title[:m.start()], deadline or m.group(1)
    if company and title and str(url).startswith("http"):
        P.append(dict(src=src, company=clean(company), title=clean(title), loc=clean(loc), url=str(url).split("?utm")[0].split("&utm")[0], posted=str(posted or "")[:10], cls=clean(cls), deadline=clean(deadline), area=clean(area)))

def table(text, src):
    hdr, last = None, ""
    strip = lambda s: re.sub(r"<[^>]+>", " ", re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s))).replace("\\|", "|")
    for l in text.splitlines():
        if not l.startswith("|"): continue
        c = [z.strip() for z in re.split(r"(?<!\\)\|", l.strip().strip("|"))]
        if set("".join(c)) <= set("-: "): continue
        low = [z.lower().strip("* ") for z in c]
        if any(z in ("company", "employer", "firm", "organization") for z in low): hdr = low; continue
        if not hdr or len(c) < 3: continue
        r = dict(zip(hdr, c)); g = lambda *k: next((r[x] for x in k if r.get(x)), "")
        co = strip(g("company", "employer", "firm", "organization")).strip(" *"); roles = g("roles")
        if co in ("↳", "", '"', "〃"): co = last  # same company as the row above
        last = co
        if roles:  # several roles in one cell
            for t, u in re.findall(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", roles): add(src, co, t, g("location", "locations"), u, g("posted"), g("class", "class year", "grad year"), g("closes", "deadline"))
            continue
        urls = re.findall(r"\((https?://[^)\s]+)\)", l) + re.findall(r'href="(https?://[^"]+)"', l)
        urls = [u for u in urls if not re.search(r"/firms/|/companies/|\.(png|svg|jpg)|shields\.io", u)] or urls
        add(src, co, strip(g("role", "position", "title", "internship", "program")), strip(g("location", "locations")), urls[-1] if urls else "", strip(g("posted", "date posted", "age", "opened")), strip(g("class", "class year", "grad year", "class of")), strip(g("closes", "deadline")), g("area", "division"))

for src in S["lists"]:
    repo, path = src["repo"], src["file"]; t = get(repo, path); n = len(P); tag = repo.split("/")[0]
    if not t: continue
    try:
        if path.endswith(".csv"):
            for r in csv.DictReader(io.StringIO(t)):
                if r.get("countries") and "United States" not in r["countries"]: continue
                add(tag, r.get("company"), r.get("title"), r.get("locations") or r.get("location"), r.get("url"), r.get("posted"))
        elif path.endswith(".json"):
            d = json.loads(t); d = d if isinstance(d, list) else d.get("jobs") or next(iter(d.values()))
            for r in d:
                j = r["job"] if isinstance(r.get("job"), dict) else r
                loc = j.get("locations") or j.get("location") or ""
                add(tag, j.get("company") or j.get("company_name"), j.get("title"), loc if isinstance(loc, str) else "; ".join(map(str, loc)), j.get("apply_url") or j.get("url"), j.get("posted") or j.get("posted_at") or r.get("first_seen"), area=j.get("category") or "")
        else: table(t, tag)
    except Exception as e: broken.append(f"{repo}/{path} ({type(e).__name__}: {e})")
    print(f"{len(P)-n:6d}  {repo}/{path}")

rx = lambda k: re.compile("|".join(S[k]), re.I)
want, intern, skip, abroad, applied = rx("keep_if_title_has"), rx("must_look_like_internship"), rx("skip_if_title_has"), rx("skip_places"), rx("already_applied")
US = re.compile(r"\b(NY|MA|CA|IL|TX|FL|OH|MI|PA|CT|NJ|GA|NC|VA|DC|CO|MN|WI|MO|TN|MD|WA|AZ|IN|RI|NH|UT)\b|new york|boston|miami|chicago|remote", re.I)
def key(p):  # the year stays in, so a 2027 role never borrows details from the 2028 one
    yr = "".join(sorted(set(re.findall(r"20\d\d", p["title"]))))
    return re.sub(r"[^a-z0-9]", "", p["company"].lower())[:14] + "|" + yr + "|" + re.sub(r"[^a-z0-9]", "", re.sub(r"\[.*?\]|\(.*?\)|20\d\d|summer|program|internship|intern", "", p["title"].lower()))[:40]

def year_note(p):
    x = p["cls"] + " " + p["title"]
    if re.search(r"2029|sophomore|rising junior|freshm", x, re.I): return "Yes"
    if re.search(r"20(26|27|28|30)", p["cls"]): return "No, class of " + re.search(r"20\d\d", p["cls"]).group(0)
    return "Check"

best = {}
for p in P:
    t = p["title"]
    if not want.search(t) or not intern.search(t + " " + p["area"]) or skip.search(t): continue
    if abroad.search(p["loc"]) and not US.search(p["loc"]): continue
    k = key(p); o = best.setdefault(k, dict(p, key=k))
    for f in ("cls", "deadline", "posted", "loc"):
        if not o[f] and p[f]: o[f] = p[f]
for p in best.values():
    x = p["title"] + " " + p["company"]; p["ok"] = year_note(p); s = 0
    for pat, pts in S["points"].items():
        if re.search(pat, x + " " + p["loc"], re.I): s += pts
    p["score"] = s + {"Yes": 6, "Check": 0}.get(p["ok"], -12) - (3 if applied.search(p["company"]) else 0)
    p["applied"] = bool(applied.search(p["company"]))

seen_file = os.path.join(HERE, "data", "seen.json")
seen = json.load(open(seen_file)) if os.path.exists(seen_file) else {}
rows = sorted(best.values(), key=lambda p: (-p["score"], p["company"].lower()))
new = [p for p in rows if p["key"] not in seen]
first = not seen
for p in rows: seen.setdefault(p["key"], TODAY.isoformat())
json.dump(seen, open(seen_file, "w"), indent=0, sort_keys=True)
with open(os.path.join(HERE, "data", "roles.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["Company", "Role", "Where", "Can a sophomore apply?", "Apply by", "Posted", "First seen", "Score", "Link"])
    for p in rows: w.writerow([p["company"], p["title"], p["loc"], p["ok"], p["deadline"], p["posted"], seen[p["key"]], p["score"], p["url"]])

soon = []
for r in csv.DictReader(open(os.path.join(HERE, "calendar.csv"), encoding="utf-8")):
    try: d = datetime.date.fromisoformat(r["date"])
    except ValueError: continue
    n = (d - TODAY).days
    if (r["kind"] == "closes" and n in (5, 3, 2, 1, 0)) or (r["kind"] == "opens" and n in (3, 0)):
        soon.append((n, r, "today" if n == 0 else "tomorrow" if n == 1 else f"in {n} days"))
soon.sort(key=lambda z: z[0])

esc = lambda s: str(s).replace("|", "/").replace("\n", " ")
def line(p): return f"| [{esc(p['title'])[:90]}]({p['url']}) | {esc(p['company'])} | {esc(p['loc'])[:40]} | {p['ok']} | {esc(p['deadline']) or 'Not shown'} |"
HEAD = "| Role | Company | Where | Can a sophomore apply? | Apply by |\n|---|---|---|---|---|"
show = [p for p in new if not p["ok"].startswith("No") and not p["applied"] and p["score"] >= S["smallest_score_to_email"]][: S["most_roles_per_email"]]
out = []
if soon:
    out.append("## Dates coming up\n")
    for n, r, w in soon: out.append(f"- **{r['firm']}** ({r['what']}) {'closes' if r['kind']=='closes' else 'usually opens'} **{w}**, {r['date']}. {r['note']}".rstrip())
if show and not first: out += ["\n## New today\n", HEAD] + [line(p) for p in show]
body = "\n".join(out).strip()
open(os.path.join(HERE, "today.md"), "w", encoding="utf-8").write(body + ("\n" if body else ""))
open(os.path.join(HERE, "title.txt"), "w", encoding="utf-8").write(f"{len(show) if not first else 0} new internships, {len(soon)} dates coming up ({TODAY:%b} {TODAY.day})")
good = [p for p in rows if not p["ok"].startswith("No")]
with open(os.path.join(HERE, "README.md"), "w", encoding="utf-8") as f:
    f.write(f"# Internship finder\n\nLast search: {TODAY:%B} {TODAY.day}, {TODAY.year}. {len(P):,} jobs checked, {len(good)} fit. The full list is in `data/roles.csv`, and setup steps are in `SETUP.md`.\n\n{HEAD}\n" + "\n".join(line(p) for p in good[:150]) + "\n")
    if broken: f.write("\n## Lists that didn't load today\n\n" + "\n".join("- " + b for b in broken) + "\n")
print(f"\n{len(P):,} jobs read, {len(rows)} fit your settings, {len(new)} not seen before, {len(show)} in today's email, {len(soon)} dates coming up")
if broken: print("Didn't load:", *broken, sep="\n  ")
if not P: sys.exit("No lists loaded, so nothing was saved.")
