# SPS-Programm

Ohne SPS-Programm bewegen sich schon alle Achsen, die mit der NC verknüpft sind ([`03_ads.md`](03_ads.md)). Dieses Kapitel beschreibt, wie die SPS Teile anhängt, Sensoren liest und die Lage aller Objekte bekommt.

> **Stand:** Die Bausteine und beide Beispielprogramme sind mit einem eigenen kleinen ST-Interpreter gegen die Simulation getestet, auch das Beispiel in §4. **In TwinCAT sind sie noch nicht übersetzt.**

## 1. Bausteine übernehmen

In XAE mit der rechten Maustaste auf das SPS-Projekt, **Hinzufügen → Vorhandenes Element…**, und alle Dateien aus `plc/Sim` auswählen. Nötig ist nur die Bibliothek `Tc2_Standard`.

| Datei | Inhalt |
|---|---|
| `GVL_Sim` | Schnittstelle zum Simulator |
| `GVL_SimConst` | `MAX_OBJ`: höchste Objektnummer (500, darf geändert werden). `VERSION`: Stand der Schnittstelle |
| `ST_SimCtrl`, `ST_SimObject`, `ST_SimPose` | Datentypen dazu |
| `FB_SimLink` | Überwacht die Verbindung, setzt Simulation und Ablauf gemeinsam auf den Anfang |
| `F_SimAttach`, `F_SimRelease` | Teil anhängen, loslassen |
| `F_SimPoseMul`, `F_SimPoseInv` und Hilfsfunktionen | Lagen verketten und umkehren |

## 2. Die Schnittstelle GVL_Sim

Jedes Objekt steht unter seiner Nummer in `GVL_Sim.aObj`. Die Nummer zeigt der Simulator oben rechts in den Eigenschaften.

**Zustände eines Objekts** (schreibt der Simulator):

| Variable | Bedeutung |
|---|---|
| `bExists` | Ist in der Szene. Teile aus Magazinen kommen und gehen |
| `bAttached`, `nParent` | Angehängt, und woran es sich gerade mitbewegt (0 = Welt) |
| `stPose` | Lage in mm und Grad: `fX`, `fY`, `fZ`, `fU` (um Z), `fV` (um Y), `fW` (um X). Bezogen auf die Welt oder das im Simulator gewählte Objekt |
| `bInPos` | Achse mit eigenem Tempo, zum Beispiel ein Greiferfinger: angekommen |
| `bDetect`, `nObject` | Sensor: belegt, und durch welches Teil. Magazin: `nObject` ist das nächste Teil, 0 = leer |
| `nCount` | Zahl der angehängten Teile, bei Magazinen die noch vorhandenen |
| `bMountOk`, `fMountDev` | Montageprüfung: sitzt richtig, Abstand vom Sollplatz in mm |
| `bCollision` | Berührt gerade etwas |
| `nError` | 1 = `AttachedTo` gibt es nicht, 2 = die Kette würde sich zum Kreis schließen, 3 = Achsstellung mit den Maßen der Kinematik nicht möglich (an ihrem ersten Objekt und am Flansch), 4 = Achse unter ihrem Minimum oder über ihrem Maximum |
| `sName` | Name im Simulator |

**Befehle an ein Objekt** (schreibt die SPS):

| Variable | Bedeutung |
|---|---|
| `bAttach`, `AttachedTo` | TRUE = hängt an Objekt `AttachedTo`. FALSE = loslassen |
| `bRemove` | Steigende Flanke: mit allem, was daran hängt, aus der Szene nehmen. `FB_SimLink` setzt es zurück, sobald das Objekt weg ist |
| `bRefill` | Magazin, steigende Flanke: freie Plätze auffüllen |

**Der Simulator als Ganzes**, `GVL_Sim.stCtrl`:

| Variable | Richtung | Bedeutung |
|---|---|---|
| `bLive` | → SPS | Live-Betrieb: Achsen und Befehle wirken |
| `bCollision` | → SPS | Irgendwo gibt es gerade eine Kollision |
| `nLifeCount` | → SPS | Zählt die Zyklen des Simulators |
| `nVersion` | → SPS | Stand der Schnittstelle, muss zu `GVL_SimConst.VERSION` passen |
| `bReset` | → Simulator | Steigende Flanke: alles zurück an den Anfang. Solange TRUE ist, wirken keine anderen Befehle |
| `bCycle` | → Simulator | Steigende Flanke: ein Produktionszyklus beginnt (für die Taktzeit) |

