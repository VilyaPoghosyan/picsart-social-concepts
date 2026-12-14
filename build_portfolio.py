#!/usr/bin/env python3
"""Weekly portfolio 1-pager (portfolio/index.html + portfolio/portfolio.png): every brand's purpose and concept,
the week's numbers with the change on the week before, and the overall totals since Oct 15, in six classes from
reach to conversion, with one chart of total reach over the whole run.

Tigran's brief (2026-11-06): one short page as a portfolio, each brand with its purpose and concept, current numbers,
updated and shared every week: overall numbers, week-over-week change, impressions and conversions in the product.
Vilya (2026-11-06): overall first, then the week, as separate sections (Tigran's order), one chart of overall reach (impressions), refreshed every Monday at 11:30.

Numbers come from two places:
  reach, audience, engagement   the refreshed brand report (summary/<brand>/index.html via build_exec.brand_numbers).
                                Views are totals, so a week's views = today's total minus the total 7 days earlier.
                                Past days are read from this repo's git history (last report commit on or before that day).
  visits, used AI, converted    Argus only, written by the Monday task to
                                ~/vilya-ai/context/reports/conversion/weekly/<report day>.json (shape: see the 2026-11-06 file)
  AI influencers                onepagers/influencers.json (bin/influencer_stats.py: Instagram insights views and saves +
                                shares; followers only from a logged-in profile read, else pending).
                                Same rows, totals and chart as the brands; their link taps read the conversion file
                                under the utm_campaign key (granny_ofik, ...) and show "-" until Argus has counted them.

Run (after bin/brand_summary_weekly.py and the conversion file): python3 onepagers/build_portfolio.py --png [--publish]
Reads local files and git history. --publish commits only the portfolio files, pushes to GitHub Pages
(https://vilyapoghosyan.github.io/picsart-social-concepts/portfolio/) and checks the live page shows today's update.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import build_exec as be
import funnel

HERE = Path(__file__).resolve().parent
OUT = HERE / "portfolio"
KIT = Path.home() / ".claude/skills/picsart-product-design/assets"
CONV = Path.home() / "vilya-ai/context/reports/conversion/weekly"
FUNNEL = Path.home() / "vilya-ai/context/reports/conversion/funnel"  # Instagram + Argus funnel steps per report day
START = date(2026, 10, 15)  # official start of the run (Vilya, 2026-11-06); earlier posts are left out of every number
CUT = datetime(2026, 10, 14, 20, 0, tzinfo=timezone.utc)  # Oct 15 00:00 Yerevan
E = html.escape

# Why each brand exists, in one line. The concept line comes from build_exec.BRANDS.
PURPOSE = {
    "reelo": "Mass reach: show what Picsart video AI makes for families and pet lovers.",
    "microdramas": "A loyal audience that follows a story, and taps through to make its own.",
    "dwell": "Home and interior lovers who save ideas, on Instagram, TikTok and Pinterest.",
    "faceless": "Creators who want to earn money with AI content made in Picsart.",
    "listed": "Online sellers who need better product photos, fixed in Picsart.",
    "granny_ofik": "Reach through a character people follow for her: a savage 84-year-old with her dog Baron.",
    "aisha_hadid": "Reach through a character people follow for her: a fishing-town girl who turns every trend into a runway.",
    "rich_ronnie": "Reach through a character people follow for him: a loud, gold-covered uncle who shows off his money.",
    "ballerina": "Reach through a character people follow for her: a stunning ballerina who finishes giant food.",
    "pingi": "Reach through a character people follow for her: a cute-but-angry baby penguin living relatable adult life.",
    "rich_lolita": "Reach through a character people follow for her: Rich Ronnie's trillionaire red-haired wife and her luxury life.",
    "rich_johnny": "Reach through a character people follow for him: a loud, flashy show-off who lives to flex his money.",
    "dolly": "Reach through a character people follow for her: a baby-doll faced girl on dance, beauty and fashion trends.",
    "strong_arthur": "Reach through a character people follow for him: a grandpa with impossible strength in the gym and beyond.",
    "big_hands_boris": "Reach through a character people follow for him: a deadpan street-food cook with giant hands.",
    "fruit_drama": "Reach through a story people follow: short dramas where every character is a fruit with a price tag.",
}

# The AI influencer accounts (Instagram only, no Picsart branding, ADR 0006). slug = their bio-link utm_campaign.
INFLUENCERS = [
    dict(slug="granny_ofik", handle="granny.ofik", name="Granny Ofik", launched=date(2026, 11, 10),
         concept="AI influencer @granny.ofik: black-humour granny lifestyle reels, recasts of viral clips."),
    dict(slug="aisha_hadid", handle="aishahadid.ai", name="Aisha Hadid", launched=date(2026, 11, 12),
         concept="AI influencer @aishahadid.ai: street-runway and trend reels, recasts of viral clips."),
    dict(slug="rich_ronnie", handle="richronnie.ai", name="Rich Ronnie", launched=date(2026, 11, 12),
         concept="AI influencer @richronnie.ai: over-the-top rich-uncle reels, recasts of viral clips."),
    dict(slug="ballerina", handle="ballerina.ai", name="The Hungry Ballerina", launched=date(2026, 11, 17),
         concept="AI influencer @ballerina.ai: a ballerina in tutu and pointe shoes taking on eating challenges."),
    dict(slug="pingi", handle="pingi.ai", name="Pingi", launched=date(2026, 11, 18),
         concept="AI influencer @pingi.ai: a baby penguin girl in everyday office, gym and money moments."),
    dict(slug="rich_lolita", handle="richlolita.ai", name="Rich Lolita", launched=date(2026, 11, 19),
         concept="AI influencer @richlolita.ai: Rich Ronnie's wife, a red-haired trillionaire, recasts of viral luxury clips."),
    dict(slug="rich_johnny", handle="richjohnny.ai", name="Rich Johnny", launched=date(2026, 11, 24), retired=date(2026, 12, 8), now_handle="fruitsdramas.ai",
         concept="AI influencer @richjohnny.ai: an over-the-top rich show-off, recasts of viral flex clips. Ran Nov 24 to Dec 8; the account became @fruitsdramas.ai on Dec 9."),
    dict(slug="dolly", handle="dollylucy.ai", name="Dolly Lucy", launched=date(2026, 11, 25),
         concept="AI influencer @dollylucy.ai: a baby-doll faced girl, recasts of viral dance, beauty and fashion clips."),
    dict(slug="strong_arthur", handle="strongarthur.ai", name="Strong Arthur", launched=date(2026, 11, 25),
         concept="AI influencer @strongarthur.ai: a super-strong grandpa, recasts of viral gym and strength clips."),
    dict(slug="big_hands_boris", handle="bigboris.ai", name="Big Boris", launched=date(2026, 11, 25),
         concept="AI influencer @bigboris.ai: a cook with giant hands, recasts of viral street-food clips."),
    dict(slug="fruit_drama", handle="fruitsdramas.ai", name="Fruit Drama", launched=date(2026, 12, 9),
         concept="AI microdramas @fruitsdramas.ai: Pixar-style fruit characters in viral drama plots (the former @richjohnny.ai account)."),
]
def accounts() -> list[dict]:
    return be.BRANDS + INFLUENCERS


# The six classes, top of the funnel first. (key, label, meaning for the week, meaning overall)
CLASSES = [
    ("views", "Reach", "views on Instagram and TikTok", "views on Instagram and TikTok"),
    ("fol", "Audience", "new followers", "followers today"),
    ("eng", "Engagement", "saves and shares", "saves and shares"),
    ("visits", "Visits", "people from the Instagram app who reached Picsart", "people from the Instagram app who reached Picsart"),
    ("used_ai", "Used AI", "visitors who used a Picsart AI tool", "visitors who used a Picsart AI tool"),
    ("conv", "Converted", "new sign-ups and purchases", "new sign-ups and purchases"),
]


def eng_synced(root: Path, slug: str) -> bool:
    page = (root / f"summary/{slug}/index.html").read_text()
    return 'not synced</div><div class="k">Saves' not in page


def views_synced(root: Path, slug: str) -> bool:
    """False when the platform has not returned views for every post yet ("Posts with views 12 of 32")."""
    page = (root / f"summary/{slug}/index.html").read_text()
    return all(a == b for a, b in re.findall(r'<div class="n">(\d+) of (\d+)</div><div class="k">Posts with views', page))


def posted(p: dict):
    try:
        return datetime.fromisoformat(str(p.get("publishedAt") or "").replace("Z", "+00:00"))
    except ValueError:
        return None


def before_start(root: Path, slug: str) -> dict:
    """Views, saves + shares and post count of the brand's posts published before START, read the way the report reads
    them (live platform numbers where the report has them, else the publishing rail), so they can be taken off its totals."""
    lv = root / "live_views.json"
    live = json.loads(lv.read_text()) if lv.exists() else {}
    out = dict(views=0, eng=0, posts=0, pins=0, undated=0)
    if slug == "reelo":  # brand_numbers already drops posts before Oct 3
        feed = json.loads((root / "reelo/feed.json").read_text())
        posts = [dict(p, platform=pl) for pl in ("instagram", "tiktok") for p in (feed.get(pl) or {}).get("posts", [])]
        posts = [p for p in posts if posted(p) and be.SINCE <= posted(p)]
    else:
        posts = list(json.loads((root / f"{slug}/stats.json").read_text()).values())
    for p in posts:
        if not isinstance(p, dict):
            continue
        if not posted(p):  # the rail has not synced this post yet, so its date is unknown
            out["undated"] += 1
            continue
        if posted(p) >= CUT:
            continue
        views, saves, shares = p.get("views") or 0, p.get("saves") or 0, p.get("shares") or 0
        url = p.get("url", "")
        if "/reel/" in url and url.split("/reel/")[1].strip("/") in live.get("instagram", {}):
            views = live["instagram"][url.split("/reel/")[1].strip("/")]
        tid = re.search(r"/video/(\d+)", url)
        if tid and tid.group(1) in live.get("tiktok", {}):
            t = live["tiktok"][tid.group(1)]
            views, saves, shares = t.get("views") or 0, t.get("saves") or 0, t.get("shares") or 0
        out["views"] += views
        out["eng"] += saves + shares
        out["posts"] += 1
    pins = root / "dwell/pinterest.json"
    if slug == "dwell" and pins.exists():
        out["pins"] = sum(p.get("impressions") or 0 for p in json.loads(pins.read_text()).get("pins", [])
                          if posted(p) and posted(p) < CUT)
    return out


def snapshot(root: Path) -> dict:
    be.HERE = root
    out = {}
    try:
        for b in be.BRANDS:
            n, old = be.brand_numbers(b["slug"]), before_start(root, b["slug"])
            views = max(n["views"] - old["views"], 0)
            out[b["slug"]] = dict(views=views if views_synced(root, b["slug"]) else None, raw_views=views, fol=n["fol"],
                                  eng=max(n["eng"] - old["eng"], 0) if eng_synced(root, b["slug"]) else None,
                                  posts=None if old["undated"] else max(n["published"] - old["posts"], 0), pins=max(be.num(n["pins"]) - old["pins"], 0))
    finally:
        be.HERE = HERE
    inf = root / "influencers.json"
    out.update(influencer_rows(json.loads(inf.read_text())["accounts"] if inf.exists() else {}))
    return out


def influencer_rows(data: dict) -> dict:
    out = {}
    for b in INFLUENCERS:
        a = data.get(b["handle"])
        if a is not None:
            # Instagram insights since launch (exact). Snapshots before 2026-11-15 only had the rounded reel-grid counts.
            views = a.get("views") if "views" in a else sum(a.get("reels", {}).values())
            out[b["slug"]] = dict(views=views, raw_views=views, fol=a.get("followers"), eng=a.get("eng"), posts=a.get("posts"), pins=0)
    return out


def influencer_commits() -> list[tuple[date, str]]:
    """The last influencers.json commit of every day, oldest first. It is committed apart from the brand report,
    sometimes after it on the same day, so the report commit of that day can hold the week before's file."""
    log = subprocess.run(["git", "-C", str(HERE), "log", "--format=%h %ad", "--date=format:%Y-%m-%d", "--", "influencers.json"],
                         capture_output=True, text=True, check=True).stdout.split("\n")
    days: dict[date, str] = {}
    for line in log:
        if line.strip():
            sha, d = line.split()
            days.setdefault(date.fromisoformat(d), sha)
    return sorted(days.items())


