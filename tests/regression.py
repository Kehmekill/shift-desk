"""Floor Call regression suite: the app's existing, non-voice features.
Run:  python3 tests/regression.py      (needs playwright + chrome at /usr/bin/google-chrome)
Same harness style as tests/voice.py. Works on main and on voice-control.
Ireland is the home market, so its checks come first and are the most thorough.
"""
import asyncio, json, os, re, sys, datetime as dt
from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
import http.server, functools, threading
class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=ROOT))
threading.Thread(target=_srv.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d/" % _srv.server_address[1]     # served over http so browser storage behaves like a real site
URL = BASE + "index.html"
SRC = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
HAS_VOICE = 'id="vcBtn"' in SRC
CHROME = "/usr/bin/google-chrome"
KEY = "shiftdesk-v2"
DB = "JSON.parse(localStorage.getItem('shiftdesk-v2'))"

T = dt.date.today()
NW = T - dt.timedelta(days=T.weekday()) + dt.timedelta(days=7)   # Monday of NEXT week (always in the future)
def D(i): return (NW + dt.timedelta(days=i)).isoformat()

TM = {"id": "tm", "name": "Morning", "start": "09:30", "end": "16:00", "color": "#e8890c", "brk": 30}
TE = {"id": "te", "name": "Evening", "start": "16:00", "end": "22:30", "color": "#1c7ed6", "brk": 30}
_n = [0]
def sh(staff, day, start, end, brk=None, tpl=None, sick=False):
    _n[0] += 1
    s = {"id": "sh%d" % _n[0], "staffId": staff, "date": D(day), "start": start, "end": end, "tpl": tpl}
    if brk is not None: s["brk"] = brk
    if sick: s.update(sick=True, start="", end="")
    return s
def person(i, name, **kw):
    p = {"id": i, "name": name, "role": "Box office", "phone": ""}; p.update(kw); return p
def mkdb(staff, shifts, country=None, **extra):
    d = {"settings": {"venue": "Test Venue", "boss": "", "bossMail": "", "me": "Manager"}, "staff": staff,
         "templates": [dict(TM), dict(TE)], "shifts": shifts, "nights": {}, "seeded": True, "brkSet": True,
         "seenGuide": True, "seenVoice": True, "lastBackup": dt.datetime.now().isoformat(), "firstUse": dt.datetime.now().isoformat()}
    if country: d["settings"]["country"] = country
    d.update(extra); return d

INIT = """
(()=>{const ls=%s;try{if(window.name!=='__seeded'){window.name='__seeded';for(const k in ls)localStorage.setItem(k,ls[k])}}catch(e){}
window.__copied=null;
try{Object.defineProperty(navigator,'clipboard',{value:{writeText:async t=>{window.__copied=t}},configurable:true})}catch(e){}
try{Object.defineProperty(window,'isSecureContext',{value:true,configurable:true})}catch(e){}
window.__xss=0;})();
"""

async def newpage(b, data=None, ls=None, vp=(1200, 900)):
    ctx = await b.new_context(viewport={"width": vp[0], "height": vp[1]}, accept_downloads=True)
    store = dict(ls or {})
    if data is not None: store[KEY] = json.dumps(data)
    pg = await ctx.new_page()
    pg.errs = []
    pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    await pg.add_init_script(INIT % json.dumps(store))
    await pg.goto(URL); await pg.wait_for_timeout(900)
    return pg

async def tab(pg, t):
    await pg.click('#tabs [data-t="%s"]' % t); await pg.wait_for_timeout(120)
async def nextweek(pg):
    await pg.click("#nextWk"); await pg.wait_for_timeout(120)
async def getdb(pg): return await pg.evaluate(DB)
async def txt(pg, sel): return (await pg.text_content(sel)) or ""
async def toast(pg): return (await pg.text_content("#toast")) or ""
async def cell(pg, sid, day): await pg.click('[data-cell="%s|%s"]' % (sid, D(day)), position={'x': 2, 'y': 2}); await pg.wait_for_timeout(120)
async def swatch(pg, b): await pg.click('#palette [data-b="%s"]' % b); await pg.wait_for_timeout(80)
async def shifts_of(pg, sid=None, day=None):
    s = (await getdb(pg))["shifts"]
    return [x for x in s if (sid is None or x["staffId"] == sid) and (day is None or x["date"] == D(day))]

async def main():
    total = [0, 0]; fails = []
    def chk(c, msg):
        total[0] += 1
        if not c: total[1] += 1; fails.append(msg)
        print(("PASS " if c else "FAIL ") + msg)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=CHROME)
        allerrs = []
        async def done(pg):
            allerrs.extend(pg.errs); await pg.context.close()

        # =====================================================================
        # IRELAND (home market) - most thorough
        # =====================================================================
        print("--- Ireland ---")
        S1 = person("s1", "Sam Walsh", phone="0871234567", rate="12")
        S2 = person("s2", "Alex Byrne", phone="+353 87 765 4321", rate="10")
        S3 = person("s3", "Zelda Quirke", phone="00447700900123")
        K1 = person("k1", "Kid Under", under18=True, phone="0861112222")
        adult = [S1, S2, S3]
        adult_sh = [sh("s1", 0, "16:00", "22:30", brk=0), sh("s1", 1, "08:30", "14:00", brk=30),
                    sh("s1", 2, "18:00", "19:30", brk=0), sh("s1", 3, "08:00", "17:00", brk=30),
                    sh("s2", 0, "09:30", "16:00", tpl="tm")]
        pg = await newpage(b, mkdb(adult, adult_sh))   # no country saved at all: must default to Ireland
        chk(await pg.evaluate("document.getElementById('country').value") == "IE", "IE: no Country saved defaults to Ireland")
        await nextweek(pg)
        await tab(pg, "week")
        hours = await txt(pg, "#hoursTable")
        chk("€" in hours and "£" not in hours and "A$" not in hours, "IE: Hours/wages in euro (€)")
        chk(re.search(r"€\d", hours) is not None, "IE: euro amount shown for a person with a rate")
        wk = await txt(pg, "#weekTitle2")
        chk(re.match(r"Week of \d{1,2} [A-Z][a-z]+$", wk.strip()) is not None, "IE: Irish date style, day before month: " + wk)
        was = await pg.evaluate("[...document.querySelectorAll('#hoursTable a[href^=\"https://wa.me/\"]')].map(a=>a.href.split('?')[0])")
        chk("https://wa.me/353871234567" in was, "IE: WhatsApp 087... becomes +353 87...: %s" % was)
        chk("https://wa.me/353877654321" in was, "IE: +353 number kept as is")
        chk("https://wa.me/447700900123" in was, "IE: 0044 number keeps its own country code")
        wtext = await pg.evaluate("decodeURIComponent([...document.querySelectorAll('#hoursTable a[href^=\"https://wa.me/\"]')][0].href.split('text=')[1])")
        chk(wtext.startswith("Hi Sam,") and "Total:" in wtext and "Test Venue" in wtext, "IE: weekly WhatsApp text for Sam")
        chk("Useful if anyone asks" in await txt(pg, "#noticeLaw"), "IE: shift notice text is the Irish one")
        chk("Employment Rights Act" not in await txt(pg, "#noticeLaw"), "IE: no UK Employment Rights Act wording")
        await tab(pg, "team")
        chk("€12/h" in await txt(pg, "#staffList"), "IE: team list shows €12/h")
        await tab(pg, "setup")
        cn = await txt(pg, "#countryNote")
        chk("euro" in cn and "+353" in cn, "IE: country note says euro and +353")
        chk("Irish law" in await txt(pg, "#ruleNote"), "IE: settings rule note is the Irish one")
        vals = await pg.evaluate("[...document.querySelectorAll('#country option')].map(o=>o.value)")
        chk(vals == ["IE", "GB", "NI", "AU"], "Country options are IE, GB, NI, AU: %s" % vals)
        await tab(pg, "rota")
        bar = await txt(pg, "#checksBar")
        chk("Organisation of Working Time Act" in bar, "IE: warnings footer names the Organisation of Working Time Act")
        chk("Sam, " in bar and "no break (at least 30 min needed" in bar, "IE: 6.5h shift with no break warns (30 min)")
        chk("only 10 hours' rest" in bar and "11 needed" in bar, "IE: 10 hours' rest between days warns (11 needed)")
        chk("unbroken" not in bar and "20-minute" not in bar, "IE: no UK 20-minute break wording")
        chk(not any(x in bar for x in ["casuals", "Award"]), "IE: no Australian award wording")
        await done(pg)
        # 15-minute break after 4.5 hours (Irish rule)
        pg = await newpage(b, mkdb([S1], [sh("s1", 0, "09:00", "14:00", brk=0), sh("s1", 1, "09:00", "14:00", brk=15)])); await nextweek(pg)
        bar = await txt(pg, "#checksBar")
        chk("no break (at least 15 min needed" in bar and bar.count("no break") == 1, "IE: 5h shift needs a 15 min break; 15 min is accepted")
        await done(pg)
        # 48-hour week and 7 days
        d3 = mkdb([S1], [sh("s1", i, "08:00", "17:00", brk=30) for i in range(7)])
        pg = await newpage(b, d3); await nextweek(pg)
        bar = await txt(pg, "#checksBar")
        chk("hours this week" in bar and "average of 48 a week" in bar, "IE: over 48 hours in a week warns")
        chk("works 7 days" in bar, "IE: seven days in a row warns")
        await done(pg)
        # under-18s in Ireland: the app has no separate young-worker rules for Ireland (it says so in its footer)
        pg = await newpage(b, mkdb([K1], [sh("k1", 0, "09:00", "18:00", brk=30), sh("k1", 1, "09:00", "14:00", brk=0)])); await nextweek(pg)
        bar = await txt(pg, "#checksBar")
        chk("Rules differ for under-18s" in bar, "IE: footer tells managers under-18 rules differ")
        chk("(under 18)" not in bar and "no more than 8 a day" not in bar, "IE: UK young-worker rules are NOT applied to Ireland")
        await pg.click('[data-editp="k1"]'); await pg.wait_for_timeout(150)
        chk(await pg.locator("#pf_u18").count() == 0, "IE: no 'Under 18' tickbox on the person (UK-only option)")
        await done(pg)
        pg = await newpage(b, mkdb(adult, adult_sh, country="XX"))
        chk(await pg.evaluate("document.getElementById('country').value") == "IE", "IE: an invalid saved country falls back to Ireland")
        await done(pg)

        # =====================================================================
        # GB / NI / AU through the Settings dropdown
        # =====================================================================
        print("--- Other countries (via Settings > Country) ---")
        T0 = person("t0", "Teen Hours", under18=True, phone="0851234567")
        young = [K1, T0]
        young_sh = [sh("k1", 4, "09:00", "14:00", brk=0), sh("k1", 5, "09:00", "18:00", brk=30), sh("k1", 6, "05:30", "11:00", brk=30)] + \
                   [sh("t0", i, "09:00", "17:00", brk=30) for i in range(6)]
        EXP = {
            "GB": dict(cur="£", dial="44", locale="en-GB", law="reasonable notice of shifts", foot="Working Time Regulations 1998", note="UK law (Great Britain)"),
            "NI": dict(cur="£", dial="44", locale="en-GB", law="doesn't apply here", foot="Working Time Regulations (Northern Ireland) 2016", note="Northern Ireland law"),
            "AU": dict(cur="A$", dial="61", locale="en-AU", law="roster changes", foot="Hospitality Industry (General) Award 2020", note="Hospitality Award (Australia)"),
        }
        pg = await newpage(b, mkdb(adult, adult_sh)); await nextweek(pg)
        await pg.click("#pubBtn"); await pg.wait_for_timeout(150)     # publish so the 'Published <date, time>' text can be checked per country
        pubat = (await getdb(pg))["published"][D(0)]["at"]
        for c, e in EXP.items():
            await tab(pg, "setup")
            await pg.select_option("#country", c); await pg.wait_for_timeout(150)
            chk((await getdb(pg))["settings"]["country"] == c, "%s: choosing the country saves it" % c)
            chk("Country set to" in await toast(pg), "%s: toast confirms the change" % c)
            cn = await txt(pg, "#countryNote")
            chk(("+" + e["dial"]) in cn, "%s: country note names +%s" % (c, e["dial"]))
            chk(e["note"] in await txt(pg, "#ruleNote"), "%s: settings rule note" % c)
            await tab(pg, "week")
            law = await txt(pg, "#noticeLaw")
            chk(e["law"] in law, "%s: shift notice text" % c)
            if c == "GB":
                chk("Employment Rights Act 2025" in law and "2027" in law, "GB: notice text cites Employment Rights Act 2025 (2027)")
            if c == "NI":
                chk("Employment Rights Act 2025" in law and "Good Jobs" in law, "NI: notice text says ERA 2025 doesn't apply, Good Jobs Bill not law")
            hours = await txt(pg, "#hoursTable")
            chk(e["cur"] in hours and "€" not in hours, "%s: wages in %s" % (c, e["cur"]))
            was = await pg.evaluate("[...document.querySelectorAll('#hoursTable a[href^=\"https://wa.me/\"]')].map(a=>a.href.split('?')[0])")
            chk(("https://wa.me/%s871234567" % e["dial"]) in was, "%s: WhatsApp 087... becomes +%s" % (c, e["dial"]))
            chk("https://wa.me/353877654321" in was and "https://wa.me/447700900123" in was, "%s: numbers with their own country code are left alone" % c)
            await tab(pg, "team")
            chk(("%s12/h" % e["cur"]) in await txt(pg, "#staffList"), "%s: team list shows %s12/h" % (c, e["cur"]))
            await tab(pg, "rota")
            pub = await txt(pg, "#pubBar")
            want = await pg.evaluate("([a,l])=>new Date(a).toLocaleString(l,{weekday:'short',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})", [pubat, e["locale"]])
            chk(want in pub, "%s: date and time style is %s: %s" % (c, e["locale"], want))
            if c == "AU": chk(re.search(r"\b[ap]m\b", pub, re.I) is not None, "AU: 12-hour clock with am/pm")
            else: chk(re.search(r"\b[ap]m\b", pub, re.I) is None, "%s: 24-hour clock" % c)
            bar = await txt(pg, "#checksBar")
            chk(e["foot"] in bar, "%s: warnings footer names %s" % (c, e["foot"]))
            if c in ("GB", "NI"):
                chk("one unbroken 20-minute break" in bar and "no break" in bar, "%s: 6.5h shift with no break warns (20-minute rule)" % c)
                chk("only 10 hours' rest" in bar, "%s: 10 hours' rest warns (11 needed)" % c)
                await tab(pg, "team"); await pg.click('[data-editstaff="s1"]'); await pg.wait_for_timeout(120)
                chk(await pg.locator("#pf_u18").count() == 1, "%s: person editor has the Under 18 tickbox" % c)
                await pg.click("#mCancel")
            else:
                chk("unpaid meal break of at least 30 minutes" in bar, "AU: meal break warning")
                chk("casuals must be paid for at least 2 hours" in bar and "1.5 hours" in bar, "AU: 2-hour casual minimum warns for a 1.5h shift")
                chk("only 10 hours' rest" not in bar, "AU: 10 hours' rest is enough (10 needed)")
                chk("paid 20-minute rest break" in bar and "Good to know" in bar, "AU: 9h shift gets the paid rest break note")
        await done(pg)
        # young workers, per country
        pg = await newpage(b, mkdb(young, young_sh)); await nextweek(pg)
        for c in ("GB", "NI", "AU"):
            await tab(pg, "setup"); await pg.select_option("#country", c); await tab(pg, "rota")
            bar = await txt(pg, "#checksBar")
            if c == "AU":
                chk("(under 18)" not in bar, "AU: no young-worker rules")
                chk("Full-time staff average 38 ordinary hours" in bar, "AU: 38-hour week note shows for 45 hours")
            else:
                chk("Kid (under 18)" in bar and "30-minute break for more than 4.5 hours" in bar, "%s: under-18 break rule (30 min over 4.5h)" % c)
                chk("8.5 hours on" in bar and "no more than 8 a day" in bar, "%s: under-18 max 8 hours a day" % c)
                chk("only 11.5 hours' rest" in bar and "12 needed for under-18s" in bar, "%s: under-18 12 hours' rest" % c)
                chk("45 hours this week" in bar and "no more than 40 a week" in bar, "%s: under-18 max 40 hours a week" % c)
                chk("works 6 days" in bar and "48 hours off in a row" in bar, "%s: under-18 needs 48 hours off a week" % c)
            await tab(pg, "team")
            chk(("Under 18" in await txt(pg, "#staffList")) == (c != "AU"), "%s: 'Under 18' tag on team list only for GB/NI" % c)
        await pg.goto(URL); await pg.wait_for_timeout(700)
        chk((await getdb(pg))["settings"]["country"] == "AU" and await pg.evaluate("document.getElementById('country').value") == "AU", "Country survives a reload")
        await done(pg)

        # =====================================================================
        # Adding, editing, removing staff and shifts; toast Undo
        # =====================================================================
        print("--- Staff and shifts ---")
        pg = await newpage(b, mkdb([S1, S3], [])); await nextweek(pg)
        await swatch(pg, "tm"); await cell(pg, "s1", 2)
        s = await shifts_of(pg, "s1", 2)
        chk(len(s) == 1 and s[0]["start"] == "09:30" and s[0]["end"] == "16:00" and s[0]["tpl"] == "tm", "Tap a day with Morning adds a 09:30-16:00 shift")
        chk(await pg.locator("#undoBtn").count() == 1, "Toast shows an Undo button")
        await pg.click("#undoBtn"); await pg.wait_for_timeout(150)
        chk(len(await shifts_of(pg, "s1", 2)) == 0 and "Undone" in await toast(pg), "Undo removes the added shift")
        await cell(pg, "s1", 2); await cell(pg, "s1", 2)
        chk(len(await shifts_of(pg, "s1", 2)) == 0, "Tapping the same shift again removes it")
        await cell(pg, "s1", 2)
        await swatch(pg, "te"); await cell(pg, "s1", 2)
        chk(len(await shifts_of(pg, "s1", 2)) == 2, "Second shift on the same day (split shift) is kept")
        await swatch(pg, "tm")
        await pg.click('#rotaGrid [data-cell="s1|%s"] [data-shift]' % (D(2))); await pg.wait_for_timeout(150)
        await pg.fill("#eStart", "10:00"); await pg.fill("#eBrk", "45"); await pg.click("#eSave"); await pg.wait_for_timeout(150)
        s = [x for x in await shifts_of(pg, "s1", 2) if x["tpl"] == "tm"][0]
        chk(s["start"] == "10:00" and s["brk"] == 45 and "Shift updated" in await toast(pg), "Editing a shift changes its start and break")
        await pg.click("#undoBtn"); await pg.wait_for_timeout(150)
        s = [x for x in await shifts_of(pg, "s1", 2) if x["tpl"] == "tm"][0]
        chk(s["start"] == "09:30", "Undo restores the old shift times")
        await pg.click('#rotaGrid [data-cell="s1|%s"] [data-shift]' % D(2)); await pg.wait_for_timeout(150)
        await pg.click("#eDel"); await pg.wait_for_timeout(150)
        chk(len(await shifts_of(pg, "s1", 2)) == 1 and "Shift removed" in await toast(pg), "Remove shift in the editor")
        await pg.click("#undoBtn"); await pg.wait_for_timeout(150)
        chk(len(await shifts_of(pg, "s1", 2)) == 2, "Undo brings the removed shift back")
        await swatch(pg, "sick"); await cell(pg, "s1", 3)
        s = await shifts_of(pg, "s1", 3)
        chk(len(s) == 1 and s[0].get("sick") is True, "Sick brush marks a day sick")
        await cell(pg, "s1", 3)
        chk(len(await shifts_of(pg, "s1", 3)) == 0, "Sick brush again clears it")
        await swatch(pg, "erase"); await cell(pg, "s1", 2)
        chk(len(await shifts_of(pg, "s1", 2)) == 0, "Day off / clear brush clears the day")
        await swatch(pg, "te")
        await pg.check('[data-selstaff="s1"]'); await pg.check('[data-selstaff="s3"]')
        await pg.check('[data-selday="%s"]' % D(4)); await pg.check('[data-selday="%s"]' % D(5))
        await pg.click("#applySel"); await pg.wait_for_timeout(150)
        chk(len(await shifts_of(pg, None, 4)) == 2 and len(await shifts_of(pg, None, 5)) == 2, "Tick people and days, Apply adds shifts for all")
        await swatch(pg, "tm")
        await pg.click('#rotaGrid [data-cell="s3|%s"] [data-shift]' % D(4)); await pg.wait_for_timeout(150)
        await pg.check("#eSick"); await pg.click("#eSave"); await pg.wait_for_timeout(150)
        chk(any(x.get("sick") for x in await shifts_of(pg, "s3", 4)), "Shift editor can mark a shift sick")
        await pg.click('[data-editp="s1"]'); await pg.wait_for_timeout(150)
        await pg.fill("#toFrom", D(4)); await pg.click("#toAdd"); await pg.wait_for_timeout(150)
        await pg.click("#mCancel"); await pg.wait_for_timeout(100)
        chk(len((await getdb(pg)).get("timeOff", [])) == 1 and "booked off" in await txt(pg, "#checksBar"), "Booked-off day with a shift raises a warning")
        await pg.click("#clearWk"); await pg.wait_for_timeout(200)
        if await pg.locator("#mOk").count(): await pg.click("#mOk"); await pg.wait_for_timeout(200)
        chk(len(await shifts_of(pg)) == 0, "Clear week removes the week's shifts")
        await pg.click("#qAdd"); await pg.wait_for_timeout(150)
        await pg.fill("#qName", "Nora Casey"); await pg.fill("#qPhone", "0851112233"); await pg.click("#qMore"); await pg.wait_for_timeout(150)
        chk("Nora Casey added" in await txt(pg, "#qAdded") and await pg.input_value("#qName") == "", "Add and add another keeps the form open")
        await pg.fill("#qName", "Liam Doyle"); await pg.click("#qSave"); await pg.wait_for_timeout(150)
        names = [x["name"] for x in (await getdb(pg))["staff"]]
        chk("Nora Casey" in names and "Liam Doyle" in names and "Liam Doyle added" in await toast(pg), "Add a person from the Rota")
        await tab(pg, "team"); await pg.fill("#tName", "Team Added"); await pg.click("#addStaff"); await pg.wait_for_timeout(120)
        chk("Team Added" in await txt(pg, "#staffList"), "Add a person from the Team tab")
        nid = [x for x in (await getdb(pg))["staff"] if x["name"] == "Nora Casey"][0]["id"]
        await pg.click('[data-editstaff="%s"]' % nid); await pg.wait_for_timeout(150)
        await pg.fill("#pf_name", "Nora Casey-Ryan"); await pg.fill("#pf_rate", "15"); await pg.fill("#pf_pin", "12"); await pg.click("#mSave"); await pg.wait_for_timeout(200)
        chk("4 digits" in await toast(pg), "A PIN that isn't 4 digits is refused")
        await pg.fill("#pf_pin", "2468"); await pg.click("#mSave"); await pg.wait_for_timeout(300)
        n = [x for x in (await getdb(pg))["staff"] if x["id"] == nid][0]
        chk(n["name"] == "Nora Casey-Ryan" and str(n["rate"]) == "15", "Editing a person saves name and rate")
        chk("pin" not in n and re.fullmatch(r"[0-9a-f]{64}", n.get("pinHash", "")) is not None, "Clock-in PIN is stored hashed, never as plain digits")
        other = [x for x in (await getdb(pg))["staff"] if x["name"] == "Liam Doyle"][0]["id"]
        await pg.click('[data-editstaff="%s"]' % other); await pg.wait_for_timeout(150)
        await pg.fill("#pf_pin", "2468"); await pg.click("#mSave"); await pg.wait_for_timeout(300)
        chk("already has that PIN" in await toast(pg), "Two people can't share a PIN")
        await pg.click("#mCancel")
        await tab(pg, "rota"); await swatch(pg, "tm"); await cell(pg, other, 1)
        await tab(pg, "team"); await pg.click('[data-delstaff="%s"]' % other); await pg.wait_for_timeout(150)
        d = await getdb(pg)
        chk(all(x["id"] != other for x in d["staff"]) and all(x["staffId"] != other for x in d["shifts"]) and "removed" in await toast(pg), "Removing a person removes them and their upcoming shifts")
        await pg.click("#undoBtn"); await pg.wait_for_timeout(150)
        d = await getdb(pg)
        chk(any(x["id"] == other for x in d["staff"]) and any(x["staffId"] == other for x in d["shifts"]), "Undo brings the person and shifts back")
        await pg.fill("#sName", "Late"); await pg.fill("#sStart", "18:00"); await pg.fill("#sEnd", "23:00"); await pg.click("#addTpl"); await pg.wait_for_timeout(120)
        chk(any(t["name"] == "Late" for t in (await getdb(pg))["templates"]), "Add a shift type")
        tid = [t for t in (await getdb(pg))["templates"] if t["name"] == "Late"][0]["id"]
        await pg.click('[data-deltpl="%s"]' % tid); await pg.wait_for_timeout(120)
        chk(all(t["name"] != "Late" for t in (await getdb(pg))["templates"]), "Remove a shift type")
        await pg.click("#undoBtn"); await pg.wait_for_timeout(120)
        chk(any(t["name"] == "Late" for t in (await getdb(pg))["templates"]), "Undo brings the shift type back")
        await pg.fill("#rName", "Barista"); await pg.click("#addRole"); await pg.wait_for_timeout(120)
        chk("Barista" in (await getdb(pg))["roles"], "Add a role")
        await done(pg)

        # =====================================================================
        # Publish, shared text (sick days not named), shift notice log
        # =====================================================================
        print("--- Publish, shared text, notice log ---")
        ZS = person("s3", "Zelda Quirke", phone="0851234567")
        data = mkdb([S1, S2, ZS], [sh("s1", 2, "09:30", "16:00", tpl="tm"), sh("s2", 2, "16:00", "22:30", tpl="te"),
                                  sh("s3", 2, "", "", sick=True), sh("s1", 3, "09:30", "16:00", tpl="tm")])
        pg = await newpage(b, data); await nextweek(pg)
        chk("isn't published yet" in await txt(pg, "#pubBar"), "Rota starts unpublished")
        await pg.click("#pubBtn"); await pg.wait_for_timeout(200)
        d = await getdb(pg)
        chk(D(0) in d.get("published", {}) and "Rota published" in await toast(pg) and "doesn't message anyone" in await toast(pg), "Publish rota records it and says it doesn't message anyone")
        chk("Published" in await txt(pg, "#pubBar") and "No changes since" in await txt(pg, "#pubBar"), "Publish bar shows 'No changes since'")
        chk(len([e for e in d.get("notice", []) if e["kind"] == "published"]) >= 3, "Publishing logs each future shift in the notice log")
        await swatch(pg, "tm"); await pg.click('#rotaGrid [data-cell="s2|%s"] [data-shift]' % D(2)); await pg.wait_for_timeout(150)
        await pg.fill("#eStart", "17:00"); await pg.click("#eSave"); await pg.wait_for_timeout(200)
        chk("1 change since you published" in await txt(pg, "#pubBar") and "Alex Byrne" in await txt(pg, "#pubBar"), "Change after publishing is flagged with who still needs telling")
        chk("Remember to send" in await toast(pg), "Toast reminds the manager to send the update")
        await pg.click("#pubBtn"); await pg.wait_for_timeout(150)
        chk("Send the updates first?" in await txt(pg, "#modalHost"), "Republishing with unsent changes asks first")
        await pg.click("#rpAnyway"); await pg.wait_for_timeout(200)
        chk("No changes since" in await txt(pg, "#pubBar"), "Republish anyway clears the change flags")
        await tab(pg, "week")
        await pg.click("#shareAll"); await pg.wait_for_timeout(300)
        shared = await pg.evaluate("window.__copied") or await pg.evaluate("(document.getElementById('cpTxt')||{}).value") or ""
        chk("Rota at Test Venue" in shared and "Sam" in shared, "Group-chat text is copied and lists who is on")
        chk("Zelda" not in shared and "Quirke" not in shared and "1 off sick" in shared, "Group-chat text never names who is off sick (counts only)")
        chk("Alex" in shared and "Walsh" not in shared, "Group-chat text uses first names only")
        if await pg.locator("#modalHost #mCancel").count(): await pg.click("#modalHost #mCancel")
        body = await txt(pg, "#noticeBody")
        chk("Published" in body and "Times changed" in body, "Notice log lists Published and Times changed rows")
        chk("Short notice" not in body, "Not flagged short notice when 24h+ was given")
        await pg.fill("#noticeHrs", "9999"); await pg.dispatch_event("#noticeHrs", "change"); await pg.wait_for_timeout(150)
        chk("Short notice" in await txt(pg, "#noticeBody") and (await getdb(pg))["settings"]["noticeHrs"] == 9999, "Raising the notice threshold flags changes as Short notice")
        await tab(pg, "rota"); await swatch(pg, "erase"); await cell(pg, "s1", 3)
        await tab(pg, "week")
        chk("Cancelled" in await txt(pg, "#noticeBody"), "Removing a published shift logs 'Cancelled'")
        link = await pg.evaluate("decodeURIComponent([...document.querySelectorAll('#hoursTable a[href^=\"https://wa.me/\"]')].map(a=>a.href).find(h=>h.includes('353851234567')).split('text=')[1])")
        chk("Off sick" in link and link.startswith("Hi Zelda"), "A person's own weekly message says Off sick (it is not the group text)")
        await done(pg)

        # =====================================================================
        # CSV export and formula guard
        # =====================================================================
        print("--- CSV exports ---")
        EVIL = person("e1", '=HYPERLINK("http://evil.example","x")', phone="0871111111", rate="10")
        PLUS = person("e2", "+SUM(1,1)", rate="10")
        NEG = person("e3", "-5", rate="10")
        AT = person("e4", "@cmd", rate="10")
        data = mkdb([EVIL, PLUS, NEG, AT, S1], [sh(x, 2, "09:30", "16:00", tpl="tm") for x in ("e1", "e2", "e3", "e4", "s1")])
        pg = await newpage(b, data); await nextweek(pg)
        await pg.click("#pubBtn"); await pg.wait_for_timeout(150)
        await swatch(pg, "tm")
        await pg.click('#rotaGrid [data-cell="e1|%s"] [data-shift]' % D(2)); await pg.wait_for_timeout(150)
        await pg.fill("#eStart", "10:00"); await pg.click("#eSave"); await pg.wait_for_timeout(150)
        await tab(pg, "week")
        async with pg.expect_download() as dl: await pg.click("#exportCsv")
        dd = await dl.value; csv = open(await dd.path(), encoding="utf-8-sig").read()
        chk("Payroll hours" in csv and csv.count("Sam Walsh") >= 2, "Payroll CSV downloads with summary and shift detail")
        chk("\"'=HYPERLINK" in csv and '"=HYPERLINK' not in csv, "Payroll CSV: =formula name is neutralised with a leading '")
        chk("\"'+SUM" in csv and "\"'@cmd" in csv, "Payroll CSV: + and @ cells neutralised")
        chk('"-5"' in csv and "\"'-5\"" not in csv, "Payroll CSV: a plain negative number is left alone")
        async with pg.expect_download() as dl: await pg.click("#noticeCsv")
        dd = await dl.value; ncsv = open(await dd.path(), encoding="utf-8-sig").read()
        chk("Logged at" in ncsv and "Times changed" in ncsv and "Published" in ncsv, "Notice-log CSV downloads with its rows")
        chk("\"'=HYPERLINK" in ncsv and '"=HYPERLINK' not in ncsv, "Notice-log CSV: formula guard applies")
        await done(pg)

        # =====================================================================
        # Escaping stored data (XSS)
        # =====================================================================
        print("--- Escaping stored data ---")
        X = "<img src=x onerror=window.__xss=1>"
        data = mkdb([person("x1", X, role="<b id=xr>R</b>", phone="<i>1</i>", notes="<script>window.__xss=2</script>", rate="<u>9</u>")],
                    [sh("x1", 2, "09:30", "16:00", tpl="tm")])
        data["settings"]["venue"] = '"><svg onload=window.__xss=3>'
        data["templates"][0]["name"] = "<img src=y onerror=window.__xss=4>"
        data["templates"][0]["color"] = "red;background:url(javascript:1)"
        data["templates"].append({"id": "bad", "name": "Bad", "start": "<x>", "end": "22:00"})
        data["shifts"].append({"id": "<bad>", "staffId": "x1", "date": "<b>", "start": "09:00", "end": "10:00"})
        data["roles"] = ["<b id=xrole>role</b>"]
        pg = await newpage(b, data)
        await nextweek(pg)
        for t in ("rota", "tonight", "report", "week", "team", "stock", "setup", "rota"):
            await tab(pg, t)
        await pg.click('[data-editp="x1"]'); await pg.wait_for_timeout(150); await pg.click("#mCancel")
        chk(await pg.evaluate("window.__xss") == 0, "No injected script or handler ran")
        chk(await pg.locator("img[src='x'], img[src='y'], svg[onload], #xr, #xrole").count() == 0, "Stored HTML is shown as text, not as elements")
        chk("<img" in await txt(pg, "#rotaGrid"), "The name is shown literally on the rota")
        d = await getdb(pg)
        chk(all(re.fullmatch(r"#[0-9a-f]{6}", t["color"], re.I) for t in d["templates"]), "A bad colour value is replaced")
        chk(all(t["name"] != "Bad" for t in d["templates"]) and all(x["date"] != "<b>" for x in d["shifts"]), "Entries with bad times or dates are dropped")
        chk("script-src" in await pg.evaluate("document.querySelector('meta[http-equiv=Content-Security-Policy]').content"), "Content-Security-Policy is set")
        await tab(pg, "setup")
        bad = dict(data); bad["staff"] = [person("<q>", "Evil " + X)]
        open("/tmp/fc_bad_backup.json", "w").write(json.dumps(bad))
        await pg.set_input_files("#importJson", "/tmp/fc_bad_backup.json"); await pg.wait_for_timeout(500)
        if await pg.locator("#mOk").count(): await pg.click("#mOk"); await pg.wait_for_timeout(500)
        chk(await pg.evaluate("window.__xss") == 0, "Restoring a booby-trapped backup runs nothing")
        await done(pg)

        # =====================================================================
        # Clock-in (kiosk) screen and PIN lockout
        # =====================================================================
        print("--- Clock-in screen ---")
        KS = person("s1", "Sam Walsh", pin="1357")
        KA = person("s2", "Alex Byrne", pin="2468")
        today_shift = {"id": "ts1", "staffId": "s1", "date": T.isoformat(), "start": "00:00", "end": "23:59", "tpl": None, "brk": 0}
        kd = mkdb([KS, KA], [today_shift], country="IE")
        kd["settings"]["kioskCode"] = "9753"
        pg = await newpage(b, kd, ls={"fc-kiosk": "1"})
        chk(await pg.is_visible("#kiosk"), "Kiosk mode comes back after a reload")
        chk(await pg.evaluate("(()=>{const r=document.getElementById('tabs').getBoundingClientRect();const e=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);return !!(e&&e.closest('#kiosk'))})()"), "Kiosk covers the manager tabs")
        chk("Sam" in await txt(pg, "#kGrid") and "Alex" not in await txt(pg, "#kGrid"), "Kiosk lists only people on today's rota")
        await pg.click("#kMore"); chk("Alex" in await txt(pg, "#kGrid"), "Show everyone lists the rest")
        d = await getdb(pg)
        chk(all("pin" not in p and re.fullmatch(r"[0-9a-f]{64}", p.get("pinHash", "")) for p in d["staff"]), "Plain PINs are converted to hashes on load")
        async def keys(code):
            for ch in code: await pg.click('#kPad [data-k="%s"]' % ch)
            await pg.wait_for_timeout(260)
        await pg.click('[data-kp="s1"]'); await pg.wait_for_timeout(100)
        await keys("1357"); await pg.wait_for_timeout(200)
        chk("Hi Sam" in await txt(pg, "#kPad"), "Right PIN opens the clock actions")
        await pg.click('[data-ka="in"]'); await pg.wait_for_timeout(200)
        chk(any(c["type"] == "in" and c["staffId"] == "s1" for c in (await getdb(pg)).get("clock", [])), "Clock in is recorded")
        await pg.wait_for_timeout(2800)
        chk("In since" in await txt(pg, "#kGrid"), "Tile shows 'In since'")
        await pg.click('[data-kp="s1"]'); await keys("1357"); await pg.click('[data-ka="breakStart"]'); await pg.wait_for_timeout(3000)
        chk("On break" in await txt(pg, "#kGrid"), "Start break shows 'On break'")
        await pg.click('[data-kp="s1"]'); await keys("1357"); await pg.click('[data-ka="breakEnd"]'); await pg.wait_for_timeout(3000)
        await pg.click('[data-kp="s1"]'); await keys("1357"); await pg.click('[data-ka="out"]'); await pg.wait_for_timeout(200)
        types = [c["type"] for c in (await getdb(pg)).get("clock", [])]
        chk(types == ["in", "breakStart", "breakEnd", "out"], "In, break, back, out are all recorded: %s" % types)
        await pg.wait_for_timeout(2800)
        await pg.click('[data-kp="s2"]'); await pg.wait_for_timeout(100)
        for i in range(5): await keys("0000")
        await pg.wait_for_timeout(200)
        chk("Too many wrong tries" in await txt(pg, "#kPad"), "Five wrong PINs lock the pad")
        lk = json.loads(await pg.evaluate("localStorage.getItem('fc-kiosk-lock')"))
        chk(lk["until"] > 0 and lk["locks"] == 1, "Lockout is saved in the browser")
        await pg.wait_for_timeout(2800)
        await pg.click('[data-kp="s2"]'); await pg.wait_for_timeout(100)
        chk("Too many wrong tries" in await txt(pg, "#kPad"), "Pad stays locked, even for the right person")
        await pg.wait_for_timeout(2800)
        await pg.goto(URL); await pg.wait_for_timeout(800)
        await pg.click("#kMore"); await pg.click('[data-kp="s1"]'); await pg.wait_for_timeout(100)
        chk("Too many wrong tries" in await txt(pg, "#kPad"), "Lockout survives a page reload")
        await pg.wait_for_timeout(2800)
        await pg.click("#kExit"); await pg.wait_for_timeout(100)
        chk("Too many wrong tries" in await txt(pg, "#kPad") and await pg.is_visible("#kiosk"), "Exit is blocked during a lockout")
        await pg.wait_for_timeout(2800)
        await pg.evaluate("localStorage.setItem('fc-kiosk-lock',JSON.stringify({fails:0,until:Date.now()-1000,locks:1}))")
        await pg.click("#kExit"); await pg.wait_for_timeout(100)
        await keys("1111")
        chk(await pg.is_visible("#kiosk"), "Wrong manager code does not leave the screen")
        await keys("9753"); await pg.wait_for_timeout(300)
        chk(await pg.is_hidden("#kiosk") and await pg.evaluate("localStorage.getItem('fc-kiosk')") is None, "Right manager code leaves the clock-in screen")
        chk(json.loads(await pg.evaluate("localStorage.getItem('fc-kiosk-lock')"))["fails"] == 0, "Right manager code resets the failure count")
        await done(pg)
        pg = await newpage(b, mkdb([person("s1", "Sam Walsh", pin="1357"), person("s2", "Alex Byrne")], [today_shift]))
        await tab(pg, "tonight"); await pg.click("#openKiosk"); await pg.wait_for_timeout(200)
        chk("1 person needs a PIN" in await txt(pg, "#modalHost"), "Open clock-in screen says who still needs a PIN")
        await pg.fill("#kCode", "12"); await pg.click("#kGo"); await pg.wait_for_timeout(200)
        chk("4 to 6 digits" in await toast(pg) and await pg.is_hidden("#kiosk"), "Manager code must be 4 to 6 digits")
        await pg.fill("#kCode", "4321"); await pg.click("#kGo"); await pg.wait_for_timeout(500)
        chk("New clock-in PINs" in await txt(pg, "#modalHost") and await pg.locator("#kPins tr").count() == 1, "A PIN is generated for the person without one and shown once")
        await pg.click("#kGo2"); await pg.wait_for_timeout(300)
        chk(await pg.is_visible("#kiosk") and (await getdb(pg))["settings"]["kioskCode"] == "4321", "Clock-in screen starts")
        await done(pg)

        # =====================================================================
        # Legal links
        # =====================================================================
        print("--- Privacy, terms, DPA ---")
        pg = await newpage(b, mkdb([S1], []))
        await tab(pg, "setup")
        links = await pg.evaluate("[...document.querySelectorAll('#legalLinks a')].map(a=>[a.getAttribute('href'),a.target,a.rel,a.textContent])")
        chk([l[0] for l in links] == ["privacy.html", "terms.html", "dpa.html"], "Settings links to privacy, terms and DPA: %s" % [l[0] for l in links])
        chk(all(l[1] == "_blank" and "noopener" in l[2] for l in links), "Legal links open in a new tab with noopener")
        for f, title in (("privacy.html", "Privacy notice"), ("terms.html", "Terms"), ("dpa.html", "Data processing agreement")):
            lp = await pg.context.new_page()
            await lp.goto(BASE + f); await lp.wait_for_timeout(200)
            chk(title in await lp.title() and await lp.locator("h1").count() >= 1, "%s page opens" % f)
            await lp.close()
        await done(pg)

        # =====================================================================
        # First run
        # =====================================================================
        print("--- First run ---")
        pg = await newpage(b, None)    # brand-new user: nothing stored
        chk(await pg.evaluate("document.getElementById('modalHost').innerHTML.length") > 0, "New user gets a welcome pop-up")
        if HAS_VOICE:
            chk(await pg.locator("#vhNext").count() == 1, "New user's first pop-up is voice help, with a Quick tour option")
            await pg.click("#vhNext"); await pg.wait_for_timeout(150)
        else:
            chk(await pg.locator(".guide").count() == 1, "New user's first pop-up is the quick guide")
        titles = [await txt(pg, "#modalHost .guide h3")]
        while await pg.locator("#gNext").count():
            await pg.click("#gNext"); await pg.wait_for_timeout(60); titles.append(await txt(pg, "#modalHost .guide h3"))
        chk(len(titles) >= 6 and "Build the rota" in titles and "Publish and tell staff" in titles, "New user can step through the quick guide: %s" % titles)
        chk(titles[-1] == "End of the night", "Guide ends on 'End of the night'")
        await pg.click("#gDone"); await pg.wait_for_timeout(150)
        chk(await pg.evaluate("document.getElementById('modalHost').innerHTML") == "" and (await getdb(pg))["seenGuide"] is True, "Finishing the guide closes it and remembers it")
        d = await getdb(pg)
        chk(len(d["staff"]) == 4 and all(x.get("example") for x in d["staff"]), "New user starts with four example people")
        chk(len(d["shifts"]) >= 10 and all(x.get("example") for x in d["shifts"]), "New user starts with a sample week of example shifts")
        chk(await pg.is_visible("#exBanner"), "Example banner is shown")
        chk([t["name"] for t in d["templates"]] == ["Morning", "Evening"] and d["templates"][0]["start"] == "09:30" and d["templates"][1]["end"] == "22:30", "Default shifts are Morning 09:30-16:00 and Evening 16:00-22:30")
        chk(d["roles"] == ["Manager", "Box office", "Medic", "Ice marshal", "Retail host"], "Default roles")
        chk(await pg.evaluate("document.getElementById('country').value") == "IE", "New user's country is Ireland")
        await pg.click("#clearExamples"); await pg.wait_for_timeout(100); await pg.click("#mOk"); await pg.wait_for_timeout(200)
        d = await getdb(pg)
        chk(d["staff"] == [] and d["shifts"] == [], "Remove examples clears the sample people and shifts")
        await pg.evaluate("(()=>{const d=JSON.parse(localStorage.getItem('shiftdesk-v2'));d.seenVoice=true;localStorage.setItem('shiftdesk-v2',JSON.stringify(d))})()")
        await pg.goto(URL); await pg.wait_for_timeout(1000)
        d = await getdb(pg)
        chk(d["staff"] == [] and await pg.evaluate("document.getElementById('modalHost').innerHTML") == "", "After removing examples, a reload brings back neither examples nor the guide")
        await done(pg)
        pg = await newpage(b, mkdb([S1, S2], [sh("s1", 0, "09:30", "16:00", tpl="tm")]))
        await pg.wait_for_timeout(600)
        chk(await pg.evaluate("document.getElementById('modalHost').innerHTML") == "", "Existing user gets no pop-up")
        d = await getdb(pg)
        chk([x["name"] for x in d["staff"]] == ["Sam Walsh", "Alex Byrne"] and not await pg.is_visible("#exBanner"), "Existing user's data is untouched, no examples added")
        await done(pg)
        v1 = {"settings": {"venue": "Old Venue"}, "shifts": [{"name": "Pat Old", "date": D(0), "in": "09:00", "out": "17:00"}], "nights": {}}
        pg = await newpage(b, None, ls={"shiftdesk-v1": json.dumps(v1)})
        d = await getdb(pg)
        chk(any(x["name"] == "Pat Old" for x in d["staff"]) and d["settings"]["venue"] == "Old Venue", "Version-1 data is migrated")
        await done(pg)
        if HAS_VOICE:
            pg = await newpage(b, mkdb([S1], [], seenVoice=False))
            chk("Just say it" in await txt(pg, "#vhT"), "Voice pop-up shows for a user who hasn't seen it")
            await done(pg)
        else:
            print("SKIP voice pop-up check (no voice control on this branch)")

        chk(len(allerrs) == 0, "No page errors in the whole run: %s" % allerrs[:3])
        await b.close()
    print("\n%d checks, %d failed" % (total[0], total[1]))
    for f in fails: print("  FAILED:", f)
    print("ALL OK" if not total[1] else "SOME FAILED")
    sys.exit(1 if total[1] else 0)

asyncio.run(main())
