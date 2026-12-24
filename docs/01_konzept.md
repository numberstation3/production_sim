# Konzept

## 1. Ziel und Abgrenzung

Die Produktion kleiner Elektronikgeräte soll sich vor dem Aufbau der Anlage durchspielen lassen: mit den echten CAD-Daten, dem echten SPS-Programm und den echten NC-Bewegungen.

| Der Simulator macht | Der Simulator macht nicht |
|---|---|
| Kinematik: Aus Achswerten wird die Lage aller Körper | Bahnplanung und Rücktransformation. Beides ist Sache der NC |
| Verkettung: Angehängte Teile bewegen sich mit | Physik. Teile fallen nicht und verrutschen nicht |
| Sensoren, Kollisionen, Montageprüfung, Taktzeit | Nachbildung einer herstellerspezifischen Robotersteuerung |
| Kamerabilder für die Bildverarbeitung | Bildverarbeitung |

## 2. Datenfluss

```
 TwinCAT                                   Simulator                       Browser
┌──────────────────┐  Achspositionen     ┌──────────────────────┐
│ NC   (Port 501)  │ ──────────────────► │ Simulation (Python)  │  Lagen    ┌────────────┐
├──────────────────┤  bAttach,           │  Achsen, Verkettung, │ ────────► │ 3D-Ansicht │
│ SPS  (Port 851)  │  AttachedTo, …      │  Sensoren, Magazine, │ WebSocket │ Bedienung  │
│  GVL_Sim         │ ──────────────────► │  Kollision, Montage  │ ◄──────── │ Taktzeit   │
│                  │ ◄────────────────── │                      │  Aufbau   └────────────┘
└──────────────────┘  Lagen, Sensoren, … └──────────────────────┘
              ADS (TCP 48898)
```

Der Browser zeigt nur an. Die Simulation läuft auch ohne ihn weiter, und mehrere Browser können gleichzeitig zusehen. Virtuelle Kameras sehen auf demselben Weg zu wie ein Browser und geben ihr Bild an die Bildverarbeitung weiter, siehe [`08_kameras.md`](08_kameras.md).

## 3. Ein Rechenzyklus

Voreingestellt sind 10 ms. Die Reihenfolge ist wichtig:

1. **SPS lesen, dann NC lesen.** Meldet die NC das Ende einer Bewegung und hängt die SPS daraufhin ein Teil an, sind die gelesenen Achswerte dadurch mindestens so neu wie der Befehl. Das Teil wird am Ziel angehängt und nicht kurz davor.
2. **Achsen setzen:** Position = Faktor × Wert + Versatz.
3. **Lagen rechnen**, entlang jeder Kette von oben nach unten.
4. **Befehle ausführen:** anhängen, loslassen, entfernen, nachfüllen. Ein Teil bleibt dabei stehen, wo es ist. Was im letzten Zyklus in einer Teilesenke lag, verschwindet jetzt.
5. **Sensoren** auswerten, alle 50 ms auch die **Kollisionen**.
6. **Montageprüfung:** Lage jedes Teils zu seinem Sollplatz.
7. **Schreiben:** geänderte Zustände an die SPS, bis zu 50 Bilder je Sekunde an die Browser.

Gemessen auf einem Rechner mit 8 Kernen: 0,8 ms Rechenzeit je Zyklus bei 133 Objekten, dazu 0,3 ms ADS-Austausch mit der nachgebildeten Steuerung. Mit 450 Objekten und sechs Robotern in Bewegung sind es 3,5 ms. Mit echtem TwinCAT kommt die Laufzeit im Netz dazu.

## 4. Aufbau des Programms

Das Backend in Python rechnet und spricht mit TwinCAT, die Oberfläche in TypeScript zeigt an und bedient. Module, Threads, Schnittstellen und ein Beispiel für eine eigene Kinematik stehen in [`06_programmaufbau.md`](06_programmaufbau.md).

## 5. Entscheidungen

