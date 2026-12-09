"""CalDAV availability with explicit calendars and conditional updates."""
import base64
import copy
import hashlib
import http.cookiejar
import json
import re
import ssl
from time import monotonic
import os
import sys
import threading
from collections import Counter
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, time, timedelta, timezone
from icalendar import Calendar
from zoneinfo import ZoneInfo

UTC=timezone.utc
D="{DAV:}"
C="{urn:ietf:params:xml:ns:caldav}"

def norm(value):
    return " ".join(str(value).strip().casefold().split())

def instant(value,zone):
    if not isinstance(value,datetime):value=datetime.combine(value,time.min)
    if value.tzinfo is None:value=value.replace(tzinfo=zone)
    return int(value.timestamp())

def all_day(event):
    """J94: an entry without a time of day (DTSTART is a date), one or several days."""
    start=event.decoded("DTSTART")
    return not isinstance(start,datetime)

def day_block(cfg,notice):
    """J94: does the text of an all-day entry clearly close the day? Only the words the practice set in /admin
    (day_blocks, as whole words or word beginnings, any case) count; without words no all-day entry blocks."""
    words=cfg.get("day_blocks")
    if not isinstance(words,(list,tuple)):return False
    return any(re.search(r"(?<!\w)"+re.escape(" ".join(str(w).casefold().split())),notice) for w in words if str(w).strip())

def interval(event,zone):
    start=event.decoded("DTSTART")
    if "DTEND" in event:end=event.decoded("DTEND")
    elif "DURATION" in event:end=start+event.decoded("DURATION")
    else:end=start if isinstance(start,datetime) else start+timedelta(days=1)
    return instant(start,zone),instant(end,zone)

_COPY={}
_FAILED={}
_USED={"at":0.0}
_LOCK=threading.RLock()
# J80: every request to Nextcloud, for the log. Metadata only: method, calendar label, kind, window, status, size, time
# and which part of John asked. Never contents, names, hrefs or addresses.
# J81: sync-tokens of every collection of the account, from one PROPFIND (Depth 1); shared by all mailboxes for 20 s.
_TOKENS={}
_STATS={"n":0,"ms":0,"by":Counter(),"by_ms":Counter()}
_STATS_LOCK=threading.Lock()
_OWN={"appointments.py","desk.py","admin.py","nachruecker.py","caldav_slots.py","probe.py","mail.py"}
_PLUMBING={"request","_report","events","_scan","<lambda>","<listcomp>","<genexpr>","run","_worker","wrapper","after_write","_request"}
def caller():
    """J80: the chain of John's own functions that led to a request, outermost first (a›b›c)."""
    names=[];frame=sys._getframe(2)
    while frame is not None:
        if os.path.basename(frame.f_code.co_filename) in _OWN and frame.f_code.co_name not in _PLUMBING:names.append(frame.f_code.co_name)
        frame=frame.f_back
    names=[n for i,n in enumerate(reversed(names)) if i==0 or n!=names[::-1][i-1]]
    if len(names)>4:names=names[:2]+["…"]+names[-2:]
    return "›".join(names) or "?"
def stats_snapshot():
    with _STATS_LOCK:return _STATS["n"],_STATS["ms"]
def stats_report(reset=True):
    """J80: one line for the period since the last report: requests, time, the five most expensive causes."""
    with _STATS_LOCK:
        n,ms,by,by_ms=_STATS["n"],_STATS["ms"],_STATS["by"].copy(),_STATS["by_ms"].copy()
        if reset:_STATS.update(n=0,ms=0,by=Counter(),by_ms=Counter())
    top=" · ".join(f"{k} {by[k]}× {v} ms" for k,v in by_ms.most_common(5))
    return f"{n} Anfragen · {ms} ms"+(f" · davon {top}" if top else "")

def overlaps(ev,zone,start,end):
    """Like Nextcloud's time-range: the entry overlaps the window; an entry without length counts at its start."""
    a,b=interval(ev,zone)
    return a<end and (b>start or (a==b and a>=start))

def drop_copy(why="",name=None):
    """J78: forget the copies (of one calendar when name is given), e.g. after a reservation found a slot taken.
    J82: no longer with the model; the copy stays until an error, a restart or the nightly reload."""
    with _LOCK:
        keys=[k for k in _COPY if name is None or k[1]==name]
        for k in keys:_COPY.pop(k,None)
    if keys:print("Kalenderkopie verworfen"+(": "+why if why else ""),flush=True)

def copy_days():
    """J82: the days the loaded copies were made on."""
    with _LOCK:return {h.get("day") for h in _COPY.values()}

def drop_older(day):
    """J82: after the nightly reload, the copies of earlier days go."""
    with _LOCK:
        keys=[k for k,h in _COPY.items() if h.get("day")!=day]
        for k in keys:_COPY.pop(k,None)
    if keys:print(f"Kalenderkopie: {len(keys)} vom Vortag verworfen",flush=True)

# J85: Nextcloud's session cookie, in memory only, one jar per server and account. With it Nextcloud does not check the
# app password again for every request (measured 2026-12-02: 0.6 s without, 0.07 s with the session).
_JARS={}
_KEYLOCKS={}
def jar_for(base,user):
    with _LOCK:return _JARS.setdefault((base,user),http.cookiejar.CookieJar())

# --- Entries written by VisitPlan (J44). The format is VisitPlan's docs/kalendereintrag.md (0.5.22): one entry per
# slot with X-VISITPLAN-KIND:slot, its state in X-VISITPLAN-STATE, the person in a template in DESCRIPTION that wins
# over the hidden fields. John reads such a slot as if it were a raster titled "<Kürzel>:", so the settings
# (free rasters, types, doctors) work for both formats, and writes it the way VisitPlan describes.
VP_LABELS={"name":"name","nachname":"name","vorname":"vorname","e-mail":"email","email":"email","telefon":"telefon",
           "telefonnummer":"telefon","sms-erinnerung":"sms","sms reminder":"sms","anmerkung":"anmerkung"}
VP_WRITE=(("name","Name"),("vorname","Vorname"),("email","E-Mail"),("telefon","Telefon"),("sms","SMS-Erinnerung"),("anmerkung","Anmerkung"))
VP_PERSON=("X-VISITPLAN-PERSON","X-VISITPLAN-FIRSTNAME","X-VISITPLAN-EMAIL","X-VISITPLAN-PHONE","X-VISITPLAN-SMS","X-VISITPLAN-NOTE")
VP_LINE=re.compile(r"^\s*([^\W\d_][\w .-]*?)\s*\*?\s*:\s?(.*)$")

def is_vp(ev):
    return str(ev.get("X-VISITPLAN-KIND",""))=="slot"

def vp_fields(desc):
    """Values of the template, first occurrence of each field."""
    out={}
    for line in str(desc or "").splitlines():
        m=VP_LINE.match(line)
        key=VP_LABELS.get(m.group(1).strip().casefold()) if m else None
        if key and key not in out:out[key]=m.group(2).strip()
    return out

def vp_set(desc,values):
    """The template with these fields changed. Other lines, the two fixed lines on top and notes below, stay."""
    lines=str(desc or "").splitlines()
    done=set();last=-1
    for i,line in enumerate(lines):
        m=VP_LINE.match(line)
        key=VP_LABELS.get(m.group(1).strip().casefold()) if m else None
        if not key:continue
        last=i
        if key in values and key not in done:
            lines[i]=m.group(1).strip()+": "+values[key]
            done.add(key)
    missing=[label+": "+values[key] for key,label in VP_WRITE if key in values and key not in done]
    lines[last+1:last+1]=missing
    return "\n".join(lines)

def vp_code(ev):
    """Kürzel of the appointment type: X-VISITPLAN-TYPE, else read from the title."""
    code=str(ev.get("X-VISITPLAN-TYPE","")).strip()
    if not code:code=str(ev.get("SUMMARY","")).split("·")[-1].split(":")[0].strip()
    # J119: VisitPlan codes may carry the colon of the raster title ("KV:"); John adds it himself (vp_title).
    return code.rstrip(":").strip()

def vp_free(ev):
    f=vp_fields(ev.get("DESCRIPTION",""))
    return str(ev.get("X-VISITPLAN-STATE","")).strip().casefold()=="free" and not f.get("name") and not f.get("vorname")

def vp_title(ev):
    """The title John works with: a free slot reads as its raster "<Kürzel>:", anything else as VisitPlan wrote it."""
    return vp_code(ev)+":" if vp_free(ev) else " ".join(str(ev.get("SUMMARY","")).split())

def vp_skip(ev):
    """VisitPlan entries John never treats as slots: notes, holidays, absences, and slots that no longer take time
    (entfällt, abgesagt)."""
    return "X-VISITPLAN-KIND" in ev and (not is_vp(ev) or str(ev.get("TRANSP","")).strip().upper()=="TRANSPARENT")

def vp_fingerprint(ev):
    """What must not change between reserving and booking. VisitPlan rewrites title and hidden fields after every
    save, so the whole entry cannot be compared."""
    f=vp_fields(ev.get("DESCRIPTION",""))
    return hashlib.sha256(json.dumps([str(ev.get("X-JOHM-CODE","")),str(ev.get("UID","")),str(ev.get("DTSTART").to_ical() if ev.get("DTSTART") is not None and hasattr(ev.get("DTSTART"),"to_ical") else ev.get("DTSTART")),
                                      f.get("name",""),f.get("vorname","")]).encode()).hexdigest()

