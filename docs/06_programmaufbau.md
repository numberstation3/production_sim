# Programmaufbau

Lesehilfe für den Code: welches Modul was macht, wer mit wem spricht und wo man etwas ändert. Das Dokument ersetzt nicht den Code, es sagt, wo man zu lesen anfängt. Warum etwas so gelöst ist, steht in [`01_konzept.md`](01_konzept.md) §5.

Wer nur Zellen baut und SPS-Programme schreibt, braucht dieses Dokument nicht.

## 1. Gesamtbild

```
   TwinCAT                   Simulator: Python, backend/prodsim/                       Browser: frontend/src/

┌────────────┐   ADS   ┌──────────┐   ┌──────────────────────────┐   ┌───────────┐ WebSocket ┌──────────────┐
│ NC    501  │ ──────► │  ads.py  │ ─►│  engine.py   Takt 10 ms  │ ─►│ server.py │ ────────► │  motion.ts   │
│ SPS   851  │ ◄─────► │          │ ◄─│    sim.py    rechnet     │   │           │           │  Viewport.ts │
│   GVL_Sim  │         └──────────┘   └──────────────────────────┘   │           │   REST    │  components/ │
└────────────┘                                     ▲                 │           │ ◄──────── │              │
                                                   │ load()          └─────┬─────┘           └──────────────┘
                                                   │                       │ edit()
                                                   │                 ┌─────▼─────┐   ┌──────────────────────┐
                                                   └──────────────── │ editor.py │ ─►│ projects/<Name>/     │
                                                                     └───────────┘   │   project.json, …    │
                                                                                     └──────────────────────┘
```

Es gibt zwei Wege durch das Programm:

| Weg | Wann | Verlauf |
|---|---|---|
| **Bewegung** (oben) | alle 10 ms | Achswerte und Befehle aus TwinCAT → Simulation → Zustände an SPS und Browser |
| **Aufbau** (unten) | bei jeder Änderung durch den Benutzer | Browser → `editor.py` → gespeichertes Projekt → Simulation beginnt neu |

Beide sind getrennt: Die Simulation ändert nie das Projekt, und der Editor bewegt nie eine Achse.

Virtuelle Kameras hängen an `server.py` wie ein weiterer Browser, laufen aber in einem eigenen Prozess (§10).

## 2. Module

### Backend, `backend/prodsim/`

| Modul | Aufgabe | Wichtigste Namen |
|---|---|---|
| `__main__.py` | Kommandozeile, Start | `main` |
| `server.py` | HTTP und WebSocket, verbindet alles | `Simulator`, `Clients`, `create_app` |
| `engine.py` | Takt: lesen, rechnen, schreiben | `Engine`, `state_for_plc` |
| `motion.py` | Bewegung für Browser, Kameras und Aufzeichnung verpacken und lesen | `frame`, `Motion`, `HEAD`, `RECORD` |
| `sim.py` | Laufzeit: Achsen, Verkettung, Magazine, Sensoren, Montageprüfung | `Sim`, `State`, `Command`, `Event` |
| `mechanism.py` | Geschlossene Kinematiken in einer Szene finden und stellen | `Mechanism`, `mechanisms` |
| `contact.py` | Kollisionen und Sensorstrahlen | `ContactWorld`, `Shapes` |
| `ads.py` | Verbindung zu NC und SPS, Diagnose | `Link`, `NcPart`, `PlcPart`, `Target` |
| `plcif.py` | Speicherlayout von `GVL_Sim` | `CTRL_STATE`, `OBJ_STATE`, `OBJ_CMD`, `VERSION` |
| `model.py` | Datenmodell, zugleich das Dateiformat | `Scene`, `Obj`, `Axis`, `Pose` |
| `editor.py` | Änderungen am Aufbau, Rückgängig | `Editor`, `check` |
| `project.py` | Projekte auf der Platte | `Workspace`, `Project`, `Assets` |
| `archive.py` | Ein Projekt als eine Datei: packen und laden | `pack`, `unpack` |
| `cad.py` | STEP und STL einlesen, GLB schreiben | `import_file`, `Asset` |
| `solids.py` | Baukasten für die Körper der Vorlagen | `box`, `cylinder`, `fuse`, `cut`, `asset` |
| `recorder.py` | Aufzeichnung und Auswertung | `Recorder`, `analyse` |
| `frames.py` | Rechnen mit Lagen (4×4-Matrizen) | `pose_to_mat`, `mat_to_pose`, `inv` |
| `fakeplc.py` | Nachgebildete TwinCAT-Laufzeit auf Protokollebene | `Runtime`, `Nc`, `Plc` |
| `camera/` | Virtuelle Kameras, siehe §10 | `CameraProcess`, `Station`, `Studio`, `Renderer` |
| `demo/` | Die Beispiele: Aufbau, Ablauf und nachgebildete Steuerung | `DEMOS`, `StandIn`, `Program`, `Builder` |
| `templates/` | Alle Vorlagen, siehe §8 | `TEMPLATES`, `machine` |