## 3. Verbindung überwachen

`FB_SimLink` einmal je Zyklus vor dem Ablauf aufrufen. Der Ablauf läuft nur, solange `bOk` TRUE ist:

- `bOk` kommt, nachdem die Simulation auf ihren Anfang zurückgegangen ist. Ablauf und Simulation beginnen also immer mit demselben Zustand.
- `bOk` fällt, wenn jemand im Browser auf **Bearbeiten** oder **Zurücksetzen** drückt oder die Verbindung länger als 500 ms fehlt. Dabei löscht der Baustein alle Befehle in `GVL_Sim`.
- `sInfo` nennt den Grund als Text.
- `bRestart` lässt den Ablauf selbst von vorn beginnen: auf TRUE setzen, bis `bOk` fällt. Das wirkt wie **Zurücksetzen** im Browser.

Außerdem nimmt der Baustein die Befehle an Objekte zurück, die gerade nicht in der Szene sind. Erscheint ein verbrauchtes Teil wieder im Magazin, beginnt es deshalb ohne alten Befehl. Der Ablauf muss dafür nichts tun.

Ohne `bOk` gehört der Ablauf in seinen ersten Schritt, wie im Beispiel unten.

## 4. Teile anhängen

Regeln:

- Jedes Objekt kann an **jedem** anderen hängen: ein Teil am Greifer, danach am Werkstückträger oder an einem anderen Teil. Ein fertiges Produkt ist eine Kette, zum Beispiel Gehäuse ← Platinenhalter ← Platine.
- Beim Anhängen und Loslassen **bleibt das Teil genau dort, wo es ist**. Es rastet nicht ein. Steht der Greifer 2 mm daneben, bleibt das Teil 2 mm daneben, und die Montageprüfung meldet es.
- **Umhängen** geht direkt: neues Ziel angeben, vorher loslassen ist nicht nötig.
- **Loslassen** mit `F_SimRelease`, oder mit `F_SimAttach` an `E_SimObj.World`.

Beispiel: ein Gehäuse aus dem Tray nehmen und auf den Werkstückträger setzen. Die Fahrbefehle sind weggelassen.

```iecst
PROGRAM MAIN
VAR
    fbLink : FB_SimLink;  // connection to the simulator
    nStep  : INT;         // step of the sequence
    nPart  : UINT;        // number of the part in the gripper
END_VAR
fbLink();
IF NOT fbLink.bOk THEN
    nStep := 0;           // the simulation begins with its layout again, so does the sequence
ELSE
    CASE nStep OF
    0:  // which part is the next one?
        nPart := GVL_Sim.aObj[E_SimObj.Tray_Gehaeuse].nObject;
        IF nPart > 0 THEN
            nStep := 10;
        END_IF

    10: // move to GVL_Sim.aObj[nPart].stPose, close the gripper
        nStep := 20;

    20: // from now on the part moves with the gripper
        IF F_SimAttach(nPart, E_SimObj.Greifer) THEN
            nStep := 30;
        END_IF

    30: // move to the workpiece carrier
        nStep := 40;

    40: // from now on the part moves with the workpiece carrier
        IF F_SimAttach(nPart, E_SimObj.Werkstuecktraeger) THEN
            nStep := 50;
        END_IF

    50: // open the gripper, move up
        nStep := 60;
    END_CASE
END_IF
```

`F_SimAttach` in jedem Zyklus aufrufen, bis es TRUE liefert. Das dauert wenige Zyklen. Es setzt `AttachedTo` und `bAttach` und prüft, ob `nParent` dem Ziel entspricht. `bAttached` allein genügt beim Umhängen nicht, denn es ist schon vorher TRUE.

## 5. Wann ist ein Zustand aktuell?

Zwischen Schreiben und Antwort liegt ein Weg hin und zurück. Wer eine Variable setzt und sofort den Zustand liest, sieht noch den alten. Deshalb den Zähler merken und **zwei Zählschritte** warten:

```iecst
12: // close the gripper
    fGripper := 44.0;
    nStamp := GVL_Sim.stCtrl.nLifeCount;
    nStep := 13;

13: // bInPos knows the new value after two counts
    IF GVL_Sim.stCtrl.nLifeCount - nStamp >= 2 AND GVL_Sim.aObj[E_SimObj.Finger_links].bInPos THEN
        nStep := 14;
    END_IF
```

`nStamp` ist ein `UDINT`. Die Differenz stimmt auch dann, wenn der Zähler überläuft. `F_SimAttach` und `F_SimRelease` brauchen das nicht, sie prüfen die Rückmeldung selbst.

## 6. Magazine, Sensoren, Taktzeit

| Aufgabe | So geht es |
|---|---|
| Nächstes Teil holen | `nObject` des Magazins ist die Nummer des Teils, dessen `stPose` seine Lage. Keine festen Koordinaten nötig |
| Magazin leer | `nObject = 0`. Automatisches Nachfüllen ist im Simulator einstellbar, sonst Flanke an `bRefill` |
| Sensor lesen | `bDetect`, oder eine beliebige BOOL-Variable, die im Simulator beim Sensor eingetragen ist |
| Fertiges Produkt abgeben | Teilesenke im Simulator, oder Flanke an `bRemove` beim untersten Teil der Kette |
| Warten, bis das Produkt weg ist | `nCount = 0` beim Werkstückträger. Nicht `bExists` eines Teils abfragen: Dasselbe Teil kann mit derselben Nummer schon wieder im Magazin liegen |
| Montage prüfen | `bMountOk`, zwei Zählschritte nach dem Anhängen |
| Taktzeit messen | `GVL_Sim.stCtrl.bCycle` am Anfang jedes Zyklus auf TRUE, später wieder auf FALSE |

Impulse an `bCycle`, `bRefill` und `bRemove` müssen mindestens zwei Zählschritte von `nLifeCount` lang stehen, sonst kann der Simulator sie übersehen. Umgekehrt hält er kurze Zustände mindestens 0,1 s: Ein entferntes Teil bleibt so lange verschwunden, eine Teilesenke meldet so lange.

## 7. Lagen und Bezugssysteme

In den Eigenschaften unter **In der SPS → Lage (stPose) bezogen auf** wird je Objekt der Bezug gewählt. Für alles, was ein Roboter anfahren soll, ist das sein Objekt **MCS**. Die Koordinaten passen dann ohne Umrechnung zur Transformation. Teile eines Magazins übernehmen dessen Einstellung. Sind in TwinCAT MCS-Offset oder Werkzeug eingetragen, hilft [`07_kinematiken.md`](07_kinematiken.md) §7.

```iecst
// gripper 10 mm above the origin of the part, turned like the part
stGrip.fZ := 10.0;
stGoal := F_SimPoseMul(GVL_Sim.aObj[nPart].stPose, stGrip);
```

`F_SimPoseMul(A, B)` liefert B, gegeben im System A, im System von A. `F_SimPoseInv(A)` kehrt eine Lage um. Gerechnet wird mit Rz(U) · Ry(V) · Rx(W).

## 8. Nummern der Objekte

Im Simulator nichts auswählen und rechts **E_SimObj.TcDUT** herunterladen. Die Datei enthält alle Namen als Aufzählung, Umlaute werden umschrieben: aus „Tray Gehäuse“ wird `E_SimObj.Tray_Gehaeuse`. Hinter jedem Namen steht als Kommentar, was das Objekt ist und woran es hängt. Nach dem Einfügen oder Umbenennen von Objekten die Datei neu holen. Einmal vergebene Nummern ändern sich nie.

Teile aus Magazinen stehen nicht darin. Ihre Nummer liefert das Magazin im Betrieb mit `nObject`, und nur diese Nummern werden wieder benutzt, wenn ein Magazin gelöscht oder verkleinert wurde.

## 9. Beispielprogramme