# J137: the name in the calendar is always "Nachname, Vorname". A name prefix belongs to the last name, a title goes.
NAME_PREFIXES={"von","van","de","zu","vom","zur","ten","ter","der","den"}
NAME_TITLES=re.compile(r"(?i)^(?:dr|prof|med|dipl|ing|rer|nat|phil|jur|dent|mag|frau|herr|fr|hr)\.?$")

def vp_split(person):
    """J137 (3): (last name with prefix, first name). "Nachname, Vorname" when a comma is there; otherwise the last word,
    with the prefix words in front of it, is the last name and the words before are the first name. Titles are dropped."""
    text=" ".join(str(person or "").split())
    clean=lambda part:[w for w in part.split() if not NAME_TITLES.match(w)]
    if "," in text:
        last,first=text.split(",",1)
        return " ".join(clean(last))," ".join(clean(first))
    words=clean(text)
    if not words:return ("","")
    i=len(words)-1
    while i>0 and words[i-1].casefold() in NAME_PREFIXES:i-=1
    return " ".join(words[i:])," ".join(words[:i])

def calendar_name(person):
    """J137 (1): "Nachname, Vorname" (or the last name alone); a mail address or nothing stays as it is."""
    text=" ".join(str(person or "").split())
    if not text or "@" in text:return text
    last,first=vp_split(text)
    return last+(", "+first if first else "") if last else text

def title_names(title,name):
    """J137: the titles an entry John booked may carry: "Nachname, Vorname", or the name as typed (written before)."""
    return {norm(title+" "+calendar_name(name)),norm(title+" "+str(name or ""))}

def keep_note(text,add=""):
    """J36: the note of a slot without VisitPlan's "Reserviert bis …", plus a note that is not in it yet."""
    parts=[p.strip() for p in str(text or "").split("·") if p.strip() and not p.strip().casefold().startswith("reserviert bis")]
    if add and add.strip() and add.strip() not in parts:parts.append(add.strip())
    return " · ".join(parts)

def vp_fill(ev,name,first,extra,note):
    """Booked or reserved: template, state, hidden fields and title, as VisitPlan describes for a full write."""
    values=dict(extra,name=name,vorname=first,anmerkung=note)
    ev_desc=vp_set(ev.get("DESCRIPTION",""),values)
    code=vp_code(ev)
    # FREED and FREED-BY stay: VisitPlan clears them when it saves the booking and keeps the refill time (Abstimmung 30.11.2026).
    for k in ("DESCRIPTION","SUMMARY","X-VISITPLAN-STATE")+VP_PERSON:ev.pop(k,None)
    ev.add("DESCRIPTION",ev_desc)
    ev.add("X-VISITPLAN-STATE","booked")
    ev.add("SUMMARY",(code+": "+(name+(", "+first if first else "") if name else first)).strip()+("; "+note if note else ""))
    for key,prop in (("name","X-VISITPLAN-PERSON"),("vorname","X-VISITPLAN-FIRSTNAME"),("email","X-VISITPLAN-EMAIL"),("telefon","X-VISITPLAN-PHONE"),("anmerkung","X-VISITPLAN-NOTE")):
        if values.get(key):ev.add(prop,values[key])
    ev.add("X-VISITPLAN-SMS","1" if values.get("sms")=="ja" else "0")