def report_commits() -> list[tuple[date, str]]:
    """The last report commit of every day, oldest first."""
    log = subprocess.run(["git", "-C", str(HERE), "log", "--format=%h %ad", "--date=format:%Y-%m-%d", "--", "summary/index.html"],
                         capture_output=True, text=True, check=True).stdout.split("\n")
    days: dict[date, str] = {}
    for line in log:
        if line.strip():
            sha, d = line.split()
            days.setdefault(date.fromisoformat(d), sha)  # log is newest first, so the first seen is the day's last
    return sorted(days.items())


def snapshot_at(sha: str) -> dict:
    has_inf = subprocess.run(["git", "-C", str(HERE), "cat-file", "-e", f"{sha}:influencers.json"], capture_output=True).returncode == 0
    with tempfile.TemporaryDirectory() as tmp:
        tar = subprocess.run(["git", "-C", str(HERE), "archive", sha, "summary", "reelo/feed.json",
                              *(f"{s}/stats.json" for s in ("microdramas", "dwell", "faceless", "listed")), "dwell/pinterest.json",
                              *(["influencers.json"] if has_inf else [])], capture_output=True, check=True)
        subprocess.run(["tar", "-x", "-C", tmp], input=tar.stdout, check=True)
        return snapshot(Path(tmp))


