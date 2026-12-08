"""Public vacancy monitor. Run on a network-enabled host; no login or cookies."""
import re, json, time, io, os, sys, unicodedata, argparse
from datetime import datetime, date
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urldefrag, parse_qsl
from urllib.robotparser import RobotFileParser
import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader
ROOT=Path(__file__).parent
OUT=ROOT/'public'/'results.json'
AGENT='A16Stellenmonitor/0.5.1 (public vacancy reader)'
SOURCES=[
 dict(id='kreis',name='Landkreis Lörrach',url='https://loerrach-landkreis.helixjobs.com/_/joblist',pattern=r'/_/jobad\?',hosts=['loerrach-landkreis.helixjobs.com']),
 dict(id='stadt',name='Stadt Lörrach',url='https://loerrach.bewerbung.dvvbw.de/index',pattern=r'/\d+[^/]*/de/job\.html',hosts=['loerrach.bewerbung.dvvbw.de']),
 dict(id='weil',name='Stadt Weil am Rhein',url='https://www.mein-check-in.de/weil-am-rhein/start',pattern=r'/weil-am-rhein/position-\d+|/weil-am-rhein(?:/[^?]*)?\?position=\d+',hosts=['www.mein-check-in.de']),
 dict(id='polizei',name='Polizei Lörrach / Weil am Rhein',url='https://ppfreiburg.polizei-bw.de/',pattern=r'/stellenangebote/[^/?#]+',hosts=['ppfreiburg.polizei-bw.de'],local=True),
 dict(id='bund',name='Bundespolizei Lörrach / Weil am Rhein',url='https://www.komm-zur-bundespolizei.de/verstaerkung/stellenmarkt',pattern=r'/verstaerkung/job/[0-9a-f]+/?$',hosts=['www.komm-zur-bundespolizei.de'],local=True),
 dict(id='bw',name='Karriereportal Baden-Württemberg',url='https://karriere.baden-wuerttemberg.de/de/startseite/stellenanzeigen',api='https://karriere.baden-wuerttemberg.de/api/job-search',hosts=['karriere.baden-wuerttemberg.de']),
]
BUND_DIRECT=next(s for s in SOURCES if s['id']=='bund')
A16=re.compile(r'(?<![\w])A[\s.-]*16(?![\w])',re.I)
GRADE=re.compile(r'\b(?:A|B|E(?:G)?)\s*\d{1,2}\b',re.I)
# Amtsbezeichnungen are strong clues, not proof of the advertised post's grade.
# Broad title matching: leading and non-leading director titles are equally
# eligible as hints, not proof of A16. Keep existing leading abbreviations.
OFFICIAL=re.compile(
    r'\b(?:(?:(?:leitend(?:er|e|en|em|es)|Ltd\.?)\s*)?'
    r'(?:(?:Regierungs|Verwaltungs|Polizei|Kriminal|Bau|Brand|Medizinal|Regierungsmedizinal|Vermessungs|Veterinär|Forst|Ministerial|Schulamts|Regierungsschul)\s*[-–]?\s*)?'
    r'direktor(?:in|innen)?|Ltd\.?\s*(?:RD|VD|PD|KD|BD|MD|Dir))\b',re.I)
