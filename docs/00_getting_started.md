# Getting Started

Dieses Dokument ist der Einstieg. Danach hast du die Demo gesehen, eine eigene kleine Zelle aufgebaut und weißt, wo es zu TwinCAT weitergeht.

Vorausgesetzt werden Grundkenntnisse in TwinCAT 3 (NC-Achsen, SPS-Projekt, ADS-Routen). Python- oder Webkenntnisse sind nicht nötig.

![Die Demo-Zelle im Live-Betrieb](bilder/demo.png)

## 1. Worum es geht

- Du baust im Browser eine Zelle auf: Tische, Vorrichtungen und Teile aus STEP- oder STL-Dateien, dazu Roboter, Linearachsen, Rundtische und Greifer aus Vorlagen.
- Für Roboter gibt es alle 24 Typen der TwinCAT Kinematic Transformation: 6-Achs-Roboter, SCARA, Delta, Tripod, Stewart-Plattform und viele mehr.
- Jedes Objekt hat ein eigenes Koordinatensystem und eine Nummer. Es hängt an einem anderen Objekt oder an der Welt.
- Jede simulierte Achse folgt einer **NC-Achse**. Der Simulator liest deren Position über ADS, dafür ist kein SPS-Code nötig.
- Die **SPS** sieht jedes Objekt als `GVL_Sim.aObj[Nummer]`: Lage, Sensorzustand, Kollision. Mit `bAttach` und `AttachedTo` hängt sie ein Objekt an ein beliebiges anderes.
- **Virtuelle Kameras** liefern ihr Livebild an ein Bildverarbeitungsprogramm.

## 2. Lesereihenfolge

| # | Dokument | Was du mitnimmst | Wann |
|---|---|---|---|
| 1 | dieses Dokument | Überblick, erste Schritte | Pflicht |
| 2 | [`05_inbetriebnahme.md`](05_inbetriebnahme.md) | in acht Stufen von der Demo zur eigenen Zelle mit TwinCAT | Pflicht, sobald TwinCAT dazukommt |
| 3 | [`10_beispiel_links_rechts.md`](10_beispiel_links_rechts.md) | ein kleiner, vollständiger Ablauf mit SPS-Programm und zwei Kameras | als erster Versuch mit TwinCAT |
| 4 | [`02_bedienung.md`](02_bedienung.md) | alle Funktionen der Oberfläche | beim Aufbau der ersten Zelle |
| 5 | [`04_sps.md`](04_sps.md) | Teile anhängen, Sensoren und Magazine in der SPS | Pflicht für SPS-Programmierer |
| 6 | [`07_kinematiken.md`](07_kinematiken.md) | Achsen, Nullstellung und Ursprung jedes Robotertyps | wenn eine Transformation verwendet wird |
| 7 | [`08_kameras.md`](08_kameras.md) | Kameras einstellen, Bild abholen, Greifpunkt berechnen | wenn Bildverarbeitung getestet wird |
| 8 | [`03_ads.md`](03_ads.md) | Route, NC-Achsen verknüpfen, Fehlersuche | zum Nachschlagen |
| 9 | [`01_konzept.md`](01_konzept.md) | Datenfluss, Entscheidungen, Grenzen | Hintergrund |
| 10 | [`06_programmaufbau.md`](06_programmaufbau.md) | wie der Code aufgebaut ist und wo man etwas ändert | nur für Änderungen am Simulator |
| 11 | [`09_arbeitsprozess.md`](09_arbeitsprozess.md) | wie das Programm entstanden ist | wenn dich der Weg interessiert |

## 3. Was liegt wo

```
production_sim/
├─ start.sh            startet den Simulator, baut bei Bedarf die Oberfläche
├─ docs/               Dokumentation (00 … 10)
├─ examples/           Beispiele für die Bildverarbeitung
├─ plc/
│   ├─ Sim/            Bausteine für jedes SPS-Projekt: GVL_Sim, FB_SimLink, F_SimAttach, …
│   ├─ Robot/          FB_DemoRobot: fährt den Roboter in beiden Beispielen
│   ├─ LinksRechts/    Programm zum Beispiel „Links nach rechts“
│   └─ Demo/           Programm zur Demo-Zelle
├─ Production_Sim-Demo/  TwinCAT-Projekt zu „Links nach rechts“, mit HMI-Seite
├─ backend/
│   ├─ prodsim/        Simulation, ADS, Webserver
│   │   ├─ camera/     virtuelle Kameras
│   │   ├─ templates/  Vorlagen, darunter alle Kinematiken
│   │   └─ demo/       beide Beispiele und ihre nachgebildete Steuerung
│   └─ tests/
├─ frontend/src/       Oberfläche
└─ projects/<Name>/    deine Zellen
    ├─ project.json    Aufbau und Einstellungen
    ├─ assets/         importierte Geometrie
    └─ recordings/     Aufzeichnungen
```

Gelöschte Projekte liegen in `projects/Papierkorb`.

## 4. Voraussetzungen

