# A16 Stellenmonitor

Persönlicher Stellenmonitor für Landkreis, Städte und Polizei in Lörrach und Weil am Rhein.

## Lokal starten

In PowerShell im Projektordner (virtuelle Umgebung aktiv):

```powershell
python -m pip install -r requirements.txt
python -m unittest -v test_scan.py
python server.py
```

http://127.0.0.1:8000 öffnen. Lokal bleibt der bisherige Server unverändert.

## Kostenlos online mit Render

1. Projekt einschließlich `cloud_app.py`, `render.yaml`, `requirements.txt` und `public/` in die GitHub-Repository pushen.
2. Mit GitHub bei https://dashboard.render.com anmelden und einen Blueprint aus der Repository erstellen (https://dashboard.render.com/blueprint/new?repo=https://github.com/wz-2026/a16-stellenmonitor).
3. Bei `A16_APP_PASSWORD` ein eigenes starkes App-Passwort (mindestens 12 Zeichen) eingeben. Render erzeugt den geheimen Sitzungsschlüssel automatisch. Das Passwort nicht in GitHub speichern.
4. Prüfen, dass ausschließlich der kostenlose Webdienst (Free) eingerichtet wird. Auf Apply klicken. Warten, bis der Dienst live ist.
5. Die von Render angezeigte HTTPS-Adresse öffnen, mit dem App-Passwort anmelden und Aktualisieren/Suchen testen.

Auf dem iPhone dieselbe Adresse in Safari öffnen, anmelden, Teilen → Zum Home-Bildschirm → Als Web-App öffnen → Hinzufügen.

Render Free läuft bei Bedarf auch dann, wenn der eigene PC ausgeschaltet ist. Nach etwa 15 Minuten Inaktivität schläft der Dienst ein; beim nächsten Aufruf startet er automatisch. Die erste Verbindung kann etwa eine Minute dauern. Suchergebnisse werden getrennt gespeichert, können aber beim Neustart oder Einschlafen verloren gehen. Falls ein Suchlauf läuft, die App offen lassen. Regelmäßige Aufrufe zum künstlichen Wachhalten sind nicht vorgesehen.

## Suche und Grenzen

- A16 Stellenangebote: die bisherigen A16-, Orts- und Fristregeln.
- Stichwortsuche: einzelne Suchwörter, ähnliche Wortformen und zusätzlich reguläre A16-Treffer; keine doppelte Anzeige.
- Aktualisieren und Suchen starten einen neuen Netzabruf; der Server liefert Fortschritt über kurze Anfragen.
- Nur ein Suchlauf gleichzeitig. Die Python-Suche bleibt unverändert. Tatsächliche Ausschreibung, Dienstort, Besoldung und Frist im Original prüfen.
- Privater Hobbybetrieb: das App-Passwort schützt Zugriff und Suchanfragen. Keine Zugangsdaten, virtuelle Umgebung, Backups oder generierten Suchergebnisse ins Repository einchecken.
