#!/usr/bin/env python3
"""Searches public internship lists on GitHub, plus LinkedIn and Indeed, every morning and writes what's new. To change what it looks for, edit the lists in settings.json."""
import csv, datetime, html, io, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
S = json.load(open(os.path.join(HERE, "settings.json"), encoding="utf-8"))
TODAY = datetime.date.today()
START = time.time()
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

def web_jobs():
    """Searches LinkedIn and Indeed with a free tool called JobSpy. It never logs in, so your own accounts aren't involved."""
    W = S.get("linkedin_and_indeed") or {}
    if not W.get("on"): return
    try: from jobspy import scrape_jobs
    except ImportError:
        import importlib, subprocess
        for extra in ([], ["--break-system-packages"]):
            if subprocess.run([sys.executable, "-m", "pip", "install", "-q", *extra, "python-jobspy==1.5.0"], capture_output=True).returncode == 0: break
        importlib.invalidate_caches()
        try: from jobspy import scrape_jobs
        except Exception as e: broken.append(f"LinkedIn and Indeed search didn't install ({type(e).__name__})"); return
    text = lambda x: x if isinstance(x, str) else x.isoformat() if hasattr(x, "isoformat") and x == x else ""  # blanks come back as odd numbers
    for site in W["sites"]:
        n, fails = len(P), 0
        for word in W["search"]:
            if time.time() - START > 270: break  # leaves enough time for everything else
            ask = dict(site_name=[site], search_term=word, location="United States", results_wanted=W["results_each"], hours_old=W["hours_back"], country_indeed="usa", verbose=0)
            if site == "linkedin": ask["job_type"] = "internship"  # Indeed can't use this and a date together
            try:
                for r in scrape_jobs(**ask).to_dict("records"): add(site.title().replace("Linkedin", "LinkedIn"), text(r.get("company")), text(r.get("title")), text(r.get("location")), text(r.get("job_url_direct")) or text(r.get("job_url")), text(r.get("date_posted")))
                fails = 0
            except Exception as e:
                fails += 1
                if fails == 2: broken.append(f"{site} stopped answering today ({type(e).__name__})"); break
            time.sleep(W.get("seconds_between", 4))
        if len(P) == n and not any(b.startswith(site) for b in broken): broken.append(f"{site} gave nothing back today")
        print(f"{len(P)-n:6d}  {site}")
web_jobs()

def check_boards():
    """Looks at a bank's own job board, for roles that are only up for a few days."""
    hits = []
    for b in S.get("watch_boards", []):
        found = {}
        for word in b["search"]:
            finder = f"findReqs;siteNumber={b['site']},keyword={urllib.parse.quote(word)},limit=100,offset=0,sortBy=POSTING_DATES_DESC"
            url = f"https://{b['host']}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations&finder={finder}"
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"}), timeout=60) as r:
                    for q in ((json.load(r).get("items") or [{}])[0].get("requisitionList") or []): found[str(q.get("Id"))] = q
            except Exception as e: broken.append(f"{b['name']} job board, search '{word}' ({type(e).__name__}: {e})")
        ok = [q for q in found.values() if re.search(b["title_has"], q.get("Title") or "", re.I) and not re.search(b["title_skips"], q.get("Title") or "", re.I) and re.search(b["place_has"], (q.get("PrimaryLocation") or "") + " " + (q.get("Title") or ""), re.I)]
        print(f"{b['name']} job board: {len(found)} jobs read, {len(ok)} that you want")
        for q in ok: hits.append(dict(id=f"{b['site']}-{q['Id']}", bank=b["name"], title=q["Title"], loc=q.get("PrimaryLocation") or "", posted=(q.get("PostedDate") or "")[:10], url=f"https://{b['host']}/hcmUI/CandidateExperience/en/sites/{b['site']}/job/{q['Id']}"))
    return hits

board = check_boards()
rx = lambda k: re.compile("|".join(S[k]), re.I)
want, intern, skip, abroad, applied = rx("keep_if_title_has"), rx("must_look_like_internship"), rx("skip_if_title_has"), rx("skip_places"), rx("already_applied")
always = re.compile("|".join(S.get("always_show_companies") or ["^$"]), re.I)
US = re.compile(r"\b(NY|MA|CA|IL|TX|FL|OH|MI|PA|CT|NJ|GA|NC|VA|DC|CO|MN|WI|MO|TN|MD|WA|AZ|IN|RI|NH|UT)\b|new york|boston|miami|chicago|remote", re.I)
def key(p):  # the year stays in, so a 2027 role never borrows details from the 2028 one
    yr = "".join(sorted(set(re.findall(r"20\d\d", p["title"]))))
    return re.sub(r"[^a-z0-9]", "", p["company"].lower())[:14] + "|" + yr + "|" + re.sub(r"[^a-z0-9]", "", re.sub(r"\[.*?\]|\(.*?\)|20\d\d|summer|program|internship|intern", "", p["title"].lower()))[:40]