| Entscheidung | Grund |
|---|---|
| **Achswerte direkt aus der NC** (Port 501), nicht über Variablen in der SPS | Kein SPS-Code nötig. Es bewegt sich auch, was von Hand, per NCI oder mit einer Transformation gefahren wird |
| Verknüpfung über den **Namen** der NC-Achse | Achs-IDs verschieben sich, wenn im Projekt Achsen dazukommen |
| Zusätzlich beliebige **SPS-Variablen** als Quelle | Für Zylinder und Greifer, die an einem Ausgang hängen und keine NC-Achse haben |
| **Ein Feld für alle Objekte**, Index = Objektnummer | Jedes Objekt lässt sich gleich ansprechen und an jedes andere hängen. Nummern werden nie neu vergeben, ein SPS-Programm greift also nicht plötzlich auf ein anderes Objekt zu. Nur Magazinteile übernehmen Nummern früherer Magazinteile, denn die SPS erfährt sie immer vom Magazin |
| **`bAttach` und `AttachedTo`** getrennt, Bestätigung mit `bAttached` und `nParent` | Der Befehl ist ein Zustand und kein Impuls. Nichts geht verloren, wenn die Verbindung kurz ausfällt. `nParent` zeigt auch beim Umhängen von Greifer auf Produkt, dass es geschehen ist |
| **Kurze Zustände dauern mindestens 0,1 s:** Ein Teil bleibt so lange verschwunden, eine Teilesenke meldet so lange | Auch eine SPS-Task, die langsamer läuft als der Simulator, bekommt sie mit |
| **Aufbau und Laufzeit getrennt** | Der Live-Betrieb ändert die gespeicherte Zelle nie. **Zurücksetzen** führt immer zum selben Anfang |
| Lage wahlweise **relativ zu einem Bezugsobjekt** | Mit dem MCS des Roboters als Bezug stehen in `stPose` direkt die Koordinaten für die Transformation |
| Drehungen **U, V, W um Z, Y, X** (Rz · Ry · Rx) | Dieselbe Regel nach DIN 9300, die Beckhoff in der Kinematic Transformation voreingestellt hat |
| **Alle Typen der TwinCAT Kinematic Transformation** als Vorlage, mit denselben Maßen, Nullstellungen und Drehrichtungen | Dieselben Zahlen gelten in TwinCAT und im Simulator. Was er nicht kennt, lässt sich ergänzen |
| Geschlossene Kinematiken (Delta, Hexapod, …) werden **vorwärts gerechnet**, von den Motoren zum Flansch | Nur die Achswerte kommen aus der NC. Die Rückrechnung bleibt bei TwinCAT, sonst würde sich der Simulator selbst bestätigen |
| Ein Projekt speichert von einer Kinematik nur **Typ und Maße** | Sie wird bei jedem Laden neu gebaut. Eine Korrektur am Typ wirkt damit auch in vorhandenen Projekten |
| **Jede Kamera ist ein Gerät im Netz**, mit HTTP und RTSP auf einem Port | Jedes Bildverarbeitungsprogramm kann sie lesen, ohne etwas vom Simulator zu wissen. Später tritt die echte Kamera an ihre Stelle |
| **Die Kamera ist ein Objekt**, ihr Koordinatensystem das der Optik | Befestigen, bewegen und in der SPS ablesen geht wie bei jedem Objekt. Ihre Lage sind die extrinsischen Parameter |
| Kamerabilder rechnet ein **eigener Prozess** und nicht der Browser | Der Rechenzyklus wird nicht gestört, die Größe des Fensters spielt keine Rolle, und es geht auch ohne offenen Browser |
| **Python** im Backend | OpenCASCADE für STEP, FCL für Kollisionen und pyads für ADS sind dort verfügbar |
| **Nachgebildete Steuerung auf Protokollebene** (AMS/TCP) | Demo und Tests laufen durch denselben ADS-Code wie der Betrieb mit TwinCAT |

## 6. Grenzen

- **Kein Echtzeitsystem.** Der Zyklus schwankt um einige Millisekunden. Gemessene Taktzeiten sind auf etwa zwei Zyklen genau (20 ms), Bahnen auf den Weg, den das Teil in einem Zyklus zurücklegt.
- **Geschlossene Kinematiken nur als Vorlage.** Jedes Objekt hat genau ein übergeordnetes. Eine Kette, die sich schließt, lässt sich deshalb nicht aus einzelnen Achsen zusammenstecken. Eigene Typen kommen mit wenigen Zeilen Python dazu ([`06_programmaufbau.md`](06_programmaufbau.md) §12).
- **Kollisionen** werden zwischen Oberflächen geprüft. Ein Teil, das vollständig in einem anderen steckt, ohne es zu berühren, fällt nicht auf.
- **Kamerabilder** sind geometrisch genau, aber einfacher als Fotos: matte Flächen, einfaches Licht, alles scharf ([`08_kameras.md`](08_kameras.md) §10).
- Die SPS sieht höchstens `MAX_OBJ` Objekte (500, einstellbar).

## 7. Ideen für später

- **Erreichbarkeit:** Punkte einfärben, die der Roboter nicht oder nur mit Achsgrenzen erreicht.
- **Punkte teachen:** Den Greifer im Browser ziehen und die Punkte in das SPS-Programm übernehmen.
- **Punkte und Koordinatensysteme aus der SPS** als Objekte anzeigen.
- **Robotermodelle** aus URDF-Dateien der Hersteller importieren.
- **Schneller als Echtzeit** mit der Usermode-Runtime und externer Zeitsteuerung (TC1702), zum Beispiel für Dauerläufe über Nacht.
- **Störungen einspielen:** fehlendes Teil, klemmender Greifer, Sensor defekt. So lässt sich die Fehlerbehandlung der SPS testen.
- **Montageprüfung aus CAD:** Die Sollplätze aus der STEP-Baugruppe des fertigen Produkts übernehmen.