FUNCTIONS=re.compile(r'\b(?:(?:[\wäöüß-]*amts|fachbereichs|dezernats|abteilungs|referats|bereichs|kämmerei|inspektions|revier|direktions|dienststellen|kriminalpolizeidirektions|führungsstabs|einsatz)leit(?:ung|er(?:in)?)|dezernent(?:in)?|(?:stadt|kreis)kämmer(?:er|in|erin)|(?:leit(?:ung|er(?:in)?)\s+(?:(?:des|der|eines|einer|vom)\s+)?(?:[\wäöüß-]*amt(?:es|s)?|fachbereich(?:s|es)?|dezernat(?:s|es)?|abteilung|referat(?:s|es)?|kämmerei|(?:bundespolizei|polizei)?inspektion|polizeirevier(?:s)?|revier(?:s)?|kriminalpolizeidirektion|polizeidirektion|dienststelle|einsatz|führungsstab(?:s|es)?|schutzpolizei|kriminalpolizei|polizeiverwaltung)))\b',re.I)
# Only body-text titles linked to a vacancy cue, not ordinary supervisor mentions.
VACANCY=re.compile(r'(?:gesucht\s+wird|wir\s+suchen|zu\s+besetzen\s+ist|stelle\s+(?:als|für)|dienstposten\s+(?:als|für)|position\s+als|funktion\s+als)\s*[:–-]?\s*(?:(?:eine[nr]?|die|den|der|als)\s+)?',re.I)
CONTEXT_OTHER=re.compile(r'\b(?:kontakt|ansprechpartner(?:in)?|auskünfte|rückfragen|vorgesetzt\w*)\b',re.I)
A16_NEGATIVE=re.compile(r'(?:nicht|keine?)\s+(?:nach\s+)?(?:besoldungsgruppe\s+)?A[\s.-]*16\b|A[\s.-]*16\s+(?:ausgeschlossen|nicht\s+möglich)',re.I)

# Literal substring search, case-insensitive, including German transliterations.
POSITION_KEYWORDS = [
    'Polizeidirektor', 'Kriminaldirektor', 'Regierungsdirektor', 'Verwaltungsdirektor',
    'Baudirektor', 'Branddirektor', 'Medizinaldirektor', 'Vermessungsdirektor', 'Direktor',
    'Amtsleiter', 'Amtsleitung', 'Fachbereichsleiter', 'Fachbereichsleitung',
    'Dezernatsleiter', 'Dezernatsleitung', 'Dezernent', 'Abteilungsleiter', 'Abteilungsleitung',
    'Referatsleiter', 'Referatsleitung', 'Bereichsleiter', 'Bereichsleitung',
    'Inspektionsleiter', 'Inspektionsleitung', 'Revierleiter', 'Revierleitung',
    'Direktionsleiter', 'Direktionsleitung', 'Dienststellenleiter', 'Dienststellenleitung',
    'Kämmerer', 'Kämmerin', 'Kämmereileitung', 'Verwaltungsleiter', 'Verwaltungsleitung',
    'Führungsstabsleiter', 'Leiter Einsatz', 'Leiter Führungsstab', 'Leiter Schutzpolizei',
    'Leiter Kriminalpolizei', 'Leiter Polizeiverwaltung', 'Sachgebietsleiter', 'Sachgebietsleitung'
]
def normalize(value):
    value=unicodedata.normalize('NFKC',value).casefold()
    return ' '.join(value.translate(str.maketrans({'ä':'ae','ö':'oe','ü':'ue'})).split())


# The free keyword mode treats separate search words as OR alternatives.
# Keep this separate from normalize()/title_hint() used by normal A16 matching.
_KEYWORD_STOP_WORDS = frozenset({
    'und', 'oder', 'der', 'die', 'das', 'den', 'dem', 'des', 'ein', 'eine',
    'einer', 'eines', 'einem', 'einen', 'fuer', 'bei', 'von', 'zu', 'zur',
    'zum', 'im', 'in', 'am', 'an', 'mit'
})
_KEYWORD_FAMILIES = (
    (frozenset({
        'ausbildung', 'ausbildungen', 'ausbildungsplatz', 'ausbildungsplaetze',
        'ausbilder', 'ausbilderin', 'auszubildende', 'auszubildender',
        'auszubildenden', 'auszubildendern', 'auszubilder', 'auszubilderin',
        'azubi', 'azubis', 'lehrling', 'lehrlinge', 'lehrstelle', 'lehrstellen'
    }), re.compile(r'ausbild|auszubild|azubi|lehrling|lehrstell')),
    (frozenset({
        'leiter', 'leiterin', 'leiterinnen', 'leitung', 'leitungen',
        'leitend', 'leitende', 'leitender', 'leitenden', 'leitendes'
    }), re.compile(r'(?<!beg)(?<!ge)leit(?:er|ung|end)')),
    (frozenset({'polizei', 'polizist', 'polizistin', 'polizisten', 'polizistinnen'}),
     re.compile(r'polizei|polizist')),
    (frozenset({'sachbearbeiter', 'sachbearbeiterin', 'sachbearbeiterinnen', 'sachbearbeitung'}),
     re.compile(r'sachbearbeit')),
)