### Oberfläche, `frontend/src/`

| Modul | Aufgabe |
|---|---|
| `main.tsx`, `App.tsx` | Start, Aufteilung des Fensters, Tastenkürzel |
| `store.ts` | Gemeinsamer Zustand aller Teile, WebSocket |
| `motion.ts` | Bewegungsdaten entpacken und zwischen den Bildern glätten, Aufzeichnung abspielen |
| `api.ts` | Alle REST-Aufrufe |
| `actions.ts` | Aktionen aus mehreren Schritten, zum Beispiel einfügen und zeigen |
| `math.ts` | Lagen, gleiche Rechenregel wie `frames.py` |
| `camera.ts` | Umrechnung zwischen Datenblatt und Kameramatrix |
| `viewport/Viewport.ts` | 3D-Ansicht: zeichnen, auswählen, ziehen |
| `viewport/bodies.ts`, `assets.ts`, `ground.ts` | Körper, CAD-Dateien, Boden |
| `components/` | Bedienflächen: `Topbar`, `Tree`, `Inspector`, `Dialogs`, `Timeline`, … |
| `kinds.ts` | Symbole der Vorlagen, Texte zu `nError`, welche Meldungen als Warnung zählen |

### SPS, `plc/`

`Sim/` enthält die Schnittstelle und die Bausteine für jedes Projekt, `Demo/` und `LinksRechts/` die Programme der beiden Beispiele, `Robot/` den Roboterbaustein für beide. Beschrieben in [`04_sps.md`](04_sps.md).

Das TwinCAT-Projekt in `Production_Sim-Demo/` enthält Kopien von `Sim/`, `Robot/` und `LinksRechts/`, dazu eine HMI-Seite für `ST_Hmi`. Beschrieben in [`10_beispiel_links_rechts.md`](10_beispiel_links_rechts.md) §3.1 und §7.

## 3. Threads

| Thread | Aufgabe | Takt |
|---|---|---|
| Webserver | HTTP, WebSocket, alle 0,25 s der Status | auf Anfrage |
| `simulation` | `Engine._run`: der Rechenzyklus | Zykluszeit des Projekts, voreingestellt 10 ms |
| `ads` | `Link._work`: verbinden, Achsen und Variablen suchen | bei Änderung, sonst alle 2 s |
| `demo` | `StandIn`: Programm der nachgebildeten Steuerung | 10 ms, nur in den Beispielen |

Zwei Aufgaben laufen in eigenen Prozessen:

- **CAD-Import:** Stürzt OpenCASCADE an einer kaputten Datei ab, läuft der Simulator weiter.
- **Kameras:** Bilder zu berechnen stört den Rechenzyklus nicht. Der Prozess läuft nur, solange das Projekt eine Kamera hat. `CameraProcess` startet ihn und startet ihn neu, falls er abbricht.

**Sperren:** Jeder Thread fasst fremde Daten nur mit der passenden Sperre an.

| Sperre | Schützt |
|---|---|
| `Simulator.lock` | geöffnetes Projekt und Editor |
| `Engine.lock` | die Laufzeit `Sim` |
| `Link._lock` | die ADS-Verbindung während einer Anfrage |

Verbinden kann Sekunden dauern. Deshalb macht es der Thread `ads`, und der Rechenzyklus tauscht nur Daten aus.

## 4. Ein Rechenzyklus

`Engine._run` in `engine.py`, mit den Funktionen in der Reihenfolge ihres Aufrufs:

| Nr | Funktion | Was passiert |
|---|---|---|
| 1 | `Link.read` | Erst SPS, dann NC. Ergebnis: Achswerte je Objekt und die Befehle aus `GVL_Sim` |
| 2 | `Engine._cycle` | Position = Faktor × Wert + Versatz |
| 3 | `Sim.step` | Der eigentliche Zyklus, siehe unten |
| 4 | `state_for_plc` | Zustand jedes geänderten Objekts als `ST_SimObject` |
| 5 | `frame` | Höchstens alle 20 ms ein Bild für die Browser, nur mit geänderten Objekten |
| 6 | `Link.write` | Geänderte Zustände an die SPS, dazu die einzelnen Variablen für Sensoren und Endlagen (`Sim.signals`) |
| 7 | | Warten bis zum nächsten Takt |

`Sim.step` in `sim.py`:

| Nr | Funktion | Was passiert |
|---|---|---|
| 1 | | Flanken von `bReset` und `bCycle` |
| 2 | `_check_range` | Achsen setzen, mit **Tempo** begrenzt, wenn eines eingestellt ist. Danach prüfen, ob sie in ihrem Bereich sind |
| 3 | `_drive` | Geschlossene Kinematiken: Stäbe und Flansch folgen den Motoren |
| 4 | `_update_world` | Lage in der Welt für alles, was sich bewegt hat. Eltern kommen vor Kindern |
| 5 | `_attach` | `bAttach` und `AttachedTo` ausführen |
| 6 | `_remove`, `_magazines` | Produkte entfernen, Magazine füllen |
| 7 | `_sensors` | Lichtschranken, Bereiche, Teilesenken |
| 8 | `_check_collisions` | Alle 50 ms, nur Paare mit einem bewegten Objekt |
| 9 | `_chain_info` | Zahl der angehängten Teile, Montageprüfung |

Die Schritte 5 bis 8 laufen nur im Live-Betrieb. Ein Fehler in einem Zyklus wird protokolliert, der nächste läuft trotzdem.

## 5. Daten: Aufbau und Laufzeit

| | Aufbau | Laufzeit |
|---|---|---|
| Klasse | `Scene` mit vielen `Obj`, in `model.py` | `State` je Objekt, in `sim.py` |
| Bedeutung | Wie die Zelle gebaut ist | Was gerade ist |
| Wer schreibt | nur `Editor` | nur `Sim` |
| Gespeichert | `project.json` | nicht, höchstens als Aufzeichnung |
| Lebensdauer | bis zur nächsten Änderung | beginnt bei jeder Änderung, bei **Live** und bei **Zurücksetzen** neu aus dem Aufbau |

**Ein Objekt kann, was seine Teile hergeben.** `Obj` hat immer Nummer, Namen, Lage und Elternobjekt. Alles andere ist wahlweise da:

| Feld | Macht das Objekt zu |
|---|---|
| `geometry` | einem Körper: CAD-Datei, Quader, Zylinder oder Seil |
| `axis` | einer Achse, mit `link` verknüpft mit NC oder SPS |
| `sensor` | einem Sensor oder einer Teilesenke |
| `magazine` | einem Magazin. Seine Teile sind eigene Objekte mit `stock_of` |
| `mount` | einem Teil mit Montageprüfung |
| `camera` | einer Kamera |
| `template` | dem ersten Objekt einer Vorlage. Es merkt sich Art, Maße und Nummern der übrigen |

Eine neue Fähigkeit ist deshalb ein weiteres Feld und keine neue Klasse.

**Lage in der Welt** = Lage des Elternobjekts · eigene Lage · Bewegung der eigenen Achse. Im Aufbau steht das Elternobjekt fest (`Obj.parent`), in der Laufzeit ändert es sich mit `AttachedTo` (`State.parent`).

## 6. Von Anfang bis Ende

### Die NC-Achse `Roboter A2` dreht sich

| Nr | Wo | Was passiert |
|---|---|---|
| 1 | `NcPart.read` | Eine Sammelanfrage an Port 501 liest alle verknüpften Achsen |
| 2 | `Engine._cycle` | Der Wert wird zur Position des Objekts `A2` |
| 3 | `Sim.step` | `State.q` ist neu, das Objekt gilt als bewegt |
| 4 | `Sim._update_world` | A2, A3 … A6, der Greifer und das Teil darin bekommen neue Lagen |
| 5 | `frame` → `Clients.send` | Ein Bild mit genau diesen Objekten geht an alle Browser |
| 6 | `Motion.apply` in `motion.ts` | Der Browser merkt sich Lage und Zeit |
| 7 | `Viewport.showMotion` | Bei jedem Bildaufbau die Lage dazwischen, 60 ms zurück. So ruckelt nichts, auch wenn Daten ungleichmäßig ankommen |
| 8 | `Link.write` | Noch im selben Zyklus stehen die neuen Lagen in `GVL_Sim.aObj[…].stPose` |

### Die SPS hängt ein Teil an

| Nr | Wo | Was passiert |
|---|---|---|
| 1 | `F_SimAttach(nPart, E_SimObj.Greifer)` in der SPS | Setzt `AttachedTo` und `bAttach` |
| 2 | `PlcPart.read` | Liest ganz `GVL_Sim` und macht aus jedem Objekt mit Befehl ein `Command` |
| 3 | `Sim._attach` | Vergleicht mit dem letzten ausgeführten Befehl. Neu? Gibt es das Ziel? Entsteht kein Kreis? |
| 4 | `Sim._place` | Neues Elternobjekt, die Lage in der Welt bleibt dieselbe |
| 5 | `Event("attach", …)` | Für **Meldungen** und Aufzeichnung |
| 6 | `state_for_plc` | `bAttached` = TRUE, `nParent` = Nummer des Greifers |
| 7 | `F_SimAttach` | Sieht `nParent` und liefert TRUE |
| 8 | nächster Zyklus | Bewegt sich der Greifer, bewegt sich das Teil mit |

