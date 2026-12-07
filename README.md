# A16 Stellenmonitor

Persönlicher Stellenmonitor für Landkreis Lörrach, Stadt Lörrach, Stadt Weil am Rhein, Landespolizei und Bundespolizei an den Standorten Lörrach und Weil am Rhein.

## Installation und Start unter Windows (Python 3.11+)

Im Projektordner eine PowerShell öffnen. Nur bei einer neuen Installation:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Bei einer bestehenden Umgebung genügt die Aktivierung; die Abhängigkeiten haben sich nicht geändert.

```powershell
python -m pip check
python -m unittest -v test_scan.py
python server.py
```

Im Browser http://127.0.0.1:8000 öffnen. Nur einen Server an Port 8000 starten, nicht zusätzlich `python -m http.server`.

- **A16 Stellenangebote:** reguläre Suche nach A16 und Amts-/Leitungsbezeichnungen, mit den bestehenden Orts-, Besoldungs- und Fristregeln.
- **Stichwortsuche:** einzelne Suchwörter (ODER), verwandte Wortformen und kleine Tippfehler; zusätzliche reguläre A16-Treffer. Stichworttreffer ohne A16-Nachweis sind keine bestätigten A16-Stellen.
- **Aktualisieren/Suchen:** startet einen neuen Suchlauf. Die beiden Suchen speichern ihre Ergebnisse getrennt.
- `public/results.json` und `public/results-keyword.json` werden durch den Scanner erzeugt und bleiben lokal. Vor dem ersten Suchlauf werden keine Treffer behauptet.

## GitHub

GitHub ist hier das Repository für den Quellcode, nicht der laufende Python-Server. GitHub Pages kann statische Dateien bereitstellen, aber nicht die Python-Suche ausführen.

Vorgesehene Dateien: `scan.py`, `server.py`, `requirements.txt`, `test_scan.py`, `README.md`, `.gitignore`, `public/index.html` und die vier Web-App-Dateien im Verzeichnis `public`.

Virtuelle Umgebungen, Backups, Zugangsdaten und generierte Suchergebnisse nicht einchecken.

## Persönlicher Zugriff auf dem iPhone über Tailscale Serve

Der Server lauscht ausschließlich auf `127.0.0.1:8000`. Für den privaten HTTPS-Zugriff kann Tailscale Serve verwendet werden: https://tailscale.com/docs/features/tailscale-serve

1. Auf dem eigenen Windows-PC und iPhone Tailscale installieren und mit dem eigenen, zugelassenen Tailscale-Netzwerk verbinden. Bei verwalteten Geräten zuerst die Freigabe des Administrators beachten.
2. In einer zweiten PowerShell auf dem PC `tailscale serve --bg http://127.0.0.1:8000` ausführen und die angebotene HTTPS-Adresse notieren. Falls erforderlich, HTTPS in Tailscale aktivieren. **Serve verwenden, nicht Funnel.** Den Zugriff im Tailscale-Netzwerk auf die berechtigten Geräte/Benutzer beschränken.
3. Den bisherigen Python-Server mit Ctrl+C beenden. In der aktiven Python-Umgebung der Projekt-PowerShell die eigene Adresse als erlaubten Ursprung setzen (Beispieladresse ersetzen):

```powershell
$env:A16_PUBLIC_ORIGIN = "https://mein-pc.mein-netz.ts.net"
python server.py
```

4. Auf dem iPhone Tailscale verbinden. Die eigene HTTPS-Adresse in Safari öffnen; beide Suchen testen.
5. Safari: Teilen → Zum Home-Bildschirm → Als Web-App öffnen → Hinzufügen (Bezeichnung kann je nach iOS-Version abweichen).

Der PC, die Python-Anwendung und die Internetverbindung müssen verfügbar bleiben. Ein Home-Bildschirm-Symbol ersetzt den Python-Server nicht. Für Zugriff bei ausgeschaltetem PC ist ein dauerhaft laufender Host erforderlich. Lang laufende Suchvorgänge zunächst mit geöffneter App testen.

## Sicherheit und Grenzen

- Der mitgelieferte Server dient dem privaten Entwicklungs-/Eigenbetrieb hinter einem zugriffsbeschränkten HTTPS-Proxy. Python `http.server` ist nicht für öffentlichen Produktionsbetrieb gedacht. Port 8000 nicht im Router oder Internet freigeben.
- Nur die genaue konfigurierte HTTPS-Adresse ist zusätzlich zu localhost für Suchanfragen erlaubt. Tailscale-Zugriffskontrolle ist erforderlich; die Host-/Origin-Prüfungen sind kein Ersatz für Authentifizierung.
- Der Scanner sucht nur öffentlich erreichbare Anzeigen. Interne oder nicht erfasste Ausschreibungen bleiben unberücksichtigt. Treffer sowie Dienstort, Bewertung und Bewerbungsfrist immer in der Originalanzeige überprüfen.
- Eine erfolgreiche lokale Testausführung ist keine Garantie für die Verfügbarkeit oder Vollständigkeit aller Stellenportale. Nutzungsbedingungen und Abrufregeln der Portale beachten.