def year_note(p):
    x = p["cls"] + " " + p["title"]
    if re.search(r"2029|sophomore|rising junior|freshm", x, re.I): return "Yes"
    if re.search(r"20(26|27|28|30)", p["cls"]): return "No, class of " + re.search(r"20\d\d", p["cls"]).group(0)
    return "Check"

# ---- opens a posting and reads it, so you don't have to
def fetch(url, js=True):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json" if js else "text/html"}), timeout=25) as r:
        t = r.read().decode("utf-8", "ignore"); return (json.loads(t) if js else t), r.geturl()

def plain(x): return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(str(x or ""))))).strip()

opened = {}
def read_posting(url, hop=0):
    """Gives back ('open', its text), ('closed', '') or ('?', '')."""
    if url in opened: return opened[url]
    if time.time() - START > 480: return ("?", "")  # 8 minutes is enough, the rest wait for tomorrow
    out = ("?", "")
    try:
        m = re.search(r"greenhouse\.io/(?:embed/job_app\?for=)?([\w-]+)/jobs/(\d+)", url)
        l = re.search(r"jobs\.lever\.co/([\w.-]+)/([0-9a-f-]{36})", url)
        a = re.search(r"jobs\.ashbyhq\.com/([^/?]+)/([0-9a-f-]{36})", url)
        w = re.search(r"https://([\w-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Za-z]{2}/)?([^/]+)/(job/[^?]+)", url)
        if m: out = ("open", plain(fetch(f"https://boards-api.greenhouse.io/v1/boards/{m[1]}/jobs/{m[2]}")[0].get("content")))
        elif l:
            d = fetch(f"https://api.lever.co/v0/postings/{l[1]}/{l[2]}")[0]
            out = ("open", plain(" ".join([str(d.get("descriptionPlain") or d.get("description") or ""), str(d.get("additionalPlain") or d.get("additional") or "")] + [str(x.get("text")) + " " + str(x.get("content")) for x in d.get("lists") or []])))
        elif a:
            j = [x for x in fetch(f"https://api.ashbyhq.com/posting-api/job-board/{a[1]}")[0].get("jobs") or [] if x.get("id") == a[2]]
            out = ("open", plain(j[0].get("descriptionPlain") or j[0].get("descriptionHtml"))) if j else ("closed", "")
        elif w: out = ("open", plain(((fetch(f"https://{w[1]}.{w[2]}.myworkdayjobs.com/wday/cxs/{w[1]}/{w[3]}/{w[4]}")[0].get("jobPostingInfo") or {}).get("jobDescription"))))
        elif re.search(r"simplify\.jobs/jobs/click|icims\.com", url) and hop == 0:
            t, end = fetch(url + ("&" if "?" in url else "?") + "in_iframe=1" if "icims" in url else url, js=False)
            if "icims" in url: out = ("closed", "") if re.search(r"no longer (?:available|accepting)|has been (?:filled|closed)|position is closed", t, re.I) else ("open", plain(re.sub(r"(?s)<(script|style).*?</\1>", " ", t)))
            elif end != url: out = read_posting(end, 1)
    except urllib.error.HTTPError as e:
        if e.code in (404, 410): out = ("closed", "")
    except Exception: pass
    opened[url] = out
    return out

MY = str(S.get("i_graduate", 2029)); SOON = r"(?:20)?(?:2[678])"
def judge(t):
    """Reads who can apply. Says Yes or No only when the posting is clear about it."""
    t = t.lower().replace("\u2013", "-").replace("\u2014", "-")
    g = re.search(r"(\d\.\d{1,2})\s*(?:/\s*4\.0+\s*)?(?:cumulative\s*)?(?:gpa|or (?:higher|above|better))|gpa[^.\d]{0,40}(\d\.\d{1,2})", t); gpa = next((x for x in (g.groups() if g else ()) if x), "")
    tail = f", needs a {gpa} GPA" if gpa and 2 <= float(gpa) <= 4 else ""
    if gpa and float(gpa) > float(S.get("my_gpa", 4)) and float(gpa) <= 4 and not re.search(r"prefer", t[max(0, g.start() - 60): g.end() + 40]): return "No" + tail
    mine = re.search(rf"\b{MY}\b|december (?:20)?{int(MY[-2:]) - 1}\b|rising (?:college )?juniors?\b|(?:current|college|be a) sophomores?|sophomores? (?:and|or|through|/)|(?:entering|going into|starting) (?:your |their |his or her )?junior\b", t)
    if mine: return "Yes" + tail
    if re.search(rf"graduat[^.]{{0,90}}(?:december (?:20)?27|(?:spring|may|june|summer) (?:20)?28)|within (?:twelve|12|one) (?:months?|year)|(?:current|rising college|a) (?:undergraduate |college )?juniors?\b|rising seniors?|penultimate|mba (?:candidate|student|program)s? (?:required|only)|\bjd\b[^.]{{0,30}}candidate", t): return "No, for people graduating sooner"
    return "Check" + tail