### Ein Produkt verlässt die Zelle, seine Teile kommen wieder

| Nr | Wo | Was passiert |
|---|---|---|
| 1 | `Sim._sensors` | Der Strahl einer Teilesenke trifft ein Teil. `_product` sucht das unterste Teil des Produkts, der Werkstückträger bleibt |
| 2 | `Sim._remove` | Einen Zyklus später verschwindet das ganze Produkt, `State.exists` = FALSE. So sieht die SPS erst das Signal und dann das leere Feld |
| 3 | `FB_SimLink` in der SPS | Nimmt die Befehle an alle Objekte zurück, die nicht in der Szene sind |
| 4 | `Sim._magazines` | Sucht für jeden leeren Platz ein Teil, das zurück darf. `_can_return` verlangt: seit 0,1 s weg und kein Befehl mehr |
| 5 | `Sim._fill` | Das Teil liegt wieder an seinem Platz, mit derselben Nummer |

Ein Magazin hat also keine unendlichen Teile, sondern einen festen Vorrat, der im Kreis läuft. Fehler steckten hier vor allem an den Übergängen: Teil noch nicht weg, Befehl noch da. Deshalb prüft `test_sim.py` sie einzeln.

### Ein Programm holt ein Kamerabild

| Nr | Wo | Was passiert |
|---|---|---|
| 1 | `Station._http` | Anfrage `image.png` am Port der Kamera |
| 2 | `Studio.fresh` | Der Prozess der Kameras schickt `expose` über den WebSocket an den Simulator |
| 3 | `Engine.fresh_frame` | Wartet auf einen Zyklus, der nach der Anfrage beginnt, und antwortet mit allen Lagen. Deshalb zeigt das Bild sicher, was vorher geschehen ist |
| 4 | `Renderer.picture` | Die Grafikkarte zeichnet die Zelle aus Sicht der Kamera |
| 5 | `Studio.still` | Verpackt das Bild als PNG, die `Station` schickt es zurück |

Für den Videostrom entfallen die Schritte 2 und 3: Er zeigt die Lagen, die ohnehin alle 20 ms kommen.

## 7. Eine Änderung am Aufbau

Beispiel: Der Benutzer zieht einen Tisch um 100 mm.

| Nr | Wo | Was passiert |
|---|---|---|
| 1 | `Viewport.drag` | Während des Ziehens rechnet der Browser selbst (`layoutNow`), der Server erfährt nichts |
| 2 | `Viewport.drop` → `api.patch` | Beim Loslassen: `PATCH /api/objects/1` mit der neuen Lage |
| 3 | `Simulator.edit` | Lehnt ab, wenn der Live-Betrieb an ist |
| 4 | `Editor.change` | Kopie der Szene, Änderung daran, dann `_stock` (Teile der Magazine), `_drive` (geschlossene Kinematiken), `_ports` (Ports neuer Kameras) und `check` (Regeln). Schlägt etwas fehl, bleibt alles beim Alten |
| 5 | `Project.save` | Erst in eine neue Datei, dann umbenennen. Ein Absturz hinterlässt nie ein halbes Projekt. Lässt sich die Datei nicht schreiben, gilt auch die Änderung nicht |
| 6 | `Engine.load` → `Link.load` | Die Laufzeit beginnt neu. Achsen und Variablen werden nur gesucht, wenn sich Verknüpfungen geändert haben |
| 7 | `scene_message` | Alle Browser bekommen die neue Szene |

Die alte Szene ist der Rückgängig-Schritt. Änderungen am selben Feld innerhalb einer Sekunde zählen als ein Schritt, zum Beispiel ein Schieber.

**Nummern** zählen nur hoch (`Scene.next_id`), weil SPS-Programme sie enthalten. Eine Ausnahme sind die Teile der Magazine: Ihre Nummern stehen in keinem Programm. Fallen sie weg, merkt sich `Scene.spare` die Nummern, und nur neue Magazinteile bekommen sie wieder.

## 8. Kinematiken

`templates/` enthält je Vorlage eine Klasse mit Maßen und eine Funktion, die daraus Objekte baut:

| Modul | Inhalt |
|---|---|
| `__init__.py` | Tabelle `TEMPLATES`: Titel, Typ in TwinCAT, Annahme, Maße, Funktion |
| `serial.py` | Roboterarme und 5-Achs-Portale |
| `delta.py`, `planar.py`, `cable.py`, `platform.py` | Geschlossene Kinematiken |
| `devices.py` | Linearachse, Rundtisch, Greifer, Tisch, Magazin, Sensoren |
| `machine.py` | `Machine`: Objekte, Bewegung, Körper und Skizze aus einer Beschreibung |
| `mechanics.py` | Geometrie: Schnitt zweier Kreise, dreier Kugeln, Näherungsverfahren |
| `parts.py` | Körper: Arm, Stab, Motor, Schiene, Zylinder |
| `base.py` | `Template`, Eingabefelder |