def _keyword_terms(query):
    raw = re.findall(r'[^\W_]+', unicodedata.normalize('NFKC', query))
    seen = set()
    terms = []
    for word in raw:
        key = normalize(word)
        if len(raw) > 1 and key in _KEYWORD_STOP_WORDS:
            continue
        if key not in seen:
            terms.append((word, key))
            seen.add(key)
    return terms


def _one_typo(a, b):
    # One insertion, deletion, substitution or adjacent transposition.
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        changes = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
        if len(changes) == 1:
            return True
        return (len(changes) == 2 and changes[1] == changes[0] + 1
                and a[changes[0]] == b[changes[1]]
                and a[changes[1]] == b[changes[0]])
    if len(a) > len(b):
        a, b = b, a
    pos = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), len(a))
    return a[pos:] == b[pos + 1:]


def smart_keyword_matches(title, query):
    """Match any search word in a title, with German variants and small typos.

    Long direct substrings recognize job-title compounds. Short/numeric terms
    use whole tokens; fuzzy matching is deliberately limited to longer words.
    """
    tokens = re.findall(r'[^\W_]+', normalize(title))
    matches = []
    for original, term in _keyword_terms(query):
        family = next((pattern for names, pattern in _KEYWORD_FAMILIES if term in names), None)
        best = 0
        for token in tokens:
            if token == term:
                best = 3
                break
            if len(term) >= 4 and not term.isdigit() and term in token:
                # Avoid treating Begleiter/Geleiter as leadership keywords.
                if term in {'leiter', 'leiterin', 'leiterinnen', 'leitung', 'leitungen', 'leitend', 'leitende', 'leitender', 'leitenden', 'leitendes'} and family is not None and not family.search(token):
                    continue
                best = 3
                break
            if family is not None and family.search(token):
                best = max(best, 2)
            elif len(term) >= 6 and len(token) >= 5 and term.isalpha() and token.isalpha() and _one_typo(term, token):
                best = max(best, 1)
        if best:
            matches.append({'term': original, 'quality': {3: 'direct', 2: 'variant', 1: 'typo'}[best]})
    return matches


def keyword_rank(matches):
    # Prefer more distinct matched words, then exact over similar words.
    weights = {'direct': 3, 'variant': 2, 'typo': 1}
    return len(matches), sum(weights.get(m['quality'], 0) for m in matches)


def title_hint(title, text=''):
    normalized=normalize(title)
    for keyword in sorted(POSITION_KEYWORDS,key=len,reverse=True):
        if normalize(keyword) in normalized: return 'Positionskeyword',keyword
    for pattern,label in ((OFFICIAL,'Amtsbezeichnung'),(FUNCTIONS,'Leitungsfunktion')):
        m=pattern.search(title)
        if m: return label,m.group()
    return None

