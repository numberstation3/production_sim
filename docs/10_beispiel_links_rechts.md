# Beispiel: Links nach rechts

Ein Roboter nimmt sechs Teile von der linken Ablage und setzt sie rechts auf ihre Plätze. Zwei Kameras sehen zu: Eine hängt fest über der linken Ablage, die andere fährt am Greifer mit. Sind alle Teile rechts, liegen sie nach einer Pause wieder links, und der Ablauf beginnt von vorn.

Das Beispiel ist klein gehalten: sechs NC-Achsen, eine BOOL-Variable für den Greifer, eine Schrittkette. Es eignet sich deshalb als **erster Versuch mit TwinCAT** und als Vorlage für eigene Abläufe.

> **Stand:** Ohne TwinCAT geprüft. Das SPS-Programm lief dafür in einem eigenen kleinen ST-Interpreter gegen die Simulation: Alle Teile saßen genau auf ihrem Platz, ohne Kollision, auch bei sechs zufälligen Anordnungen der Teile. **In TwinCAT ist es noch nicht übersetzt.**

![Der Roboter setzt das zweite Netzteil ab, rechts das Livebild der festen Kamera](bilder/links_rechts.png)

## 1. Ohne TwinCAT starten

```
./start.sh --demo umsetzen
```

Läuft der Simulator schon, geht es auch im Browser: auf den Projektnamen klicken und unter **Beispiele** bei „Links nach rechts“ auf **Starten** drücken. Eine nachgebildete Steuerung fährt den Ablauf, eine Runde dauert 24 s.

Zum Ausprobieren:

1. **Kameras:** Links `Kamera oben` oder `Kamera am Greifer` anklicken. Rechts erscheint das Livebild. Der Knopf darunter, zum Beispiel `localhost:8101`, öffnet es in einem eigenen Browserfenster.
2. **Taktzeit:** Oben **Aufnehmen**, eine halbe Minute warten, **Aufnahme beenden**. Jedes Teil zählt als ein Zyklus von etwa 3,5 s. Beim letzten Teil einer Runde kommen die Fahrt in die Grundstellung und die Pause dazu.
3. **Teile verschieben:** Auf **Bearbeiten** schalten, links ein Teil verschieben oder drehen, zurück auf **Live**. Der Roboter greift am neuen Platz, denn das Programm liest die Lage aus dem Simulator.

## 2. Was in der Zelle steht

| Nr. | Objekt | Bemerkung |
|---|---|---|
| 1 | `Arbeitstisch` | 1300 × 900 mm |
| 2 … 9 | `Roboter`, `MCS`, `A1` … `A6` | 6-Achs-Roboter mit den Maßen der Vorlage |
| 10 … 13 | `Greifer`, `Finger links`, `Finger rechts`, `TCP` | öffnet auf 56 mm, schließt auf 40 mm |
| 14, 15 | `Ablage links`, `Ablage rechts` | rechts 2 × 3 Plätze im Abstand 90 × 70 mm |
| 16 … 21 | `Netzteil 1`, `Netzteil 2`, `Relais 1`, `Relais 2`, `Drehgeber 1`, `Drehgeber 2` | dort, wo sie gegriffen werden, 40 mm breit. Nullpunkt in der Mitte der Unterseite |
| 22 | `Kamerahalter` | |
| 23 | `Kamera oben` | 600 mm über der linken Ablage, Port 8101 |
| 24 | `Kamera am Greifer` | am Flansch, mit Ringlicht, Port 8102 |

- Die Lagen aller Teile und Ablagen sind auf das **MCS** des Roboters bezogen. Das Programm fährt sie deshalb ohne Umrechnung an.
- Jedes Teil hat eine Montageprüfung. `bMountOk` wird TRUE, sobald es richtig auf seinem Platz sitzt.

## 3. Mit TwinCAT

Voraussetzungen: Die ADS-Route antwortet ([`05_inbetriebnahme.md`](05_inbetriebnahme.md) Stufe 2), und an den NC-Achsen hängen keine echten Antriebe.