| | Offene Kinematik | Geschlossene Kinematik |
|---|---|---|
| Beispiele | 6-Achs-Roboter, SCARA, 5-Achs-Portal | Delta, Tripod, Stewart, Seilroboter |
| Woraus folgt die Lage | Jedes Glied hängt am vorigen, mehr ist nicht nötig | `Machine.solve(Achswerte)` liefert die Lage aller angetriebenen Teile |
| Unmögliche Stellung | gibt es nicht | `Unreachable`: Teile bleiben stehen, `nError` = 3 |
| In der Szene | normale Objekte | normale Objekte, zusätzlich ein `Mechanism` |

`solve` rechnet immer **vorwärts**, von den Motoren zum Flansch. Die Rückrechnung ist Sache von TwinCAT.

Ein Projekt speichert nur Art und Maße. `mechanisms` baut die Kinematik daraus bei jedem Laden neu. Deshalb wirkt eine Korrektur an einer Vorlage auch in vorhandenen Projekten.

## 9. ADS-Verbindung

`Link` hat zwei Seiten: Der Thread `ads` baut auf und ab, der Rechenzyklus ruft nur `read` und `write`. Nach einem Fehler markiert der Rechenzyklus die Verbindung als verloren und weckt den Thread.

| Schritt im Fenster | Funktion | Was geprüft wird |
|---|---|---|
| TwinCAT-Rechner | `_probe` | TCP-Port 48898 ist offen |
| ADS-Route | `_open` | Der Systemdienst (Port 10000) antwortet |
| NC-Achsen | `_look_up_nc` | Namen, Einheiten und IDs aller Achsen, dann die verknüpften |
| SPS-Programm | `_look_up_plc` | `GVL_Sim` und die verknüpften Variablen, Größe der Strukturen |

| Zugriff | So |
|---|---|
| NC-Istposition, Sollposition | Indexgruppe `0x4100` + Achs-ID, Offset `0x10002` oder `0x0A` |
| SPS | Handles, Indexgruppen `0xF003`, `0xF005`, `0xF006` |
| Mehrere Werte auf einmal | Sammelkommandos `0xF080` (lesen) und `0xF081` (schreiben), höchstens 500 je Anfrage |
| Online-Change erkennen | Zähler `0xF008`, alle 100 Zyklen. Ist er neu, wird neu verbunden, denn alte Handles gelten nicht mehr |

`PlcPart.write` merkt sich, was zuletzt geschrieben wurde, und schickt nur Unterschiede.

**Fehler bleiben klein:** Passt der Aufbau von `GVL_Sim` nicht zum Simulator (`PlcPart.outdated`), laufen NC-Achsen und einzelne Variablen weiter. Die Variable eines Sensors oder einer Endlage (`Obj.outputs`) wird beim Suchen einmal mit ihrem eigenen Wert beschrieben. Lehnt die SPS das ab, betrifft es nur dieses Objekt. Eine Variable, die schon eine Achse steuert, beschreibt der Simulator nie, sonst ginge der Befehl der SPS verloren. Zählt in der SPS `nLifeCount` schon weiter, bevor der Simulator zum ersten Mal schreibt, ist dort ein anderer am Werk (`PlcPart.occupied`), und dieser liest nur mit. Reißt eine Verbindung gleich nach dem Aufbau wieder ab, wartet der Thread zwei Sekunden bis zum nächsten Versuch.

**`fakeplc.py`** ist die Gegenseite: ein TCP-Server, der dieselben Anfragen beantwortet wie TwinCAT. Demo und Tests laufen dadurch durch denselben Code wie der echte Betrieb.

## 10. Kollisionen, CAD, Aufzeichnung, Kameras

**`contact.py`:** Zuerst werden umschließende Quader verglichen, das kostet fast nichts. Nur bei Paaren, die sich nahe sind, prüft FCL die echten Oberflächen. Jeder Körper ist dafür um 0,3 mm kleiner, damit Berühren erlaubt ist. Liegt ein Sensor ganz im Inneren eines Körpers, berührt er keine Oberfläche. Das erkennt `_filled` an den Flächen darüber und darunter. Gleiche Teile teilen sich eine Form.

**`cad.py`:** OpenCASCADE liest die STEP-Datei samt Baugruppen, Namen und Farben und vernetzt sie. Daraus entstehen zwei Dateien: `<id>.glb` für 3D-Ansicht und Kollision, `<id>.json` mit Baum und anklickbaren Flächen. Die `id` ist aus dem Inhalt gebildet, dieselbe Datei wird also nur einmal gespeichert.

