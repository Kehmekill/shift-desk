import asyncio, json
from playwright.async_api import async_playwright
URL="file://"+__import__("os").path.abspath(__import__("os").path.join(__import__("os").path.dirname(__file__),"..","index.html"))+""
MOCK_LOCAL="""
window.__started=[];class FakeSR{constructor(){this.lang='';}start(){window.__started.push({lang:this.lang,pl:this.processLocally,mode:this.mode});window.__rec=this}stop(){this.onend&&this.onend()}
 static async available(o){return window.__avail||'available'} static async install(o){window.__installed=o;return true}}
window.SpeechRecognition=FakeSR;
"""
DB="JSON.parse(localStorage.getItem('shiftdesk-v2'))"
TODAY="(()=>{const d=new Date();return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0')})()"
async def say(pg,text):
    await pg.fill("#vcIn",text); await pg.click("#vcGo"); await pg.wait_for_timeout(60)
    return (await pg.inner_text("#vcOut")).strip()
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path="/usr/bin/google-chrome")
        ok=True
        def chk(c,msg):
            nonlocal ok
            print(("PASS " if c else "FAIL ")+msg); ok=ok and c
        # ---- first run: voice help is the first pop-up ----
        pg=await b.new_page(viewport={"width":1200,"height":900})
        errs=[];pg.on("pageerror",lambda e:errs.append(str(e)))
        await pg.add_init_script(MOCK_LOCAL)
        await pg.goto(URL); await pg.wait_for_timeout(900)
        title=await pg.evaluate("document.querySelector('#vhT')?.textContent||''")
        chk("Just say it" in title,"first pop-up is voice help: "+title)
        await pg.screenshot(path="/home/claude/test/v_help.png")
        chk(await pg.is_visible("#vhNext"),"new user also offered the quick tour")
        await pg.click("#vhTry"); await pg.wait_for_timeout(200)
        chk(await pg.is_visible("#vcPanel"),"Turn on voice opens the panel")
        st=await pg.evaluate("window.__started")
        chk(bool(st) and st[-1]['pl']==True,"listening started on-device (processLocally): "+json.dumps(st))
        # simulate speech result
        await pg.evaluate("""()=>{const r=window.__rec;const res=[[{transcript:"who's on today"}]];res[0].isFinal=true;r.onresult({results:res});r.onend&&r.onend()}""")
        await pg.wait_for_timeout(100)
        out=(await pg.inner_text("#vcOut")).strip();print("  spoken ->",out)
        chk(out.startswith("On today") ,"speech result answered")
        await pg.screenshot(path="/home/claude/test/v_panel.png")
        tpls=await pg.evaluate(DB+".templates.map(t=>t.name+' '+t.start+'-'+t.end)");print("  templates:",tpls)
        # ---- commands ----
        r=await say(pg,"who's on tonight"); print("  ",r); chk(r.startswith("On today"),"WHO'S ON")
        r=await say(pg,"whos off tomorrow"); print("  ",r); chk(r.startswith("Off tomorrow"),"WHO'S OFF (whos)")
        r=await say(pg,"show rota"); chk(r=="Rota." and await pg.evaluate("!document.getElementById('rota').classList.contains('hide')"),"SHOW rota")
        r=await say(pg,"so team"); chk(r=="Team.","SHOW misheard as 'so'")
        r=await say(pg,"show next week"); chk("next week" in r,"SHOW next week: "+r)
        await say(pg,"show this week")
        r=await say(pg,"when's Sam on"); print("  ",r); chk(r.startswith("Sam"),"WHEN'S")
        # SICK flow with confirm
        r=await say(pg,"six Sam today"); print("  ",r)
        if "Yes or no" in r:
            before=await pg.evaluate(DB+".shifts.filter(s=>s.sick).length")
            r=await say(pg,"yes"); print("  ",r)
            after=await pg.evaluate(DB+".shifts.filter(s=>s.sick).length")
            chk(after>before,"SICK (heard as six) + yes marks sick")
            r=await say(pg,"undo"); print("  ",r); chk(r.startswith("Undone") and await pg.evaluate(DB+".shifts.filter(s=>s.sick).length")==before,"UNDO reverses it")
        else: chk(False,"SICK asked to confirm")
        # 'no' cancels
        r=await say(pg,"sick Jordan today"); r2=await say(pg,"no"); chk(r2=="OK, left as it was.","NO cancels: "+r2)
        # 'now' is not a yes
        r=await say(pg,"sick Jordan today"); n0=await pg.evaluate(DB+".shifts.filter(s=>s.sick).length"); r2=await say(pg,"now"); n1=await pg.evaluate(DB+".shifts.filter(s=>s.sick).length")
        chk(n0==n1,"unclear answer ('now') changes nothing")
        # PUT
        r=await say(pg,"put Sam on Saturday evening"); print("  ",r)
        n0=await pg.evaluate(DB+".shifts.length"); r=await say(pg,"yeah"); n1=await pg.evaluate(DB+".shifts.length"); print("  ",r)
        chk(n1==n0+1 or "already" in r,"PUT adds a shift")
        r=await say(pg,"put Sam on Saturday evening"); chk("already" in r,"PUT twice says already on: "+r)
        r=await say(pg,"but Alex on Sunday"); print("  ",r); chk("Which shift" in r or "Yes or no" in r,"PUT heard as 'but'")
        await say(pg,"no")
        r=await say(pg,"remove Sam Saturday"); print("  ",r); r2=await say(pg,"yes"); chk(r2.startswith("Done"),"REMOVE + yes")
        # WHO'S FREE then PUT uses context
        r=await say(pg,"who's free Saturday evening"); print("  ",r); chk(r.startswith("Free"),"WHO'S FREE")
        # INCIDENT / FOLLOW UP keep words
        r=await say(pg,"Incident: customer slipped at the door, first aid given"); chk(r.startswith("Incident saved: Customer slipped"),"INCIDENT: "+r)
        r=await say(pg,"follow up order more grit"); chk(r.startswith("Follow-up saved: Order more grit"),"FOLLOW UP")
        night=await pg.evaluate(DB+".nights["+TODAY+"]"); print("  night:",night)
        chk("Customer slipped at the door, first aid given" in night.get('inc','') and night.get('fwd','').endswith("Order more grit"),"report lines stored with the words as said")
        # NUMBERS several at once
        r=await say(pg,"numbers walk-ins 120, takings 1450"); print("  ",r)
        night=await pg.evaluate(DB+".nights["+TODAY+"]"); chk(night.get('walk')=='120' and night.get('take')=='1450',"NUMBERS sets two values")
        r=await say(pg,"walk ins for"); night=await pg.evaluate(DB+".nights["+TODAY+"]"); chk(night.get('walk')=='4',"number word 'for' = 4")
        r=await say(pg,"stock"); print("  ",r); chk(r.startswith("There's no stock") or r.startswith("Stock") or r.startswith("Running"),"STOCK")
        r=await say(pg,"blah blah"); r2=await say(pg,"more blah"); chk(r.startswith("Didn't catch") and r2.startswith("Still not"),"miss, then second miss offers typing")
        r=await say(pg,"sick Zebedee today"); print("  ",r); chk(r.startswith("No one called"),"name not found")
        # Irish name sounds-like + near match
        await pg.evaluate("(()=>{const d=JSON.parse(localStorage.getItem('shiftdesk-v2'));d.staff.push({id:'nm1',name:'Niamh Byrne',role:'Box office'},{id:'sb1',name:'Sarah Byrne',role:'Medic'},{id:'sk1',name:'Sarah Kelly',role:'Medic'},{id:'x1',name:'<img src=x onerror=window.__x=1>',role:''});localStorage.setItem('shiftdesk-v2',JSON.stringify(d))})()")
        await pg.reload(); await pg.wait_for_timeout(700); await pg.evaluate("closeModal()"); await pg.click("#vcBtn"); await pg.wait_for_timeout(150)
        r=await say(pg,"when's neve on"); chk(r.startswith("Niamh"),"Niamh heard as 'neve': "+r)
        r=await say(pg,"sick Sarah today"); chk(r.startswith("Two Sarahs"),"two Sarahs asks surname: "+r)
        r=await say(pg,"sick Sarah Kelly today"); chk("Sarah Kelly" in r,"full name picks one")
        await say(pg,"no")
        r=await say(pg,"when's Jordon on"); chk(r.startswith("Did you mean Jordan"),"near match asks: "+r)
        await say(pg,"no")
        # XSS: names and spoken text are shown as text, not HTML
        await say(pg,"<img src=x onerror=window.__x=2>"); await say(pg,"who's off today")
        chk(not await pg.evaluate("window.__x"),"no HTML injection through names or heard text")

        # --- Fable round-1 regressions ---
        r=await say(pg,"numbers takings 1,450"); night=await pg.evaluate(DB+".nights["+TODAY+"]"); chk(night.get('take')=='1450',"takings 1,450 saved as 1450 ("+str(night.get('take'))+")")
        r=await say(pg,"takings 2,300.75"); night=await pg.evaluate(DB+".nights["+TODAY+"]"); chk(night.get('take')=='2300.75',"takings 2,300.75 kept the cents")
        r=await say(pg,"walk ins for 120"); night=await pg.evaluate(DB+".nights["+TODAY+"]"); chk(night.get('walk')=='120',"'walk ins for 120' saves 120")
        await say(pg,"sick Jordan today"); f0=await pg.evaluate(DB+".nights["+TODAY+"].fwd||''"); r=await say(pg,"not now"); f1=await pg.evaluate(DB+".nights["+TODAY+"].fwd||''")
        chk(f0==f1 and r.startswith("Nothing changed yet"),"'not now' during a question changes nothing: "+r)
        await say(pg,"no")
        await pg.evaluate("(()=>{const d=JSON.parse(localStorage.getItem('shiftdesk-v2'));d.staff.push({id:'mk1',name:'Mark Doyle',role:'Medic'});localStorage.setItem('shiftdesk-v2',JSON.stringify(d))})()")
        await pg.reload(); await pg.wait_for_timeout(700); await pg.evaluate("closeModal()"); await pg.click("#vcBtn"); await pg.wait_for_timeout(150)
        r=await say(pg,"sick Mark today"); chk("Mark Doyle" in r,"a person called Mark works: "+r); await say(pg,"no")
        r=await say(pg,"mark Sam sick today"); chk("Sam Walsh" in r,"'mark Sam sick' still means Sam: "+r); await say(pg,"no")
        r=await say(pg,"put Sam off Saturday"); chk(r.startswith("To take someone off"),"'put Sam off' explains Remove: "+r)
        await say(pg,"show next week"); r=await say(pg,"show next week"); t1=await pg.inner_text("#weekTitle"); await say(pg,"show this week"); t0=await pg.inner_text("#weekTitle")
        await pg.click("#nextWk"); t2=await pg.inner_text("#weekTitle"); await pg.click("#thisWk")
        chk(t1==t2,"'show next week' twice stays on next week")
        chk(await pg.evaluate("!('vcCloud' in "+DB+".settings)") and await pg.evaluate("localStorage.getItem('fc-vc-cloud')")!='1',"online-speech consent kept per device, not in synced data")
        await pg.evaluate("document.body.classList.add('staffMode')"); await pg.wait_for_timeout(100)
        chk(not await pg.is_visible("#vcBtn") and not await pg.is_visible("#vcPanel"),"staff mode hides and closes voice at once")
        await pg.evaluate("vcOpen()"); chk(not await pg.is_visible("#vcPanel"),"vcOpen refuses in staff mode")
        await pg.evaluate("document.body.classList.remove('staffMode')"); await pg.wait_for_timeout(100)
        chk(await pg.is_visible("#vcBtn"),"button back after staff mode ends")
        chk(not errs,"no page errors: "+"; ".join(errs))
        # ---- blocked: no on-device speech and online speech off ----
        pg2=await b.new_page(viewport={"width":390,"height":844})
        await pg2.add_init_script(MOCK_LOCAL+"window.__avail='unavailable';")
        await pg2.goto(URL); await pg2.wait_for_timeout(900)
        await pg2.click("#vhClose"); await pg2.wait_for_timeout(100)
        chk(await pg2.evaluate(DB+".seenVoice&&"+DB+".seenGuide"),"Not now marks help as seen")
        await pg2.click("#vcBtn"); await pg2.wait_for_timeout(300)
        out=await pg2.inner_text("#vcOut"); chk("Voice is off on this browser" in out and not await pg2.evaluate("window.__started.length"),"no on-device speech: stays off, nothing sent")
        await pg2.screenshot(path="/home/claude/test/v_blocked_mobile.png")
        await pg2.click("#vcCloudOn"); await pg2.click("#vcMic"); await pg2.wait_for_timeout(200)
        st=await pg2.evaluate("window.__started"); chk(len(st)==1 and not st[0]['pl'],"after allowing online speech, it listens (not on-device)")
        await pg2.reload(); await pg2.wait_for_timeout(900)
        chk(not await pg2.evaluate("!!document.querySelector('#vhT')"),"help doesn't pop up again once seen")
        # downloadable pack
        pg3=await b.new_page(); await pg3.add_init_script(MOCK_LOCAL+"window.__avail='downloadable';")
        await pg3.goto(URL); await pg3.wait_for_timeout(900); await pg3.click("#vhClose"); await pg3.click("#vcBtn"); await pg3.wait_for_timeout(300)
        chk(await pg3.is_visible("#vcDl"),"offers the one-time speech pack download")
        await pg3.click("#vcDl"); await pg3.wait_for_timeout(200); chk(await pg3.evaluate("!!window.__installed"),"download calls install()")
        # existing user who saw the old guide still gets the voice pop-up once
        pg4=await b.new_page(); await pg4.goto(URL); await pg4.wait_for_timeout(300)
        await pg4.evaluate("localStorage.setItem('shiftdesk-v2',JSON.stringify(Object.assign(JSON.parse(localStorage.getItem('shiftdesk-v2')),{seenGuide:true,seenVoice:false})))")
        await pg4.reload(); await pg4.wait_for_timeout(900)
        chk(await pg4.evaluate("!!document.querySelector('#vhT')") and not await pg4.is_visible("#vhNext"),"existing user sees voice help once, without the tour button")
        # kiosk hides the button
        await pg4.evaluate("(()=>{const d=JSON.parse(localStorage.getItem('shiftdesk-v2'));d.settings.kioskCode='1234';d.seenVoice=true;localStorage.setItem('shiftdesk-v2',JSON.stringify(d))})()");await pg4.reload();await pg4.wait_for_timeout(700);await pg4.evaluate("kioskOn()"); await pg4.wait_for_timeout(200)
        chk(not await pg4.is_visible("#vcBtn"),"Speak button hidden on the clock-in screen")
        # --- Fable round-2 regressions ---
        TOM="(()=>{const d=new Date();d.setDate(d.getDate()+1);return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0')})()"
        SICKN=DB+".shifts.filter(s=>s.sick).length"
        pg5=await b.new_page(viewport={"width":1200,"height":900}); errs5=[];pg5.on("pageerror",lambda e:errs5.append(str(e)))
        await pg5.add_init_script(MOCK_LOCAL.replace("stop(){","abort(){window.__aborted=(window.__aborted||0)+1}stop(){"))
        await pg5.goto(URL); await pg5.wait_for_timeout(900); await pg5.click("#vhClose")
        await pg5.evaluate("(()=>{const d=JSON.parse(localStorage.getItem('shiftdesk-v2'));const sam=d.staff.find(p=>/^Sam/.test(p.name));d.shifts=d.shifts.filter(s=>!(s.staffId===sam.id&&s.date==="+TOM+"));d.shifts.push({id:'ov1',staffId:sam.id,date:"+TOM+",start:'17:00',end:'23:00',tpl:null});localStorage.setItem('shiftdesk-v2',JSON.stringify(d))})()")
        await pg5.reload(); await pg5.wait_for_timeout(700); await pg5.evaluate("vcOpen()"); await pg5.wait_for_timeout(100)
        chk(await pg5.evaluate("document.activeElement.id")=="vcIn","desktop: opening the panel puts the cursor in the type box")
        await say(pg5,"incident round two marker"); s0=await pg5.evaluate(SICKN)
        await say(pg5,"sick Sam today"); r=await say(pg5,"undo"); inc=await pg5.evaluate(DB+".nights["+TODAY+"].inc||''")
        chk(r=="OK, left as it was." and "Round two marker" in inc and await pg5.evaluate(SICKN)==s0,"'undo' during a question means No, and doesn't undo an earlier change: "+r)
        await say(pg5,"sick Sam today"); r=await say(pg5,"sure"); chk(r.startswith("Done") and await pg5.evaluate(SICKN)>s0,"'sure' counts as Yes: "+r)
        r=await say(pg5,"undo"); chk(r.startswith("Undone") and await pg5.evaluate(SICKN)==s0,"UNDO still works when no question is open: "+r)
        r=await say(pg5,"put Sam on tomorrow evening"); chk("This replaces 17:00 to 23:00" in r and "Yes or no" in r,"PUT says which shift it replaces: "+r)
        await pg5.click("#vcClose"); await pg5.click("#vcBtn"); await pg5.wait_for_timeout(250)
        chk("Yes or no" not in await pg5.inner_text("#vcOut"),"closing the panel clears an unanswered question")
        n0=await pg5.evaluate(DB+".shifts.length"); await say(pg5,"yes"); chk(await pg5.evaluate(DB+".shifts.length")==n0,"a late 'yes' after closing changes nothing")
        chk(await pg5.evaluate("document.getElementById('vcMic').classList.contains('on')"),"reopening with Speak is listening")
        await pg5.evaluate("window.__old=window.__rec"); await pg5.click("#vcClose"); await pg5.wait_for_timeout(100)
        await pg5.evaluate("""()=>{const r=window.__old;const res=[[{transcript:"incident ghost line"}]];res[0].isFinal=true;r.onresult&&r.onresult({results:res});r.onend&&r.onend()}""")
        await pg5.wait_for_timeout(100); inc=await pg5.evaluate(DB+".nights["+TODAY+"].inc||''")
        chk("host line" not in inc and await pg5.evaluate("window.__aborted")>=1 and not await pg5.evaluate("document.getElementById('vcMic').classList.contains('on')") and (await pg5.inner_text("#vcBtn")).strip()=="Speak","closing the panel stops the mic, and words heard after that are ignored")
        await pg5.evaluate("vcOpen()"); n0=await pg5.evaluate("window.__started.length"); await pg5.evaluate("document.getElementById('vcMic').click();document.getElementById('vcMic').click()"); await pg5.wait_for_timeout(200)
        chk(await pg5.evaluate("window.__started.length")==n0+1,"a double tap starts the mic once only")
        await pg5.evaluate("vcClose();vcOpen();document.getElementById('vcMic').click();vcClose()"); await pg5.wait_for_timeout(200)
        chk(await pg5.evaluate("window.__started.length")==n0+1 and not await pg5.evaluate("document.getElementById('vcMic').classList.contains('on')"),"the mic never starts after the panel has closed")
        chk(not errs5,"no page errors (round 2): "+"; ".join(errs5))
        # a question can't be answered blind after the 'voice is off' message replaces it
        pg6=await b.new_page(); await pg6.add_init_script(MOCK_LOCAL+"window.__avail='unavailable';")
        await pg6.goto(URL); await pg6.wait_for_timeout(900); await pg6.click("#vhClose"); await pg6.evaluate("vcOpen()")
        await say(pg6,"sick Sam today"); s0=await pg6.evaluate(SICKN); await pg6.click("#vcMic"); await pg6.wait_for_timeout(250); await say(pg6,"yes")
        chk(await pg6.evaluate(SICKN)==s0 and not await pg6.evaluate("window.__started.length"),"a hidden question can't be answered Yes, and nothing was sent")
        # touch screens: don't pop the keyboard up over the panel
        cx=await b.new_context(viewport={"width":390,"height":844},has_touch=True,is_mobile=True); pg7=await cx.new_page(); await pg7.add_init_script(MOCK_LOCAL)
        await pg7.goto(URL); await pg7.wait_for_timeout(900); await pg7.click("#vhClose"); await pg7.click("#vcBtn"); await pg7.wait_for_timeout(250)
        chk(await pg7.evaluate("document.activeElement.id")=="vcMic","touch screen: focus goes to the mic, not the type box")
        print("ALL OK" if ok else "SOME FAILED")
        await b.close()
asyncio.run(main())