LOC=re.compile(r'\b(?:Lörrach|Loerrach|Weil\s+am\s+Rhein)\b',re.I)
DEADLINE=re.compile(r'(?:Bewerbungsfrist|Bewerbungsschluss|bewerben\s+Sie\s+sich\s+bis|Bewerbung\s+bis)\s*[:\-]?\s*(\d{1,2}\.\s*\d{1,2}\.\s*\d{4})',re.I)
robots={}; last={}
def get(url, _redirects=0, *, json_response=False):
    p=urlsplit(url); host=p.netloc
    if p.scheme!='https': raise ValueError('Nur HTTPS erlaubt')
    if host not in robots:
        rp=RobotFileParser(); ru=f'https://{host}/robots.txt'; rp.set_url(ru)
        r=requests.get(ru,headers={'User-Agent':AGENT},timeout=12,allow_redirects=False)
        # Follow the BW portal's canonical same-origin robots.txt redirect.
        if host=='karriere.baden-wuerttemberg.de' and r.status_code in (301,302,307,308):
            dest=urljoin(ru,r.headers.get('Location',''))
            if urlsplit(dest).scheme!='https' or urlsplit(dest).netloc!=host:
                raise RuntimeError('robots.txt: unzulässige Weiterleitung')
            r=requests.get(dest,headers={'User-Agent':AGENT},timeout=12,allow_redirects=False)
        if r.status_code==404: rp.parse([])
        elif r.status_code==200: rp.parse(r.text.splitlines())
        else: raise RuntimeError(f'robots.txt nicht prüfbar ({r.status_code})')
        robots[host]=rp
    rp=robots[host]
    if not rp.can_fetch(AGENT,url): raise RuntimeError('robots.txt untersagt Abruf')
    delay=max(1.0,rp.crawl_delay(AGENT) or 0,rp.crawl_delay('*') or 0)
    last[host]=time.monotonic()
    with requests.get(url,headers={'User-Agent':AGENT},timeout=20,allow_redirects=False,stream=True) as r:
        if 300<=r.status_code<400:
            dest=urljoin(url,r.headers.get('Location',''))
            if _redirects>=5 or urlsplit(dest).netloc!=host or urlsplit(dest).scheme!='https': raise RuntimeError('Weiterleitung: Quelle manuell prüfen')
            return get(dest,_redirects+1,json_response=json_response)
        r.raise_for_status(); data=bytearray()
        for chunk in r.iter_content(65536):
            data.extend(chunk)
            if len(data)>8_000_000: raise RuntimeError('Datei zu groß')
        if json_response: return json.loads(bytes(data))
        if 'pdf' in r.headers.get('Content-Type','').lower() or urlsplit(url).path.lower().endswith('.pdf'):
            return None,' '.join(page.extract_text() or '' for page in PdfReader(io.BytesIO(data)).pages[:25])
        # Prefer valid UTF-8; otherwise let HTTP/meta charset guide decoding.
        try: html=bytes(data).decode('utf-8-sig'); soup=BeautifulSoup(html,'html.parser')
        except UnicodeDecodeError:
            charset=re.search(r'charset\s*=\s*[\"\']?([\w.-]+)',r.headers.get('Content-Type',''),re.I)
            soup=BeautifulSoup(bytes(data),'html.parser',from_encoding=charset.group(1) if charset else None)
        clean=BeautifulSoup(str(soup),'html.parser')
        for tag in clean.select('script,style,nav,footer,header,noscript'): tag.decompose()
        return soup,clean.get_text(' ',strip=True)
def links(soup,base,src):
    found={}
    for a in soup.select('a[href]'):
        url=urldefrag(urljoin(base,a['href']))[0]; p=urlsplit(url)
        if p.scheme=='https' and p.netloc in src['hosts'] and re.search(src['pattern'],p.path+('?' + p.query if p.query else '')):
            label=a.get_text(' ',strip=True)
            if re.search(r'Datenschutz|DSGVO|Initiativbewerbung',label+' '+p.path,re.I): continue
            if label and (url not in found or len(label)>len(found[url])): found[url]=label
            elif url not in found: found[url]=''
    return found