| Ordner | Projekt im Simulator | Inhalt |
|---|---|---|
| `plc/LinksRechts` | „Links nach rechts“ | ein Roboter setzt sechs Teile um, eine einzige Schrittkette. **Zum Einstieg**, mit fertigem TwinCAT-Projekt und HMI-Seite, Anleitung in [`10_beispiel_links_rechts.md`](10_beispiel_links_rechts.md) §3 |
| `plc/Demo` | Demo-Zelle | Roboter und Linearachse arbeiten gleichzeitig, mit Magazinen und Teilesenke, vier Teile je Gerät. Im Test dauert ein Gerät etwa 11 s |

Beide brauchen zusätzlich `plc/Robot`. So geht es mit der Demo-Zelle:

1. **SPS-Projekt:** Bibliotheken `Tc2_Standard` und `Tc2_MC2`, Task mit 10 ms. Das leere `MAIN` löschen, dann alle Dateien aus `plc/Sim`, `plc/Robot` und `plc/Demo` hinzufügen.
2. **NC-Achsen** anlegen, Namen genau so:

   | Achse | Einheit | Tempo, Beschleunigung mindestens | verknüpfen mit |
   |---|---|---|---|
   | `Roboter A1` … `Roboter A6` | ° | 540 °/s, 2700 °/s² | `MAIN.aRobot[1]` … `MAIN.aRobot[6]` |
   | `Linearachse` | mm | 900 mm/s, 4000 mm/s² | `MAIN.stShuttle` |

   Verknüpft wird bei der Achse unter **Settings → Link To PLC…**
3. **Aktivieren, einloggen, starten.**
4. **Simulator** mit `./start.sh --demo` starten. Im Verbindungsfenster statt `127.0.0.1` die Adresse des TwinCAT-Rechners eintragen und auf **Live** schalten.

Der Ablauf steht in `MAIN` in den Aktionen `RobotSequence` und `ShuttleSequence`. `MAIN.sInfo` nennt den Grund, wenn er steht. **Zurücksetzen** im Browser beginnt von vorn und quittiert dabei auch Fehler der NC-Achsen.

`FB_DemoRobot` ersetzt hier eine Transformation. Er rechnet die Achswinkel für einen senkrecht nach unten zeigenden Greifer und fährt nur PTP, also keine Geraden. Sein Eingang `fOverride` stellt das Tempo in Prozent ein, bei 0 steht der Roboter. Für die Beispiele genügt das, für einen echten Roboter ist er nicht gedacht.

## 10. Kartesisch fahren

Für Geraden und Kreise im Raum gibt es in TwinCAT die Transformationen TF5111 (einfache ebene Typen), TF5112 (SCARA, Delta, Tripod, Seilroboter, …) und TF5113 (6-Achs-Roboter, Hexapod, 5-Achs-Portale). Für jeden ihrer Typen hat der Simulator eine Vorlage mit denselben Maßen, derselben Nullstellung und einem Objekt **MCS** am Ursprung der Maschinenkoordinaten.

- Verknüpft bleiben die ACS-Achsen, im Simulator ändert sich durch die Transformation nichts.
- **Flanschlage kopieren** liefert die Vergleichswerte zu einer Achsstellung.
- Wie Rechnung und Bewegung verglichen werden, steht in [`05_inbetriebnahme.md`](05_inbetriebnahme.md) Stufe 6.

TF5113 liefert Beckhoff aus rechtlichen Gründen nicht mit dem Paket TF5400 aus. Man fragt es beim Vertrieb an ([Handbuch TF5110–TF5113](https://download.beckhoff.com/download/document/automation/twincat3/TF5110-TF5113_TC3_Kinematic_Transformation_EN.pdf)).

## 11. Speicherlayout

Der Simulator greift über feste Abstände zu. Die Strukturen haben keine Lücken und hängen nicht vom Pack-Mode ab. Wer sie ändert, muss `backend/prodsim/plcif.py` mitändern und `VERSION` auf beiden Seiten hochzählen. `backend/tests/test_plc.py` vergleicht beide.

| Struktur | Größe | Zustände | Befehle |
|---|---|---|---|
| `ST_SimCtrl` | 16 Byte | 0 … 7 | 8 … 15 |
| `ST_SimObject` | 112 Byte | 0 … 103 | 104 … 111 |

Bei 500 Objekten belegt `GVL_Sim` 56 kB. Der Simulator schreibt nur Zustände, die sich geändert haben.