def snapshot_on(day: date, commits: list[tuple[date, str]]) -> dict:
    """The brand numbers as the last report commit on or before `day` left them."""
    before = [sha for d, sha in commits if d <= day]
    snap = snapshot_at(before[-1]) if before else {}
    inf = [sha for d, sha in influencer_commits() if d <= day]
    if inf:
        shown = subprocess.run(["git", "-C", str(HERE), "show", f"{inf[-1]}:influencers.json"], capture_output=True, text=True, check=True)
        snap.update(influencer_rows(json.loads(shown.stdout)["accounts"]))
    for b in INFLUENCERS:  # an account that did not exist yet on that day had nothing yet
        if b["slug"] not in snap and b["launched"] > day:
            snap[b["slug"]] = dict(views=0, raw_views=0, fol=0, eng=0, posts=0, pins=0)
    return snap


def diff(a: dict, b: dict, key: str):
    if a.get(key) is None or b.get(key) is None:
        return None
    if a[key] < b[key] * 0.99:  # a real drop means the two readings came from different sources: no honest weekly number
        return None
    return max(a[key] - b[key], 0)  # platforms revise counts down a little; a week never adds negative views


def fmt(n, k: str = "") -> str:
    """A number not known yet says why, never 0."""
    if n is None:
        return "not synced" if k in ("views", "eng") else "pending"
    return f"{max(n, 0):,}"


