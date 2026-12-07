import unittest
from scan import classify, SOURCES,links,normalize,scan_source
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
  s=SOURCES[-1]; self.assertIsNone(classify('Leitung','A16 Berlin',s,'x')); self.assertEqual(classify('Leitung','A16 Weil am Rhein',s,'x')['kind'],'potential')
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
if __name__=='__main__':unittest.main()
