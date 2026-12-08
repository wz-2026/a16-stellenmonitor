import unittest
from scan import bw_classify, classify, SOURCES,links,normalize,scan_source,bund_title,bund_pagination,BUND_DIRECT
from unittest.mock import patch
from bs4 import BeautifulSoup
class Tests(unittest.TestCase):
 def test_grades(self):
  s=SOURCES[0]; u='https://example.org'
  for g in ['A16','A 16','A15/A16','A 15 – A 16','bis A16']:
   self.assertIsNotNone(classify('Leitung','Besoldung '+g,s,u))
  for g in ['A15','E15','A160']:
   self.assertIsNone(classify('Sachbearbeitung',g,s,u))
 def test_location(self):
  s=BUND_DIRECT; self.assertIsNone(classify('Leitung','A16 Berlin',s,'x')); self.assertEqual(classify('Leitung','A16 Weil am Rhein',s,'x')['kind'],'potential')
 def test_expired(self):
  self.assertIsNone(classify('Leitung','A16 Bewerbungsfrist: 01.01.2000',SOURCES[0],'x'))
 def test_links(self):
  s=SOURCES[0]; h=BeautifulSoup('<a href="/_/jobad?prj=1">Job</a><a href="https://evil.test/_/jobad?prj=1">Bad</a>','html.parser'); self.assertEqual(len(links(h,s['url'],s)),1)
 def test_official_titles(self):
  for title in ['Leitender Regierungsdirektor','Leitende Polizeidirektorin','Leitender Kriminaldirektor','Leitender Baudirektor','Ltd. PD','Leitende Verwaltungsdirektorin','Leitender Medizinaldirektor']:
   with self.subTest(title=title):
    result=classify(title,'Eine Stelle ist zu besetzen.',SOURCES[0],'x')
    self.assertEqual(result['kind'],'potential')
    self.assertTrue(any(x in result['summary'] for x in ('Amtsbezeichnung','Positionskeyword')))
 def test_functions(self):
  for title in ['Amtsleitung','Fachbereichsleiterin','Dezernatsleitung','Kämmereileitung','Stadtkämmererin','Bauamtsleitung','Leitung der Bundespolizeiinspektion','Leiter eines Polizeireviers','Leiter Führungsstab','Leiterin der Schutzpolizei','Inspektionsleitung']:
   with self.subTest(title=title): self.assertEqual(classify(title,'Ausschreibung einer Stelle',SOURCES[0],'x')['kind'],'potential')
 def test_other_grades(self):
  for g in ['A15','E15','EG 15','B2','B 3']:
   with self.subTest(grade=g): self.assertIsNone(classify('Amtsleitung','Besoldung '+g,SOURCES[0],'x'))
  for title in ['Bürgermeister','Polizeipräsident']:
   with self.subTest(title=title): self.assertIsNone(classify(title,'Stelle zu besetzen',SOURCES[0],'x'))
 def test_broad_titles(self):
  for title in ['Polizeidirektor','Polizeidirektorin','Leitender Polizeidirektor','Leitende Polizeidirektorin','Kriminaldirektor','Kriminaldirektorin','Regierungsdirektor','Regierungsdirektorin','Verwaltungsdirektor','Verwaltungsdirektorin','Baudirektor','Baudirektorin','Direktor','Direktorin','Amtsleiter','Amtsleiterin','Fachbereichsleiter','Fachbereichsleiterin','Dezernatsleiter','Dezernatsleiterin','Inspektionsleiter','Inspektionsleiterin','Revierleiter','Revierleiterin','Polizeidirektor (m/w/d)','Polizeidirektor*in']:
   with self.subTest(title=title):
    result=classify(title,'Stelle zu besetzen',SOURCES[0],'x')
    self.assertEqual(result['kind'],'potential')
 def test_broad_title_grade_override(self):
  for title in ['Polizeidirektor','Leitender Polizeidirektor','Direktorin','Revierleiter']:
   with self.subTest(title=title):
    for grade in ['A15','E15','B2','B3']:
     self.assertIsNone(classify(title,'Besoldung '+grade,SOURCES[0],'x'))
    self.assertEqual(classify(title,'Besoldungsgruppe A16',SOURCES[0],'x')['kind'],'a16')
    self.assertEqual(classify(title,'Besoldung A15/A16',SOURCES[0],'x')['kind'],'potential')
 def test_broad_title_body_context(self):
  self.assertIsNone(classify('Stellenausschreibung','Wir suchen einen Polizeidirektor.',SOURCES[0],'x'))
  self.assertIsNone(classify('Sachbearbeitung','Kontakt: Polizeidirektor Müller',SOURCES[0],'x'))
 def test_vacancy_context(self):
  self.assertIsNone(classify('Stellenausschreibung','Wir suchen eine Leitende Regierungsdirektorin.',SOURCES[0],'x'))
  self.assertIsNone(classify('Sachbearbeitung','Kontakt: Leitender Regierungsdirektor Müller',SOURCES[0],'x'))
 def test_grade_context(self):
  self.assertEqual(classify('Amtsleitung','Bewertung A 15 / A 16',SOURCES[0],'x')['kind'],'potential')
  self.assertEqual(classify('A16 – Amtsleitung','Stelle frei',SOURCES[0],'x')['kind'],'a16')
  self.assertIsNone(classify('Amtsleitung','Keine A16',SOURCES[0],'x'))
 def test_substring_unicode(self):
  for title in ['Stellvertretende Kämmereileitung (m/w/d)', 'STELLVERTRETENDE KAEMMEREILEITUNG', 'Stadtverwaltungsdirektorin (m/w/d)', 'Fachbereichsleiterin für Bürgerdienste', 'Verwaltungsleiter Kulturamt']:
   with self.subTest(title=title): self.assertIsNotNone(classify(title,'Stelle zu besetzen',SOURCES[0],'x'))
  self.assertEqual(normalize('Ä Ö Ü Straße'),normalize('Ae Oe Ue Strasse'))
 def test_positive_test_mode(self):
  t='Bundesfreiwilligendienst Kreisjugendreferat Lörrach (m/w/d)'
  j=classify(t,'A15',SOURCES[0],'x',test_keyword='bundesfreiwilligendienst')
  self.assertEqual(j['title'],t); self.assertTrue(j['grade'].startswith('TEST'))
  self.assertIsNone(classify('Sachbearbeitung','Bundesfreiwilligendienst',SOURCES[0],'x',test_keyword='Bundesfreiwilligendienst'))
  self.assertIsNone(classify(t,'Keine Besoldung',SOURCES[0],'x'))
 def test_discovery_and_count(self):
  src=SOURCES[1]; listing=BeautifulSoup('<h1>2 offene Stellen</h1><a href="/4207-bfd/de/job.html">Bundesfreiwilligendienst Feuerwehr Lörrach</a><a href="/5000-stelle/de/job.html">Sachbearbeitung</a>','html.parser')
  body='Eine öffentliche Stellenausschreibung. '*8
  with patch('scan.get',side_effect=[(listing,'2 offene Stellen'),(BeautifulSoup('<h1>Stellenausschreibung</h1>','html.parser'),body),RuntimeError('Nicht erreichbar')]):
   jobs,status=scan_source(src,'Bundesfreiwilligendienst')
  self.assertEqual((status['discovered'],status['checked'],status['matched'],status['failed']),(2,1,1,1))
  self.assertEqual(status['status'],'partial')
 def test_bund_title_uses_job_heading(self):
  page=BeautifulSoup('<title>Ausbildung Koch/Köchin (m/w/d) | Bundespolizei</title><nav><h2 class="visually-hidden">Main navigation</h2></nav><main id="main-content"><h2>Stellenmarkt der Bundespolizei</h2><div class="job"><h3 class="job__head">Ausbildung Koch/Köchin (m/w/d)</h3><h4>Kurzinfo</h4></div><h3>Online-Bewerbung</h3></main>','html.parser')
  self.assertEqual(bund_title(page,'Ausbildung Koch/Köchin (m/w/d) Vollzeit Deggendorf 29.01.2027'),'Ausbildung Koch/Köchin (m/w/d)')
 def test_bund_title_fallbacks(self):
  page=BeautifulSoup('<nav><h2>Main navigation</h2></nav><title>Amtsleiterin | Bundespolizei</title>','html.parser')
  self.assertEqual(bund_title(page,'Details ansehen'),'Amtsleiterin')
  empty=BeautifulSoup('<nav><h2>Main navigation</h2></nav><main><h2>Stellenmarkt der Bundespolizei</h2><h3>Online-Bewerbung</h3></main>','html.parser')
  self.assertEqual(bund_title(empty,'Jetzt lesen'),'')
  self.assertEqual(bund_title(empty,'Fachbereichsleiterin Vollzeit / Teilzeit Lörrach 30.12.2026'),'Fachbereichsleiterin')
 def test_bund_pagination_direct_only(self):
  p=BeautifulSoup('<a href="?page=0">1</a><a href="?page=1">2</a><a href="?page=2">3</a><a href="?page=1&sort_by=title">Sort</a><a href="/stellenmarkt?page=1">Broken</a><a href="https://karriere.bund.de/die-bundesverwaltung/behoerden-und-organisationen/bundespolizei/72?page=1">Other portal</a>','html.parser')
  base=BUND_DIRECT['url']
  self.assertEqual(list(bund_pagination(p,base,BUND_DIRECT)),[base,base+'?page=1',base+'?page=2'])
 def test_bund_direct_only_combined_and_default(self):
  src=BUND_DIRECT; base=src['url']; job1='https://www.komm-zur-bundespolizei.de/verstaerkung/job/aa11'; job2='https://www.komm-zur-bundespolizei.de/verstaerkung/job/bb22'
  self.assertIs(src,BUND_DIRECT)
  self.assertEqual(src['hosts'],['www.komm-zur-bundespolizei.de'])
  self.assertEqual(base,'https://www.komm-zur-bundespolizei.de/verstaerkung/stellenmarkt')
  listing=BeautifulSoup(f'<a href="{job1}">Sachbearbeitung Vollzeit Lörrach 31.12.2027</a><a href="{job2}">Auszubildende Vollzeit München 31.12.2027</a><a href="https://karriere.bund.de/arbeiten-bei-uns/stellenangebote/unrelated/12345">Other portal</a>','html.parser')
  body='Eine öffentliche Stellenausschreibung. '*8
  def detail(title): return BeautifulSoup(f'<nav><h2>Main navigation</h2></nav><main><h2>Stellenmarkt der Bundespolizei</h2><h3 class="job__head">{title}</h3></main>','html.parser')
  def fixture(url):
   if url==base:return listing,'2 offene Stellen'
   if url==job1:return detail('Sachbearbeitung'),body+' Besoldung A16, Dienstort Lörrach'
   if url==job2:return detail('Auszubildende'),body+' A15 München'
   raise AssertionError('Unexpected request: '+url)
  with patch('scan.get',side_effect=fixture) as fetch:
   jobs,status=scan_source(src,'ausbildung')
  self.assertEqual([x.args[0] for x in fetch.call_args_list],[base,job1,job2])
  self.assertEqual({j['title'] for j in jobs},{'Sachbearbeitung','Auszubildende'})
  self.assertEqual((status['discovered'],status['checked'],status['matched'],status['skipped'],status['failed'],status['duplicates']),(2,2,2,0,0,0))
  self.assertEqual(status['url'],base)
  self.assertEqual(status['status'],'checked')
  with patch('scan.get',side_effect=fixture):
   jobs,status=scan_source(src)
  self.assertEqual([j['title'] for j in jobs],['Sachbearbeitung'])
  self.assertEqual((status['checked'],status['matched'],status['skipped']),(2,1,1))
 def test_bund_direct_failure_counts(self):
  src=BUND_DIRECT; job='https://www.komm-zur-bundespolizei.de/verstaerkung/job/aa11'
  listing=BeautifulSoup(f'<a href="{job}">Stelle</a>','html.parser')
  with patch('scan.get',side_effect=[(listing,'1 offene Stellen'),RuntimeError('Nicht erreichbar')]):
   jobs,status=scan_source(src)
  self.assertEqual((status['discovered'],status['checked'],status['matched'],status['failed']),(1,0,0,1))
  self.assertEqual(status['status'],'partial')

 def test_bw_structured_matching(self):
  src=next(s for s in SOURCES if s['id']=='bw')
  row=dict(id=1,title='Sachbearbeitung',location='Lörrach',department='Polizei',compensation_short='A.16',url=src['url']+'/test',application_deadline='31. Dezember 2027')
  for grade in ['A16','a 16','A.16','a-16']:
   self.assertIsNotNone(bw_classify(dict(row,compensation_short=grade),src))
  self.assertIsNone(bw_classify(dict(row,location='Stuttgart'),src))
  self.assertIsNone(bw_classify(dict(row,title='Amtsleitung',compensation_short='A15'),src))
  self.assertIsNone(bw_classify(dict(row,compensation_short='A160'),src))
  self.assertTrue(bw_classify(row,src,'unrelated')['a16_match'])
  result=bw_classify(dict(row,location='Stuttgart'),src,'Leiter und Polizei')
  self.assertFalse(result['a16_match'])
  self.assertEqual([m['term'] for m in result['keyword_matches']],['Polizei'])
  self.assertIsNotNone(bw_classify(dict(row,location='Stuttgart'),src,'A16'))
  self.assertIsNotNone(bw_classify(dict(row,title='Auszubildende',location='Stuttgart'),src,'Ausbildung'))
 def test_bw_all_pages_and_dedup(self):
  src=next(s for s in SOURCES if s['id']=='bw')
  row=dict(id=1,title='Sachbearbeitung',location='Weil am Rhein',department='Polizei',compensation_short='A16',url=src['url']+'/one')
  other=dict(row,id=2,location='Stuttgart',url=src['url']+'/two')
  def response(page,rows):
   return dict(pagination=dict(page=page,total_pages=2,total_items=2),listings=rows)
  with patch('scan.get',side_effect=[response(1,[row]),response(2,[row,other])]) as fetch:
   jobs,status=scan_source(src)
  self.assertEqual([c.args[0] for c in fetch.call_args_list],[src['api']+'?page=1',src['api']+'?page=2'])
  self.assertEqual((status['discovered'],status['checked'],status['matched'],status['duplicates']),(2,2,1,1))
  self.assertEqual(status['status'],'checked')
  with patch('scan.get',side_effect=[response(1,[row]),RuntimeError('Timeout')]):
   jobs,status=scan_source(src)
  self.assertEqual(status['status'],'partial')
if __name__=='__main__':unittest.main()