def classify(title, text, src, url, test_keyword=None, *, a16_title=None):
    text=' '.join(text.split()); title=' '.join(title.split())
    combined=title+' — '+text
    if test_keyword:
        # OR-union: reuse the full A16 classifier without changing its rules,
        # and independently evaluate the smart title keywords.
        keyword_matches = smart_keyword_matches(title, test_keyword)
        a16_result = classify(a16_title if a16_title is not None else title, text, src, url)
        if a16_result:
            a16_result.update(a16_match=True, keyword_matches=keyword_matches)
            if keyword_matches and title != a16_result['title']:
                a16_result['keyword_title'] = title
            return a16_result
        if not keyword_matches: return None
        return dict(title=title,authority=src['name'],source=src['id'],url=url,grade='TEST – kein A16-Nachweis',kind='potential',location=src['name'],deadline=None,summary='Testkeyword: '+test_keyword,location_review=bool(src.get('local')),keyword_matches=keyword_matches,a16_match=False)
    matches=[m for m in A16.finditer(combined) if not A16_NEGATIVE.search(combined[max(0,m.start()-45):m.end()+30])]
    match=matches[0] if matches else None
    if src.get('local') and not LOC.search(combined): return None
    hint=title_hint(title,text)
    # Exclude explicit other grades when A16 is not offered/mentioned.
    if not match and (not hint or GRADE.search(combined)): return None
    if not match and A16_NEGATIVE.search(combined): return None
    deadline=DEADLINE.search(text); deadline=deadline.group(1).replace(' ','') if deadline else None
    if deadline:
        try:
            if datetime.strptime(deadline,'%d.%m.%Y').date()<datetime.now(ZoneInfo('Europe/Berlin')).date(): return None
        except ValueError: deadline=None
    evidence=combined[max(0,match.start()-80):match.end()+100] if match else ''
    conditional=bool(match and re.search(r'\bbis\b|\bA\s*1[345]\b|Voraussetzung|Entwicklung|Beförderung',evidence,re.I))
    locations=list(dict.fromkeys('Lörrach' if x.lower() in ('lörrach','loerrach') else 'Weil am Rhein' for x in LOC.findall(combined)))
    if match:
        grade='A16 (Bedingungen prüfen)' if conditional else 'A16 erwähnt'
        summary=evidence
        kind='potential' if conditional or src.get('local') else 'a16'
    else:
        grade='A16 möglich – nicht angegeben'
        summary=f'{hint[0]}: {hint[1]}. Tatsächliche Stellenbewertung nicht angegeben; Original prüfen.'
        kind='potential'
    return dict(title=title,authority=src['name'],source=src['id'],url=url,grade=grade,kind=kind,location=', '.join(locations) if locations else ('Landkreis Lörrach' if src['id']=='kreis' else src['name'].replace('Stadt ','')),deadline=deadline,summary=summary,location_review=bool(src.get('local')))

def scan_source(src, test_keyword=None):
    if src['id']=='bund': return scan_bund(src,test_keyword)
    if src['id']=='bw': return scan_bw(src,test_keyword)
    soup, text=get(src['url']); candidates=links(soup,src['url'],src); warnings=[]; jobs=[]; checked=0; failed=0; skipped=0; titles=[]
    if not candidates: warnings.append('Keine Anzeigenlinks erkannt; Portalstruktur manuell prüfen')
    expected_count=None
    expected_match=re.search(r'(\d+)\s+(?:offene Stellen|Ausschreibungen im\s+System)',text,re.I)
    if expected_match: expected_count=int(expected_match.group(1))
    if src['id']=='kreis' and expected_count is None:
        counts=[re.search(pattern,text,re.I) for pattern in (r'Praktikum & Bundesfreiwilligendienst\s*\((\d+)\)',r'Aktuelle Stellenangebote\s*\((\d+)\)',r'Ausbildung & Duales Studium\s*\((\d+)\)')]
        if all(counts): expected_count=sum(int(m.group(1)) for m in counts)
    if expected_count is not None and len(candidates)<expected_count: warnings.append(f'Portal meldet {expected_count} Einträge; {len(candidates)} Anzeigenlinks entdeckt (Initiativbewerbungen ggf. ausgeschlossen)')
    print(f'  {len(candidates)} Anzeigenlinks entdeckt',flush=True)
    for url,label in candidates.items():
        try:
            page,body=get(url)
            h=page.find('h1') if page else None
            heading=h.get_text(' ',strip=True) if h else ''
            generic=re.compile(r'^(?:stellenanzeige|stellenausschreibung|stellenangebote|jetzt lesen|details ansehen|bewerbungsportal|karriere)$',re.I)
            title=heading if heading and not generic.fullmatch(heading) else label
            # Reproduce the regular A16 title selection separately so an
            # alternate keyword-rich listing label cannot hide an A16 result.
            a16_title=title
            if label and title_hint(label) and not title_hint(a16_title): a16_title=label
            if test_keyword:
                if label and keyword_rank(smart_keyword_matches(label, test_keyword)) > keyword_rank(smart_keyword_matches(title, test_keyword)): title=label
            else: title=a16_title
            title=title or 'Stellenanzeige (Original prüfen)'
            a16_title=a16_title or 'Stellenanzeige (Original prüfen)'
            if len(body)<150: warnings.append('Anzeige ohne ausreichend lesbaren Text: '+url); failed+=1; continue
            # PDF attachments linked from police vacancy pages can carry the actual grade.
            if page and src['id']=='polizei':
                for a in page.select('a[href]'):
                    purl=urljoin(url,a['href'])
                    if urlsplit(purl).netloc in src['hosts'] and urlsplit(purl).path.lower().endswith('.pdf') and not re.search('datenschutz|dsgvo',purl,re.I):
                        try:
                            _,pdf=get(purl); body+=' '+pdf
                            if len(pdf.strip())<100: warnings.append('PDF ohne extrahierbaren Text')
                        except Exception as e: warnings.append('PDF: '+str(e))
            item=classify(title,body,src,url,test_keyword=test_keyword,a16_title=a16_title if test_keyword else None)
            checked+=1
            if item: jobs.append(item)
            else: skipped+=1
            outcome='TREFFER' if item else 'kein Treffer'
            titles.append(dict(title=title,url=url,outcome=outcome))
            print(f'  [{outcome}] {title}',flush=True)
        except Exception as e:
            failed+=1; warnings.append(f'{url}: {e}'); print(f'  [FEHLER] {url}: {e}',flush=True)
    return jobs,dict(id=src['id'],name=src['name'],url=src['url'],status='partial' if warnings else 'checked',discovered=len(candidates),checked=checked,matched=len(jobs),skipped=skipped,failed=failed,portal_count=expected_count,titles=titles,notes=list(dict.fromkeys(warnings)))
