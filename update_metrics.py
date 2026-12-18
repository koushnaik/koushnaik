"""Create SVG cards from public GitHub data using only Python's standard library."""
import datetime as dt
import html
import json
import os
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT
USER = os.environ.get("PROFILE_USER", "koushnaik")
BG, BORDER, TEXT, MUTED, TEAL = "#171529", "#3a3158", "#f5f0ff", "#c4b9dc", "#c4a7ff"
LEVELS = ["#2c2740", "#514178", "#7755af", "#9b77dc", "#c4a7ff"]
LANG_COLORS = {"C++":"#f34b7d","Python":"#3572a5","JavaScript":"#f1e05a","TypeScript":"#3178c6","HTML":"#e34c26","CSS":"#a98be1","Shell":"#89e051","SQL":"#e38c00"}

def esc(s):
    return html.escape(str(s), quote=True)

def label(x,y,s,size=18,fill=TEXT,weight=400,anchor="start"):
    return f'<text x="{x}" y="{y}" font-family="Arial, Helvetica, sans-serif" font-size="{size}" fill="{fill}" font-weight="{weight}" text-anchor="{anchor}">{esc(s)}</text>'

def rect(x,y,w,h,fill,rx=0,stroke=None):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}"' + (f' stroke="{stroke}"' if stroke else "") + '/>'

def card(height, title, desc):
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="{height}" viewBox="0 0 1000 {height}" role="img" aria-label="{esc(title)}">',rect(1,1,998,height-2,BG,18,BORDER),label(26,40,title,23,TEXT,700),label(26,65,desc,15,MUTED)]
    return parts

def write_svg(filename, parts):
    (ASSETS/filename).write_text("\n".join(parts+["</svg>"])+"\n", encoding="utf-8")

def request_json(url, payload=None, authenticated=False):
    headers={"Accept":"application/vnd.github+json","User-Agent":"public-profile-metrics","X-GitHub-Api-Version":"2022-11-28"}
    if authenticated:
        headers["Authorization"]="Bearer "+os.environ["GITHUB_TOKEN"]
    if payload is not None: headers["Content-Type"]="application/json"
    with urlopen(Request(url,headers=headers,data=None if payload is None else json.dumps(payload).encode()),timeout=25) as response:
        return json.load(response)

def calendar():
    query="""query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks { contributionDays { date contributionCount contributionLevel weekday } }
          }
        }
      }
    }"""
    result=request_json("https://api.github.com/graphql",{"query":query,"variables":{"login":USER}},True)
    if result.get("errors"):
        raise RuntimeError("GitHub GraphQL did not return usable contribution data")
    return result["data"]["user"]["contributionsCollection"]["contributionCalendar"]

def language_totals():
    # Public REST endpoints deliberately avoid requiring broader account access.
    totals=defaultdict(int)
    page=1
    while True:
        repos=request_json(f"https://api.github.com/users/{quote(USER,safe='')}/repos?per_page=100&page={page}&type=owner")
        for repo in repos:
            if repo["fork"] or repo["name"].casefold()==USER.casefold():
                continue
            langs=request_json(f"https://api.github.com/repos/{quote(USER,safe='')}/{quote(repo['name'],safe='')}/languages")
            for language,count in langs.items(): totals[language]+=count
        if len(repos)<100: break
        page+=1
    return totals

def activity(data):
    weeks=data["weeks"]
    dates=sorted((d for w in weeks for d in w["contributionDays"]),key=lambda d:d["date"])
    recent=dates[-30:]
    active=sum(d["contributionCount"]>0 for d in dates)
    parts=card(390,"Contribution activity","GitHub-reported contributions · rolling year")
    longest=run=0
    for d in dates:
        run=run+1 if d["contributionCount"]>0 else 0
        longest=max(longest,run)
    current=0
    # A zero on the final day does not break yesterday's streak before today ends.
    streak_days=dates[:-1] if dates and dates[-1]["contributionCount"]==0 else dates
    for d in reversed(streak_days):
        if d["contributionCount"]==0: break
        current+=1
    stats=[("CONTRIBUTIONS",data["totalContributions"]),("ACTIVE DAYS",active),("CURRENT STREAK",f"{current}d"),("LONGEST STREAK",f"{longest}d")]
    for i,(name,value) in enumerate(stats):
        x=26+i*240
        parts.extend([rect(x,86,228,69,"#211c37",9),label(x+13,108,name,13,MUTED,700),label(x+13,141,value,30,TEAL,700)])
    parts.append(label(26,182,"Year overview",16,TEXT,700))
    # Equal-size weekly columns; exact daily levels come from GitHub.
    levels={"NONE":0,"FIRST_QUARTILE":1,"SECOND_QUARTILE":2,"THIRD_QUARTILE":3,"FOURTH_QUARTILE":4}
    for i,w in enumerate(weeks[-54:]):
        for d in w["contributionDays"]:
            x=29+i*17.4; y=197+d["weekday"]*15
            parts.append(rect(x,y,13,12,LEVELS[levels.get(d["contributionLevel"],0)],2))
    parts += [label(26,321,"Less",11,MUTED)]
    for i,color in enumerate(LEVELS): parts.append(rect(58+i*16,311,12,12,color,2))
    parts.append(label(143,321,"More",11,MUTED))
    parts.append(label(256,321,f"Last 30 days · {sum(d['contributionCount'] for d in recent)} contributions",14,TEXT,700))
    peak=max([d["contributionCount"] for d in recent]+[1])
    for i,d in enumerate(recent):
        h=36*d["contributionCount"]/peak
        parts.append(rect(260+i*23,365-max(h,2),17,max(h,2),TEAL if h else LEVELS[0],2))
    parts.append(label(974,382,"Public visibility and GitHub counting rules apply",11,MUTED,400,"end"))
    write_svg("activity.svg",parts)

def languages(totals):
    total=sum(totals.values())
    parts=card(202,"Repository languages","Code-size distribution · public owned, non-fork repositories")
    if total<=0:
        parts.append(label(26,115,"No public source-language data available.",18,MUTED))
    else:
        ranked=sorted(totals.items(),key=lambda item:(-item[1],item[0]))
        top=ranked[:5]
        rest=sum(v for _,v in ranked[5:])
        if rest: top.append(("Other",rest))
        x=26
        for idx,(lang,n) in enumerate(top):
            w=948*n/total; color=LANG_COLORS.get(lang,["#4b96cc","#ab92dd","#efb46f","#68be97","#f18da1","#8296a9"][idx])
            parts.append(rect(x,87,w,17,color,0)); x+=w
            col=idx%3; row=idx//3; bx=26+col*319; by=132+row*30
            parts += [rect(bx,by-10,12,12,color,3),label(bx+20,by,f"{lang} · {100*n/total:.1f}%",16,TEXT)]
    write_svg("languages.svg",parts)

if __name__=="__main__":
    # Preserve existing cards if either API query fails; don't publish invented data.
    data=calendar()
    totals=language_totals()
    activity(data)
    languages(totals)