def short(n: int) -> str:
    return f"{n / 1e6:.1f}M" if n >= 1e6 else (f"{n / 1000:.0f}K" if n >= 10000 else (f"{n / 1000:.1f}K" if n >= 1000 else f"{n:,}"))


def add(*xs):
    return None if any(x is None for x in xs) else sum(xs)


def change(now, before) -> str:
    """Week-over-week mark: a coloured arrow and percent, never a fill."""
    if now is None or before is None:
        return '<span class="wow">no compare</span>'
    if before == 0:
        return '<span class="wow up">new</span>' if now > 0 else '<span class="wow">no change</span>'
    pct = round(100 * (now - before) / before)
    if pct == 0:
        return '<span class="wow">no change</span>'
    cls, arrow = ("up", "&uarr;") if pct > 0 else ("down", "&darr;")
    if pct >= 1000:  # "142x" reads better than "14067%"
        return f'<span class="wow {cls}">{arrow} {now / before:.0f}x</span>'
    return f'<span class="wow {cls}">{arrow} {abs(pct)}%</span>'


def nice(d: date) -> str:
    return f"{d:%a} {d.day} {d:%b}"


def overall_chart(points: list[tuple[date, int]]) -> str:
    """Total reach since Oct 15, one point per report day. The plot is SVG, the labels are HTML, so text never scales."""
    points = [(START, 0)] + points
    span = (points[-1][0] - START).days or 1
    top = max(v for _, v in points)
    step = 10 ** (len(str(top)) - 1)
    ymax = -(-top // step) * step  # round up to a clean axis top
    xy = [(100 * (d - START).days / span, 100 - 100 * v / ymax) for d, v in points]
    line = " ".join(f"{x:.2f},{y:.2f}" for x, y in xy[1:])
    area = f"{xy[1][0]:.2f},100 {line} 100,100"
    gap = f'<line x1="0" y1="100" x2="{xy[1][0]:.2f}" y2="{xy[1][1]:.2f}" class="gap"/>'  # launch to first reading: no data
    grid = "".join(f'<span class="gl" style="top:{100 - 100 * g / 4:.2f}%"><em>{short(int(ymax * g / 4))}</em></span>' for g in range(1, 5))
    dots = "".join(f'<i class="pt" style="left:{x:.2f}%;top:{y:.2f}%" title="{E(nice(d))}: {v:,} views since Oct 15"></i>'
                   for (x, y), (d, v) in zip(xy[1:], points[1:]))
    last_x, last_y = xy[-1]
    label = f'<b class="last" style="left:{last_x:.2f}%;top:{last_y:.2f}%">{short(points[-1][1])}</b>'
    ticks, prev = [], None
    for d, _ in reversed(points):  # newest first, so the latest day always keeps its label
        if prev is None or (prev - d).days >= 5:
            ticks.append(d)
            prev = d
    xl = "".join(f'<span style="left:{100 * (d - START).days / span:.2f}%">{d.day} {d:%b}</span>' for d in reversed(ticks))
    return (f'<div class="lc"><div class="plot">{grid}'
            f'<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">'
            f'<polygon points="{area}" class="area"/>{gap}<polyline points="{line}" class="line"/></svg>{dots}{label}</div>'
            f'<div class="xl">{xl}</div></div>')


def auto_notes(week: dict, prev: dict, names: dict, tw: dict, ta: dict) -> list[str]:
    """Plain-word lines computed from the numbers, so the Monday run needs nobody to write them."""
    out = []
    if tw["views"]:
        top = max(week, key=lambda s: week[s]["views"] or 0)
        share = round(100 * (week[top]["views"] or 0) / tw["views"])
        out.append(f"{names[top]} brought {short(week[top]['views'] or 0)} of this week's {short(tw['views'])} views ({share}%).")
    moves = [(s, (week[s]["views"] - prev[s]["views"]) / prev[s]["views"]) for s in week
             if week[s]["views"] is not None and (prev[s]["views"] or 0) >= 1000]
    if moves:
        s, m = max(moves, key=lambda x: abs(x[1]))
        out.append(f"Biggest reach change: {names[s]}, {'up' if m > 0 else 'down'} {abs(round(100 * m))}% on the week before.")
    if tw["visits"]:
        lead = max(week, key=lambda s: week[s]["visits"] or 0)
        n, ai = tw["visits"], week[lead]["used_ai"] or 0
        who = (f"Only 1 real visitor reached Picsart this week, from {names[lead]}" if n == 1 else
               f"{names[lead]} sent {week[lead]['visits']} of the {n} visitors from the Instagram app to Picsart this week")
        out.append(f"{who}; {'nobody' if not ai else ai} used a Picsart AI tool.")
    elif tw["visits"] == 0:  # None = not read yet, never "nobody"
        out.append("No brand sent a real visitor to Picsart this week.")
    if ta["conv"] == 0:
        out.append("No sign-ups or purchases from any brand yet.")
    elif tw["conv"]:
        n = tw["conv"]
        out.append(f"{n} new {'sign-up or purchase' if n == 1 else 'sign-ups and purchases'} this week, {ta['conv']} since Oct 15.")
    return out


def instagram(b: dict) -> tuple[str, str]:
    """The account's Instagram handle (without @) and profile URL."""
    if b.get("handle"):  # a renamed account's old handle no longer resolves: link to the profile it became
        return b["handle"], f"https://www.instagram.com/{b.get('now_handle', b['handle'])}/"
    _, handle, url = next(x for x in b["plats"] if x[0] == "Instagram")
    return handle.lstrip("@"), url


def link_handle(b: dict, text: str) -> str:
    """The @handle inside an (already escaped) concept line, as a link to the profile."""
    handle, url = instagram(b)
    return text.replace(f"@{E(handle)}", f'<a class="ig" href="{E(url)}" target="_blank" rel="noopener">@{E(handle)}</a>', 1)


def since_line(b: dict, n: dict) -> str:
    if n.get("posts") is None:
        return ""
    if b.get("launched"):
        return f'{n["posts"]:,} reels since {b["launched"].day} {b["launched"]:%b}.'
    return f'{n["posts"]:,} posts since Oct 15.'


def count_word(n: int) -> str:
    return ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen"][n] if n <= 15 else str(n)


def stat_cards(vals: dict, meanings: dict, sub: dict) -> str:
    return "".join(
        f'<div class="stat"><span class="cls">{E(label)}</span><b>{fmt(vals[k])}</b>'
        f'<span>{E(meanings[k])}</span><small>{sub[k]}</small></div>'
        for k, label, *_ in CLASSES)


FUNNEL_STEPS = [  # top of the funnel first; key, label, what it counts, source
    ("views", "Views", "Views of our reels and posts on Instagram and TikTok.", "Instagram + TikTok"),
    ("profile_visits", "Profile visits", "Times people opened one of our Instagram profiles.", "Instagram insights"),
    ("link_taps", "Link taps", "Taps on the Picsart link in our bios, plus clicks on the Microdramas ads. Story link-sticker taps are only in the Instagram app and are not included.", "Instagram insights + Meta Ads"),
    ("visits", "People on Picsart", "People from the Instagram app who opened picsart.com through one of our links, each counted once. Our own link checks are left out.", "Picsart data (Argus)"),
    ("ai_screen", "Opened the AI screen", "Of those, people who opened an AI tool screen on Picsart.", "Picsart data (Argus)"),
    ("used_ai", "Used AI", "People who did any action on the AI screen, including the prompt that opens on its own from our ad and message links.", "Picsart data (Argus)"),
    ("generate", "Pressed Generate", "People who pressed Generate. Without an account, the sign-in screen stops them here.", "Picsart data (Argus)"),
    ("signups", "Created an account", "People who signed up for a new Picsart account after coming through our link.", "Picsart data (Argus)"),
    ("credits_users", "Spent credits", "Signed-in people who spent Picsart credits on AI after coming through our link.", "Picsart data (Argus)"),
    ("purchases", "Paid", "People who bought a subscription or credits after coming through our link.", "Picsart data (Argus)"),
]


def funnel_data(f: dict, now: dict, wk1: dict, week: dict, alltime: dict, conv: dict, start: date, end: date) -> dict:
    """The funnel section's data: views from the same snapshots as the cards, the rest from the funnel and conversion files."""
    def views(s, table):
        if table[s]["views"] is not None:
            return table[s]["views"]
        raw = now[s].get("raw_views")
        return raw if table is alltime else max((raw or 0) - (wk1.get(s, {}).get("raw_views") or 0), 0)
    values = {}
    for w, table, c in (("all", alltime, "all"), ("week", week, "this")):
        values[w] = {}
        for b in accounts():
            s = b["slug"]
            cv = (conv["brands"].get(s) or {}).get(c) or {}
            fs = f[w].get(s, {})
            values[w][s] = {"views": views(s, table), "visits": cv.get("real"), "used_ai": cv.get("used_ai"),
                            "signups": cv.get("signups"), "purchases": cv.get("purchases"), **fs}
    order = sorted(accounts(), key=lambda b: -(values["all"][b["slug"]]["views"] or 0))
    credits = f" {f['credits_note']}" if f.get("credits_note") else ""
    return {
        "windows": [{"key": "all", "label": "Since Oct 15", "note": f"Since Oct 15: views and Instagram numbers to {nice(date.fromisoformat(f['day']))}, Picsart numbers to {nice(end)}.{credits}"},
                    {"key": "week", "label": "This week", "note": f"{nice(start)} to {nice(end)}.{credits}"}],
        "steps": [{"key": k, "label": l, "def": d, "source": src} for k, l, d, src in FUNNEL_STEPS],
        "accounts": [{"slug": b["slug"], "name": b["name"], "img": f"img/{b['slug']}.jpg"} for b in order],
        "values": values,
        "pending": f.get("pending", {}),
    }


def funnel_section(day: date) -> tuple[str, str, str]:
    """The portfolio's 'From views to paying' funnel for report day `day`, for other pages (the visitors page).
    Same inputs as the portfolio: snapshots for views, funnel/<day>.json and conversion/weekly/<day>.json for the rest."""
    fpath = FUNNEL / f"{day.isoformat()}.json"
    if not fpath.exists():
        return "", "", ""
    commits = report_commits()
    now, wk1 = snapshot(HERE), snapshot_on(day - timedelta(days=7), commits)
    conv = json.loads((CONV / f"{day.isoformat()}.json").read_text())
    start, end = (date.fromisoformat(conv["week"][k]) for k in ("start", "end"))
    week = {b["slug"]: {"views": diff(now[b["slug"]], wk1.get(b["slug"], {}), "views")} for b in accounts()}
    alltime = {b["slug"]: {"views": now[b["slug"]]["views"]} for b in accounts()}
    return funnel.render(funnel_data(json.loads(fpath.read_text()), now, wk1, week, alltime, conv, start, end))


def build(day: date) -> str:
    commits = report_commits()
    now = snapshot(HERE)
    wk1, wk2 = snapshot_on(day - timedelta(days=7), commits), snapshot_on(day - timedelta(days=14), commits)
    conv = json.loads((CONV / f"{day.isoformat()}.json").read_text())
    start, end = (date.fromisoformat(conv["week"][k]) for k in ("start", "end"))

    week, prev, alltime = {}, {}, {}
    none = {k: None for k in ("real", "used_ai", "signups", "purchases")}
    for b in accounts():
        s = b["slug"]
        c = conv["brands"].get(s) or {"this": none, "prev": none, "all": none}  # not counted yet: shows "-"
        week[s] = {k: diff(now[s], wk1.get(s, {}), k) for k in ("views", "fol", "eng")}
        prev[s] = {k: diff(wk1.get(s, {}), wk2.get(s, {}), k) for k in ("views", "fol", "eng")}
        alltime[s] = {k: now[s][k] for k in ("views", "fol", "eng")}
        for k, src in (("visits", "real"), ("used_ai", "used_ai")):  # real taps only: team link tests stay out
            week[s][k], prev[s][k], alltime[s][k] = c["this"][src], c["prev"][src], c["all"][src]
        for target, p in ((week, "this"), (prev, "prev"), (alltime, "all")):
            target[s]["conv"] = add(c[p]["signups"], c[p]["purchases"])

    def total(table: dict, k: str):
        vals = [table[s][k] for s in table]
        known = [v for v in vals if v is not None]  # an account not counted yet is left out, and says so in its row
        return sum(known) if known else None

    tw = {k: total(week, k) for k, *_ in CLASSES}
    tp = {k: total(prev, k) for k, *_ in CLASSES}
    ta = {k: total(alltime, k) for k, *_ in CLASSES}

    week_stats = stat_cards(tw, {k: m for k, _, m, _ in CLASSES}, {k: change(tw[k], tp[k]) + " vs the week before" for k, *_ in CLASSES})
    all_stats = stat_cards(ta, {k: m for k, _, _, m in CLASSES},
                           {k: f'+{fmt(tw[k])} this week' if tw[k] else "nothing new this week" for k, *_ in CLASSES})

    heads = "".join(f'<th scope="col">{E(label)}</th>' for _, label, *_ in CLASSES)
    week_rows, all_rows = [], []
    def name_cell(b):  # profile picture + name, as on the executive summary, with the Instagram profile one click away
        handle, url = instagram(b)
        return (f'<span class="bn"><img src="img/{b["slug"]}.jpg" alt=""><span class="bnt">{E(b["name"])}'
                f'<a class="ig" href="{E(url)}" target="_blank" rel="noopener">@{E(handle)}</a></span></span>')

    def by_reach(table):  # highest reach first, unknown last
        return sorted(accounts(), key=lambda b: -(table[b["slug"]]["views"] if table[b["slug"]]["views"] is not None else -1))

    for b in by_reach(week):
        s = b["slug"]
        week_rows.append(f'<tr><th scope="row">{name_cell(b)}</th>' + "".join(
            f'<td data-label="{E(label)}"><b class="n">{fmt(week[s][k], k)}</b>{change(week[s][k], prev[s][k])}</td>'
            for k, label, *_ in CLASSES) + "</tr>")
    for b in by_reach(alltime):
        s = b["slug"]
        pins = f' Plus {now[s]["pins"]:,} Pinterest impressions.' if now[s]["pins"] else ""
        views_all = fmt(alltime[s]["views"], "views") if alltime[s]["views"] is not None else f'{now[s]["raw_views"]:,} (partly synced)'
        all_rows.append(
            f'<tr><th scope="row">{name_cell(b)}<span class="pp">{E(PURPOSE[s])}</span>'
            f'<span class="cc">{link_handle(b, E(b["concept"]))}{E(pins)} {since_line(b, now[s])}</span></th>'
            f'<td data-label="Reach"><b class="n">{views_all}</b></td>' + "".join(
                f'<td data-label="{E(label)}"><b class="n">{fmt(alltime[s][k], k)}</b></td>' for k, label, *_ in CLASSES[1:]) + "</tr>")

    history = []
    for d, sha in commits:
        if d < day:
            history.append((d, sum(v["views"] or 0 for v in snapshot_on(d, commits).values())))  # same rule as the cards
    history.append((day, sum(v["views"] or 0 for v in now.values())))

    names = {b["slug"]: b["name"] for b in accounts()}
    pending = [b["name"] for b in INFLUENCERS if b["slug"] not in conv["brands"]]
    extra = [f"Bio-link taps of {', '.join(pending[:-1]) + ' and ' + pending[-1] if len(pending) > 1 else pending[0]} are not counted yet, so their visits show -."] if pending else []
    notes = "".join(f"<li>{E(n)}</li>" for n in auto_notes(week, prev, names, tw, ta) + conv.get("notes", []) + extra)
    css = (OUT / "page.css").read_text()
    fn_css = fn_html = fn_js = ""
    fpath = FUNNEL / f"{day.isoformat()}.json"
    if fpath.exists():
        fn_css, fn_html, fn_js = funnel.render(funnel_data(json.loads(fpath.read_text()), now, wk1, week, alltime, conv, start, end))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Social Brands Portfolio</title>
<meta name="description" content="{count_word(len(accounts()))} social brands and AI influencers on one page: purpose, concept, the week's numbers with the change on the week before, and the totals since Oct 15.">
<meta name="color-scheme" content="dark light">
<meta name="theme-color" content="#121212">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Mulish:wght@400;500;600;700&display=swap">
<link rel="preload" href="fonts/Acorn-Regular.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="fonts/Gilroy-SemiBold.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="picsart.css">
<style>{css}{fn_css}</style>
</head>
<body>
<svg width="0" height="0" style="position:absolute" aria-hidden="true" focusable="false">
  <symbol id="i-sun" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/></symbol>
  <symbol id="i-moon" viewBox="0 0 24 24"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></symbol>
</svg>
<header class="top">
  <div class="top-in">
    <a class="brand" href="#main" aria-label="Social portfolio, back to top"><b>Social portfolio</b></a>
    <span class="chname">/ {nice(start)} to {nice(end)}</span>
    <div class="tools">
      <button type="button" class="ibtn theme-btn" id="theme-btn" aria-label="Switch light or dark theme">
        <svg class="icon sun" aria-hidden="true"><use href="#i-sun"/></svg><svg class="icon moon" aria-hidden="true"><use href="#i-moon"/></svg>
      </button>
    </div>
  </div>
</header>
<main class="wrap" id="main">
  <div class="page-head">
    <h1>{count_word(len(accounts()))} brands, one <span class="g">week.</span></h1>
    <p class="dek">AI-made social brands and AI influencers that grow an audience and send it to Picsart. First everything since Oct 15, then the week.</p>
  </div>

  <section class="sec" aria-labelledby="o-h">
    <div class="sec-head"><h2 id="o-h">Overall</h2><span class="pill">since Thu 15 Oct</span></div>
    <div class="stats">{all_stats}</div>
    <div class="panel chart">
      <div class="chart-head"><h3>Total reach since Oct 15</h3><span class="legend">views on Instagram and TikTok, all brands and AI influencers. Dashed: launch to the first reading</span></div>
      {overall_chart(history)}
    </div>
    <div class="panel tbl">
      <table class="pf pf-all">
        <thead><tr><th scope="col">Brand<small>purpose, concept</small></th>{heads}</tr></thead>
        <tbody>{"".join(all_rows)}</tbody>
      </table>
    </div>
  </section>

  {fn_html}

  <section class="sec" aria-labelledby="w-h">
    <div class="sec-head"><h2 id="w-h">This week</h2><span class="pill">{nice(start)} to {nice(end)}</span></div>
    <div class="stats">{week_stats}</div>
    <div class="panel tbl">
      <table class="pf pf-week">
        <thead><tr><th scope="col">Brand</th>{heads}</tr></thead>
        <tbody>{"".join(week_rows)}</tbody>
      </table>
    </div>
  </section>

  {f'<section class="panel moved" aria-labelledby="m-h"><h2 id="m-h">What moved</h2><ul>{notes}</ul></section>' if notes else ""}
  <footer class="foot">
    <p>Updated {datetime.now():%a %-d %b %Y, %H:%M} Yerevan. Refreshed every Monday at 11:30.</p>
  </footer>
</main>
<script>{fn_js}</script>
<script>
document.getElementById("theme-btn").addEventListener("click", () => {{
  const r = document.documentElement; r.dataset.theme = r.dataset.theme === "light" ? "dark" : "light";
}});
</script>
</body>
</html>
"""


def png(page: Path) -> Path:
    """Full-page screenshot for Slack, dark theme, 1280 wide."""
    shot = page.with_name("portfolio.png")
    code = (
        "import sys, http.server, threading, functools, glob, os\n"
        "from playwright.sync_api import sync_playwright\n"
        "d=sys.argv[1]; h=functools.partial(http.server.SimpleHTTPRequestHandler, directory=d)\n"
        "s=http.server.ThreadingHTTPServer(('127.0.0.1',0),h); threading.Thread(target=s.serve_forever,daemon=True).start()\n"
        "ex=sorted(glob.glob(os.path.expanduser('~/Library/Caches/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-mac-*/chrome-headless-shell')))\n"
        "with sync_playwright() as p:\n"
        "  b=p.chromium.launch(executable_path=ex[-1] if ex else None)\n"
        "  pg=b.new_page(viewport={'width':1280,'height':900}, device_scale_factor=2, color_scheme='dark')\n"
        "  pg.goto(f'http://127.0.0.1:{s.server_address[1]}/index.html'); pg.wait_for_load_state('networkidle')\n"
        "  pg.evaluate('document.fonts.ready'); pg.add_style_tag(content='.top{position:static}')\n"
        "  pg.screenshot(path=sys.argv[2], full_page=True); b.close()\n"
    )
    subprocess.run(["uv", "run", "--quiet", "--with", "playwright", "python", "-c", code, str(page.parent), str(shot)],
                   check=True, stderr=subprocess.DEVNULL)
    return shot


LIVE = "https://vilyapoghosyan.github.io/picsart-social-concepts/portfolio/"
FILES = ["build_portfolio.py", "influencers.json", "portfolio/index.html", "portfolio/page.css", "portfolio/picsart.css", "portfolio/fonts",
         "portfolio/portfolio.png", "portfolio/img"]


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(HERE), *args], capture_output=True, text=True, check=True).stdout


def publish(day: date) -> None:
    """Commit only the portfolio's files, push, then wait for GitHub Pages to show this build."""
    git("add", "--", *FILES)
    if not git("diff", "--cached", "--name-only", "--", *FILES).strip():
        print("publish: nothing changed")
        return
    git("commit", "-m", f"chore(portfolio): weekly refresh {day.isoformat()}", "--", *FILES)
    git("push", "origin", "HEAD")
    stamp = re.search(r"Updated [^<]*Yerevan", (OUT / "index.html").read_text()).group(0)  # this build's exact time
    for _ in range(24):  # Pages usually updates within a few minutes
        time.sleep(15)
        try:
            page = urllib.request.urlopen(f"{LIVE}?v={time.time():.0f}", timeout=20).read().decode()
        except OSError:
            continue
        if stamp in page:
            print(f"publish: pushed, live {LIVE}")
            return
    print(f"publish: pushed, but the live page does not show '{stamp}' yet: {LIVE}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--day", type=date.fromisoformat, default=date.today(), help="report day (default today)")
    ap.add_argument("--png", action="store_true", help="also render portfolio.png for Slack")
    ap.add_argument("--publish", action="store_true", help="commit the portfolio files and push them to GitHub Pages")
    ap.add_argument("--gitlab", action="store_true", help="also publish the self-contained page to the GitLab Pages site under /portfolio/")
    a = ap.parse_args()
    if not (CONV / f"{a.day.isoformat()}.json").exists():
        sys.exit(f"Missing {CONV / (a.day.isoformat() + '.json')}: write this week's Argus numbers first.")
    (OUT / "fonts").mkdir(parents=True, exist_ok=True)
    shutil.copy(KIT / "picsart.css", OUT / "picsart.css")
    for f in (KIT / "fonts").glob("*.woff2"):
        shutil.copy(f, OUT / "fonts" / f.name)
    page = OUT / "index.html"
    page.write_text(build(a.day))
    print(page)
    if a.png:
        print(png(page))
    if a.publish:
        publish(a.day)
    if a.gitlab:
        gitlab_publish(page, a.day)


GITLAB = Path.home() / "vilya-ai/projects/social-performance-dashboard-site"  # gitlab.com/vilya.poghosyan/social-performance-dashboard


def gitlab_publish(page: Path, day: date) -> None:
    """Self-contained copy (fonts and CSS inlined, images next to it, noindex) under /portfolio/ of the dashboard site."""
    pub = GITLAB / "public/portfolio"
    pub.mkdir(parents=True, exist_ok=True)
    subprocess.run(["python3", str(KIT.parent / "scripts/inline_assets.py"), str(page), "-o", str(pub / "index.html")], check=True)
    h = (pub / "index.html").read_text()
    if 'name="robots"' not in h:
        h = h.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n<meta name="robots" content="noindex">', 1)
    (pub / "index.html").write_text(h)
    shutil.copytree(OUT / "img", pub / "img", dirs_exist_ok=True)
    run = lambda *x: subprocess.run(["git", "-C", str(GITLAB), *x], check=True)  # noqa: E731
    run("add", "--", "public/portfolio")
    if subprocess.run(["git", "-C", str(GITLAB), "diff", "--cached", "--quiet"]).returncode:
        run("commit", "-q", "-m", f"feat: portfolio page {day.isoformat()}")
        run("push", "-q", "origin", "HEAD:main")
    print("gitlab: pushed, live https://social-performance-dashboard-ac007a.gitlab.io/portfolio/")


if __name__ == "__main__":
    main()