def bund_pagination(page, base, portal):
    """Follow only published Bundespolizei Stellenmarkt pagination links."""
    for a in page.select('a[href]'):
        url=urldefrag(urljoin(base,a['href']))[0]; p=urlsplit(url)
        if p.scheme!='https' or p.netloc not in portal['hosts']: continue
        # Only the real Drupal pager; sorting links multiply requests.
        if p.path.rstrip('/') != '/verstaerkung/stellenmarkt': continue
        pairs=parse_qsl(p.query,keep_blank_values=True)
        if len(pairs)!=1 or pairs[0][0]!='page' or not re.fullmatch(r'[0-9]+',pairs[0][1]): continue
        number=int(pairs[0][1])
        yield portal['url'] + (f'?page={number}' if number else '')

def bund_discover(portal):
    queue=[portal['url']]; visited=set(); found={}; notes=[]; expected=None
    while queue and len(visited)<100:
        url=queue.pop(0)
        if url in visited: continue
        visited.add(url)
        print(f'  [ÜBERSICHT] {url}',flush=True)
        try:
            soup,text=get(url)
            if soup is None: raise RuntimeError('Keine HTML-Übersicht')
            count=re.search(r'(\d+)\s+offene Stellen',text,re.I)
            if count: expected=max(expected or 0,int(count.group(1)))
            for u,label in links(soup,url,portal).items():
                found.setdefault(u,label)
            queue.extend(u for u in bund_pagination(soup,url,portal) if u not in visited and u not in queue)
        except Exception as e:
            msg=f'Übersicht {url}: {e}'; notes.append(msg); print('  [FEHLER] '+msg,flush=True)
    if queue: notes.append('Sicherheitslimit für Übersichtsseiten erreicht')
    if not found: notes.append('Keine Anzeigenlinks entdeckt: '+portal['url'])
    if expected is not None and len(found)<expected: notes.append(f'Portal meldet {expected} Stellen, {len(found)} Links entdeckt: {portal["url"]}')
    if expected is None: notes.append('Gesamtzahl der Anzeigen nicht verifiziert: '+portal['url'])
    print(f'  {len(found)} Anzeigenlinks entdeckt ({portal["url"]})',flush=True)
    return found,notes,expected