1. **SPS-Projekt:** Ein Standardprojekt mit den Bibliotheken `Tc2_Standard` und `Tc2_MC2` anlegen, Task mit 10 ms. Das leere `MAIN` löschen. Dann alle Dateien aus diesen drei Ordnern hinzufügen:

   | Ordner | Inhalt |
   |---|---|
   | `plc/Sim` | Schnittstelle und Bausteine, für jedes Projekt gleich |
   | `plc/Robot` | `FB_DemoRobot`: fährt die sechs Achsen |
   | `plc/LinksRechts` | `MAIN` mit dem Ablauf, `E_SimObj` mit den Objektnummern |

2. **NC-Achsen:** Sechs Achsen `Roboter A1` … `Roboter A6` anlegen, Einheit °, mindestens 540 °/s und 2700 °/s². Jede unter **Settings → Link To PLC…** mit `MAIN.aRobot[1]` … `MAIN.aRobot[6]` verknüpfen.
3. **Aktivieren, einloggen, starten.**
4. **Simulator:** Das Beispiel wie in §1 starten. Oben rechts das Verbindungsfenster öffnen, statt `127.0.0.1` die IP-Adresse des TwinCAT-Rechners eintragen, dazu die AmsNetId. Auf **Live** schalten.

| Nr | Prüfung | Erwartung |
|---|---|---|
| 1 | Verbindungsfenster | Vier Haken, „6 Achsen gefunden, 6 verknüpft“ |
| 2 | `MAIN.fbLink.bOk` | TRUE kurz nach dem Umschalten auf **Live** |
| 3 | Roboter | Fährt in die Grundstellung und holt das erste Netzteil |
| 4 | `MAIN.nIndex` | Zählt von 1 bis 6. Im Test dauerte eine Runde 19 s |
| 5 | **Meldungen** | Keine Kollision |

Steht der Ablauf, nennt `MAIN.sInfo` den Grund. Meldet eine NC-Achse einen Fehler, ihn in XAE quittieren und im Browser **Zurücksetzen** drücken.

## 4. So arbeitet das SPS-Programm

`MAIN` besteht aus drei Teilen: `fbLink` überwacht die Verbindung, die Schrittkette `nStep` bestimmt den Ablauf, und `fbRobot` fährt die Achsen.

| Schritt | Was geschieht | Weiter, wenn |
|---|---|---|
| 0 | Greifer auf, Roboter in Grundstellung | der Roboter dort ist |
| 10 | Ziel berechnen: Lage des Teils, Greifermitte 14 mm über der Unterseite | sofort |
| 11, 12 | 70 mm über das Teil, dann hinunter | der Roboter dort ist |
| 13 | Greifer schließen | der Finger steht (`bInPos`, siehe [`04_sps.md`](04_sps.md) §5) |
| 14 | Teil an den Greifer hängen | `F_SimAttach` TRUE liefert |
| 15 | Teil anheben | der Roboter oben ist |
| 20 | Ziel berechnen: Platz auf der rechten Ablage | sofort |
| 21, 22 | über den Platz, dann hinunter | der Roboter dort ist |
| 23 | Teil an die rechte Ablage hängen | `F_SimAttach` TRUE liefert |
| 24 | Greifer öffnen | der Finger steht |
| 25 | Roboter hoch | er oben ist. Danach das nächste Teil ab Schritt 10, nach dem sechsten Schritt 30 |
| 30 | Grundstellung | der Roboter dort ist |
| 40 | 3 s Pause | die Zeit um und `bRepeat` TRUE ist |
| 41 | Alles zurück nach links | `bOk` fällt. Danach beginnt Schritt 0 |

Diese drei Dinge lassen sich in eigene Programme übernehmen:

- **Keine festen Koordinaten für Teile und Ablage.** Der Griffpunkt ist nur gegenüber dem Teil festgelegt. Liegt das Teil anders, ändert sich das Ziel von selbst mit, auch die Drehung:

  ```iecst
  stGrip.fZ := GRIP;
  stGoal := F_SimPoseMul(GVL_Sim.aObj[nPart].stPose, stGrip);
  ```

- **Die Reihenfolge beim Greifen und Ablegen.** Greifen: erst den Greifer schließen, dann das Teil an ihn hängen. Ablegen: erst das Teil an die Ablage hängen, dann den Greifer öffnen.
- **Neu beginnen.** Mit `fbLink(bRestart := …)` gehen Simulation und Ablauf gemeinsam an den Anfang. `MAIN.bRepeat` auf FALSE schaltet das ab, dann bleibt der Roboter nach einer Runde stehen.