def vp_clear(ev,freed_by=""):
    """Free again: template emptied (field names and the fixed lines stay), state free, title the Kürzel."""
    desc=vp_set(ev.get("DESCRIPTION",""),{"name":"","vorname":"","email":"","telefon":"","sms":"nein","anmerkung":""})
    code=vp_code(ev)
    for k in ("DESCRIPTION","SUMMARY","X-VISITPLAN-STATE","X-JOHM-ORIGINAL","X-JOHM-CODE","X-VISITPLAN-FREED","X-VISITPLAN-FREED-BY")+VP_PERSON:ev.pop(k,None)
    ev.add("DESCRIPTION",desc)
    ev.add("X-VISITPLAN-STATE","free")
    ev.add("SUMMARY",code)
    if freed_by:
        # Contract "frei geworden" with VisitPlan 0.5.22: who cancelled stays visible until the slot is booked again.
        ev.add("X-VISITPLAN-FREED",datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"))
        ev.add("X-VISITPLAN-FREED-BY",freed_by)

from functools import lru_cache

@lru_cache(maxsize=16)
def holidays(year,extra=()):
    """Nationwide German public holidays plus configured days ("JJJJ-MM-TT" or yearly "MM-TT")."""
    a,b,c=year%19,year//100,year%100
    d,e,f=b//4,b%4,(b+8)//25
    g=(b-f+1)//3
    h=(19*a+b-d-g+15)%30
    i,k=c//4,c%4
    l=(32+2*e+2*i-h-k)%7
    m=(a+11*h+22*l)//451
    easter=date(year,(h+l-7*m+114)//31,(h+l-7*m+114)%31+1)
    days={date(year,1,1),easter-timedelta(days=2),easter+timedelta(days=1),date(year,5,1),easter+timedelta(days=39),
          easter+timedelta(days=50),date(year,10,3),date(year,12,25),date(year,12,26)}
    for item in extra:
        try:days.add(date.fromisoformat(item if len(item)>5 else f"{year}-{item}"))
        except (ValueError,TypeError):pass
    return days

MARKED=r"(?i)\b(?:absage|abgesagt|storno|storniert)\b"
# J45: the note John leaves on a slot that a patient cancelled by mail, until it is booked again.
FREED_LINE=re.compile(r"^\s*Abgesagt per Mail am \d")
# J63: a late arrival reported by mail. Kept as history in the entry; removed when the slot is freed.
LATE_LINE=re.compile(r"^\s*Verspätung gemeldet per Mail um \d")
A="{http://apple.com/ns/ical/}"
_colors={}

def tint(value):
    """A colour from the calendar, passed on only as #hex or a plain CSS colour name."""
    value=str(value or "").strip()
    return value if re.fullmatch(r"#[0-9a-fA-F]{3,8}|[A-Za-z]{3,30}",value) else ""

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

class DAV:
    def __init__(self,cfg,password):
        self.cfg=cfg
        self.zone=ZoneInfo(cfg["timezone"])
        self.home=cfg["calendar_home"].rstrip("/")+"/"
        parsed=urllib.parse.urlsplit(self.home)
        if parsed.scheme!="https" or not parsed.hostname or parsed.username or parsed.query or parsed.fragment:
            raise ValueError("Ungültige HTTPS-Kalenderadresse.")
        self.base=parsed.scheme+"://"+parsed.netloc
        self.calendars={}
        for entry in cfg["calendars"]:
            name=entry["path"]
            if not re.fullmatch(r"[\w.-]+",name) or name in (".","..") or name in self.calendars:
                raise ValueError("Ungültiger oder doppelter Kalenderpfad.")
            self.calendars[name]=entry
        auth=base64.b64encode((cfg["username"]+":"+password).encode()).decode()
        self.headers={"Authorization":"Basic "+auth}
        self.jar=jar_for(self.base,cfg["username"])
        self.http=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),
            urllib.request.HTTPSHandler(context=ssl.create_default_context()),urllib.request.HTTPCookieProcessor(self.jar))
    calls=0;spent=0.0
    def request(self,method,url,body=None,headers=None):
        """J85: with the session cookie; refused (401) with a cookie: the cookie goes and the request is made once more
        with the app password alone, so John is never slower than without the session."""
        try:return self._request(method,url,body,headers)
        except urllib.error.HTTPError as error:
            if error.code!=401 or not len(self.jar):raise
            self.jar.clear()
            print("Nextcloud: Sitzung abgelehnt, neu angemeldet",flush=True)
            return self._request(method,url,body,headers)
    def _request(self,method,url,body=None,headers=None):
        req=urllib.request.Request(url,data=body,method=method,headers={**self.headers,**(headers or {})})
        began=monotonic();status="?";size=0
        # J85 diagnosis: did the request carry a session, and did Nextcloud set cookies (names only, never values)?
        session={"sent":len(self.jar)>0,"set":[]}
        try:
            with self.http.open(req,timeout=25) as response:
                raw=response.read(20*1024*1024+1)
                status=str(response.status);size=len(raw)
                session["set"]=[c.split("=",1)[0].strip() for c in (getattr(response.headers,"get_all",lambda *_:None)("Set-Cookie") or [])]
                if len(raw)>20*1024*1024:raise ValueError("Kalenderantwort zu groß.")
                return raw,response.headers
        except Exception as error:
            status=str(getattr(error,"code","") or type(error).__name__)
            raise
        finally:
            # J77: how many requests and how long Nextcloud took, for the time log. No content, no names.
            took=monotonic()-began
            self.calls+=1;self.spent+=took
            # J80: one line per request, and the totals for the background lines and the ten-minute summary.
            try:self.log_request(method,url,body,headers or {},status,size,took,session)
            except Exception:pass
            # J78: what John wrote is read again into the copy (only the entry, only when a copy is loaded).
            if method in ("PUT","DELETE") and _COPY:self.after_write(url)
            # J81: what John wrote changes a token; the next look asks Nextcloud again.
            if method in ("PUT","DELETE"):_TOKENS.clear()
    def label_of(self,url):
        path=urllib.parse.urlsplit(url).path
        for name,entry in self.calendars.items():
            if path.startswith(urllib.parse.urlsplit(self.collection(name)).path):return entry.get("label") or "Kalender"
        return "Kalenderliste" if path.rstrip("/")==urllib.parse.urlsplit(self.home).path.rstrip("/") else "andere Adresse"
    def log_request(self,method,url,body,headers,status,size,took,session=None):
        """J80: Nextcloud: METHOD label kind · window · status · size · ms · cause."""
        text=body.decode("utf-8","replace") if isinstance(body,bytes) else str(body or "")
        kind=""
        if method=="REPORT":
            if "calendar-multiget" in text:kind=f"Einzeln {text.count('<d:href>')}"
            elif "sync-collection" in text:kind="Änderungen"
            elif "<c:expand" in text:kind="Serien ausgerechnet"
            else:kind="wie gespeichert"
        elif method=="PROPFIND":kind="Eigenschaften Tiefe "+str(headers.get("Depth","?"))
        elif method in ("GET","PUT","DELETE"):kind="Eintrag"+(" mit If-Match" if "If-Match" in headers else "")
        window=""
        found=re.search(r'time-range start="(\d{8})T\d+Z" end="(\d{8})T',text) or re.search(r'expand start="(\d{8})T\d+Z" end="(\d{8})T',text)
        if found:
            a,b=(f"{v[6:8]}.{v[4:6]}.{v[2:4]}" for v in found.groups());window=f" · {a}–{b}"
        ms=int(took*1000);who=caller()
        slow=" · LANGSAM" if took>=5 else ""
        mark=""
        if session is not None:
            mark=" · mit Sitzung" if session["sent"] else " · ohne Sitzung"
            if session["set"]:mark+=" · setzt "+",".join(sorted(set(session["set"])))[:120]
        print(f"Nextcloud: {method} {self.label_of(url)} {kind}{window} · {status} · {size//1024} KB · {ms} ms · {who}{mark}{slow}",flush=True)
        root=who.split("›")[0]
        with _STATS_LOCK:
            _STATS["n"]+=1;_STATS["ms"]+=ms;_STATS["by"][root]+=1;_STATS["by_ms"][root]+=ms
    def after_write(self,url):
        path=urllib.parse.urlsplit(url).path
        for name in self.calendars:
            prefix=urllib.parse.urlsplit(self.collection(name)).path
            if path.startswith(prefix):
                try:self.refresh_copy(name,[path])
                except Exception as error:print("Kalenderkopie:",type(error).__name__,flush=True);drop_copy("Fehler beim Nachlesen")
                return
    def year_of(self,entry):
        """J77: the year a calendar holds, from /admin or a year standing alone in its short label; None for every year.
        Never from the path: paths of Nextcloud and VisitPlan carry random characters ("…a2041b…"), and a calendar read
        as the wrong year was left out of every search (0.10.27/0.10.28, fixed in 0.10.29)."""
        # 0.10.30: only a year entered in /admin counts; nothing is guessed from label or path.
        return entry["year"] if type(entry.get("year")) is int else None
    def in_window(self,entry,start,end):
        """J77: only the year calendars the window touches (two across the turn of the year); calendars without a year always."""
        if self.all_years:return True
        year=self.year_of(entry)
        if year is None:return True
        first=datetime.fromtimestamp(start,self.zone).year;last=datetime.fromtimestamp(max(start,end-1),self.zone).year
        return first<=year<=last
    def collection(self,name):
        if name not in self.calendars:raise ValueError("Kalender nicht freigegeben.")
        return self.home+urllib.parse.quote(name)+"/"
    def url(self,name,href):
        url=urllib.parse.urljoin(self.base,href)
        prefix=self.collection(name)
        tail=urllib.parse.unquote(url[len(prefix):]) if url.startswith(prefix) else ""
        if not tail or "/" in tail or tail in (".","..") or any(ch in tail for ch in "?#\\\r\n"):
            raise ValueError("Unerwarteter CalDAV-Ressourcenpfad.")
        return url
    # --- J78: copy of the calendars in this server's memory, loaded when staff first need it, never on disk.
    fresh=False
    all_years=False
    def _report(self,name,start,end,expand,hrefs=None):
        """(href, etag, events) of one calendar from Nextcloud. expand: Nextcloud works out the series for the window.
        hrefs: only these objects (calendar-multiget)."""
        stamp=lambda t: datetime.fromtimestamp(t,UTC).strftime("%Y%m%dT%H%M%SZ")
        limits=f'start="{stamp(start)}" end="{stamp(end)}"'
        data_prop=f'<c:calendar-data><c:expand {limits}/></c:calendar-data>' if expand else '<c:calendar-data/>'
        if hrefs is None:
            xml=(f'<c:calendar-query xmlns:d="DAV:" xmlns:c="{C[1:-1]}"><d:prop><d:getetag/>{data_prop}</d:prop><c:filter><c:comp-filter name="VCALENDAR">'
                 f'<c:comp-filter name="VEVENT"><c:time-range {limits}/></c:comp-filter></c:comp-filter></c:filter></c:calendar-query>')
        else:
            from xml.sax.saxutils import escape
            xml=(f'<c:calendar-multiget xmlns:d="DAV:" xmlns:c="{C[1:-1]}"><d:prop><d:getetag/>{data_prop}</d:prop>'
                 +"".join("<d:href>"+escape(h)+"</d:href>" for h in hrefs)+"</c:calendar-multiget>")
        raw,_=self.request("REPORT",self.collection(name),xml.encode(),{"Depth":"1","Content-Type":"application/xml"})
        root=ET.fromstring(raw)
        if root.tag!=D+"multistatus":raise ValueError("Ungültige CalDAV-Antwort.")
        out=[]
        for row in root.findall(D+"response"):
            ok=[ps for ps in row.findall(D+"propstat") if " 200 " in (ps.findtext(D+"status") or "")]
            data=next((ps.findtext(D+"prop/"+C+"calendar-data") for ps in ok if ps.findtext(D+"prop/"+C+"calendar-data")),None)
            href=row.findtext(D+"href")
            if not data:
                if hrefs is not None:out.append((href,None,None));continue
                if expand:raise ValueError("Kalendereintrag unvollständig. Keine verlässliche Verfügbarkeit.")
                continue
            self.url(name,href)
            etag=next((ps.findtext(D+"prop/"+D+"getetag") for ps in ok if ps.findtext(D+"prop/"+D+"getetag")),None)
            out.append((href,etag,Calendar.from_ical(data).walk("VEVENT")))
        return out
    def span_for(self,name,expand):
        """J82: the span today's copy of a calendar holds, or None."""
        today=datetime.now(self.zone).replace(hour=0,minute=0,second=0,microsecond=0)
        if expand:
            a=int((today-timedelta(days=1)).timestamp())
            b=int((today+timedelta(days=int(self.cfg.get("max_days_mfa",90))+2)).timestamp())
        else:
            a=int((today-timedelta(days=367)).timestamp())
            b=int((today+timedelta(days=190)).timestamp())
        year=self.year_of(self.calendars[name])
        if year:
            a=max(a,int(datetime(year,1,1,tzinfo=self.zone).timestamp()));b=min(b,int(datetime(year+1,1,1,tzinfo=self.zone).timestamp()))
        return (a,b) if a<b else None
    def preload(self):
        """J82: every copy this mailbox's searches use, loaded now (start of the service, nightly), not at the first mail."""
        if self.cfg.get("calendar_copy","an") not in ("an","probe"):return
        # J86: first the copies the search needs (series worked out), then the large ones for the phone lookup.
        for expand in (True,False):
            for name in self.calendars:
                span=self.span_for(name,expand)
                if span:self.events(name,*span,expand=expand)
    def copy_span(self,name,start,end,expand):
        """The span one copy of a calendar holds: from yesterday (a year back for phone numbers) to the upper limit of the
        search (at least half a year ahead for cancellations), within the calendar's year (J77). None: not from a copy."""
        today=datetime.now(self.zone).replace(hour=0,minute=0,second=0,microsecond=0)
        # 0.10.29: the search window of /admin (plus a day each side). 0.10.31: the phone lookup (J66) a year back and half
        # a year ahead, entries as stored (no series worked out), loaded once like the rest.
        if expand:
            a=int((today-timedelta(days=1)).timestamp())
            b=int((today+timedelta(days=int(self.cfg.get("max_days_mfa",90))+2)).timestamp())
        else:
            a=int((today-timedelta(days=367)).timestamp())
            b=int((today+timedelta(days=190)).timestamp())
        year=self.year_of(self.calendars[name])
        if year:
            a=max(a,int(datetime(year,1,1,tzinfo=self.zone).timestamp()));b=min(b,int(datetime(year+1,1,1,tzinfo=self.zone).timestamp()))
        return (a,b) if a<=start and end<=b and a<b else None
    def events(self,name,start,end,expand=True,fresh=False):
        """J78: the entries of one calendar in the window: from the copy in memory when it holds the window, else from
        Nextcloud. Setting calendar_copy: "an" (the copy counts), "probe" (Nextcloud counts, differences are logged),
        "aus". Writing never relies on the copy: reservations read Nextcloud (fresh)."""
        mode=self.cfg.get("calendar_copy","an")
        if fresh or self.fresh or mode not in ("an","probe"):return self._report(name,start,end,expand)
        span=self.copy_span(name,start,end,expand)
        if span is None:return self._report(name,start,end,expand)
        # 0.10.32: one copy per span. Mailboxes with other settings (another search window) asked for other spans of the
        # same calendar and replaced each other's copy, so a calendar was loaded again and again.
        key=(self.home,name,expand,span)
        find=lambda:_COPY.get(key) or next((h for (home,cal,exp,_),h in list(_COPY.items()) if home==self.home and cal==name and exp==expand
                                     and h["span"][0]<=start and end<=h["span"][1]),None)
        hit=find()
        if not hit:
            # 0.10.35: one load per copy. Two searches at the same time both found the copy missing and both loaded it.
            with _LOCK:gate=_KEYLOCKS.setdefault(key,threading.Lock())
            with gate:hit=find() or self._load(name,start,end,expand,key,span)
        if hit is None:return self._report(name,start,end,expand)
        return self._from_copy(hit,start,end,expand)
    def _load(self,name,start,end,expand,key,span):
        """J78: load one copy; None when it failed (then Nextcloud directly for ten minutes)."""
        # A load that failed (too large, too slow) is not tried again for ten minutes; meanwhile Nextcloud directly.
        if _FAILED.get(key,0)>monotonic():return None
        began=monotonic()
        try:loaded={"span":span,"day":datetime.now(self.zone).date().isoformat(),"rows":{h:(e,evs) for h,e,evs in self._report(name,*span,expand)}}
        except (OSError,ValueError) as error:
            _FAILED[key]=monotonic()+600
            print(f"Kalenderkopie nicht geladen: {self.calendars[name].get('label','')} · {type(error).__name__}; zehn Minuten direkt",flush=True)
            return None
        with _LOCK:_COPY[key]=loaded
        print(f"Kalenderkopie geladen: {self.calendars[name].get('label','')} · {len(loaded['rows'])} Einträge · {int((monotonic()-began)*1000)} ms",flush=True)
        return loaded
    def _from_copy(self,hit,start,end,expand):
        name=next((k[1] for k,h in list(_COPY.items()) if h is hit),"")
        mode=self.cfg.get("calendar_copy","an")
        _USED["at"]=monotonic()
        local=[]
        with _LOCK:rows=list(hit["rows"].items())
        for href,(etag,evs) in rows:
            inside=[ev for ev in evs if (not expand and any(k in ev for k in ("RRULE","RDATE"))) or overlaps(ev,self.zone,start,end)]
            if inside:local.append((href,etag,inside))
        if mode=="probe" and name:
            direct=self._report(name,start,end,expand)
            seen=lambda rows:{(h,instant(ev.decoded("RECURRENCE-ID"),self.zone) if "RECURRENCE-ID" in ev else interval(ev,self.zone)[0],
                               str(ev.get("SUMMARY",""))) for h,_,evs in rows for ev in evs if not expand or overlaps(ev,self.zone,start,end)}
            mine,theirs=seen(local),seen(direct)
            if mine!=theirs:
                print(f"Kalenderkopie weicht ab: {self.calendars[name].get('label','')} · {len(mine-theirs)} nur in der Kopie · {len(theirs-mine)} nur in Nextcloud",flush=True)
            else:print(f"Kalenderkopie stimmt: {self.calendars[name].get('label','')}",flush=True)
            return direct
        return local
    def refresh_copy(self,name,hrefs):
        """J78: entries John wrote or Nextcloud reported as changed are read again into the copy, one request per calendar."""
        hrefs=[h for h in dict.fromkeys(hrefs) if h]
        for key,hit in list(_COPY.items()):
            home,cal,expand=key[:3]
            if home!=self.home or cal!=name or not hrefs:continue
            try:fresh=self._report(name,*hit["span"],expand,hrefs=hrefs)
            except (OSError,ValueError) as error:
                print("Kalenderkopie:",type(error).__name__,flush=True);_COPY.pop(key,None);continue
            with _LOCK:
                answered=set()
                for href,etag,evs in fresh:
                    answered.add(href)
                    if evs is None:hit["rows"].pop(href,None)
                    else:hit["rows"][href]=(etag,evs)
                # J82: an entry Nextcloud no longer returns was deleted; the copy lives on, so it must go here too.
                for href in hrefs:
                    if href not in answered:hit["rows"].pop(href,None)
    def scan(self,start,end,held=None):
        """Free slots in the window. 0.10.30: when the year filter left calendars out or the copy was used and nothing at
        all is planned in the window, everything is read again from Nextcloud, every calendar, so staff are never told
        "nothing planned" because of a filter or a copy."""
        slots=self._scan(start,end,held)
        skipped=any(not self.in_window(e,start,end) for e in self.calendars.values())
        # 0.10.32: only the year filter is second-guessed. The copy is Nextcloud's own answer; an empty window there is
        # empty, and asking Nextcloud again for every empty window cost seconds each time.
        copied=False
        if not self.planned and skipped:
            was=(self.fresh,self.all_years)
            self.fresh,self.all_years=True,True
            try:slots=self._scan(start,end,held)
            finally:self.fresh,self.all_years=was
            # 0.10.32: the copy goes only when Nextcloud really has what the copy lacked; an empty window is normal
            # (blocks only, nothing planned yet) and dropping the copy there made John load it again and again.
            if self.planned:
                print("Kalender: im Fenster nichts gefunden"+(" (Jahresfilter)" if skipped else "")+(" (Kopie)" if copied else "")+", bei Nextcloud schon; nachgelesen",flush=True)
                if copied:drop_copy("Kopie unvollständig")
        return slots
    def _scan(self,start,end,held=None):
        blocked=[]; busy={}; slots=[]
        # J61: every appointment-like entry by day, raster and calendar, free or booked. Tells "nothing planned yet" from "full".
        self.planned=set()
        # J78: a reservation check (held) always reads Nextcloud itself.
        fresh=self.fresh or held is not None
        for name,entry in self.calendars.items():
            if not self.in_window(entry,start,end):continue
            busy[name]=[]
            for href,etag,events in self.events(name,start,end,True,fresh):
                for ev in events:
                    if norm(ev.get("STATUS",""))=="cancelled" or vp_skip(ev):continue
                    a,b=interval(ev,self.zone)
                    title=norm(vp_title(ev) if is_vp(ev) else ev.get("SUMMARY",""))
                    notice=title+" "+norm(ev.get("DESCRIPTION",""))
                    if re.search(r"\bnichts\s+eintragen\b",notice) or any(re.search(rule,notice,re.I) for rule in self.cfg["global_blocks"]):
                        blocked.append((a,b));continue
                    if entry.get("blocks_only"):continue
                    # J94: an all-day note (a hint about a time window, a name) does not take the day.
                    if all_day(ev) and not day_block(self.cfg,notice):continue
                    if any(k in ev for k in ("RRULE","RDATE")):raise ValueError("Server hat Serie nicht expandiert.")
                    if 300<=b-a<=14400:
                        lead=re.match(r"\s*([^\s:]{1,15}:)",norm(vp_code(ev)+":") if is_vp(ev) else title)
                        raster=title if title in {norm(k) for k in self.cfg["free_titles"]} else lead.group(1) if lead else ""
                        self.planned.add((datetime.fromtimestamp(a,self.zone).date().isoformat(),raster,entry["label"]))
                    owned=held and str(ev.get("X-JOHM-CODE",""))==held
                    if (not owned and title not in {norm(k) for k in self.cfg["free_titles"]}) or not 300<=b-a<=14400 or ev.get("ATTENDEE") or ev.get("ORGANIZER"):
                        busy[name].append((a,b));continue
                    rid=instant(ev.decoded("RECURRENCE-ID"),self.zone) if "RECURRENCE-ID" in ev else a
                    slot=dict(title=norm(ev.get("X-JOHM-ORIGINAL",title)) if owned else title,cal=name,href=href,uid=str(ev["UID"]),rid=rid,start=a,end=b,label=entry["label"])
                    slot["id"]=hashlib.sha256(json.dumps(slot,sort_keys=True).encode()).hexdigest()
                    slot["etag"]=etag
                    # After the id: the colour is display only and must not change which slot this is.
                    # A slot that became free carries its own colour (J45); proposals show the colour it had before.
                    shown=ev.get("X-JOHM-COLOR-BEFORE","") if "X-JOHM-RELEASED" in ev else ev.get("COLOR","")
                    # 0.10.100: then the colour of the appointment type in VisitPlan (same raster), then the calendar's.
                    slot["color"]=tint(shown) or (self.cfg.get("type_colors") or {}).get(slot["title"],"") or self.calendar_color(name)
                    slots.append(slot)
        candidates_by_day={}
        for item in slots:
            for day in range(item["start"]//86400,(item["end"]-1)//86400+1):
                candidates_by_day.setdefault((item["cal"],day),[]).append(item)
        return [s for s in sorted(slots,key=lambda x:x["start"]) if start<=s["start"]<end and not self.closed(s["start"]) and
                not any(s["start"]<b and a<s["end"] for a,b in blocked+busy[s["cal"]]) and
                not any(other is not s and s["cal"]==other["cal"] and s["start"]<other["end"] and other["start"]<s["end"] for other in candidates_by_day.get((s["cal"],s["start"]//86400),[]))]
    def taken(self,slot,ev):
        """J79: which slot is no longer free, and why, for the notice of staff. No names from the entry."""
        when=datetime.fromtimestamp(slot["start"],self.zone).strftime("%d.%m.%Y %H:%M")
        if ev.get("X-JOHM-CODE"):return f"Termin {when} ist schon für ein anderes Angebot von John reserviert (Code {ev.get('X-JOHM-CODE')}). Bitte einen anderen Platz wählen."
        return f"Termin {when} ist im Kalender inzwischen belegt oder umbenannt. Bitte neu suchen."

    def calendar_color(self,name):
        """Colour of the calendar in Nextcloud, remembered for ten minutes. Never a reason to fail."""
        import time as clock
        url=self.collection(name)
        if url in _colors and _colors[url][0]>clock.monotonic():return _colors[url][1]
        try:
            xml=b'<d:propfind xmlns:d="DAV:" xmlns:a="http://apple.com/ns/ical/"><d:prop><a:calendar-color/></d:prop></d:propfind>'
            raw,_=self.request("PROPFIND",url,xml,{"Depth":"0","Content-Type":"application/xml"})
            color=tint(ET.fromstring(raw).findtext(".//"+A+"calendar-color"))
        except Exception:
            color=""
        _colors[url]=(clock.monotonic()+600,color)
        return color
    def closed(self,ts):
        day=datetime.fromtimestamp(ts,self.zone).date()
        return day in holidays(day.year,tuple(self.cfg.get("extra_holidays",())))
    def collection_tokens(self,max_age=20):
        """J81: {path: sync-token} of every calendar and task list the account sees, in one request. A collection whose
        token did not change has nothing new; so one small request per round replaces one REPORT per calendar and list."""
        key=(self.home,self.cfg.get("username"))
        hit=_TOKENS.get(key)
        if hit and hit[0]>monotonic()-max_age:return hit[1]
        xml=b'<d:propfind xmlns:d="DAV:"><d:prop><d:sync-token/></d:prop></d:propfind>'
        raw,_=self.request("PROPFIND",self.home,xml,{"Depth":"1","Content-Type":"application/xml"})
        root=ET.fromstring(raw)
        if root.tag!=D+"multistatus":raise ValueError("Ungültige CalDAV-Antwort.")
        out={}
        for row in root.findall(D+"response"):
            token=row.findtext(".//"+D+"sync-token")
            if token:out[urllib.parse.unquote(urllib.parse.urlsplit(row.findtext(D+"href") or "").path).rstrip("/")+"/"]=token
        _TOKENS[key]=(monotonic(),out)
        return out
    def token_of(self,url,max_age=20):
        """J81: the current sync-token of one collection, or None (then the caller reads as before)."""
        try:return self.collection_tokens(max_age).get(urllib.parse.unquote(urllib.parse.urlsplit(url).path).rstrip("/")+"/")
        except Exception:return None
    def sync_token(self,name):
        xml=b'<d:propfind xmlns:d="DAV:"><d:prop><d:sync-token/></d:prop></d:propfind>'
        raw,_=self.request("PROPFIND",self.collection(name),xml,{"Depth":"0","Content-Type":"application/xml"})
        token=ET.fromstring(raw).findtext(".//"+D+"sync-token")
        if not token:raise ValueError("Kalender liefert kein Sync-Token.")
        return token
    def changed(self,name,token):
        """Entries changed since the token, and the next token."""
        from xml.sax.saxutils import escape
        xml='<d:sync-collection xmlns:d="DAV:"><d:sync-token>'+escape(token)+'</d:sync-token><d:sync-level>1</d:sync-level><d:prop><d:getetag/></d:prop></d:sync-collection>'
        raw,_=self.request("REPORT",self.collection(name),xml.encode(),{"Content-Type":"application/xml"})
        root=ET.fromstring(raw)
        if root.tag!=D+"multistatus":raise ValueError("Ungültige CalDAV-Antwort.")
        hrefs=[row.findtext(D+"href") for row in root.findall(D+"response")
               if any(" 200 " in (ps.findtext(D+"status") or "") for ps in row.findall(D+"propstat"))]
        # J82: deleted entries come as 404; they leave the copy (refresh_copy), the rest of the sweep does not see them.
        self.gone=getattr(self,"gone",{})
        self.gone[name]=[row.findtext(D+"href") for row in root.findall(D+"response") if " 404 " in (row.findtext(D+"status") or "")]
        return [h for h in hrefs if h],root.findtext(D+"sync-token") or token
    def clear_entry(self,ev,raster,note=""):
        """Back to the free raster title. Phone, SMS and e-mail lines go (J72), other notes of the practice stay."""
        kept=[line for line in str(ev.get("DESCRIPTION","")).splitlines() if not re.match(r"\s*(?:Telefon|SMS-Erinnerung|E-Mail):",line) and not FREED_LINE.match(line) and not LATE_LINE.match(line)]
        if note:kept.append(note)
        # J63: the late mark belongs to the person; the colour it replaced comes back.
        if "X-JOHM-LATE" in ev:
            before=str(ev.get("X-JOHM-COLOR-BEFORE",""))
            for k in ("COLOR","X-JOHM-LATE","X-JOHM-COLOR-BEFORE"):ev.pop(k,None)
            if before:ev.add("COLOR",before)
        for k in ("SUMMARY","DESCRIPTION","X-JOHM-ORIGINAL","X-JOHM-CODE","DTSTAMP"):ev.pop(k,None)
        ev.add("SUMMARY",raster)
        if any(line.strip() for line in kept):ev.add("DESCRIPTION","\n".join(kept))
        ev.add("DTSTAMP",datetime.now(UTC).replace(microsecond=0))
    def unmark(self,ev):
        """Remove what J45 left on a freed slot: the note line with the name and the colour. Returns True if anything went."""
        desc=str(ev.get("DESCRIPTION",""))
        lines=desc.splitlines()
        kept=[line for line in lines if not FREED_LINE.match(line)]
        changed=len(kept)!=len(lines)
        if changed:
            ev.pop("DESCRIPTION",None)
            if any(line.strip() for line in kept):ev.add("DESCRIPTION","\n".join(kept))
        color=self.cfg.get("freed_color","")
        if "X-JOHM-RELEASED" in ev:
            before=str(ev.get("X-JOHM-COLOR-BEFORE",""))
            ev.pop("COLOR",None)
            if before:ev.add("COLOR",before)
            for k in ("X-JOHM-RELEASED","X-JOHM-COLOR-BEFORE"):ev.pop(k,None)
            changed=True
        elif changed and color and str(ev.get("COLOR",""))==color:
            # The calendar app may have dropped John's own properties; the colour is recognised by its value.
            ev.pop("COLOR",None)
        return changed
    def fetch_entry(self,name,href):
        """J86: one GET of a changed entry, shared by the cancellation check and the clean-up."""
        return self.request("GET",self.url(name,href))
    def clean_rebooked(self,name,href,fetched=None):
        """A freed slot that someone booked again, also in the calendar app: the old name and colour go (J45)."""
        url=self.url(name,href)
        raw,headers=fetched or self.request("GET",url)
        tag=headers.get("ETag","")
        cal=Calendar.from_ical(raw)
        done=0
        for ev in cal.walk("VEVENT"):
            if any(k in ev for k in ("RRULE","RDATE")) or "X-VISITPLAN-KIND" in ev:continue
            title=" ".join(str(ev.get("SUMMARY","")).split())
            # Still free (only the raster) or marked for cancellation: nothing to clean yet.
            if re.fullmatch(r"[^\s:]{1,12}:",title) or re.search(MARKED,title):continue
            if self.unmark(ev):
                ev.pop("DTSTAMP",None);ev.add("DTSTAMP",datetime.now(UTC).replace(microsecond=0))
                done+=1
        if done:
            if not tag.startswith('"'):raise ValueError("Kalender liefert keinen starken ETag.")
            self.request("PUT",url,cal.to_ical(),{"If-Match":tag,"Content-Type":"text/calendar; charset=utf-8"})
        return done
    def free_entry(self,ref,note="",freed=False,who=""):
        """Free the existing appointment of a confirmed move. Only if it still looks exactly as when it was found."""
        url=self.url(ref["cal"],ref["href"])
        raw,headers=self.request("GET",url)
        tag=headers.get("ETag","")
        if not tag.startswith('"'):return False
        cal=Calendar.from_ical(raw)
        for ev in cal.walk("VEVENT"):
            if any(k in ev for k in ("RRULE","RDATE")):continue
            title=vp_title(ev) if is_vp(ev) else " ".join(str(ev.get("SUMMARY","")).split())
            if interval(ev,self.zone)[0]!=ref["start"] or title!=ref["title"]:continue
            if is_vp(ev):
                # J44/J45: VisitPlan's slot is freed through its template; who cancelled goes to X-VISITPLAN-FREED-BY,
                # never as a note under the template (it would stay there for the next patient).
                if vp_free(ev):return False
                vp_clear(ev,(who+", Absage per Mail" if who else "Absage per Mail") if freed else "")
                if freed:ev.add("X-JOHM-RELEASED",datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"))
                ev.pop("DTSTAMP",None);ev.add("DTSTAMP",datetime.now(UTC).replace(microsecond=0))
                self.request("PUT",url,cal.to_ical(),{"If-Match":tag,"Content-Type":"text/calendar; charset=utf-8"})
                return True
            found=re.findall(r"(?<!\w)([A-Za-zÄÖÜäöüß]{1,12}:)",title)
            if not found or "X-VISITPLAN-KIND" in ev:return False
            self.clear_entry(ev,found[0],note)
            before=str(ev.get("COLOR",""))
            if freed:
                # J45: visible for people until the slot is booked again; the old colour is kept to restore it.
                for k in ("COLOR","X-JOHM-RELEASED","X-JOHM-COLOR-BEFORE"):ev.pop(k,None)
                if self.cfg.get("freed_color"):ev.add("COLOR",self.cfg["freed_color"])
                ev.add("X-JOHM-RELEASED",datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"))
                if before:ev.add("X-JOHM-COLOR-BEFORE",before)
            self.request("PUT",url,cal.to_ical(),{"If-Match":tag,"Content-Type":"text/calendar; charset=utf-8"})
            return True
        return False
    def mark_late(self,ref,line):
        """J63: a late arrival, never a cancellation. A line in the entry and, in raster calendars, the colour late_color;
        only if the entry still looks exactly as when it was found. Returns True if written."""
        url=self.url(ref["cal"],ref["href"])
        raw,headers=self.request("GET",url)
        tag=headers.get("ETag","")
        if not tag.startswith('"'):return False
        cal=Calendar.from_ical(raw)
        for ev in cal.walk("VEVENT"):
            if any(k in ev for k in ("RRULE","RDATE")) or ev.get("X-JOHM-CODE"):continue
            title=vp_title(ev) if is_vp(ev) else " ".join(str(ev.get("SUMMARY","")).split())
            if interval(ev,self.zone)[0]!=ref["start"] or title!=ref["title"]:continue
            if is_vp(ev):
                # VisitPlan overwrites COLOR (J45): the line goes into the Anmerkung.
                if vp_free(ev):return False
                f=vp_fields(ev.get("DESCRIPTION",""))
                note=keep_note(" · ".join(p for p in str(f.get("anmerkung","")).split("·") if not LATE_LINE.match(p.strip())),line)
                desc=vp_set(ev.get("DESCRIPTION",""),{"anmerkung":note})
                for k in ("DESCRIPTION","X-VISITPLAN-NOTE"):ev.pop(k,None)
                ev.add("DESCRIPTION",desc)
                if note:ev.add("X-VISITPLAN-NOTE",note)
            else:
                lines=[l for l in str(ev.get("DESCRIPTION","")).splitlines() if not LATE_LINE.match(l)]+[line]
                ev.pop("DESCRIPTION",None);ev.add("DESCRIPTION","\n".join(lines))
                color=self.cfg.get("late_color","orange")
                if color and "X-JOHM-LATE" not in ev:
                    before=str(ev.get("COLOR",""))
                    ev.pop("COLOR",None);ev.add("COLOR",color)
                    if before:ev.add("X-JOHM-COLOR-BEFORE",before)
                ev.pop("X-JOHM-LATE",None);ev.add("X-JOHM-LATE",datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"))
            ev.pop("DTSTAMP",None);ev.add("DTSTAMP",datetime.now(UTC).replace(microsecond=0))
            self.request("PUT",url,cal.to_ical(),{"If-Match":tag,"Content-Type":"text/calendar; charset=utf-8"})
            return True
        return False
    def late_color_done(self,ref):
        """J63: the day of a late appointment is over; its colour goes back, the line stays as history."""
        url=self.url(ref["cal"],ref["href"])
        raw,headers=self.request("GET",url)
        tag=headers.get("ETag","")
        if not tag.startswith('"'):return False
        cal=Calendar.from_ical(raw)
        done=False
        for ev in cal.walk("VEVENT"):
            if "X-JOHM-LATE" not in ev or interval(ev,self.zone)[0]!=ref["start"]:continue
            before=str(ev.get("X-JOHM-COLOR-BEFORE",""))
            for k in ("COLOR","X-JOHM-LATE","X-JOHM-COLOR-BEFORE"):ev.pop(k,None)
            if before:ev.add("COLOR",before)
            ev.pop("DTSTAMP",None);ev.add("DTSTAMP",datetime.now(UTC).replace(microsecond=0))
            done=True
        if done:self.request("PUT",url,cal.to_ical(),{"If-Match":tag,"Content-Type":"text/calendar; charset=utf-8"})
        return True
    def cancel_entry(self,slot,name,freed=False,dry=False,note=""):
        """The patient cancels an appointment John booked: back to its raster, only if the entry still looks as it was booked.
        freed: visible as freed (J45, J54); dry: only check that it still looks so."""
        url=self.url(slot["cal"],slot["href"])
        raw,headers=self.request("GET",url)
        tag=headers.get("ETag","")
        if not tag.startswith('"'):return False
        cal=Calendar.from_ical(raw)
        expected=title_names(slot["title"],name)
        for ev in cal.walk("VEVENT"):
            if any(k in ev for k in ("RRULE","RDATE")) or ev.get("X-JOHM-CODE"):continue
            if interval(ev,self.zone)!=(slot["start"],slot["end"]) or norm(ev.get("SUMMARY","")) not in expected:continue
            if dry:return True
            if is_vp(ev):vp_clear(ev,(name+", " if name else "")+"Absage per Mail")
            else:
                raster=re.match(r"\s*([^\s:]{1,12}:)",str(ev.get("SUMMARY","")))
                if not raster:return False
                self.clear_entry(ev,raster.group(1),note)
                before=str(ev.get("COLOR",""))
                if freed:
                    for k in ("COLOR","X-JOHM-RELEASED","X-JOHM-COLOR-BEFORE"):ev.pop(k,None)
                    if self.cfg.get("freed_color"):ev.add("COLOR",self.cfg["freed_color"])
                    ev.add("X-JOHM-RELEASED",datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"))
                    if before:ev.add("X-JOHM-COLOR-BEFORE",before)
            self.request("PUT",url,cal.to_ical(),{"If-Match":tag,"Content-Type":"text/calendar; charset=utf-8"})
            return True
        return False
    def set_contact(self,slot,name,phone="",sms="",fill=False):
        """J38: phone and SMS line of an appointment John booked, only if it still looks as booked (raster, name, time).
        phone="" leaves the number; sms "ja", "nein" or "festnetz". Returns "ok", "other" (another number is there) or
        "changed". J68: fill=True writes only where no number is there yet; otherwise the word had."""
        url=self.url(slot["cal"],slot["href"])
        raw,headers=self.request("GET",url)
        tag=headers.get("ETag","")
        if not tag.startswith('"'):return "changed"
        cal=Calendar.from_ical(raw)
        expected=title_names(slot["title"],name)
        digits=lambda v:re.sub(r"\D","",str(v or ""))
        for ev in cal.walk("VEVENT"):
            if any(k in ev for k in ("RRULE","RDATE")) or ev.get("X-JOHM-CODE"):continue
            if interval(ev,self.zone)!=(slot["start"],slot["end"]) or norm(ev.get("SUMMARY","")) not in expected:continue
            if is_vp(ev):
                f=vp_fields(ev.get("DESCRIPTION",""))
                if fill and digits(f.get("telefon")):return "had"
                if phone and digits(f.get("telefon")) and digits(f.get("telefon"))!=digits(phone):return "other"
                values={}
                if phone:values["telefon"]=phone
                if sms in ("ja","nein"):values["sms"]=sms
                desc=vp_set(ev.get("DESCRIPTION",""),values)
                for k in ("DESCRIPTION",)+(("X-VISITPLAN-PHONE",) if phone else ())+(("X-VISITPLAN-SMS",) if sms in ("ja","nein") else ()):ev.pop(k,None)
                ev.add("DESCRIPTION",desc)
                if phone:ev.add("X-VISITPLAN-PHONE",phone)
                if sms in ("ja","nein"):ev.add("X-VISITPLAN-SMS","1" if sms=="ja" else "0")
            else:
                lines=str(ev.get("DESCRIPTION","")).splitlines()
                old=next((l.split(":",1)[1].strip() for l in lines if re.match(r"\s*Telefon:",l)),"")
                if fill and digits(old):return "had"
                if phone and digits(old) and digits(old)!=digits(phone):return "other"
                text={"ja":"ja","nein":"nein","festnetz":"offen – Festnetznummer, keine SMS möglich"}.get(sms,"")
                lines=[l for l in lines if not (phone and re.match(r"\s*Telefon:",l)) and not (text and re.match(r"\s*SMS-Erinnerung:",l))]
                lines+=(["Telefon: "+phone] if phone else [])+(["SMS-Erinnerung: "+text] if text else [])
                ev.pop("DESCRIPTION",None);ev.add("DESCRIPTION","\n".join(lines))
            ev.pop("DTSTAMP",None);ev.add("DTSTAMP",datetime.now(UTC).replace(microsecond=0))
            self.request("PUT",url,cal.to_ical(),{"If-Match":tag,"Content-Type":"text/calendar; charset=utf-8"})
            return "ok"
        return "changed"
    def reset_cancelled(self,name,href,fetched=None):
        """Staff wrote the word Absage into a title: reset that entry to its free raster title. Never touches a whole series."""
        url=self.url(name,href)
        raw,headers=fetched or self.request("GET",url)
        tag=headers.get("ETag","")
        cal=Calendar.from_ical(raw)
        done=[]
        for ev in cal.walk("VEVENT"):
            title=" ".join(str(ev.get("SUMMARY","")).split())
            # VisitPlan has its own cancellation states; John never resets its entries here (J44).
            if "X-VISITPLAN-KIND" in ev or not re.search(MARKED,title) or any(k in ev for k in ("RRULE","RDATE")):continue
            raster=" ".join(str(ev.get("X-JOHM-ORIGINAL","")).split())
            if not raster:
                found=[t for t in re.findall(r"(?<!\w)([A-Za-zÄÖÜäöüß]{1,12}:)",title) if not re.search(MARKED,t)]
                raster=found[0] if found else ""
            if not raster:continue
            code=str(ev.get("X-JOHM-CODE",""))
            self.clear_entry(ev,raster)
            done.append({"code":code,"raster":raster})
        if done:
            if not tag.startswith('"'):raise ValueError("Kalender liefert keinen starken ETag.")
            self.request("PUT",url,cal.to_ical(),{"If-Match":tag,"Content-Type":"text/calendar; charset=utf-8"})
        return done
    # --- J53: the slot VisitPlan holds for a waiter, and the appointment the waiter already has.
    def find_uid(self,uid):
        """(calendar, href, start, end) of the single entry with this UID in the configured calendars, or None."""
        if not isinstance(uid,str) or not re.fullmatch(r"[\w@.:+-]{1,200}",uid):return None
        xml=(f'<c:calendar-query xmlns:d="DAV:" xmlns:c="{C[1:-1]}"><d:prop><d:getetag/><c:calendar-data/></d:prop><c:filter><c:comp-filter name="VCALENDAR">'
             f'<c:comp-filter name="VEVENT"><c:prop-filter name="UID"><c:text-match collation="i;octet">{uid}</c:text-match></c:prop-filter></c:comp-filter></c:comp-filter></c:filter></c:calendar-query>')
        hits=[]
        for name,entry in self.calendars.items():
            if entry.get("blocks_only"):continue
            raw,_=self.request("REPORT",self.collection(name),xml.encode(),{"Depth":"1","Content-Type":"application/xml"})
            for row in ET.fromstring(raw).findall(D+"response"):
                data=row.findtext(".//"+C+"calendar-data")
                if not data:continue
                for ev in Calendar.from_ical(data).walk("VEVENT"):
                    if str(ev.get("UID",""))==uid and not any(k in ev for k in ("RRULE","RDATE")):
                        a,b=interval(ev,self.zone)
                        hits.append((name,row.findtext(D+"href"),a,b))
        return hits[0] if len(hits)==1 else None
    def held_slot(self,cal,href,action,start,by="",note=""):
        """VisitPlan holds the slot for a waiter (name in the template, Anmerkung "Reserviert bis …").
        confirm: "Reserviert bis …" goes, the booking and other notes stay, note joins them (J36). release: the template is
        emptied, the slot is free again."""
        url=self.url(cal,href)
        raw,headers=self.request("GET",url)
        tag=headers.get("ETag","")
        if not tag.startswith('"'):raise ValueError("Kalender liefert keinen starken ETag.")
        cal_=Calendar.from_ical(raw)
        ev=next((e for e in cal_.walk("VEVENT") if is_vp(e) and interval(e,self.zone)[0]==start),None)
        if ev is None or vp_free(ev):return False
        if action=="confirm":
            # J36: only the line "Reserviert bis …" goes; what else stands in the note stays, and the note of the entry joins it.
            desc=vp_set(ev.get("DESCRIPTION",""),{"anmerkung":keep_note(vp_fields(ev.get("DESCRIPTION","")).get("anmerkung",""),note)})
            for k in ("DESCRIPTION","X-VISITPLAN-NOTE"):ev.pop(k,None)
            ev.add("DESCRIPTION",desc)
            ev.pop("SUMMARY",None);f=vp_fields(desc)
            if f.get("anmerkung"):ev.add("X-VISITPLAN-NOTE",f["anmerkung"])
            ev.add("SUMMARY",vp_code(ev)+": "+" ".join(v for v in (f.get("vorname",""),f.get("name","")) if v)+("; "+f["anmerkung"] if f.get("anmerkung") else ""))
        else:vp_clear(ev,by)
        ev.pop("DTSTAMP",None);ev.add("DTSTAMP",datetime.now(UTC).replace(microsecond=0))
        self.request("PUT",url,cal_.to_ical(),{"If-Match":tag,"Content-Type":"text/calendar; charset=utf-8"})
        return True
    def release_uid(self,uid,start,name,by):
        """Free the appointment a waiter gives up for an earlier one: only if it still starts then and carries the name."""
        hit=self.find_uid(uid)
        if not hit or hit[2]!=start:return False
        cal,href,a,b=hit
        url=self.url(cal,href)
        raw,headers=self.request("GET",url)
        tag=headers.get("ETag","")
        if not tag.startswith('"'):return False
        cal_=Calendar.from_ical(raw)
        ev=next((e for e in cal_.walk("VEVENT") if interval(e,self.zone)[0]==start),None)
        if ev is None:return False
        words=[w.casefold() for w in str(name).split() if len(w)>1]
        if is_vp(ev):
            f=vp_fields(ev.get("DESCRIPTION",""))
            if vp_free(ev) or not all(w in (f.get("vorname","")+" "+f.get("name","")).casefold() for w in words):return False
            vp_clear(ev,by)
        else:
            title=str(ev.get("SUMMARY",""))
            raster=re.match(r"\s*([^\s:]{1,12}:)",title)
            if not raster or not all(re.search(r"(?<!\w)"+re.escape(w)+r"(?!\w)",title.casefold()) for w in words):return False
            self.clear_entry(ev,raster.group(1),"Abgesagt am "+datetime.now(self.zone).strftime("%d.%m.%Y %H:%M")+" – "+by)
        self.request("PUT",url,cal_.to_ical(),{"If-Match":tag,"Content-Type":"text/calendar; charset=utf-8"})
        return True
    def agenda(self,start,end):
        """Every entry in the window, for staff questions in the local chat. Read only."""
        blocked=[]; rows=[]
        for name,entry in self.calendars.items():
            if not self.in_window(entry,start,end):continue
            for href,etag,events in self.events(name,start,end,True):
                for ev in events:
                    if norm(ev.get("STATUS",""))=="cancelled" or vp_skip(ev):continue
                    a,b=interval(ev,self.zone)
                    title=vp_title(ev) if is_vp(ev) else " ".join(str(ev.get("SUMMARY","")).split())
                    notice=norm(title)+" "+norm(ev.get("DESCRIPTION",""))
                    if re.search(r"\bnichts\s+eintragen\b",notice) or any(re.search(rule,notice,re.I) for rule in self.cfg["global_blocks"]):
                        blocked.append((a,b))
                    # J72: the e-mail of the booked person (VisitPlan template or the line John writes).
                    mail=vp_fields(ev.get("DESCRIPTION","")).get("email","") if is_vp(ev) else next((l.split(":",1)[1].strip() for l in str(ev.get("DESCRIPTION","")).splitlines() if re.match(r"\s*E-Mail:",l)),"")
                    rid=instant(ev.decoded("RECURRENCE-ID"),self.zone) if "RECURRENCE-ID" in ev else None
                    # J140: the phone number of the entry, digits only, to find a caller's appointments.
                    phone=vp_fields(ev.get("DESCRIPTION","")).get("telefon","") if is_vp(ev) else next((l.split(":",1)[1].strip() for l in str(ev.get("DESCRIPTION","")).splitlines() if re.match(r"\s*Telefon:",l)),"")
                    rows.append(dict(start=a,end=b,title=title,calendar=entry["label"],raster=not entry.get("blocks_only"),path=name,href=href,rid=rid,email=str(mail).strip().casefold(),
                                     phone=re.sub(r"\D","",str(phone))))
        for r in rows:
            # Free means: an untouched raster entry such as "Termin:" that no block note covers.
            r["free"]=bool(r["raster"] and re.fullmatch(r"[^\s:]{1,12}:",r["title"]) and not self.closed(r["start"]) and not any(r["start"]<b and a<r["end"] for a,b in blocked))
        return sorted(rows,key=lambda r:(r["start"],r["calendar"]))
    def web_link(self,href,start,rid=None):
        """J95: address of the entry in the Nextcloud calendar app, opened in its editor. The app names an entry by the
        base64 of its CalDAV path; one occurrence of a series by its start (Unix seconds), a single entry by "next".
        The app does not accept "/" in that part of the address; for such a path the link opens the day instead."""
        day=datetime.fromtimestamp(start,self.zone).date().isoformat()
        view=self.base+"/index.php/apps/calendar/timeGridDay/"+day
        if not isinstance(href,str) or not href.startswith("/"):return view
        obj=base64.b64encode(href.encode()).decode()
        if "/" in obj:return view
        return view+"/edit/full/"+obj+"/"+(str(int(rid)) if rid is not None else "next")
    def day_link(self,start):
        """J95: the day in the Nextcloud calendar app."""
        return self.base+"/index.php/apps/calendar/timeGridDay/"+datetime.fromtimestamp(start,self.zone).date().isoformat()
    def contacts(self,start,end):
        """J66: booked entries with a phone number in the window: start, title, calendar, VisitPlan e-mail, phone, SMS line.
        Read only; series and free slots are left out."""
        out=[]
        for name,entry in self.calendars.items():
            if not self.in_window(entry,start,end):continue
            if entry.get("blocks_only"):continue
            for href,etag,events in self.events(name,start,end,False):
                for ev in events:
                    if any(k in ev for k in ("RRULE","RDATE")) or ev.get("X-JOHM-CODE") or norm(ev.get("STATUS",""))=="cancelled":continue
                    if is_vp(ev):
                        if vp_free(ev) or vp_skip(ev):continue
                        f=vp_fields(ev.get("DESCRIPTION",""))
                        phone,sms,email=f.get("telefon",""),f.get("sms",""),f.get("email","")
                    else:
                        lines=str(ev.get("DESCRIPTION","")).splitlines()
                        pick=lambda label:next((l.split(":",1)[1].strip() for l in lines if re.match(r"\s*"+label+r":",l)),"")
                        phone,sms,email=pick("Telefon"),pick("SMS-Erinnerung"),pick("E-Mail")
                    if not re.search(r"\d{6}",re.sub(r"\D","",phone)):continue
                    out.append(dict(start=interval(ev,self.zone)[0],title=vp_title(ev) if is_vp(ev) else " ".join(str(ev.get("SUMMARY","")).split()),
                                    cal=name,email=email.strip().casefold(),phone=phone.strip(),sms=sms.strip().casefold()))
        return out
    def held_available(self,slot,code,expected):
        possible=self.scan(slot["start"],slot["end"],held=code)
        if not any(s["id"]==slot["id"] for s in possible):return False
        raw,_=self.request("GET",self.url(slot["cal"],slot["href"]))
        return any(str(e.get("X-JOHM-CODE",""))==code and (vp_fingerprint(e) if is_vp(e) else hashlib.sha256(e.to_ical()).hexdigest())==expected
                   for e in Calendar.from_ical(raw).walk("VEVENT"))
    def held_person(self,slot,code):
        """J62: the name John reserved the slot under (J11, J44), for a booking whose answer names no one."""
        raw,_=self.request("GET",self.url(slot["cal"],slot["href"]))
        for e in Calendar.from_ical(raw).walk("VEVENT"):
            if str(e.get("X-JOHM-CODE",""))!=code:continue
            if is_vp(e):
                f=vp_fields(e.get("DESCRIPTION",""))
                return " ".join(x for x in (f.get("vorname",""),f.get("name","")) if x).strip()
            m=re.match(r"RESERVIERT für (.+?) · ",str(e.get("SUMMARY","")))
            return m.group(1).strip() if m else ""
        return ""
    def change(self,slot,code,action,name="",phone="",sms="offen",until="",expected="",note="",until_ts=None,email=""):
        url=self.url(slot["cal"],slot["href"])
        raw,headers=self.request("GET",url)
        tag=headers.get("ETag","")
        if not tag.startswith('"'):raise ValueError("Kalender liefert keinen starken ETag.")
        if action=="hold" and tag!=slot["etag"]:raise ValueError("Kalenderobjekt seit Prüfung geändert.")
        cal=Calendar.from_ical(raw)
        events=cal.walk("VEVENT")
        if not events or any(str(e["UID"])!=slot["uid"] for e in events):
            raise ValueError("Kalenderobjekt geändert.")
        master=next((e for e in events if "RECURRENCE-ID" not in e),None)
        ev=next((e for e in events if "RECURRENCE-ID" in e and instant(e.decoded("RECURRENCE-ID"),self.zone)==slot["rid"]),None)
        if ev is None:
            if master is None:raise ValueError("Termin fehlt.")
            ev=master
            if any(k in master for k in ("RRULE","RDATE")):
                if action!="hold":raise ValueError("Reservierte Serienausnahme fehlt.")
                ev=copy.deepcopy(master)
                for k in ("RRULE","RDATE","EXDATE","DTSTART","DTEND","DURATION"):ev.pop(k,None)
                tz=master.decoded("DTSTART").tzinfo or self.zone
                for k,v in [("RECURRENCE-ID","rid"),("DTSTART","start"),("DTEND","end")]:
                    ev.add(k,datetime.fromtimestamp(slot[v],tz))
                cal.add_component(ev)
        if interval(ev,self.zone)!=(slot["start"],slot["end"]) or ev.get("ATTENDEE") or ev.get("ORGANIZER"):
            raise ValueError("Termin wurde geändert oder ist eine Einladung.")
        vp=is_vp(ev)
        fingerprint=(lambda:vp_fingerprint(ev)) if vp else (lambda:hashlib.sha256(ev.to_ical()).hexdigest())
        if vp:
            # J44: VisitPlan's slot, written through its template.
            if action=="hold":
                if not vp_free(ev) or ev.get("X-JOHM-CODE"):raise ValueError(self.taken(slot,ev))
                person=str(name).split(" · ")[0].strip()
                last,first=("Reservierung","") if "@" in person or not person else vp_split(person)
                stamp=datetime.fromtimestamp(until_ts,self.zone).strftime("Reserviert bis %d.%m.%Y %H:%M") if until_ts else ""
                ev.add("X-JOHM-ORIGINAL",vp_code(ev)+":")
                ev.add("X-JOHM-CODE",code)
                # J36: the note from the mail is visible while the slot is held; the booking writes it alone.
                vp_fill(ev,last,first,{"email":email or (person if "@" in person else "")}," · ".join(x for x in (stamp,note) if x))
            else:
                if str(ev.get("X-JOHM-CODE",""))!=code or fingerprint()!=expected:
                    raise ValueError("Reservierung manuell geändert. Bitte prüfen.")
                if action=="release":vp_clear(ev)
                else:
                    keep=vp_fields(ev.get("DESCRIPTION",""))
                    last,first=("Reservierung","") if "@" in str(name) else vp_split(name)
                    for k in ("X-JOHM-ORIGINAL","X-JOHM-CODE"):ev.pop(k,None)
                    vp_fill(ev,last,first,{"telefon":phone,"sms":"ja" if sms=="ja" else "nein","email":email or keep.get("email","")},note)
            ev.pop("DTSTAMP",None);ev.add("DTSTAMP",datetime.now(UTC).replace(microsecond=0))
            digest=fingerprint()
            self.request("PUT",url,cal.to_ical(),{"If-Match":tag,"Content-Type":"text/calendar; charset=utf-8"})
            return digest
        if action=="hold":
            title=str(ev.get("SUMMARY",""))
            if norm(title) not in {norm(t) for t in self.cfg["free_titles"]} or ev.get("X-JOHM-CODE"):
                raise ValueError(self.taken(slot,ev))
            # The name of whoever cancelled before must not appear in the next reservation (J45).
            self.unmark(ev)
            ev.add("X-JOHM-ORIGINAL",title)
            ev.add("X-JOHM-CODE",code)
            person,_,rest=str(name or "").partition(" · ")
            shown=calendar_name(person)+(" · "+rest if rest else "") if person else ""
            ev.pop("SUMMARY",None);ev.add("SUMMARY",f"RESERVIERT für {shown or code} · bis {until} · {title}")
        else:
            if str(ev.get("X-JOHM-CODE",""))!=code or fingerprint()!=expected:
                raise ValueError("Reservierung manuell geändert. Bitte prüfen.")
            title=str(ev.pop("X-JOHM-ORIGINAL"))
            ev.pop("X-JOHM-CODE")
            ev.pop("SUMMARY",None);ev.add("SUMMARY",title if action=="release" else f"{title} {calendar_name(name)}")
            if action=="book":
                desc=str(ev.get("DESCRIPTION",""))
                # J72: the address the offer went to, so a cancellation by mail finds the appointment by it.
                ev.pop("DESCRIPTION",None);ev.add("DESCRIPTION",(desc+"\n" if desc else "")+f"Telefon: {phone or 'bitte nachreichen'}\nSMS-Erinnerung: {sms}"+(f"\nE-Mail: {email}" if email else "")+("\n"+note if note else ""))
        ev.pop("DTSTAMP",None);ev.add("DTSTAMP",datetime.now(UTC).replace(microsecond=0))
        digest=fingerprint()
        self.request("PUT",url,cal.to_ical(),{"If-Match":tag,"Content-Type":"text/calendar; charset=utf-8"})
        return digest
