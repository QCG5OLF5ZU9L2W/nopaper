"use strict";
const el=id=>document.getElementById(id);
let current=null, item=null, thread=[], saveKey=null, busy=false, dirty=false;
function notice(text){el("status").textContent=text;}
function heldView(held,source){
  const box=document.createElement("div");box.className="held";
  const head=document.createElement("h4");head.textContent="Reserviert für diese Absenderin";box.append(head);
  held.forEach(h=>{
    const line=document.createElement("p");
    line.textContent=h.when+(h.who?" · "+h.who:"")+" · "+h.label+(h.name?" · "+h.name:"")+" · reserviert bis "+h.until+(h.state==="manual"?" · liegt bei der MFA":"");
    if(h.asked){line.textContent+=" · Buchung läuft, Bestätigung geht gleich hinaus.";box.append(line);return;}
    const go=document.createElement("button");go.type="button";go.textContent="Buchen und bestätigen";
    go.onclick=async()=>{
      go.disabled=true;
      try{const r=await api("held-book",{id:source.id,revision:source.revision,code:h.code});
        line.textContent="Termin "+r.when+" wird gebucht. John sendet die Bestätigung an die Patientin und legt die Mail ab.";
        notice("Buchung vorgemerkt. John bucht im Hintergrund und bestätigt per Mail.");}
      catch(e){go.disabled=false;notice(e.message||String(e));}
    };
    line.append(" ",go);box.append(line);
  });
  return box;
}
// J106: mail history with the sender's address; searched only when unfolded.
let trailFor=null;
function clearTrail(){trailFor=null;el("trailbox").open=false;el("trail").replaceChildren();el("trailstatus").textContent="";}
async function loadTrail(){
  if(!item)return;
  const mine=item;trailFor=mine.id;
  el("trail").replaceChildren();el("trailstatus").textContent="Verlauf wird gesucht …";
  let rows;
  try{rows=await api("history",{id:mine.id,revision:mine.revision});}
  catch(e){if(item===mine){el("trailstatus").textContent="Verlauf nicht lesbar: "+e.message;trailFor=null;}return;}
  if(item!==mine)return;
  el("trailstatus").textContent=rows.length?rows.length+(rows.length===1?" Mail":" Mails")+" der letzten sechs Monate, neueste zuerst":"Keine weiteren Mails mit dieser Adresse in den letzten sechs Monaten.";
  el("trail").replaceChildren(...rows.map(r=>{
    const b=document.createElement("button");b.type="button";b.className="trailrow"+(r.current?" current":"");
    b.append(document.createTextNode([r.when,r.way==="von"?"von":"an",r.subject||"(ohne Betreff)",r.folder].filter(Boolean).join(" · ")+(r.current?" · diese Mail":"")));
    if(r.john){const s=document.createElement("small");s.textContent=r.john;b.append(s);}
    b.onclick=async()=>{
      const next=b.nextElementSibling;
      if(next&&next.classList.contains("trailtext")){next.remove();return;}
      const pre=document.createElement("pre");pre.className="trailtext";pre.textContent="Wird gelesen …";b.after(pre);
      try{const m=await api("history-mail",{id:mine.id,revision:mine.revision,ref:r.ref});pre.textContent=m.text+((m.pdfs||[]).length?"\n\nPDF-Anhänge: "+m.pdfs.join(", "):"");}
      catch(e){pre.textContent="Nicht lesbar: "+e.message;}
    };
    return b;
  }));
}
function reset(){
  clearCalendar();
  clearTrail();
  for(const id of ["pregflag","translation"])el(id).hidden=true;
  el("pregflag").textContent="";el("translated").textContent="";
  el("faxpanel").hidden=true;el("faxtext").textContent="";el("pdflinks").replaceChildren();el("send").hidden=false;
  el("comparison").hidden=true;el("latest").textContent="";current=null;
  item=null; thread=[]; dirty=false; saveKey=null;
  el("work").hidden=true;
  for(const id of ["subject","address","original","history"]) el(id).replaceChildren();
  for(const id of ["draft","question","fwdto","fwdnote"]) el(id).value="";
  el("forwardpanel").hidden=true;el("fwdbook").replaceChildren();
}
async function api(action,body){
  const options={cache:"no-store"};
  if(body){options.method="POST";options.headers={"Content-Type":"application/json"};options.body=JSON.stringify(body);}
  if(action==="list" && typeof globalThis.AbortSignal?.timeout==="function")options.signal=AbortSignal.timeout(60000);
  const response=await fetch("api/"+action,options);
  if(!response.ok){
    if([401,403].includes(response.status)){ reset();el("list").replaceChildren(); }
    const err=new Error(await response.text());err.status=response.status;throw err;
  }
  return response.json();
}
// J130 (15): a valid pickup code in the mail – send only after the staff member types JA!
async function apiCode(action,body){
  try{return await api(action,body);}
  catch(e){
    if(e.status!==428)throw e;
    const answer=prompt(e.message);
    if(answer!=="JA!"){const stop=new Error("Nicht gesendet. Die Mail bleibt im Entwurf.");stop.status=428;throw stop;}
    return await api(action,{...body,ja:"JA!"});
  }
}
async function task(fn){
  if(busy)return;
  busy=true;
  const fields=[...document.querySelectorAll("button,textarea")];
  fields.forEach(x=>x.disabled=true);
  try{await fn();}catch(e){
    notice(e.name==="TimeoutError"?"Zeitüberschreitung beim Laden der Postfachliste. Bitte erneut aktualisieren.":e.message || "Anfrage fehlgeschlagen. Bitte erneut aktualisieren.");
    if(e.status===409&&item){
      try{
        const fresh=await api("list");
        const candidates=[];
        for(const row of fresh){
          if(row.id===item.id || (row.subject===item.draftSubject && row.to===item.to)) candidates.push(row);
        }
        current=null;
        for(const row of candidates){
          try{const ctx=await api("open",{id:row.id});
            if(ctx.source===item.source){current={...ctx,id:row.id};break;}
          }catch(ignore){}
        }
        el("latest").textContent=current?.draft||"Kein aktueller Entwurf zu dieser Originalmail gefunden.";
        el("adopt").hidden=!current;el("comparison").hidden=false;
      }catch(ignore){}
    }
  }
  finally{busy=false;fields.forEach(x=>x.disabled=false);}
}
function canLeave(){return (!dirty&&!picks.size&&!waitPick)||confirm("Ungespeicherte Fassung verwerfen?");}
function refreshAlerts(){
  api("calendar-status").then(alerts=>{el("alerts").textContent=alerts.map(r=>r.state==="note"?"Hinweis · "+r.when+" · "+r.label:(r.state==="sent"?"Im Kalender reserviert bis "+r.until:"Termin manuell prüfen")+" · "+r.label+" · "+r.when+" · Code "+r.code).join("\n");}).catch(()=>{el("alerts").textContent="Kalenderstatus derzeit nicht verfügbar.";});
}
function bindRow(b,row){
    b.onclick=()=>task(async()=>{
      if(!canLeave())return;
      notice("Mail und PDF-Anhänge werden gelesen …");
      const data=await api("open",{id:row.id});reset();item={id:row.id,draftSubject:row.subject,...data};
      // J47: each PDF opens in a new tab with the browser's own viewer, straight from the mailbox.
      el("pdflinks").replaceChildren(...(data.pdfs||[]).map((name,n)=>{const a=document.createElement("a");a.href="api/pdf?"+new URLSearchParams({id:row.id,rev:data.revision,n:String(n)});a.target="_blank";a.rel="noopener noreferrer";a.textContent="PDF anzeigen: "+name;a.style.marginRight="1em";return a;}));
      el("faxpanel").hidden=!(data.fax||(data.pdfs||[]).length);el("faxtext").textContent=(data.fax||"")+(data.fax?.length>22000?"\n\nFür den Chat werden die ersten 22.000 Zeichen verwendet.":"");el("send").hidden=data.faxBlocked;
      el("subject").textContent=data.subject;el("original").textContent=data.original;
      el("address").textContent="Von "+data.sender+(data.received?" · "+data.received:"")+" · Antwort an "+data.to;
      el("stamm").replaceChildren();el("stamm").hidden=true;
      el("johnstatus").textContent=data.johnStatus||"";el("johnstatus").hidden=!data.johnStatus;
      el("revise").textContent=row.kind==="review"?"Antwort vorschlagen":"Entwurf überarbeiten";
      el("save").textContent=row.kind==="review"?"Ersten Entwurf speichern":"Entwurf übernehmen";
      el("draft").value=data.draft;el("work").hidden=false;
      fillForwardBook(data.forwardBook||[]);
      loadReading(item);
      for(const x of el("list").children)x.setAttribute("aria-current",String(x===b));
      notice("");
    });
}
async function loadList(){
  notice("Postfachliste wird geladen …");
  refreshAlerts();
  const rows=await api("list");el("list").replaceChildren();
  for(const group of ["review","draft"]){
    const subset=rows.filter(row=>(row.kind||"draft")===group);
    if(!subset.length)continue;
    const label=document.createElement("h3");label.textContent=group==="review"?"Posteingang":"Mit Entwurf";el("list").append(label);
    for(const row of subset){
    const b=document.createElement("button");b.textContent=(row.subject||"(ohne Betreff)")+" · "+row.to+" · "+row.status+" · UID "+row.uid;
    // J112: the light only if John already knows it (read ahead or opened); the list never asks for it.
    const dot=ampel(row.ampel,false);if(dot)b.prepend(dot);
    b.setAttribute("aria-current",String(row.id===item?.id));
    bindRow(b,row);
    el("list").append(b);
    }
  }
  notice(rows.length===1?"1 Nachricht im Posteingang":rows.length?rows.length+" Nachrichten im Posteingang":"Der Posteingang enthält keine anzuzeigenden Nachrichten.");
}
function pregnancy(state,text){
  const banner=el("pregflag");banner.dataset.state=state;banner.textContent=text;banner.hidden=!text;
  banner.style.borderLeft="";
}
// Colours come from the calendar and are set as style properties only, never as markup.
function paint(node,color,width){if(color)node.style.borderLeft=(width||5)+"px solid "+color;}
// J112: the patient file (mirror, E87) as a small traffic light; the details appear on hover, on keyboard focus or on
// a tap. Built from text nodes only, never markup. Green: found; yellow: please check or several people; red: not
// found although the mail concerns a patient; grey: not reachable. No light without a patient reference.
function ampel(st,focusable){
  if(!st?.state)return null;
  const make=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;};
  const dot=make("span","amp");dot.dataset.state=st.state;
  const tip=make("span","amp-tip");tip.append(make("strong","",st.title||st.line||""));
  // J121: a wish for a prescription puts the quarter's case first; without a case this quarter with the hint.
  const sc=st.schein,scLine=sc?make("span","amp-line"+(sc.warn?" amp-warn":""),sc.text+(sc.hint?" – "+sc.hint:"")):null;
  if(sc&&sc.rezept)tip.append(scLine);
  if(st.state==="found"||st.state==="check"){
    const l=make("span","amp-line");
    l.append("zuletzt da ",make("strong","",st.visit||"noch kein Besuch erfasst")," · Arzt beim letzten Besuch ",make("strong","",st.doctor||"nicht hinterlegt"));
    tip.append(l);
    // J118: found by one name only while the other read name does not fit - show both, text only.
    if(st.kartei_first)tip.append(make("span","amp-line","Vorname in der Kartei: "+st.kartei_first+" · gelesen: "+(st.read_first||"")));
    if(st.read_last)tip.append(make("span","amp-line","gelesener Nachname passt nicht: "+st.read_last));
    if(sc&&!sc.rezept)tip.append(scLine);
  }
  for(const p of st.people||[])tip.append(make("span","amp-line",p.first+(p.year?", *"+p.year:"")+" · "+(p.visit?"zuletzt da "+p.visit:"noch kein Besuch")+" · "+(p.doctor||"Arzt nicht hinterlegt")));
  const notes=[];
  if(st.via)notes.push("gefunden über "+st.via);
  if(st.state==="none")notes.push("weder Adresse, Name noch Telefonnummer passen · bitte im AIS suchen");
  if(st.other)notes.push("Mail betrifft eine andere Person – der Treffer kann die Absenderin sein");
  if(st.stand)notes.push("Stand der Kartei "+st.stand);
  if(notes.length)tip.append(make("small","",notes.join(" · ")));
  dot.append(tip);
  dot.setAttribute("aria-label",(st.title||"")+(st.visit?", zuletzt da "+st.visit:""));
  if(focusable){dot.tabIndex=0;dot.setAttribute("role","button");dot.addEventListener("click",()=>dot.classList.toggle("open"));}
  return dot;
}
function stammCard(st){
  const box=el("stamm"),dot=ampel(st,true);
  // J121: for a prescription wish the quarter's case is visible next to the light, not only on hover.
  const sc=st&&st.schein,badge=sc&&sc.rezept?Object.assign(document.createElement("span"),{className:"schein"+(sc.warn?" warn":""),textContent:sc.text+(sc.hint?" – "+sc.hint:"")}):null;
  box.replaceChildren(...(dot?[dot]:[]),...(badge?[badge]:[]));box.hidden=!dot;
}
// J123: the complete reply for a prescription wish without the card read this quarter. An empty draft is filled; a
// draft staff already have stays, and a button puts the template in on request. Text only.
function rezeptDraft(text){
  if(!text)return;
  if(!el("draft").value.trim()){el("draft").value=text;dirty=true;saveKey=null;notice("Antwortvorschlag aus der Vorlage „Rezept ohne Schein“. Bitte prüfen und senden.");return;}
  const b=document.createElement("button");b.type="button";b.className="schein-vorlage";b.textContent="Vorlage „Rezept ohne Schein“ einsetzen";
  b.onclick=()=>{el("draft").value=text;dirty=true;saveKey=null;b.remove();notice("Vorlage „Rezept ohne Schein“ eingesetzt. Bitte prüfen und senden.");};
  el("stamm").append(b);
}
async function loadReading(source){
  const pane=el("translation"), output=el("translated");
  pane.hidden=false;output.textContent="John prüft die Sprache und übersetzt bei Bedarf …";
  const mention=(source.mentions||[]).join(", ");
  if(mention)pregnancy("uncertain",mention+" im Text erwähnt · Zuordnung wird geprüft.");
  try{
    const info=await api("reading",{id:source.id,revision:source.revision});
    if(item!==source)return;
    output.textContent=info.translation;pane.hidden=!info.translation;
    // J110: last visit and treating doctor from the mirror, or "Neupatient"; text only, never markup.
    stammCard(info.stamm||{});
    rezeptDraft(info.rezeptDraft||"");
    if(source.original.length>=24000 && info.translation)output.textContent+="\n[Übersetzt wurde der in Johm sichtbare Auszug.]";
    const lines=info.hits.map(h=>{
      const label=h.id==="pregnancy" && h.state==="reported"?"Schwangerschaft oder positiver Test angegeben":h.id==="urgent"?(h.state==="reported"?"Dringendes Anliegen":"Möglicherweise dringend"):h.label+(h.state==="reported"?" angegeben":" · Angabe unklar");
      return label+(h.id==="pregnancy"?" · Raster und Zeitpunkt prüfen.":h.id==="urgent"?" · Bitte sofort prüfen.":"")+"\n„"+h.evidence+"“";
    });
    for(const label of info.unverified||[])lines.push(label+" · Merkmal unklar, bitte Original prüfen.");
    pregnancy(info.hits.some(h=>h.state==="reported")?"reported":"uncertain",lines.join("\n\n"));
    // J69: also with a pregnancy; the search stays in the raster for pregnant patients or says that staff assign.
    if(source.calendarEnabled)loadCalendar(source);
  }catch(error){
    if(item!==source)return;
    output.textContent="Sprach- und Merkmalsprüfung fehlgeschlagen. Bitte Original lesen. "+error.message;
    if(mention)pregnancy("uncertain",mention+" im Text erwähnt · Bitte Original prüfen.");
  }
}
function renderThread(){
  el("history").replaceChildren();
  for(const m of thread){
    const p=document.createElement("p");p.textContent=(m.role==="user"?"MFA: ":"John: ")+m.content;el("history").append(p);
  }
}
function isDoneCommand(){
  return el("question").value.trim().toLowerCase()==="erledigt";
}
async function finishItem(){
  if(!item)return;
  const result=await api("finish",{id:item.id,revision:item.revision});
  reset();
  try{await loadList();notice(result.notice);}
  catch{notice(result.notice+" Liste bitte aktualisieren.");}
}
el("question").addEventListener("keydown",event=>{
  // Enter sends, Shift+Enter starts a new line, Ctrl+Enter asks for a reply draft.
  if(event.key!=="Enter" || event.shiftKey || event.isComposing)return;
  event.preventDefault();
  if(isDoneCommand())task(finishItem);
  else if(el("question").value.trim()){
    const mode=event.ctrlKey||event.metaKey?"revise":"ask";
    task(()=>chat(mode)).then(()=>{if(item)el("question").focus();});
  }
});
async function chat(mode){
  if(isDoneCommand())return finishItem();
  const question=el("question").value.trim() || (mode==="revise" ? "Formuliere einen passenden Antwortvorschlag für die Praxis." : "");if(!item||!question){notice("Bitte eine Frage oder Stichpunkte eingeben.");return;}
  notice("John bearbeitet die Anfrage …");
  const r=await api("chat",{id:item.id,revision:item.revision,question,days:el("calendar").hidden?null:(Number(el("caldays").value)||null),draft:editableBase(),history:thread.slice(-10),mode,override:calOverride,shown:calShown,lookup:calLookup});
  if(draftBlock && (mode==="revise" || r.patientReply)){
    if(r.text.split(slotToken).length!==2)throw new Error("John konnte die Terminauswahl nicht in die Überarbeitung übernehmen. Der bisherige Entwurf enthält die gewählten Termine.");
    r.text=r.text.replace(slotToken,draftBlock);
  }else if(draftBlock){r.text=r.text.replaceAll(slotToken,draftBlock);}
  thread.push({role:"user",content:question},{role:"assistant",content:r.text});renderThread();el("question").value="";
  if("calendar" in r && item.calendarEnabled)loadCalendar(item,Number(el("caldays").value)||undefined,r.calendar,null);
  if(r.waitlist){const go=waitOpeners.get(r.waitlist.index);if(go)await go(r.waitlist.prefs);else notice("Bitte zuerst „Passende Termine“ laden, dann erneut „auf die Nachrückliste“.");}
  if(mode==="revise" || r.patientReply){el("draft").value=r.text;dirty=true;saveKey=null;notice(!picks.size && el("wishes").querySelector(".slots button")?"Vorschlag aktualisiert. Termine bitte unter „Passende Termine“ anklicken, sie werden in den Text eingefügt.":"Vorschlag aktualisiert. Bitte vor dem Speichern prüfen.");}
  else notice("");
}
el("draft").oninput=()=>{dirty=true;saveKey=null;};
el("ask").onclick=()=>task(()=>chat("ask"));el("revise").onclick=()=>task(()=>chat("revise"));
el("refresh").onclick=()=>task(loadList);
el("save").onclick=()=>task(async()=>{
  if(picks.size||waitPick){notice("Terminauswahl und Nachrückliste sind für den Direktversand. Zum reinen Speichern Auswahl aufheben.");return;}
  if(!item||!dirty){notice("Der Entwurf wurde noch nicht geändert.");return;}
  saveKey??=crypto.randomUUID();
  const result=await api("save",{id:item.id,revision:item.revision,text:el("draft").value,action:saveKey});
  dirty=false;item.id=result.id;const ctx=await api("open",{id:result.id});
  Object.assign(item,ctx);el("save").textContent="Entwurf übernehmen";el("revise").textContent="Entwurf überarbeiten";saveKey=null;el("draft").value=ctx.draft;await loadList();notice("Entwurf in Mailcow aktualisiert.");
});
el("send").onclick=()=>task(async()=>{
  const text=editableBase();
  if([...picks.values()].some(row=>row.preview)){notice("Vorschau: Der markierte Platz kann erst im Livebetrieb reserviert und versendet werden.");return;}
  if(!item || !text.trim()){notice("Bitte zuerst einen Antworttext eingeben.");return;}
  if(!confirm("Antwort jetzt an "+item.to+" senden?"+(picks.size?" Dabei "+picks.size+" Termin(e) reservieren"+([...picks.values()].some(p=>p.old)?" und den bisherigen Termin freigeben":"")+".":"")+(waitPick?" Auf die Nachrückliste: "+waitPick.label+".":"")))return;
  const first=earliest();
  const result=await apiCode("send",{id:item.id,revision:item.revision,text,picks:[...picks.values()].map(p=>({...p,deadline:first.deadline})),waitlist:waitPick});
  reset();
  notice(result.notice);
  try{await loadList();notice(result.notice);}catch{notice(result.notice+" Liste bitte aktualisieren.");}
});
// Forwarding: any address can be typed, configured recipients are one click away.
function addresses(text){return text.split(/[,;\n]/).map(part=>{const m=part.match(/<([^<>]+)>/);return (m?m[1]:part).trim();}).filter(Boolean);}
function fillForwardBook(book){
  const row=el("fwdbook");row.replaceChildren();
  for(const entry of book){
    const b=document.createElement("button");b.type="button";b.textContent=entry.name;b.title=entry.address;
    b.onclick=()=>{const list=addresses(el("fwdto").value);
      if(!list.some(a=>a.toLowerCase()===entry.address.toLowerCase()))list.push(entry.address);
      el("fwdto").value=list.join(", ");};
    row.append(b);
  }
  row.hidden=!book.length;
}
el("forward").onclick=()=>{if(!item)return;el("forwardpanel").hidden=!el("forwardpanel").hidden;if(!el("forwardpanel").hidden)el("fwdto").focus();};
el("fwdcancel").onclick=()=>{el("forwardpanel").hidden=true;};
el("fwdsend").onclick=()=>task(async()=>{
  if(!item)return;
  const list=addresses(el("fwdto").value);
  if(!list.length){notice("Bitte mindestens eine Empfängeradresse eingeben.");el("fwdto").focus();return;}
  const known=new Set((item.forwardBook||[]).map(e=>e.address.toLowerCase()));
  const lines=list.map(a=>"• "+a+(known.has(a.toLowerCase())?"":"   ← bitte Schreibweise prüfen"));
  if(!confirm("Originalmail mit allen Anhängen weiterleiten an:\n\n"+lines.join("\n")+"\n\nBetreff: "+item.subject))return;
  const result=await apiCode("forward",{id:item.id,revision:item.revision,to:list.join(", "),note:el("fwdnote").value});
  el("forwardpanel").hidden=true;el("fwdto").value="";el("fwdnote").value="";
  notice(result.notice);
});
el("fwdto").onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();el("fwdsend").click();}};
el("adopt").onclick=()=>{
  if(!current||!canLeave())return;
  item={...current,draftSubject:item.draftSubject};el("draft").value=item.draft;dirty=false;saveKey=null;thread=[];renderThread();
  el("comparison").hidden=true;current=null;notice("Aktueller Mailcow-Stand geladen.");
};
const picks=new Map();
const slotToken="[[JOHM_TERMINE]]";
let draftBlock="";
function editableBase(){
  const text=el("draft").value;
  if(!draftBlock)return text;
  if(text.split(draftBlock).length!==2)throw new Error("Die Terminliste im Text wurde geändert. Bitte die Zeiten über die Terminschaltflächen wählen oder die letzte Textänderung rückgängig machen.");
  return text.replace(draftBlock,slotToken);
}
// J102: every slot has its own deadline; the offer takes the earliest of the chosen slots.
function earliest(){return [...picks.values()].reduce((a,b)=>!a||b.deadline<a.deadline?b:a,null);}
function applySlots(base,phrases){
  const rows=[...picks.values()].sort((a,b)=>a.index-b.index || a.start-b.start);
  const groups=new Set(rows.map(r=>r.index));
  const list=rows.map(r=>(groups.size>1?"["+String(r.index+1)+"] ":"")+"• "+r.label).join("\n");
  draftBlock=list?phrases.offer+"\n"+list+"\n\n"+((earliest()||{}).deadlineLabel||phrases.deadline):"";
  let body=base.trim() || phrases.intro;
  // J113 (c): from round 2 on the offer is built from the templates only; a draft the model wrote before is not used.
  if(list && phrases.round && !body.includes(slotToken))body=phrases.intro;
  if(list && phrases.salutation && /^(?:guten tag|hallo|hello|dear sir or madam)[,!]?(?:\n|$)/i.test(body)){
    body=body.replace(/^[^\n]+/,()=>phrases.salutation);
  }
  if(!body.includes(slotToken) && list){
    if(/(?:Termin|Vorsorge)[^\n]{0,120}:\s*\n+\[VON DER MFA ZU ERGÄNZEN\]/i.test(body)){
      body=body.replace(/^([^\n]*(?:Termin|Vorsorge)[^\n]{0,120}:)\s*\n+\[VON DER MFA ZU ERGÄNZEN\]$/im,slotToken);
    }else if(phrases.contact && body.includes(phrases.contact)){
      body=body.replace(phrases.contact,slotToken+"\n\n"+phrases.contact);
    }else body+="\n\n"+slotToken;
  }
  body=body.replace(slotToken,draftBlock).replace(/\n{3,}/g,"\n\n").trim();
  // J113: the text of the round stands right after the list (outside the list block, so it is sent as written).
  if(list && phrases.round && !body.includes(phrases.round))body=body.replace(draftBlock,draftBlock+"\n\n"+phrases.round);
  // J69: a medical question gets the sentence of the practice, never an answer.
  if(list && phrases.medical && !body.includes(phrases.medical)){
    if(phrases.contact && body.includes(phrases.contact))body=body.replace(phrases.contact,phrases.medical+"\n\n"+phrases.contact);
    else body+="\n\n"+phrases.medical;
  }
  if(list && phrases.contact && !body.includes(phrases.contact))body+="\n\n"+phrases.contact;
  if(list && phrases.closing && !body.includes(phrases.closing.split("\n")[0]) && !/^(?:(?:mit |besten |vielen )?freundlichen grüßen|freundliche grüße|beste grüße|herzliche grüße|liebe grüße|viele grüße|kind regards|best regards|sincerely|yours sincerely|best wishes)[,! .]*$/im.test(body))body+="\n\n"+phrases.closing;
  el("draft").value=body;dirty=true;saveKey=null;
}
let calRequest=0, calOverride=null, calShown=null, calDouble=null, calLookup={}, lookupDraft="";
// J134: per wish, what staff typed as note (kept when the double box changes) and John's reason, asked once per mail.
let calNotes={}, calReasons={};
function clearCalendar(){
  ++calRequest;picks.clear();waitPick=null;waitOpeners.clear();draftBlock="";calOverride=null;calShown=null;calDouble=null;calLookup={};lookupDraft="";calNotes={};calReasons={};
  el("caldays").value="";el("calfacts").hidden=true;el("calendar").hidden=true;el("offerpreview").hidden=true;el("wishes").replaceChildren();
}
function previewOffer(){
  const rows=[...picks.values()];
  const heading=rows.some(r=>r.preview)?"Vorschau der Terminauswahl":"Terminangebot beim Senden";
  el("offerpreview").textContent=(rows.length?heading+":\n"+rows.map(r=>r.person+" · "+r.label).join("\n")+"\n"+earliest().deadlineLabel:"")+(waitPick?(rows.length?"\n\n":"")+"Nachrückliste beim Senden: "+waitPick.label:"");
  el("offerpreview").hidden=!rows.length&&!waitPick;
}
// J48: "Auf die Nachrückliste". Staff confirm type, practitioner, dates and name; written into VisitPlan when the reply is sent.
let waitPick=null;
const waitOpeners=new Map();
// J52: one status line per wish, always visible; the button only where the list is possible.
function waitlistView(w,index,source,version,days){
  const m=w.waitlist;
  const box=document.createElement("div");box.className="waitlist"+(m.highlight?" highlight":"")+(m.offer?"":" off");
  const status=document.createElement("strong");
  const on=(m.on_list||[]).map(h=>h.summary+" · "+h.practitioner+(h.to?" · bis "+h.to.slice(6,8)+"."+h.to.slice(4,6)+".":"")).join("; ");
  status.textContent="Nachrückliste: "+(on?"steht schon drauf ("+on+")":m.offer?(m.highlight?"empfohlen – "+m.why:"möglich"):"nicht möglich – "+(m.why||""));
  box.append(status);
  if(!m.offer)return box;
  const button=document.createElement("button");button.type="button";button.textContent="Auf die Nachrückliste";
  const why=document.createElement("span");why.className="hint";
  const form=document.createElement("div");form.hidden=true;
  box.append(" ",button,why,form);
  const field=(label,input)=>{const l=document.createElement("label");l.append(label+" ",input);return l;};
  const open=async(prefs)=>{
    if(item!==source||version!==calRequest)return;
    if(!form.hidden&&!prefs){form.hidden=true;return;}
    form.replaceChildren();form.hidden=false;
    const info=document.createElement("p");info.textContent="Nachrückliste wird aus VisitPlan geladen …";form.append(info);
    let o;
    try{o=await api("waitlist",{id:source.id,revision:source.revision,index,days,override:calOverride,prefs:prefs||null});}
    catch(e){info.textContent="Nachrückliste nicht verfügbar: "+e.message;return;}
    if(item!==source||version!==calRequest)return;
    info.textContent=o.existing.length?"Steht schon auf der Nachrückliste: "+o.existing.map(e=>e.summary+" · "+e.practitioner).join("; ")+". Ein zweiter Eintrag ist meist nicht nötig.":"";
    info.hidden=!o.existing.length;
    const select=(list,value)=>{const s=document.createElement("select");s.append(new Option("bitte wählen",""));for(const [v,text] of list)s.append(new Option(text,v,false,v===value));s.value=value||"";return s;};
    const type=select(o.types.map(x=>[x.code,x.code+" · "+x.name]),o.preset.type);
    const doctor=select(o.practitioners.map(x=>[x.id,x.name]),o.preset.practitioner);
    const first=document.createElement("input");first.type="date";first.value=o.preset.first;
    const last=document.createElement("input");last.type="date";last.value=o.preset.last;
    const urgent=document.createElement("input");urgent.type="checkbox";urgent.checked=!!o.preset.urgent;
    const vorname=document.createElement("input");vorname.value=o.preset.vorname;vorname.placeholder="Vorname";
    const name=document.createElement("input");name.value=o.preset.name;name.placeholder="Name";
    const extra=document.createElement("input");extra.value=o.preset.note||"";extra.maxLength=120;extra.placeholder="Anmerkung (z. B. Zusatzleistung)";
    const keep=document.createElement("button");keep.type="button";keep.textContent="Für die Antwort vormerken";
    const drop=document.createElement("button");drop.type="button";drop.textContent="Nicht vormerken";
    const state=document.createElement("p");state.className="hint";
    const show=()=>{state.textContent=waitPick&&waitPick.index===index?"Vorgemerkt: Beim Senden kommt "+(vorname.value+" "+name.value).trim()+" auf die Nachrückliste, und die Antwort bekommt den Absatz mit dem Einwilligungslink.":"";button.setAttribute("aria-pressed",String(!!(waitPick&&waitPick.index===index)));previewOffer();};
    keep.onclick=()=>{
      if(!type.value||!doctor.value||!first.value||!last.value||!name.value.trim()){state.textContent="Bitte Terminart, Behandler, beide Daten und den Namen angeben.";return;}
      if(first.value>last.value){state.textContent="Das früheste Datum liegt nach dem spätesten.";return;}
      waitPick={index,days,override:calOverride,type:type.value,practitioner:doctor.value,first:first.value,last:last.value,urgent:urgent.checked,name:name.value.trim(),vorname:vorname.value.trim(),note:extra.value.trim(),label:(type.selectedOptions[0]||{}).text+" · "+(doctor.selectedOptions[0]||{}).text+" · "+first.value+" bis "+last.value};
      show();
    };
    drop.onclick=()=>{if(waitPick&&waitPick.index===index)waitPick=null;show();};
    const problems=document.createElement("p");problems.className="hint";problems.textContent=(o.problems||[]).length?"Nicht alle Listen lesbar: "+o.problems.join(" "):"";
    form.append(field("Terminart",type),field("Behandler",doctor),field("frühestens",first),field("spätestens",last),field("dringend",urgent),vorname,name,field("Anmerkung",extra),keep,drop,state,problems);
    show();
    // From the chat: marked at once when everything is clear, otherwise the form says what is missing.
    if(prefs){keep.onclick();box.scrollIntoView({block:"center"});}
  };
  button.onclick=()=>task(()=>open(null));
  waitOpeners.set(index,prefs=>open(prefs||{}));
  return box;
}
// A cancellation (J41): what John did with it, or the entries staff can free with one click.
function cancelView(w,index,source){
  const box=document.createElement("div");box.className="oldpick";
  const c=w.cancel||{},line=document.createElement("p");
  const texts={freigegeben:"Abgesagt und im Kalender freigegeben: "+c.when+".",vorbei:"Der Termin am "+c.when+" hat schon begonnen. Nichts freigegeben.",
    vorschau:"Vorschau: Der Termin würde freigegeben. Freigaben sind ausgeschaltet.",nicht_gefunden:"Termin im Kalender nicht gefunden. Bitte von Hand freigeben.",
    bestaetigung:"Absage angekündigt für "+c.when+", aber nicht von der im Termin hinterlegten Adresse. John hat dorthin einen Bestätigungslink geschickt; der Termin bleibt bis zur Bestätigung. Nach Rücksprache können Sie ihn unten selbst freigeben.",
    gescheitert:"Freigabe vom Kalender abgelehnt (Eintrag geändert oder Serie). Bitte prüfen.",fehler:"Kalender nicht erreichbar. Bitte später erneut öffnen.",
    offen:"Termin nicht sicher gefunden. Bitte den richtigen freigeben:"};
  line.textContent=texts[c.state]||texts.fehler;
  // J128 (4): why a move freed the old appointment at once.
  if(c.state==="freigegeben"&&w.why)line.textContent=line.textContent.replace(/\.$/,w.why==="bald"?" (Termin heute/morgen).":" (Absage in der Mail).");
  box.append(line);
  if(c.state==="offen"||c.state==="gescheitert"||c.state==="bestaetigung"){
    const weak=(c.options||[]).filter(o=>o.weak);
    if(weak.length){
      const hint=document.createElement("p");hint.className="hint";
      hint.textContent="Nur ein Teil des Namens passt – vermutlich andere Patientinnen, daher ohne Knopf. Bitte im Kalender prüfen: "+weak.map(o=>o.label).join("; ");
      box.append(hint);
      if(weak.length===(c.options||[]).length)line.textContent="Termin nicht gefunden. Im Kalender stehen nur Einträge, bei denen ein Teil des Namens passt.";
    }
    for(const o of (c.options||[]).filter(o=>!o.weak)){
      const row=document.createElement("p"),b=document.createElement("button");
      b.type="button";b.textContent="Freigeben";
      b.onclick=async()=>{
        if(busy||item!==source)return;
        if(!confirm("Diesen Termin freigeben?\n\n"+o.label+"\n\nDie Patientin wird nicht benachrichtigt."))return;
        b.disabled=true;
        try{const r=await api("cancel-release",{id:source.id,revision:source.revision,index,old:o.id});line.textContent="Abgesagt und im Kalender freigegeben: "+r.when+".";box.querySelectorAll("button").forEach(x=>x.remove());}
        catch(e){b.disabled=false;notice(e.message);}
      };
      row.append(b," "+o.label);box.append(row);
    }
  }
  return box;
}
// A late arrival (J63): marked in the calendar, never cancelled; staff decide and answer.
function lateView(w,index,source){
  const box=document.createElement("div");box.className="oldpick";
  const c=w.late||{},line=document.createElement("p");
  const texts={verspaetung:"Verspätung im Termin "+c.when+" vermerkt – nicht abgesagt. Bitte entscheiden und antworten.",
    vorschau:"Vorschau: Der Termin würde markiert. Änderungen sind ausgeschaltet.",nicht_gefunden:"Termin im Kalender nicht gefunden. Nichts geändert; bitte antworten.",
    gescheitert:"Markieren vom Kalender abgelehnt (Eintrag geändert oder Serie). Bitte prüfen und antworten.",fehler:"Kalender nicht erreichbar. Bitte später erneut öffnen.",
    offen:"Termin nicht sicher gefunden. Bitte den richtigen vermerken:"};
  line.textContent=texts[c.state]||texts.fehler;box.append(line);
  if(c.state==="offen"||c.state==="gescheitert"){
    const weak=(c.options||[]).filter(o=>o.weak);
    if(weak.length){
      const hint=document.createElement("p");hint.className="hint";
      hint.textContent="Nur ein Teil des Namens passt – vermutlich andere Patientinnen, daher ohne Knopf. Bitte im Kalender prüfen: "+weak.map(o=>o.label).join("; ");
      box.append(hint);
    }
    for(const o of (c.options||[]).filter(o=>!o.weak)){
      const row=document.createElement("p"),b=document.createElement("button");
      b.type="button";b.textContent="Verspätung vermerken";
      b.onclick=async()=>{
        if(busy||item!==source)return;
        if(!confirm("Verspätung in diesem Termin vermerken?\n\n"+o.label+"\n\nDer Termin bleibt bestehen. Die Patientin wird nicht benachrichtigt."))return;
        b.disabled=true;
        try{const r=await api("late-mark",{id:source.id,revision:source.revision,index,old:o.id});line.textContent="Verspätung im Termin "+r.when+" vermerkt – nicht abgesagt. Bitte entscheiden und antworten.";box.querySelectorAll("button").forEach(x=>x.remove());}
        catch(e){b.disabled=false;notice(e.message);}
      };
      row.append(b," "+o.label);box.append(row);
    }
  }
  return box;
}
// J65: the booked appointment(s) of the person who asks; staff choose the one the draft may name.
function lookupView(w,index){
  const box=document.createElement("div");box.className="oldpick";
  const l=w.lookup||{},line=document.createElement("p");
  line.textContent=l.state==="gefunden"?"Gebuchte Termine dieser Person – den gewählten nennt der Antwortentwurf:":l.state==="fehler"?"Kalender nicht erreichbar. Bitte später erneut öffnen.":"Kein Termin für diese Person gefunden. Freie Plätze werden nicht gesucht.";
  box.append(line);
  if(!(index in calLookup))calLookup[index]=l.pick||"";
  // J65: a sure hit (or the one staff choose) gives a prepared answer, as long as the draft is empty or still John's text.
  const prepare=()=>{
    const text=(l.drafts||{})[calLookup[index]]||"",now=el("draft").value.trim();
    if(now && now!==lookupDraft.trim())return;
    el("draft").value=text;lookupDraft=text;dirty=true;saveKey=null;
  };
  if(calLookup[index])prepare();
  const choices=[{id:"",label:"keinen nennen"},...(l.options||[])];
  for(const o of choices){
    const row=document.createElement("label"),r=document.createElement("input");
    r.type="radio";r.name="lookup"+index;r.checked=calLookup[index]===o.id;
    r.onchange=()=>{calLookup[index]=o.id;prepare();};
    row.append(r," "+o.label+(o.weak?" – anderer Name möglich, bitte prüfen":""));box.append(row,document.createElement("br"));
  }
  return box;
}
async function loadCalendar(source,days,override,double){
  calOverride=override||null;
  if(double!==undefined)calDouble=double;
  if(draftBlock){try{el("draft").value=editableBase().replace(slotToken,"").trim();}catch(e){notice(e.message);return;}}
  const version=++calRequest;picks.clear();waitPick=null;waitOpeners.clear();draftBlock="";previewOffer();
  el("calendar").hidden=false;el("wishes").replaceChildren();el("more").hidden=true;
  el("calstatus").textContent="Terminanfrage wird geprüft …";
  try{
    const result=await api("appointments",{id:source.id,revision:source.revision,days,override:calOverride,double:calDouble});
    if(version!==calRequest || item!==source)return;
    if(result.urgent)paint(el("pregflag"),result.urgentColor,10);
    const starts=result.wishes.flatMap(w=>w.options.map(o=>o.start));
    calShown=starts.length?{first:Math.min(...starts),last:Math.max(...starts)}:null;
    // J69: week, window and call back for staff only; never in the draft.
    const facts=[result.pregnancyInfo,result.callback&&result.callback.quote?"Rückruf erbeten („"+result.callback.quote+"“)"+(result.callback.phone?" · Telefon "+result.callback.phone+" ("+result.callback.source+")":" · keine Nummer bekannt"):"",result.medical?"Medizinische Frage („"+result.medical+"“) · John beantwortet sie nicht.":"",
      // J107: what John takes from the request for the reply link and the booking.
      result.fromRequest&&(result.fromRequest.name||result.fromRequest.phone)?"Aus der Anfrage übernommen: "+[result.fromRequest.name?"Name "+result.fromRequest.name:"",result.fromRequest.phone?"Telefon "+result.fromRequest.phone:""].filter(Boolean).join(" · "):""].filter(Boolean);
    el("calfacts").textContent=facts.join("\n");el("calfacts").hidden=!facts.length;
    // J92: a reservation John holds for this patient; staff book it here, the background books and confirms it.
    if((result.held||[]).length)el("wishes").append(heldView(result.held,source));
    if(!result.wishes.length){el("calstatus").textContent=result.pregnancy!=="none"?"Schwangerschaft angegeben. Ohne Terminart für Schwangere (Einstellungen) vergibt die MFA den Termin.":"Kein Terminanliegen erkannt. Bitte im Original gegenlesen.";return;}
    el("caldays").value=result.days;el("caldays").max=result.maxDays;el("more").hidden=false;
    const onlyCancel=result.wishes.every(w=>w.action==="absagen"||w.action==="verspaetet"||w.action==="auskunft");
    const onlyLookup=result.wishes.every(w=>w.action==="auskunft");
    const onlyLate=result.wishes.every(w=>w.action==="verspaetet");
    el("calstatus").textContent=onlyLookup?"Frage nach einem bestehenden Termin. Es werden keine freien Plätze gesucht.":onlyLate?"Verspätung erkannt. Der Termin bleibt bestehen; es werden keine neuen Termine gesucht.":onlyCancel?"Absage erkannt. Es werden keine neuen Termine gesucht.":"Suchzeitraum: "+result.days+" Tage. "+(result.live?"Reservierung beim Senden.":"Vorschau · Kalenderbuchung ausgeschaltet.")+(result.skipped?" Bereits angebotene Termine werden nicht erneut vorgeschlagen.":"")+(calOverride?" Suche nach Vorgabe der MFA.":"")+(result.capped?" Gesucht wurden höchstens drei Monate am Stück.":"")+(result.untranslated?" Die Standardtexte ließen sich nicht in die Sprache der Mail übersetzen und stehen auf Englisch.":"");
    // J113 (10): the round for staff; after the last round the closing text can be put in by button.
    const rnd=result.round||{};
    if(rnd.n>=2){
      el("calstatus").textContent+=rnd.closed?" Abstimmung abgeschlossen ("+rnd.max+" von "+rnd.max+"): John schlägt keine Termine mehr vor; die eigene Suche bleibt möglich.":" Runde "+rnd.n+" von "+rnd.max+": alle Ärztinnen und Ärzte, Zeitraum erweitert; bisher angeboten: "+rnd.offered+".";
      const ph=result.draftPhrases||{};
      if(rnd.closed){
        // J113 (8): staff allow one more round; only account and time are noted.
        const more=document.createElement("button");more.type="button";more.textContent="Eine weitere Runde erlauben";
        more.onclick=async()=>{more.disabled=true;try{await api("round-extra",{id:source.id,revision:source.revision});notice("Weitere Runde erlaubt.");loadCalendar(source,days,override,double);}catch(e){notice(e.message);more.disabled=false;}};
        el("wishes").append(more);
      }
      if(rnd.closed&&ph.round){
        const b=document.createElement("button");b.type="button";b.textContent="Abschlusstext einsetzen";
        b.onclick=()=>{el("draft").value=[ph.salutation||"",ph.round,ph.contact||"",ph.closing||""].filter(Boolean).join("\n\n");dirty=true;saveKey=null;b.remove();notice("Abschlusstext eingesetzt. Bitte prüfen und senden.");};
        el("wishes").append(b);
      }
    }
    result.wishes.forEach((w,index)=>{
      const section=document.createElement("div");
      const heading=document.createElement("h4");
      heading.textContent=w.person+" · "+w.label+(w.hint?(w.hint.startsWith("Vorgabe")||w.action==="absagen"||w.action==="verspaetet"||w.action==="auskunft"?" · ":" · Wunsch: ")+w.hint:"")+((w.extras||[]).length?" · Zusatz: "+w.extras.map(x=>x.what).join("; "):"");
      section.append(heading);
      // J64: a double appointment (two slots in a row, same doctor), from an extra in the mail or chosen here.
      if(w.action==="auskunft"){section.append(lookupView(w,index));el("wishes").append(section);return;}
      if(w.action!=="absagen"&&w.action!=="verspaetet"&&w.kind!=="manuell"){
        const dl=document.createElement("label"),db=document.createElement("input");
        db.type="checkbox";db.checked=!!w.double;dl.className="hint";
        dl.append(db," Doppeltermin");dl.title="Zwei Plätze direkt hintereinander beim selben Behandler";
        db.onchange=()=>{const d=Object.assign({},calDouble||{});d[index]=db.checked;loadCalendar(source,Number(el("caldays").value)||undefined,calOverride,d);};
        // J134 (1): with a double appointment the note sits right behind the box as the reason for the calendar.
        // J134: one line "Doppeltermin  Grund: …"; the details are in the hover text.
        const row=document.createElement("div");row.className="hint doublerow";
        const reasonSlot=document.createElement("span");reasonSlot.className="reason";
        row.append(dl,reasonSlot);section.append(row);w._reasonSlot=reasonSlot;
      }
      if(w.action==="absagen"){section.append(cancelView(w,index,source));el("wishes").append(section);return;}
      if(w.action==="verspaetet"){section.append(lateView(w,index,source));el("wishes").append(section);return;}
      let oldChoice=w.old_pick||"";
      if(w.action==="verschieben"){
        const old=document.createElement("fieldset");old.className="oldpick";
        const legend=document.createElement("legend");
        legend.textContent=w.old_options.length?"Bisheriger Termin – wird beim Senden des Angebots freigegeben":"Bisheriger Termin im Kalender nicht gefunden. Bitte von Hand freigeben.";
        old.append(legend);
        const choices=w.old_options.map(o=>[o.id,o.label]);
        if(choices.length)choices.push(["","keinen freigeben"]);
        choices.forEach(([id,text])=>{
          const label=document.createElement("label"),radio=document.createElement("input");
          radio.type="radio";radio.name="old"+index;radio.checked=id===oldChoice;
          radio.onchange=()=>{oldChoice=id;for(const pick of picks.values())if(pick.index===index)pick.old=id;};
          label.append(radio," "+text);old.append(label);
        });
        if(w.old_options.length && !w.old_pick){
          const note=document.createElement("p");note.className="hint";
          note.textContent=w.old_options.length>1?"Mehrere Termine passen zum Namen. Bitte den richtigen wählen.":"Der Name passt nicht eindeutig. Bitte prüfen und auswählen.";
          old.append(note);
        }
        section.append(old);
      }
      if(!w.options.length){
        const message=document.createElement("p");
        const cover=w.coverage||{};
        message.textContent=w.kind==="manuell"?"Bearbeitung durch die MFA.":["beyond","empty"].includes(cover.state)?cover.text+".":(w.double?"Kein Doppeltermin frei im Zeitraum.":"Kein passender Platz im Zeitraum.")+(cover.state==="partial"?" "+cover.text+".":"");
        if(cover.state==="beyond")message.textContent+=" Obergrenze unter Verwaltung → Suchzeitraum (max_days_mfa) anheben oder die Mail später erneut öffnen.";
        section.append(message);
      }else{
        if((w.coverage||{}).state==="partial"){
          const note=document.createElement("p");note.className="hint";note.textContent=w.coverage.text+".";section.append(note);
        }
        if(w.fallback){
          const note=document.createElement("p");
          note.textContent="Im Wunschzeitraum ist nichts frei. Nächste freie Termine danach, die zum Wunsch passenden zuerst:";
          section.append(note);
        }
        // J36 part 2: what the mail asks for in addition; it goes into the calendar entry, staff may change or clear it.
        const extra=document.createElement("input");extra.value=calNotes[index]!==undefined?calNotes[index]:(w.note||"");extra.maxLength=120;extra.className="extra";
        extra.placeholder="Vermerk im Termin (z. B. Zusatzleistung)";extra.setAttribute("aria-label","Vermerk im Termin");
        extra.title=(w.extras||[]).length?"Aus der Mail: "+w.extras.map(x=>"„"+x.quote+"“").join(", "):"";
        extra.oninput=()=>{calNotes[index]=extra.value;if(extra.dataset.john){delete extra.dataset.john;extra.title="";}for(const pick of picks.values())if(pick.index===index)pick.note=extra.value.trim();};
        // J51: the offer asks "and gladly earlier" next to each appointment; staff can switch it off.
        const nrBox=document.createElement("input");nrBox.type="checkbox";nrBox.checked=true;
        const nrLabel=document.createElement("label");nrLabel.className="hint";nrLabel.append(nrBox," Im Angebot fragen: „und gern früher, falls etwas frei wird“");
        nrLabel.hidden=!(result.live&&w.waitlist&&w.waitlist.offer&&!(w.waitlist.on_list||[]).length);
        nrBox.onchange=()=>{for(const pick of picks.values())if(pick.index===index)pick.nr=nrBox.checked&&!nrLabel.hidden;};
        const name=document.createElement("input");
        name.placeholder="Patientenname, falls bekannt";
        name.setAttribute("aria-label",name.placeholder);
        const buttons=new Map();
        const toggle=option=>{
          if(item!==source || version!==calRequest || busy)return;
          if(picks.has(option.id) && picks.get(option.id).index!==index){
            el("calstatus").textContent="Dieser Platz ist bereits für einen anderen Terminwunsch markiert.";return;
          }
          const selected=!picks.has(option.id);
          // J79: a slot counts once, also as half of a double appointment ("<id1>+<id2>").
          const parts=new Set(option.id.split("+"));
          const clash=selected&&[...picks.values()].find(r=>r.id.split("+").some(x=>parts.has(x)));
          if(clash){el("calstatus").textContent="Dieser Platz ist schon gewählt"+(clash.person&&clash.person!==w.person?" (für „"+clash.person+"“)":"")+". Bitte einen anderen Platz wählen.";return;}
          if(selected && picks.size>=10){el("calstatus").textContent="Maximal zehn Plätze pro Angebot.";return;}
          let base;
          try{base=editableBase();}catch(e){notice(e.message);return;}
          if(selected)picks.set(option.id,{id:option.id,index,days:result.days,deadline:option.deadline||result.deadline,deadlineLabel:option.deadlineText||result.draftPhrases.deadline,name:name.value.trim(),label:option.label,start:option.start,person:w.person,kind:w.kind,year:w.year,old:oldChoice,preview:!result.live,override:calOverride,double:calDouble,nr:nrBox.checked&&!nrLabel.hidden,note:extra.value.trim()});
          else picks.delete(option.id);
          applySlots(base,result.draftPhrases);
          for(const b of buttons.get(option.id))b.setAttribute("aria-pressed",String(selected));
          name.hidden=!result.live || ![...picks.values()].some(r=>r.index===index);
          previewOffer();
        };
        const chip=(option,text)=>{
          const button=document.createElement("button");
          button.type="button";button.textContent=text;paint(button,option.color);
          button.title=option.label+(option.raster&&!option.label.includes(option.raster)?" · "+option.raster:"")+(option.minutes?" ("+option.minutes+" Min)":"");
          button.setAttribute("aria-pressed","false");
          button.onclick=()=>toggle(option);
          if(!buttons.has(option.id))buttons.set(option.id,[]);
          buttons.get(option.id).push(button);
          return button;
        };
        // J113 (6): John's three slots spread over the period (different weeks); otherwise the closest, one per day.
        const spreadIds=w.spread||[];
        const best=spreadIds.map(id=>w.options.find(o=>o.id===id)).filter(Boolean);
        if(!best.length)for(const option of w.options){
          if(!best.some(o=>o.date===option.date))best.push(option);
          if(best.length===3)break;
        }
        const bestLabel=document.createElement("p");bestLabel.className="hint";
        bestLabel.textContent=spreadIds.length?"Vorschlag von John, über den Zeitraum verteilt":w.hint?"Am nächsten am Wunsch":"Nächste freie Termine";
        const bestRow=document.createElement("div");bestRow.className="slots";
        best.forEach(option=>bestRow.append(chip(option,option.label+(option.minutes?" ("+option.minutes+" Min)":""))));
        if(spreadIds.length>1){
          const all=document.createElement("button");all.type="button";all.textContent="Diese "+best.length+" wählen";
          all.onclick=()=>{for(const option of best)if(!picks.has(option.id))toggle(option);};
          bestRow.append(all);
        }
        section.append(bestLabel,bestRow);
        // Filters work on what is already loaded.
        const doctors=[...new Set(w.options.map(o=>o.doctor).filter(Boolean))];
        const short=doctor=>doctor.trim().split(/\s+/).pop().slice(0,2);
        const state={doctor:"",part:""};
        const bar=document.createElement("div");bar.className="filters";
        const weeksBox=document.createElement("div");
        const cells=[];
        const apply=()=>{
          for(const week of weeksBox.children){
            let weekCount=0;
            for(const day of week.querySelectorAll(".day")){
              let dayCount=0;
              for(const band of day.querySelectorAll(".band")){
                let bandCount=0;
                for(const b of band.querySelectorAll("button")){
                  const off=(state.doctor && b.dataset.doctor!==state.doctor) || (state.part!=="" && b.dataset.pm!==state.part);
                  b.hidden=off;if(!off)bandCount++;
                }
                band.hidden=!bandCount;dayCount+=bandCount;
              }
              day.querySelector(".count").textContent=dayCount+" frei";
              day.classList.toggle("empty",!dayCount);weekCount+=dayCount;
            }
            week.querySelector("summary").textContent=week.dataset.label+" · "+weekCount+" frei";
          }
        };
        const filter=(label,key,value)=>{
          const b=document.createElement("button");
          b.type="button";b.textContent=label;b.dataset.key=key;b.dataset.value=value;
          b.setAttribute("aria-pressed",String(state[key]===value));
          b.onclick=()=>{
            state[key]=value;
            for(const x of bar.querySelectorAll("button"))if(x.dataset.key===key)x.setAttribute("aria-pressed",String(x.dataset.value===value));
            apply();
          };
          return b;
        };
        if(doctors.length>1){bar.append(filter("Alle Ärzte","doctor",""));doctors.forEach(d=>bar.append(filter(d,"doctor",d)));}
        bar.append(filter("Ganzer Tag","part",""),filter("Vormittag","part","0"),filter("Nachmittag","part","1"));
        section.append(bar,weeksBox);
        // One block per week, weekdays in fixed columns, mornings above afternoons.
        const weeks=new Map();
        for(const option of [...w.options].sort((x,y)=>x.start-y.start)){
          if(!weeks.has(option.week))weeks.set(option.week,new Map());
          const days=weeks.get(option.week);
          if(!days.has(option.date))days.set(option.date,[]);
          days.get(option.date).push(option);
        }
        const columns=Math.max(5,...w.options.map(o=>o.weekday));
        let opened=false;
        for(const days of weeks.values()){
          const all=[...days.values()];
          const box=document.createElement("details");
          box.open=!opened;opened=true;
          box.dataset.label="KW "+all[0][0].kw+" · "+all[0][0].day+(all.length>1?" bis "+all[all.length-1][0].day:"");
          const summary=document.createElement("summary");
          const grid=document.createElement("div");grid.className="week";
          grid.style.gridTemplateColumns="repeat("+columns+",minmax(0,1fr))";
          for(const list of all){
            const day=document.createElement("div");
            day.className="day"+((w.weekdays||[]).includes(list[0].weekday)?" wished":"");
            day.style.gridColumn=String(list[0].weekday);
            const head=document.createElement("div");head.className="dayhead";
            const title=document.createElement("span");title.textContent=list[0].day;
            const count=document.createElement("span");count.className="count";
            head.append(title,count);day.append(head);
            for(const pm of [false,true]){
              const band=document.createElement("div");band.className="slots band";
              for(const option of list.filter(o=>o.pm===pm)){
                const b=chip(option,option.time+(doctors.length>1?" "+short(option.doctor):""));
                b.dataset.doctor=option.doctor||"";b.dataset.pm=pm?"1":"0";
                band.append(b);
              }
              day.append(band);
            }
            grid.append(day);
          }
          box.append(summary,grid);weeksBox.append(box);
        }
        apply();
        if(result.live){
          name.hidden=true;
          name.oninput=()=>{for(const pick of picks.values())if(pick.index===index)pick.name=name.value.trim();};
          const extraLabel=document.createElement("label");extraLabel.className="hint";
          if(w.double&&w._reasonSlot){
            // J134: one field; empty → John suggests a keyword from the mail history, staff may change or clear it.
            extra.placeholder="z. B. Zusatzuntersuchung";extra.setAttribute("aria-label","Grund des Doppeltermins (in den Kalender)");
            extraLabel.title="Steht im Kalender in beiden Hälften: „…; Grund · Doppeltermin 1/2“ und „2/2“";
            extraLabel.className="";extraLabel.append("Grund: ",extra);w._reasonSlot.append(extraLabel);section.append(name,nrLabel);
            const fill=reason=>{
              if(!reason||extra.value.trim()||calNotes[index]!==undefined||version!==calRequest||item!==source)return;
              extra.value=reason;extra.dataset.john="1";extra.title="Vorschlag von John aus dem Mailverlauf – bitte prüfen";
              for(const pick of picks.values())if(pick.index===index)pick.note=reason;
            };
            if(!extra.value.trim()&&calNotes[index]===undefined){
              if(calReasons[index]!==undefined)fill(calReasons[index]);
              else{
                const hint=document.createElement("small");hint.className="hint";hint.textContent=" John sucht …";hint.title="John sucht einen Grund im Mailverlauf der letzten vier Tage";extraLabel.append(hint);
                api("double-reason",{id:source.id,revision:source.revision,extras:w.extras||[],kind:w.label||""})
                  .then(r=>{calReasons[index]=(r&&r.reason)||"";hint.remove();fill(calReasons[index]);})
                  .catch(()=>{hint.remove();});
              }
            }
          }else{
            extraLabel.append("Vermerk im Termin ",extra);
            section.append(name,extraLabel,nrLabel);
          }
        }
      }
      if(w.waitlist)section.append(waitlistView(w,index,source,version,result.days));
      el("wishes").append(section);
    });
  }catch(e){if(version===calRequest){el("calstatus").textContent="Kalendersuche nicht verfügbar. "+e.message;}}
}
el("calsearch").onclick=()=>{if(item)loadCalendar(item,Number(el("caldays").value),calOverride);};
window.addEventListener("pagehide",()=>{reset();el("list").replaceChildren();});
window.addEventListener("pageshow",e=>{if(e.persisted)task(loadList);});
for(const button of el("list").querySelectorAll("button[data-id]"))bindRow(button,button.dataset);
el("boot-note").hidden=true;
refreshAlerts();
el("trailbox").addEventListener("toggle",()=>{if(el("trailbox").open&&item&&trailFor!==item.id)loadTrail();});