| Für | Was |
|---|---|
| Simulator | Linux, [uv](https://docs.astral.sh/uv/getting-started/installation/), [Node.js](https://nodejs.org/en/download) ab 22.12 |
| Browser | Aktueller Firefox oder Chromium mit WebGL |
| Kameras | OpenGL 3.3, auf einem Linux-Desktop schon vorhanden. Ohne Grafikkarte geht es auch, aber langsam |
| Bewegung | TwinCAT 3 mit einer NC-Achse je simulierter Achse. Für Tests genügen Achsen ohne Hardware |
| Ablauf | SPS-Projekt mit den Bausteinen aus `plc/Sim` |

- **uv** holt Python 3.12 und alle Pakete selbst. Installation: `curl -LsSf https://astral.sh/uv/install.sh | sh`
- **Node.js** wird nur zum Bauen der Oberfläche gebraucht. Das Paket der Linux-Distribution ist oft zu alt, `node --version` zeigt es.

Der erste Start lädt Pakete und baut die Oberfläche. Das dauert je nach Leitung einige Minuten, danach startet der Simulator sofort.

## 5. Schritt 1: Demo ansehen

```
./start.sh --demo
```

Der Browser öffnet sich von selbst, sonst http://localhost:8000. Roboter und Linearachse bauen aus vier Trays ein kleines Gerät zusammen: Gehäuse, Platinenhalter, Platine, Deckel. TwinCAT ist dafür nicht nötig. Eine nachgebildete Steuerung beantwortet die ADS-Anfragen und fährt den Ablauf.

Zum Ausprobieren:

1. Mit der linken Maustaste drehen, mit der rechten verschieben, mit dem Rad zoomen.
2. Eine Platine anklicken. Rechts steht, woran sie gerade hängt (`AttachedTo`) und ob sie richtig sitzt.
3. Oben **Aufnehmen**, etwa eine halbe Minute warten, **Aufnahme beenden**. Unten erscheint das Zeitdiagramm mit der Taktzeit, die Leertaste spielt die Aufnahme ab.
4. **Bearbeiten** wählen und zum Beispiel ein Tray mit dem Pfeilkreuz verschieben. Zurück zu **Live**: Der Roboter holt die Teile am neuen Platz ab, denn das Programm liest ihre Lage aus dem Simulator.

**Zweites Beispiel:** `./start.sh --demo umsetzen` zeigt einen Roboter, der sechs Teile von links nach rechts setzt, beobachtet von zwei Kameras. Ablauf und SPS-Programm sind einfacher als in der Demo-Zelle, siehe [`10_beispiel_links_rechts.md`](10_beispiel_links_rechts.md). Beide Beispiele starten auch im Browser: auf den Projektnamen klicken, dort stehen sie unter **Beispiele**.

## 6. Schritt 2: Eigene Zelle aufbauen

Am Ende steht ein Roboter mit Greifer auf einem Tisch und bewegt ein Teil. Das geht noch ohne TwinCAT.

1. Oben links auf den Projektnamen klicken, einen Namen eingeben, **Anlegen**.
2. **Einfügen → Arbeitstisch**, die Maße übernehmen.
3. **Einfügen → Roboter, Delta, SCARA …** und **6-Achs-Roboter** wählen. Die Maße heißen wie in TwinCAT, die Skizze zeigt sie. Mit **Einfügen** bestätigen. Der Roboter steht danach auf dem Tisch und ist dort befestigt.
4. **Einfügen → Parallelgreifer**. Er sitzt sofort am Flansch des Roboters.
5. Den Roboter anklicken und unter **Achsen von Hand bewegen** A3 und A5 auf 90 stellen. Der Greifer zeigt nach unten.
6. **Einfügen → Quader**. Er steht für ein Teil. Eigene Teile kommen genauso leicht dazu: STEP- oder STL-Datei in die Ansicht ziehen.
7. Oben auf **Live** schalten, den Quader anklicken und unter **Von Hand anhängen an** den `Greifer` wählen.
8. Den Roboter anklicken und A1 bewegen. Der Quader fährt mit.

![Die erste eigene Zelle: Der Quader hängt am Greifer](bilder/erste_zelle.png)

Der Quader hängt am Greifer, obwohl er ihn nicht berührt. Das ist Absicht: Beim Anhängen bleibt ein Teil genau dort, wo es ist. Im echten Ablauf fährt die SPS den Greifer vorher an das Teil.

Mit **Bearbeiten** steht alles wieder so da, wie du es aufgebaut hast. Jede Änderung am Aufbau ist sofort gespeichert, **Strg+Z** macht sie rückgängig. Später öffnest du die Zelle mit einem Klick auf den Projektnamen wieder. Dort lässt sie sich auch als Datei speichern und laden, siehe [`02_bedienung.md`](02_bedienung.md) §3.

## 7. Schritt 3: Mit TwinCAT verbinden

Kurzfassung, ausführlich mit Prüfungen in [`05_inbetriebnahme.md`](05_inbetriebnahme.md):

1. In TwinCAT die ADS-Route zum Rechner mit dem Simulator eintragen, siehe [`03_ads.md`](03_ads.md) §2.
2. Im Simulator oben rechts auf **TwinCAT aus** klicken, IP-Adresse und AmsNetId eintragen, **Mit TwinCAT verbinden** einschalten. Rechts im Fenster steht zu jedem Schritt, ob er klappt.
3. Den Roboter anklicken. Unter **Verknüpfung mit TwinCAT** bei A1 die erste NC-Achse auswählen, dann **Übrige Achsen fortzählen**.
4. Auf **Live** schalten. Ab jetzt folgt der Roboter der NC, zum Beispiel im Handbetrieb der Achsen in XAE.

## 8. Schritt 4: Ablauf in der SPS

Die Dateien aus `plc/Sim` in das SPS-Projekt übernehmen und `FB_SimLink` aufrufen. Beispiel und Regeln stehen in [`04_sps.md`](04_sps.md). Vollständige Programme gibt es für beide Beispiele: `plc/LinksRechts` mit einer einzigen Schrittkette und `plc/Demo`, in dem Roboter und Linearachse gleichzeitig arbeiten.

## 9. Typische Stolpersteine

| Beobachtung | Ursache |
|---|---|
| Objekte lassen sich nicht verschieben | Der Live-Betrieb ist an. Der Aufbau ändert sich nur unter **Bearbeiten** |
| Teile eines Delta-Roboters lassen sich nicht einzeln verschieben | Ihre Lage folgt aus den Motoren. Beweglich sind nur die Achsen und die ganze Kinematik |
| Der Roboter steht nach dem Verknüpfen anders als an der Maschine | Drehsinn oder Nullpunkt weichen ab. In den Eigenschaften der Achse **Faktor** (−1) und **Versatz** einstellen. Mit einer Transformation stattdessen die NC-Achse anpassen, siehe [`05_inbetriebnahme.md`](05_inbetriebnahme.md) §3.3 |
| Eine Kinematik bleibt im Live-Betrieb stehen | Die Achswerte passen nicht zu ihren Maßen, oft weil die NC-Achsen noch auf 0 stehen. Startwerte in [`07_kinematiken.md`](07_kinematiken.md) §5 |
| Ein Teil bleibt liegen, obwohl die SPS `bAttach` setzt | `nError` des Objekts ansehen: 1 = das Ziel gibt es nicht, 2 = die Kette würde sich schließen |
| Ein Teil hängt schief am Greifer | Beim Anhängen bleibt es genau dort, wo es in diesem Moment ist. Die SPS hat angehängt, bevor der Roboter am Ziel war |
| Magazin füllt sich nicht nach | Alle Teile sind verbraucht. Sie kommen erst zurück, wenn eine Teilesenke oder `bRemove` sie aus der Szene nimmt |
| Kollisionen an Stellen, die sich berühren sollen | In **Meldungen** bei der Kollision **Berührung erlauben** wählen |
| Meldung, dass eine Achse ihr Maximum überschreitet | Der Bereich aus der Vorlage ist nur ein Richtwert. Die echten Grenzen in den Eigenschaften der Achse eintragen. Stimmen sie schon, fährt das Programm zu weit |
| Ein Projekt ist nach dem Löschen doch noch nötig | Es liegt in `projects/Papierkorb`. Seinen Ordner zurück nach `projects/` schieben |
| Port 8000 ist belegt | Oft läuft schon ein Simulator, dann genügt http://localhost:8000. Sonst `./start.sh --port 8010` |

## 10. Begriffe

| Begriff | Bedeutung |
|---|---|
| Objekt | Alles in der Szene. Hat Nummer, Namen, Lage und je nach Bedarf Körper, Achse, Sensor, Magazin, Montageprüfung |
| Nummer | Index in `GVL_Sim.aObj`. Wird auch nach dem Löschen nicht neu vergeben. Ausnahme sind Teile in Magazinen: Ihre Nummer nennt das Magazin der SPS erst im Betrieb |
| `AttachedTo` | Nummer des Objekts, an dem ein Teil hängen soll |
| Aufbau | Die Zelle, wie sie unter **Bearbeiten** steht. **Zurücksetzen** stellt sie wieder her |
| Kinematik | Roboter oder Maschine aus mehreren Achsen, die zusammen einen Flansch bewegen |
| ACS-Achsen | Die Motoren einer Kinematik (Axis Coordinate System). Mit ihnen ist der Simulator verknüpft |
| MCS | Maschinenkoordinatensystem einer Kinematik, Bezug der TwinCAT-Transformation |
| Flansch | Letztes Objekt einer Kinematik. Daran hängt der Greifer |
| Teiletyp | Gleiche Teile haben denselben Typ, zum Beispiel alle Platinen eines Trays |
| Teilesenke | Sensor, der erkannte Produkte aus der Szene nimmt. Ein Werkstückträger bleibt dabei stehen |