def bund_title(page,label):
    """Extract the actual vacancy heading, not the site's navigation."""
    generic=re.compile(r'^(?:main navigation|navigation|hauptnavigation|menü|stellenmarkt(?: der bundespolizei)?|bundespolizei|stellenangebote|stellenanzeige|stellenausschreibung|stellenprofil\.?|jetzt lesen|details(?: ansehen)?|kurzinfo|tätigkeitsprofil|anforderungsprofil|was wir bieten|hinweise|kontakt|online[- ]bewerbung|zurück zum stellenmarkt)$',re.I)
    def usable(value):
        value=' '.join(value.replace('\u00ad','').split())
        return value if value and not generic.fullmatch(value) else ''
    if page:
        # The actual site renders the precise job title in h3.job__head.
        for heading in page.select('.job__head'):
            title=usable(heading.get_text(' ',strip=True))
            if title: return title
        if page.title:
            title=usable(re.sub(r'\s*\|\s*Bundespolizei\s*$', '',page.title.get_text(' ',strip=True),flags=re.I))
            if title: return title
    # Listing rows contain job title + work schedule + location + deadline.
    # Remove metadata when the expected complete row format is present.
    label=re.sub(r'\s+(?:Vollzeit|Teilzeit)(?:\s*/\s*(?:Vollzeit|Teilzeit))?\s+.+?\s+\d{1,2}\.\d{1,2}\.\d{4}\s*$','',label or '',flags=re.I)
    title=usable(label)
    if title: return title
    if page:
        for heading in page.select('main h1,main h2,main h3,[role="main"] h1,[role="main"] h2,[role="main"] h3'):
            if heading.find_parent(['nav','header','footer','aside']): continue
            if any('visually-hidden' in (node.get('class') or []) or node.get('aria-hidden')=='true' for node in [heading,*heading.parents]): continue
            title=usable(heading.get_text(' ',strip=True))
            if title: return title
    return ''

def scan_bund(src,test_keyword=None):
    # The official Bundespolizei Stellenmarkt contains nearly all vacancies
    # observed on the redundant federal publication portal. Scan it directly.
    candidates,notes,expected=bund_discover(src)
    jobs=[]; titles=[]; checked=failed=skipped=0
    for i,(url,label) in enumerate(candidates.items(),1):
        print(f'  [{i}/{len(candidates)}] Abruf: {url}',flush=True)
        started=time.monotonic()
        try:
            page,body=get(url); title=bund_title(page,label)
            if not title or len(body.strip())<150: raise RuntimeError('Anzeige ohne lesbaren Titel oder ausreichenden Text')
            item=classify(title,body,src,url,test_keyword=test_keyword)
            checked+=1
            outcome='TREFFER' if item else 'kein Treffer'
            if item: jobs.append(item)
            else: skipped+=1
            titles.append(dict(title=title,url=url,outcome=outcome))
            print(f'  [{outcome}] {title} ({time.monotonic()-started:.1f} s)',flush=True)
        except Exception as e:
            failed+=1; notes.append(f'{url}: {e}'); print(f'  [FEHLER] {url}: {e}',flush=True)
    print(f'  Bundespolizei: {len(candidates)} Links entdeckt, {checked} geprüft, {len(jobs)} Treffer, {failed} Fehler',flush=True)
    return jobs,dict(id=src['id'],name=src['name'],url=src['url'],status='partial' if notes or not candidates else 'checked',discovered=len(candidates),checked=checked,matched=len(jobs),skipped=skipped,failed=failed,portal_count=expected,duplicates=0,titles=titles,notes=list(dict.fromkeys(notes)))


def bw_classify(row, src, test_keyword=None):
    title, location, department, compensation = (
        ' '.join(str(row.get(key) or '').split())
        for key in ('title','location','department','compensation_short'))
    # This portal uses explicit structured salary AND location, not title hints.
    a16 = bool(A16.search(compensation) and LOC.search(location))
    fields = ' '.join((title,location,department,compensation))
    # Treat spaced/punctuated A16 variants as the same keyword.
    fields = A16.sub('A16',fields)
    query = A16.sub('A16',test_keyword or '')
    matches = smart_keyword_matches(fields,query) if query else []
    if not a16 and not matches: return None
    item = dict(title=title,authority=department or src['name'],source=src['id'],
                url=row['url'],grade='A16 erwähnt' if a16 else 'TEST – kein A16-Nachweis',
                kind='a16' if a16 else 'potential',location=location,
                deadline=row.get('application_deadline') or None,
                summary='Vergütung: '+(compensation or 'Nicht angegeben'),
                location_review=False)
    if test_keyword: item.update(a16_match=a16,keyword_matches=matches)
    return item