best = {}
for p in P:
    t = p["title"]
    if not (want.search(t) or always.search(p["company"])) or not intern.search(t + " " + p["area"]) or skip.search(t): continue
    if abroad.search(p["loc"]) and not US.search(p["loc"]): continue
    if re.match(r"20(1\d|2[0-5])", p["posted"]) or re.search(r"20(1\d|2[0-5])", t): continue  # years old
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
fits = [p for p in new if not p["ok"].startswith("No") and not p["applied"] and p["score"] >= S["smallest_score_to_email"]]
cap = S["most_roles_per_email"]; keepers = []; tried = 0
for p in ([] if first else fits):  # opens the best new ones until the email is full
    if len(keepers) >= cap or tried >= S.get("postings_to_open", 120): break
    tried += 1; st, text = read_posting(p["url"])
    if st == "closed": p["ok"] = "No, it's closed"; continue
    if text: p["ok"] = judge(text); p["read"] = True
    if not p["ok"].startswith("No"): keepers.append(p)
later = set() if first else {p["key"] for p in fits[tried:]}  # too many for one email, so they come tomorrow
for p in rows:
    if p["key"] not in later: seen.setdefault(p["key"], TODAY.isoformat())
json.dump(seen, open(seen_file, "w"), indent=0, sort_keys=True)
with open(os.path.join(HERE, "data", "roles.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["Company", "Role", "Where", "Can a sophomore apply?", "Apply by", "Posted", "First seen", "Score", "Link"])
    for p in rows: w.writerow([p["company"], p["title"], p["loc"], p["ok"], p["deadline"], p["posted"], seen.get(p["key"], TODAY.isoformat()), p["score"], p["url"]])

def load(name): 
    p = os.path.join(HERE, "data", name)
    return json.load(open(p)) if os.path.exists(p) else {}
known = load("boards.json"); hot = [h for h in board if h["id"] not in known]
for h in board: known.setdefault(h["id"], TODAY.isoformat())
json.dump(known, open(os.path.join(HERE, "data", "boards.json"), "w"), indent=0)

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
show = fits[:cap] if first else keepers
out = []
if hot:
    out.append("## Just opened, apply today\n")
    for h in hot: out.append(f"- **{h['bank']}**: [{h['title']}]({h['url']}), {h['loc']}. Their postings have only stayed up about 5 days.")
    out.append("")
if soon:
    out.append("## Dates coming up\n")
    for n, r, w in soon: out.append(f"- **{r['firm']}** ({r['what']}) {'closes' if r['kind']=='closes' else 'usually opens'} **{w}**, {r['date']}. {r['note']}".rstrip())
if show and not first: out += ["\n## New today\n", HEAD] + [line(p) for p in show]
body = "\n".join(out).strip()
open(os.path.join(HERE, "today.md"), "w", encoding="utf-8").write(body + ("\n" if body else ""))
open(os.path.join(HERE, "title.txt"), "w", encoding="utf-8").write((f"{hot[0]['bank']} just opened. " if hot else "") + f"{len(show) if not first else 0} new internships, {len(soon)} dates coming up ({TODAY:%b} {TODAY.day})")
for p in rows[: S.get("postings_to_recheck", 80)]:  # keeps the main list honest
    st, text = read_posting(p["url"])
    if st == "closed": p["ok"] = "No, it's closed"
    elif text: p["ok"] = judge(text)
good = [p for p in rows if not p["ok"].startswith("No")]
with open(os.path.join(HERE, "README.md"), "w", encoding="utf-8") as f:
    f.write(f"# Internship finder\n\nLast search: {TODAY:%B} {TODAY.day}, {TODAY.year}. {len(P):,} jobs checked, {len(good)} fit. The full list is in `data/roles.csv`, and setup steps are in `SETUP.md`.\n\n{HEAD}\n" + "\n".join(line(p) for p in good[:150]) + "\n")
    if broken: f.write("\n## Lists that didn't load today\n\n" + "\n".join("- " + b for b in broken) + "\n")
print(f"\n{len(P):,} jobs read, {len(rows)} fit your settings, {len(new)} not seen before, {len(show)} in today's email, {len(soon)} dates coming up, {len(hot)} just opened on a bank's own board, {sum(v[0] != '?' for v in opened.values())} postings opened and read")
if broken: print("Didn't load:", *broken, sep="\n  ")
if not P: sys.exit("No lists loaded, so nothing was saved.")
