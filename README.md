# production_sim

3D-Simulator für eine Produktionszelle. Er läuft im Browser und wird von einer Beckhoff-Steuerung (TwinCAT 3) bewegt.

![Demo-Zelle: Ein Roboter baut kleine Geräte zusammen](docs/bilder/demo.png)

**Rolle der Beckhoff:**
- Die NC liefert die Achspositionen: eine NC-Achse je simulierter Achse, direkt über ADS.
- Die SPS steuert den Ablauf. Sie liest die Lage aller Objekte und hängt Teile mit einem Bit aneinander.

**Rolle des Simulators:** Er zeigt die Zelle und rechnet mit, was die Steuerung nicht wissen kann: wo jedes Teil ist, was Sensoren sehen, was sich berührt und ob ein Teil richtig sitzt. Er bildet keine Robotersteuerung nach.

**Roboter und Kinematiken:** alle 24 Typen der TwinCAT 3 Kinematic Transformation (TF5111 bis TF5113) als Vorlage mit denselben Maßen wie in TwinCAT: 6-Achs-Roboter, SCARA, Delta, Tripod, Hexapod, Seilroboter, 5-Achs-Portale und andere. Dazu Linearachsen, Rundtische und Greifer.

**Virtuelle Kameras:** beliebig viele, fest oder am Roboter, mit einstellbarer Optik. Jede liefert ihr Livebild über HTTP und RTSP an ein Bildverarbeitungsprogramm.

## Aufbau

| Ordner / Datei | Inhalt |
|---|---|
| [`docs/00_getting_started.md`](docs/00_getting_started.md) | **Einstieg:** Überblick, Lesereihenfolge, Demo, die erste eigene Zelle, Stolpersteine, Begriffe |
| [`docs/01_konzept.md`](docs/01_konzept.md) | Konzept: Datenfluss, Entscheidungen und ihre Gründe, Grenzen |
| [`docs/02_bedienung.md`](docs/02_bedienung.md) | Bedienung: importieren, anordnen, Achsen, Magazine, Sensoren, Montageprüfung, Taktzeit, Tastenkürzel |
| [`docs/03_ads.md`](docs/03_ads.md) | Verbindung zu TwinCAT: Route, Einstellungen, NC-Achsen verknüpfen, Fehlersuche |
| [`docs/04_sps.md`](docs/04_sps.md) | SPS-Programm: `GVL_Sim`, `AttachedTo`, Bausteine, Beispiele |
| [`docs/05_inbetriebnahme.md`](docs/05_inbetriebnahme.md) | **Inbetriebnahme:** in Stufen von der Demo bis zur eigenen Zelle mit TwinCAT, mit Prüfungen und offenen Punkten |
| [`docs/06_programmaufbau.md`](docs/06_programmaufbau.md) | **Programmaufbau:** Module, Threads, Datenwege, Schnittstellen, eigene Kinematik ergänzen |
| [`docs/07_kinematiken.md`](docs/07_kinematiken.md) | Alle Robotertypen: Achsen, Nullstellung, Ursprung, Annahmen, Startwerte |
| [`docs/08_kameras.md`](docs/08_kameras.md) | Kameras: einfügen, Optik einstellen, Bild abholen, Beispiel vom Bild zum Greifpunkt |
| [`docs/09_arbeitsprozess.md`](docs/09_arbeitsprozess.md) | Wie das Programm entstanden ist: Vorgehen, Fragen, Irrwege. Auch als [PDF](docs/09_arbeitsprozess.pdf) |
| [`docs/10_beispiel_links_rechts.md`](docs/10_beispiel_links_rechts.md) | **Beispielprojekt:** ein Roboter setzt sechs Teile um, zwei Kameras sehen zu. Mit SPS-Programm, geeignet als erster Versuch mit TwinCAT |
| [`examples/`](examples/) | Beispiele für die Bildverarbeitung in Python mit OpenCV |
| [`plc/`](plc/) | SPS-Programme: `Sim/` für jedes Projekt, `LinksRechts/` und `Demo/` für die beiden Beispiele, `Robot/` für beide |
| `Production_Sim-Demo/` | **TwinCAT-Projekt** zu „Links nach rechts“: SPS, sechs NC-Achsen und eine HMI-Seite, siehe [`docs/10_beispiel_links_rechts.md`](docs/10_beispiel_links_rechts.md) §3 |
| [`backend/`](backend/) | Simulation, ADS und Webserver (Python) |
| [`frontend/`](frontend/) | Oberfläche im Browser (TypeScript, React, three.js) |
| `projects/` | Deine Zellen, jede Änderung ist sofort gespeichert. Entsteht beim ersten Start, **nicht** im Repository. Zum Sichern oder Weitergeben gibt es eine Datei je Zelle: [`docs/02_bedienung.md`](docs/02_bedienung.md) §3 |

## Schnellstart

Nötig sind [uv](https://docs.astral.sh/uv/) und [Node.js](https://nodejs.org) ab Version 22.12.

```
./start.sh --demo             # Demo-Zelle, ohne TwinCAT
./start.sh --demo umsetzen    # Beispiel „Links nach rechts“ mit zwei Kameras, ohne TwinCAT
./start.sh                    # zuletzt geändertes Projekt
```

Der Browser öffnet sich von selbst mit http://localhost:8000. Beim ersten Mal lädt das Skript die Pakete und baut die Oberfläche, danach startet es sofort.

Tests:

```
cd backend && uv run pytest
cd frontend && npm test
```

## Stand

| Teil | Stand |
|---|---|
| Simulator und Oberfläche | Fertig, in Firefox und Chromium durchgespielt. Tests grün: 453 im Backend, 55 in der Oberfläche |
| Kameras | Mit OpenCV, GStreamer und VLC ausprobiert, die Abbildung mit einer Kalibrierung in OpenCV gegengeprüft. **HALCON und TwinCAT Vision noch nicht getestet** |
| Kinematiken | Alle 24 Typen nach dem Beckhoff-Handbuch gebaut und mit getrennt aufgestellten Gleichungen geprüft. **Mit der echten Transformation noch nicht verglichen**, wo das Handbuch etwas offen lässt, steht eine Annahme in [`docs/07_kinematiken.md`](docs/07_kinematiken.md) §4 |
| ADS | Gegen eine nachgebildete Steuerung getestet, die auf Protokollebene antwortet. **Mit echtem TwinCAT noch nicht getestet** |
| SPS-Bausteine und Beispielprogramme | Mit einem eigenen kleinen ST-Interpreter gegen die Simulation getestet. **In TwinCAT noch nicht übersetzt** |
| TwinCAT-Projekt und HMI-Seite | Aufbau mit echten Projektdateien und mit den Beschreibungen der HMI-Pakete verglichen. **In XAE noch nicht geöffnet** |

> ⚠ Der Simulator ist ein Werkzeug zum Entwickeln. Seine Kollisionsprüfung ersetzt keine Sicherheitsfunktion und keine Prüfung an der echten Anlage.