**`recorder.py`:** Schreibt genau die Bilder mit, die auch der Browser bekommt, dazu jede Sekunde ein vollständiges. Das erste ist immer vollständig. Beim Beenden berechnet `analyse` die Zeiten für das Diagramm.

**`camera/`:** Der Prozess meldet sich beim Simulator an wie ein Browser. Szene und Bewegung kommen über den WebSocket, die Körper über REST.

| Modul | Aufgabe |
|---|---|
| `process.py` | Läuft noch im Simulator: startet den Prozess und sieht nach ihm |
| `__main__.py` | Anmeldung beim Simulator, je Kamera eine `Station` |
| `station.py` | Die Kamera im Netz: HTTP und RTSP auf einem Port. Alle Zuschauer teilen sich ein Bild |
| `studio.py` | Kennt Szene und Bewegung, lässt zeichnen und verpackt die Bilder |
| `render.py` | Zeichnet mit OpenGL, ohne Fenster |
| `lens.py` | Kameramodell: von Punkten zu Pixeln und zurück |
| `rtp.py` | Verpackt JPEG-Bilder für RTSP (RFC 2435) |

`Renderer` zeichnet ein Bild in vier Schritten: ein winziges, das nur sagt, welcher Teil der Zelle zu sehen ist, die Schatten in diesem Teil, die Zelle wie mit einer Lochkamera, und zuletzt den Sensor mit Verzeichnung, Helligkeit und Rauschen.

## 11. Schnittstellen

### WebSocket `/ws`

| Richtung | Nachricht | Inhalt |
|---|---|---|
| → Browser | Bild (binär) | Kopf 16 Byte, je Objekt 48 Byte: Nummer, Zustandsbits, Elternobjekt, Fehler, Lage, Drehung, Achsstellung. Aufbau in `motion.py`, `HEAD` und `RECORD` |
| → Browser | `scene` | Projekt und ganzer Aufbau, nach jeder Änderung |
| → Browser | `status` | Live-Betrieb, Zykluszeit, die vier Verbindungsschritte, die letzte Unterbrechung, Rohwerte der Achsen |
| → Browser | `events` | Anhängen, Kollision, Sensor, … |
| ⇄ | `jog` | Schieber einer geschlossenen Kinematik: Achswerte hin, Lagen zurück. Gespeichert wird dabei nichts |
| → Server | `axis`, `attach` | Achse von Hand bewegen, Teil von Hand anhängen |
| ⇄ | `expose` | Nur von den Kameras: Die Antwort ist ein vollständiges Bild aus einem Zyklus nach der Anfrage |
| → Server | `cameras` | Nur von den Kameras: Bilder je Sekunde und Fehler jeder Kamera |

Kommt ein Browser nicht mit, werden alte Bilder verworfen und durch ein vollständiges ersetzt.

### REST `/api/…`

| Bereich | Adressen |
|---|---|
| Projekte | `projects`, `projects/{name}`, `projects/{name}/open`, `projects/{name}/copy`, `demo/{kind}` |
| Projekt als Datei | `projects/{name}/file` zum Speichern, `projects/file` zum Laden |
| Vorlagen | `templates`, `templates/{kind}/sketch` |
| Objekte | `objects`, `objects/template`, `objects/asset`, `objects/{id}`, dazu `…/duplicate`, `…/split`, `…/origin`, `…/template`, `…/pose` |
| Szene | `scene`, `undo`, `redo` |
| CAD-Dateien | `assets`, `assets/{file}` |
| Betrieb | `live`, `reset`, `ads/axes`, `ads/symbols`, `ads/reconnect`, `plc/E_SimObj.TcDUT` |
| Aufzeichnung | `recording`, `recordings`, `recordings/{name}`, `recordings/{name}/frames` |

Eine Ablehnung hat den Code 400 und einen deutschen Text, den die Oberfläche unverändert anzeigt. Lässt sich etwas nicht speichern, ist es der Code 500. Der Server nimmt nur Anfragen von der eigenen Seite an, und ohne `--host` nur vom eigenen Rechner.

### Dateien eines Projekts

| Datei | Inhalt |
|---|---|
| `project.json` | `Scene` als JSON. Voreinstellungen sind weggelassen |
| `assets/<id>.glb`, `<id>.json` | importierte oder erzeugte Geometrie |
| `recordings/<Zeit>.rec` | die Bilder, jedes mit 4 Byte Länge davor |
| `recordings/<Zeit>.json` | die Auswertung dazu |

**Als Datei** ist ein Projekt ein gewöhnliches ZIP-Archiv mit `project.json` und den benutzten Dateien aus `assets/`. Beim Laden prüft `unpack` alles in einem eigenen Ordner, bevor daraus ein Projekt wird: Aufbau, Regeln und ob jeder Körper da ist. Andere Dateien im Archiv bleiben unbeachtet.