def scan_bw(src,test_keyword=None):
    jobs=[]; titles=[]; notes=[]; seen=set(); checked=failed=skipped=duplicates=0
    expected=None; pages=1; page=1; discovered=0
    while page<=pages and page<=500:
        url=src['api']+f'?page={page}'
        try:
            data=get(url,json_response=True)
            meta=data['pagination']; rows=data['listings']
            if not isinstance(rows,list) or int(meta['page'])!=page:
                raise ValueError('Unerwartete API-Seite')
            reported=int(meta['total_pages']); total=int(meta['total_items'])
            if reported<0 or total<0: raise ValueError('Ungültige API-Gesamtzahl')
            if expected is not None and (expected!=total or pages!=max(1,reported)):
                notes.append('API-Gesamtzahl während des Abrufs geändert')
            expected=total; pages=max(1,reported)
        except Exception as e:
            if page==1: raise
            notes.append(f'API-Seite {page}: {e}')
            page+=1; continue
        for row in rows:
            try:
                link=row['url']; key=row.get('id') or link
                if key in seen:
                    duplicates+=1; continue
                seen.add(key); discovered+=1
                parsed=urlsplit(link)
                if parsed.scheme!='https' or parsed.netloc not in src['hosts'] or not row.get('title'):
                    raise ValueError('Ungültiger Anzeigentitel oder Link')
                item=bw_classify(row,src,test_keyword)
                checked+=1
                if item: jobs.append(item)
                else: skipped+=1
                titles.append(dict(title=row['title'],url=link,outcome='TREFFER' if item else 'kein Treffer'))
            except Exception as e:
                failed+=1; notes.append(f'API-Anzeige: {e}')
        page+=1
    if page<=pages: notes.append('Sicherheitslimit für API-Seiten erreicht')
    if expected is not None and discovered!=expected:
        notes.append(f'Portal meldet {expected} Stellen; {discovered} eindeutige Anzeigen entdeckt')
    return jobs,dict(id=src['id'],name=src['name'],url=src['url'],
        status='partial' if notes else 'checked',discovered=discovered,checked=checked,
        matched=len(jobs),skipped=skipped,failed=failed,duplicates=duplicates,
        portal_count=expected,titles=titles,notes=list(dict.fromkeys(notes)))

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--test-keyword',help='Stichwortsuche im Titel (ODER, ähnliche Wortformen) einschließlich regulärer A16-Treffer'); parser.add_argument('--source', choices=[s['id'] for s in SOURCES], help='Nur ausgewählte Quelle prüfen'); args=parser.parse_args()
    if hasattr(sys.stdout,'reconfigure'): sys.stdout.reconfigure(encoding='utf-8',errors='replace')
    jobs=[]; statuses=[]
    for s in SOURCES:
        if args.source and s['id']!=args.source: continue
        print(s['name'],flush=True)
        try:
            j,status=scan_source(s,args.test_keyword); jobs+=j; statuses.append(status)
        except Exception as e: statuses.append(dict(id=s['id'],name=s['name'],url=s['url'],status='error',discovered=0,checked=0,matched=0,skipped=0,failed=0,notes=[str(e)]))
        print(s['name'],statuses[-1]['status'],flush=True)
    if args.test_keyword:
        jobs.sort(key=lambda job: (-keyword_rank(job['keyword_matches'])[0], -keyword_rank(job['keyword_matches'])[1], normalize(job['title'])))
    payload=dict(test_keyword=args.test_keyword,source_filter=args.source,scanned_at=datetime.now(ZoneInfo('Europe/Berlin')).isoformat(),jobs=jobs,sources=statuses)
    tmp=OUT.with_suffix('.tmp'); tmp.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(OUT)
    return 0 if all(s['status']=='checked' for s in statuses) else 1
if __name__=='__main__': sys.exit(main())