`FB_DemoRobot` rechnet die Achswinkel selbst und fährt nur PTP. Für einen echten Roboter gehört an seine Stelle eine Transformation, siehe [`04_sps.md`](04_sps.md) §10.

## 5. Kameras und Bildverarbeitung

![Links die feste Kamera, rechts die Kamera am Greifer kurz vor dem Greifen](bilder/links_rechts_kameras.png)

Beide Bilder gibt es im Browser, als Einzelbild und als Videostrom über HTTP und RTSP, siehe [`08_kameras.md`](08_kameras.md) §4. Die feste Kamera hat die Adresse `http://localhost:8101/`, die am Greifer `http://localhost:8102/`.

**Relais im Bild finden.** [`examples/pick.py`](../examples/pick.py) sucht die Platinen der Demo-Zelle. In einer Kopie davon genügen für die beiden blauen Relais drei andere Werte:

| Wert | in `pick.py` | für die Relais |
|---|---|---|
| `HEIGHT`, Höhe der Oberseite | `814.6` | `-278.0` |
| Farbgrenzen in `boards` | `(60, 90, 40), (95, 255, 255)` | `(100, 120, 150), (115, 255, 255)` |
| kleinste Fläche in `boards` | `20_000` | `5_000` |

Vor dem Aufruf auf **Bearbeiten** schalten, dann liegen alle Teile links und der Roboter steht nicht im Bild. Das Ergebnis:

```
X  302.11   Y -395.81   U -75.00°
X   98.36   Y -297.89   U -35.04°
```

In Wahrheit liegen die Relais bei 302 / −396 und 98 / −298, die Abweichung ist also kleiner als 0,4 mm. Was dabei zu beachten ist:

- Die Koordinaten zählen ab dem **MCS** des Roboters, weil die Kamera darauf bezogen ist. Die SPS kann sie direkt anfahren. Auch `HEIGHT` zählt ab dort.
- Die Grenze `150` lässt nur die hell beleuchtete Oberseite gelten. Mit einem kleineren Wert zählen Seitenflächen mit, und die Mitte liegt bis zu 2 mm daneben.
- Die Relais sind quadratisch. Ihr Winkel ist deshalb nur bis auf Vielfache von 90° bestimmt: Das zweite steht in Wahrheit auf 55°, nicht auf −35°.

**Vom Bild zum Griff.** Zwei Stellen in `MAIN` fragen bisher den Simulator:

| Schritt | Bisher | Mit Bildverarbeitung |
|---|---|---|
| 10 | Lage aus `GVL_Sim.aObj[nPart].stPose` | X, Y und U aus dem Bild, zum Beispiel über ADS in eine Variable vom Typ `ST_SimPose` geschrieben. Dazu Z = −312, die Oberseite der linken Ablage |
| 14 | `nPart` aus der Liste `PARTS` | Nummer des Teils zwischen den Fingern. Dafür im Simulator einen **Bereichssensor** mit 20 × 20 × 10 mm einfügen, am `TCP` befestigen und die Lage auf 0 / 0 / 0 stellen. Er meldet das Teil in `nObject` |

## 6. Eigene Änderungen

| Vorhaben | Was zu tun ist |
|---|---|
| Teile links anders hinlegen | Unter **Bearbeiten** verschieben oder um Z drehen. Zwischen den Mitten zweier Teile mindestens 85 mm lassen, dann stoßen die Finger nirgends an |
| Rechte Ablage verschieben | Ebenso. Die Plätze wandern mit |
| Eigene CAD-Teile verwenden | STEP-Datei importieren, Nullpunkt in die Mitte der Unterseite legen, unter **In der SPS** das `MCS` als Bezug wählen. `E_SimObj.TcDUT` neu holen und den Namen in `PARTS` eintragen |
| Andere Breite greifen | Beim Greifer unter **Maße** Öffnung und Hub ändern |
| Mehr oder weniger Teile | Länge von `PARTS` und `LAST` ändern, in Schritt 20 die Plätze anpassen |

Die nachgebildete Steuerung kennt nur die sechs Teile unter ihren Namen. Mit anderen Teilen läuft nur das SPS-Programm.