## 12. Eine Kinematik ergänzen

TwinCAT erlaubt eigene Transformationen als C++-Modul. Als Beispiel dient die XC-Kinematik aus dem [Beckhoff-Handbuch](https://download.beckhoff.com/download/document/automation/twincat3/TF5110-TF5113_TC3_Kinematic_Transformation_EN.pdf), Kapitel 7: eine Linearachse in X mit einem Schwenkarm.

**1. Maße und Aufbau**, am Ende von `templates/serial.py`:

```python
class XCParams(MachineParams):
    arm: float = number("Arm length", 250, "Achse M2 bis Flansch", symbol="L", gt=0)
    travel: float = extra("Hub M1", 600, "Verfahrweg der Linearachse", gt=0)
    height: float = height(120)


def xc(p: XCParams) -> Machine:
    """Carriage along X (M1) with an arm that turns about Z (M2), the arm points to X at 0."""
    m = Machine("XC-Kinematik", p)
    m.part("M1", axis=lin(so.X, 0, p.travel))
    m.part("M2", "M1", axis=rot(so.Z))
    m.part("Flansch", "M2", frames.translation([p.arm, 0, 0]), body=False)

    def draw() -> dict[str, pt.Bodies]:
        rail = max(p.height - 60, 1)
        return {
            m.name: [(so.box(p.travel + 160, 120, rail, (p.travel / 2, 0, 0)), so.ALU)],
            "M1": [(so.box(140, 140, 30, (0, 0, -50)), so.DARK)],
            "M2": pt.upright(pt.arm(p.arm, 30, 20, 30)),
        }

    m.draw = draw
    m.line("MCS", (0, 0, 0), (p.travel, 0, 0), look="base")
    m.line("M2", (0, 0, 0), (p.arm, 0, 0), text="L")
    m.sketch_at = (0.3 * p.travel, 40)
    return m
```

| Aufruf | Bedeutung |
|---|---|
| `number`, `extra` | Eingabefeld: Maß der Transformation, oder nur für den Simulator |
| `m.part(name, parent, at, axis)` | Ein Objekt. Die Reihenfolge der Achsen ist die der Motoren, das letzte Objekt ist der Flansch |
| `m.draw` | Körper je Objekt, erst bei Bedarf gebaut |
| `m.line`, `m.measure` | Striche und Maße der Skizze |

**2. Eintrag in die Tabelle**, in `templates/__init__.py` bei `ARMS`:

```python
    "xc": _kinematic(
        "XC-Kinematik",
        "Eigenes C++-Modul",
        "ITcNcTrafo",
        "Linearachse mit Schwenkarm",
        serial.XCParams,
        serial.xc,
    ),
```

Damit erscheint sie in der Übersicht, mit Skizze, Eingabefeldern und Verknüpfung. Im Browser ist nichts zu ändern.

**3. Test mit der Gleichung**, in `tests/test_kinematics.py`. Die Gleichung getrennt aufschreiben und nicht aus dem Programm übernehmen:

```python
def test_xc():
    m = flange("xc", [120, 30], arm=250)
    assert np.allclose(m[:3, 3], [120, 0, 0] + 250 * turned(30))
```

Alle allgemeinen Prüfungen gelten für neue Typen von selbst, zum Beispiel ob Glieder ineinanderstecken und ob die Skizze lesbar ist.

**Geschlossene Kinematik:** Zusätzlich `m.solve` setzen, eine Funktion von den Achswerten zu `{Name: Lage im Elternobjekt}`. Ist eine Stellung unmöglich, löst sie `Unreachable` aus. `m.start` wählt die erste mögliche Stellung aus einer Liste. Das kürzeste vollständige Beispiel ist `three_cables` in `cable.py`.

## 13. Wo ändere ich was?

| Vorhaben | Stelle | Prüfen mit |
|---|---|---|
| Neue Kinematik | §12 | `test_kinematics.py`, `test_mechanism.py` |
| Neue einfache Vorlage | `templates/devices.py`, Tabelle in `templates/__init__.py` | `test_editor.py` |
| Annahme einer Kinematik korrigieren | Funktion des Typs, Text `note` in `templates/__init__.py`, [`07_kinematiken.md`](07_kinematiken.md) §4 | `test_kinematics.py`, `test_docs.py` |
| Neue Variable in `GVL_Sim` | `plcif.py` und `plc/Sim` gemeinsam, `VERSION` auf beiden Seiten hochzählen, `state_for_plc` oder `PlcPart.read` | `test_plc.py` vergleicht beide Seiten |
| Neue Fähigkeit eines Objekts | Feld in `model.py`, Verhalten in `sim.py`, Typ in `types.ts`, Abschnitt in `Inspector.tsx` | `test_sim.py` |
| Neue Fehlernummer | `ERR_…` in `plcif.py`, Text in `kinds.ts`, Tabelle in [`04_sps.md`](04_sps.md) §2 | |
| Neue Meldung | `_event` in `sim.py`, Text in `Events.tsx`, eine Warnung auch in `kinds.ts` | `test_sim.py` |
| Genauigkeit der Kollisionsprüfung | `TOLERANCE` in `contact.py` | `test_contact.py` |
| Bildrate, Verzögerung im Browser | `FRAME_TIME` in `engine.py`, `DELAY` in `motion.ts` | |
| Texte der Oberfläche | `components/`, Meldungen des Servers in `editor.py`, `ads.py`, `project.py` und `archive.py` | |
| Ein Beispiel ändern | Aufbau und nachgebildeter Ablauf in `demo/cell.py` oder `demo/transfer.py`, SPS-Programm in `plc/Demo` oder `plc/LinksRechts`, bei `LinksRechts` auch die Kopie im TwinCAT-Projekt | `test_demo.py`, `test_plc.py`, `test_twincat.py` |
| Neuer Wert auf der HMI-Seite | `ST_Hmi`, Zuweisung am Ende von `MAIN` in `plc/LinksRechts`, Element auf der Seite | `test_plc.py`, `test_twincat.py` |
| Neues Beispiel | Modul in `demo/` wie `transfer.py`, Eintrag in `DEMOS`, Angebot in `Projects.tsx`, Ordner in `FOLDERS` von `test_plc.py` | `test_demo.py`, `test_plc.py` |
| Neue Eigenschaft der Kamera | `Camera` in `model.py`, Wirkung in `camera/render.py`, Eingabe in `CameraSection.tsx` und `types.ts` | `test_camera.py` |
| Licht und Güte der Kamerabilder | `SUN`, `SAMPLES`, `SHADOW` und das Programm `_LIGHT` in `camera/render.py` | `test_camera.py` |

## 14. Entwickeln und testen

```
cd backend
uv run pytest                          # alle Tests
uv run pytest tests/test_sim.py        # ein Modul
uv run ruff check && uv run ruff format

cd frontend
npm run check                          # Typen prüfen
npm test
npm run dev                            # Oberfläche mit sofortiger Aktualisierung, http://localhost:5173
```

`npm run dev` braucht einen laufenden Simulator auf Port 8000 (`./start.sh --no-browser`).

| Test | Prüft |
|---|---|
| `test_sim.py`, `test_contact.py`, `test_frames.py` | Rechenkern |
| `test_engine.py` | Takt und Aufzeichnung |
| `test_kinematics.py`, `test_mechanism.py` | Kinematiken: Gleichungen aus dem Handbuch, dazu allgemeine Regeln für jeden Typ |
| `test_editor.py`, `test_project.py`, `test_cad.py`, `test_server.py` | Aufbau, Projekte und ihre Dateien, Import, Webserver |
| `test_ads.py`, `test_demo.py` | Verbindung und Beispiele gegen `fakeplc.py`, über echtes TCP |
| `test_camera.py` | Kameras: Abbildung, Schatten, HTTP, RTSP und der ganze Prozess. Braucht OpenGL, eine Grafikkarte ist nicht nötig |
| `test_plc.py` | Dateien in `plc/`: Format, Speicherlayout, Funktionen und beide Beispielprogramme. Ausgeführt von einem kleinen ST-Interpreter in `tests/st.py` |
| `test_twincat.py` | TwinCAT-Projekt in `Production_Sim-Demo/`: dieselben Dateien wie in `plc/`, alle Achsen verknüpft, die HMI-Seite passt zu `ST_Hmi`. Fehlt der Ordner, entfällt der Test |
| `test_docs.py` | Verweise, Tabellen und Beispiele in dieser Dokumentation |

Im Code sind Namen und Kommentare englisch, Texte für den Benutzer deutsch. SPS-Variablen tragen die üblichen Präfixe (`b`, `n`, `f`, `st`, …).

## 15. Lesereihenfolge

1. `model.py`: die Begriffe, auf denen alles aufbaut.
2. `sim.py`, zuerst `Sim.step`, dann `_attach` und `_update_world`.
3. `engine.py`: wie der Zyklus an TwinCAT und Browser hängt.
4. `ads.py`, zuerst `Link.read`, dann `NcPart` und `PlcPart`.
5. `server.py`, Klasse `Simulator`, und `Editor.change` in `editor.py`.
6. In der Oberfläche `store.ts`, `motion.ts`, dann `Viewport.ts`.
7. Für die Kameras `camera/station.py`, `studio.py`, dann `render.py`.
