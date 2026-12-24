# Inbetriebnahme

Dieses Dokument bringt den Simulator Schritt für Schritt an eine Beckhoff-Steuerung: von der Demo ohne TwinCAT bis zur eigenen Zelle mit kinematischer Transformation. Einzelheiten stehen in [`02_bedienung.md`](02_bedienung.md) (Oberfläche), [`03_ads.md`](03_ads.md) (Verbindung) und [`04_sps.md`](04_sps.md) (SPS-Bausteine).

> **Stand:** Stufe 1 ist am laufenden Programm geprüft. Die Stufen 2 bis 5 sind gegen eine nachgebildete Steuerung durchgespielt, die auf Protokollebene antwortet. **Mit echtem TwinCAT ist noch keine Stufe gelaufen.** Was deshalb offen ist, steht am Ende unter „Offene Punkte“.

> ⚠ Der Simulator schreibt nie in die NC und kann keine Achse bewegen. Das SPS-Programm und der Handbetrieb in XAE können es. **Nur an einem TwinCAT-System arbeiten, an dem keine echten Antriebe hängen**, oder vorher bei jeder Achse *Simulation* einschalten (§3.1).

Die Inbetriebnahme läuft in Stufen, jede setzt die vorherige voraus. So ist bei einem Fehler immer nur eine Sache neu.

| Stufe | Inhalt | Fertig, wenn |
|---|---|---|
| 0 | Voraussetzungen | Software, Netz und Achsliste vollständig sind |
| 1 | Simulator allein | die Demo-Zelle Geräte baut |
| 2 | Verbindung zu TwinCAT | die ADS-Route antwortet |
| 3 | NC-Achsen | jede Achse im Browser dort steht, wo sie in der NC steht |
| 4 | SPS-Bausteine | die SPS ein Teil anhängen kann |
| 5 | Beispielprogramme (empfohlen) | ein Beispiel mit TwinCAT läuft |
| 6 | Kinematische Transformation (nur bei Bedarf) | TwinCAT und Simulator dieselbe Flanschlage rechnen |
| 7 | Eigene Zelle | der Ablauf ohne Kollision durchläuft |
| 8 | Abnahme | die Liste in Stufe 8 abgehakt ist |

---

## Stufe 0: Voraussetzungen

### 0.1 Software und Lizenzen

| Rechner | Nötig | Ab Stufe | Prüfen |
|---|---|---|---|
| Simulator | Linux, uv, Node.js ab 22.12, siehe [`00_getting_started.md`](00_getting_started.md) §4 | 1 | `./start.sh --help` zeigt die Hilfe |
| TwinCAT | TwinCAT 3.1 mit Kernel- oder Usermode-Runtime. Die Usermode-Runtime gibt es ab Build 4026 | 2 | Runtime im Run-Modus |
| TwinCAT | NC PTP | 3 | In XAE lässt sich unter **MOTION** eine NC-Konfiguration anlegen |
| TwinCAT | SPS mit `Tc2_Standard`, für die Beispiele auch `Tc2_MC2` | 4 | Leeres SPS-Projekt läuft |
| TwinCAT | TF5400 Advanced Motion Pack mit TF5111 oder TF5112. TF5113 liefert Beckhoff nur auf Anfrage | 6 | Der Typ lässt sich im Kinematik-Kanal einfügen |

Für Versuche genügen die 7-Tage-Testlizenzen (**SYSTEM → License**).

**Pakete bei Build 4026:** auf dem Engineering-Rechner `TF5000.NcPtp.XAE` und für Stufe 6 `TF5400.AdvancedMotionPack.XAE`. Bis TF5400 V3 braucht die Laufzeit zusätzlich `TF5000.NcPtp.XAR` und `TF5400.AdvancedMotionPack.XAR` in derselben Version. Ab V4.0.12 kommen die Teile beim Aktivieren von selbst auf das Zielsystem, es braucht dafür mindestens Build 4026.23.

**Usermode-Runtime:** Beckhoff nennt für NC-Achsen darin eigene Pakete, `TwinCAT.XARUM.NCPTP` und `TwinCAT.XARUM.AdvancedMotion`. Ob sie neben TF5400 V4 noch nötig sind, ist offen (siehe „Offene Punkte“).

### 0.2 Netzwerk

Diese vier Angaben vorher aufschreiben. Woher sie kommen, steht in [`03_ads.md`](03_ads.md) §2.

| Angabe | Beispiel (TwinCAT in einer VM) | Eigener Wert |
|---|---|---|
| IP-Adresse des Simulator-Rechners, vom TwinCAT-Rechner aus gesehen | `192.168.164.1` | |
| AmsNetId des Simulators | `192.168.164.1.1.1` | |
| IP-Adresse des TwinCAT-Rechners | `192.168.164.128` | |
| AmsNetId der Laufzeit | `199.4.42.250.1.1` | |

### 0.3 Achsliste

Eine Zeile je bewegter Achse. Beispiel:

| Achse im Simulator | Quelle in TwinCAT | Einheit | Bereich | Bemerkung |
|---|---|---|---|---|
| `Roboter`, A1 … A6 | NC-Achsen `Roboter A1` … `Roboter A6` | ° | ±180 | Nullstellung gestreckt nach oben |
| `Schlitten` | NC-Achse `Linearachse` | mm | 0 … 600 | |
| `Finger links`, `Finger rechts` | SPS-Variable `MAIN.bGreiferZu` | BOOL | 0 / 1 | keine NC-Achse |

Mit einer Transformation gehören Typ und Maße dazu. Die 24 Typen mit Achsen, Nullstellung und Ursprung stehen in [`07_kinematiken.md`](07_kinematiken.md).

---

## Stufe 1: Simulator allein

```
./start.sh --demo
```

| Nr | Prüfung | Erwartung |
|---|---|---|
| 1 | 3D-Ansicht | Roboter und Linearachse bauen Geräte zusammen, nichts wird rot |
| 2 | Anzeige oben rechts | „Demo-Steuerung“ mit etwa 10 ms |
| 3 | Anzeige anklicken | Vier Schritte mit Haken, darunter „7 Achsen gefunden, 7 verknüpft“ und „GVL_Sim mit 500 Objekten“ |
| 4 | Zeile unter den Schritten | Datenaustausch und Simulation zusammen deutlich unter 10 ms. Gemessen auf 8 Kernen: 0,3 bis 1 ms und 0,6 bis 0,8 ms |
| 5 | **Aufnehmen**, eine Minute warten, **Aufnahme beenden** | Taktzeit etwa 13 s, 0 Kollisionen |

Hält der Simulator die 10 ms nicht ein, ist der Rechner ausgelastet, zum Beispiel durch die TwinCAT-VM auf demselben Rechner. 20 ms Zykluszeit genügen für die meisten Abläufe.

`Strg+C` im Terminal beendet den Simulator.

---

## Stufe 2: Verbindung zu TwinCAT

In TwinCAT genügt hier ein beliebiges Projekt im **Run-Modus**, auch ein leeres.

1. Route und Firewall einrichten, siehe [`03_ads.md`](03_ads.md) §2.
2. `./start.sh` starten, auf den Projektnamen klicken und ein Projekt `Inbetriebnahme` anlegen.
3. Oben rechts auf **TwinCAT aus** klicken, IP-Adresse und AmsNetId eintragen, **Mit TwinCAT verbinden** einschalten.

![Das Verbindungsfenster, hier mit der Demo-Steuerung](bilder/verbindung.png)

| Nr | Schritt im Fenster | Erwartung in dieser Stufe |
|---|---|---|
| 1 | TwinCAT-Rechner | Haken, „192.168.164.128, TCP-Port 48898“ |
| 2 | ADS-Route | Haken, „199.4.42.250.1.1 antwortet (Run-Modus), eigene AmsNetId 192.168.164.1.1.1“ |
| 3 | NC-Achsen | „Keine NC gefunden. …“ ist hier in Ordnung |
| 4 | SPS-Programm | „Auf Port 851 läuft kein SPS-Programm“ ist hier in Ordnung |

Die Anzeige oben bleibt auf „TwinCAT getrennt“, solange es weder NC noch SPS gibt. Entscheidend sind die ersten beiden Haken. Fehlt einer, hilft die Fehlersuche in [`03_ads.md`](03_ads.md) §4. Vorher nicht weitermachen.

---

## Stufe 3: NC-Achsen

### 3.1 Eine Achse anlegen

In XAE:

1. Rechte Maustaste auf **MOTION → Neues Element hinzufügen… → NC/PTP NCI Configuration**. Fehlt der Knoten: rechte Maustaste auf das Projekt, **Show Hidden Configurations → Show MOTION Configuration**.
2. Rechte Maustaste auf **Axes → Neues Element hinzufügen… → Continuous Axis**, Name `Linearachse`.
3. **Settings:** Einheit `mm`. Kein Antrieb und kein Encoder verknüpft, dann rechnet TwinCAT die Achse simuliert. Hängt an der Achse schon Hardware, hier *Simulation* einschalten (ab Build 4026).
4. Konfiguration aktivieren, Run-Modus.

Im Simulator:

5. **Einfügen → Linearachse**, die Maße übernehmen.
6. In den Eigenschaften unter **Verknüpfung mit TwinCAT** die NC-Achse auswählen. Neben dem Feld erscheint der Wert aus TwinCAT.

### 3.2 Eine Achse prüfen

Oben auf **Live** schalten. In XAE bei der Achse unter **Online → Set** alle Freigaben setzen, dann mit den Handtasten fahren (F1/F2 zurück, F3/F4 vor) oder eine Zielposition eingeben und mit F5 starten.

| Nr | Prüfung | Erwartung |
|---|---|---|
| 1 | Achse von Hand fahren | Der Schlitten folgt ohne sichtbare Verzögerung |
| 2 | Zielposition 300 | Der Schlitten steht bei 300. **Stellung** in den Eigenschaften zeigt denselben Wert wie XAE |
| 3 | TwinCAT in den Config-Modus schalten | Alles bleibt stehen, oben erscheint „TwinCAT getrennt“ |
| 4 | Wieder Run-Modus | Die Verbindung kommt nach wenigen Sekunden von selbst |

### 3.3 Alle Achsen

1. Die übrigen Achsen aus der Achsliste anlegen. Gleiche Namen mit fortlaufender Nummer sparen Arbeit, zum Beispiel `Roboter A1` … `Roboter A6`.
2. Beim Roboter die erste Achse auswählen und **Übrige Achsen fortzählen** drücken.
3. Achsen ohne NC, zum Beispiel Zylinder, bekommen eine SPS-Variable, siehe [`03_ads.md`](03_ads.md) §6.
4. Bei jeder Achse **Minimum** und **Maximum** aus dem Datenblatt eintragen. Fährt die NC darüber hinaus, steht es unter **Meldungen**.

Danach **jede Achse einzeln** prüfen:

| Prüfung | Vorgehen | Wenn es nicht passt |
|---|---|---|
| Einheit | 90° oder 100 mm fahren | Einheit der Achse in TwinCAT ändern, sonst **Faktor** |
| Drehsinn | +10° fahren und mit der Maschine oder dem Datenblatt vergleichen | **Faktor** −1 |
| Nullpunkt | auf 0 fahren und vergleichen | **Versatz** |

> Mit einer Transformation bleiben Faktor 1 und Versatz 0. Dann muss die NC-Achse selbst so zählen, wie es das Beckhoff-Handbuch für den Typ vorgibt, denn TwinCAT rechnet mit demselben Wert. Die einzige Ausnahme steht in §6.3: Zeigt der Vergleich, dass eine Annahme des Simulators nicht stimmt, wird sie hier ausgeglichen.

### 3.4 Startwerte setzen

Manche Kinematiken haben bei 0 keine mögliche Stellung: Stewart-Plattform, Seilroboter, Schwenksäule, Tripods und Schere. Im Live-Betrieb bleiben ihre Teile dann stehen, und **Meldungen** nennt die Kinematik. Die NC-Achsen brauchen zuerst passende Werte. [`07_kinematiken.md`](07_kinematiken.md) §5 nennt sie, **Achswerte kopieren** im Simulator liefert sie für eigene Maße.

- **Von Hand:** bei jeder Achse unter **Functions → Set Actual Position** den Wert eintragen und setzen.
- **Im Programm**, einmal nach dem Einschalten der Achsen, mit `Tc2_MC2`:

```iecst
FOR i := 1 TO 6 DO
    fbSetPos[i](Axis := aCylinder[i], Execute := bSetStart, Position := 450.0);
END_FOR
```

`fbSetPos` ist ein Feld aus `MC_SetPosition`.

> ⚠ *Set Actual Position* verschiebt den Nullpunkt der Achse. An echten Antrieben gehört das zur Referenzfahrt und nicht hierher.

---

## Stufe 4: SPS-Bausteine

### 4.1 Einbinden

1. Alle Dateien aus `plc/Sim` in das SPS-Projekt übernehmen, siehe [`04_sps.md`](04_sps.md) §1. Bibliothek `Tc2_Standard`, Task mit 10 ms.
2. In `MAIN` zunächst nur die Verbindung aufrufen:

```iecst
PROGRAM MAIN
VAR
    fbLink : FB_SimLink;  // connection to the simulator
END_VAR
fbLink();
```

3. Projekt neu erstellen. Es dürfen keine Fehler erscheinen.
4. Aktivieren, einloggen, starten.

### 4.2 Verbindung prüfen

| Nr | Prüfung | Erwartung |
|---|---|---|
| 1 | Verbindungsfenster im Simulator | Vierter Schritt mit Haken: „SPS läuft, GVL_Sim mit 500 Objekten“ |
| 2 | Simulator unter **Bearbeiten** | `fbLink.bOk` = FALSE, `sInfo` = 'The simulator is not in live mode' |
| 3 | Auf **Live** schalten | `bOk` = TRUE nach wenigen Zyklen, `sInfo` = 'Running' |
| 4 | `GVL_Sim.aObj[1]` in der Online-Ansicht | `sName` zeigt den Namen aus dem Simulator, `bExists` = TRUE |

### 4.3 Ein Teil anhängen

Das geht ohne Ablauf, mit Werten von Hand in der Online-Ansicht:

1. Unter **Bearbeiten** einen **Quader** einfügen. Die Nummern von Quader und Schlitten oben in den Eigenschaften ablesen, hier im Beispiel 3 und 2.
2. Auf **Live** schalten.
3. Bei `GVL_Sim.aObj[3]` schreiben: `AttachedTo` = 2, `bAttach` = TRUE.

| Nr | Prüfung | Erwartung |
|---|---|---|
| 1 | `aObj[3]` nach dem Schreiben | `bAttached` = TRUE, `nParent` = 2, `nError` = 0 |
| 2 | Linearachse um 100 mm fahren | Der Quader fährt mit, `stPose.fX` ändert sich um 100 |
| 3 | `bAttach` = FALSE schreiben, Achse weiterfahren | Der Quader bleibt stehen, `nParent` = 0 |

### 4.4 Störungen durchspielen

Diese Fälle kommen im Betrieb vor. Es lohnt sich, sie einmal gesehen zu haben:

| Nr | Auslösen | Erwartung |
|---|---|---|
| 1 | `AttachedTo` = 499 (gibt es nicht), `bAttach` = TRUE | `nError` = 1, das Teil bleibt liegen. Mit einem gültigen Ziel hängt es sofort an |
| 2 | Zwei Quader gegenseitig anhängen | `nError` = 2 beim zweiten, er hängt nicht |
| 3 | **Zurücksetzen** im Browser | `bOk` fällt und kommt nach etwa 0,3 s wieder. Alle Teile stehen am Anfang, alle Befehle sind gelöscht |
| 4 | **Bearbeiten** im Browser | `bOk` = FALSE, solange der Aufbau offen ist |
| 5 | Simulator mit `Strg+C` beenden | `bOk` = FALSE nach 0,5 s, `sInfo` = 'No connection to the simulator' |
| 6 | Online-Change in der SPS | Der Simulator verbindet sich selbst neu. Dauert das länger als 0,5 s, fällt `bOk` kurz und der Ablauf beginnt von vorn |

---

## Stufe 5: Beispielprogramme

Diese Stufe prüft alles Bisherige zusammen, mit Abläufen, die im Simulator schon laufen.

**Zuerst „Links nach rechts“.** Es braucht nur sechs NC-Achsen und hat eine einzige Schrittkette. Das TwinCAT-Projekt dazu liegt fertig in `Production_Sim-Demo/`. Anleitung und Prüfungen stehen in [`10_beispiel_links_rechts.md`](10_beispiel_links_rechts.md) §3.

**Danach bei Bedarf die Demo-Zelle.** Roboter und Linearachse arbeiten gleichzeitig, dazu kommen Magazine und eine Teilesenke. Die Anleitung steht in [`04_sps.md`](04_sps.md) §9: eine siebte NC-Achse anlegen, `plc/LinksRechts` durch `plc/Demo` ersetzen und danach die Verknüpfungen der Achsen prüfen, im Verbindungsfenster der Demo-Zelle die Adresse des TwinCAT-Rechners eintragen.

| Nr | Prüfung | Erwartung |
|---|---|---|
| 1 | Verbindungsfenster | „7 Achsen gefunden, 7 verknüpft“, vier Haken |
| 2 | **Live** | Der Roboter fährt in Grundstellung und holt das erste Gehäuse |
| 3 | `MAIN.nDevices` | Zählt je Gerät um 1 hoch. Im Test dauerte ein Gerät etwa 11 s |
| 4 | **Zurücksetzen** mitten im Ablauf | Der Ablauf beginnt von vorn |
| 5 | Unter **Bearbeiten** ein Tray um 30 mm verschieben, wieder **Live** | Der Roboter greift am neuen Platz |

Steht der Ablauf, sagt `MAIN.sInfo`, worauf er wartet.

---

## Stufe 6: Kinematische Transformation

### 6.1 Typ und Maße

1. Im Simulator **Einfügen → Roboter, Delta, SCARA …** und den Typ wählen, der auch in TwinCAT eingefügt wird. Die Bezeichnungen stehen in [`07_kinematiken.md`](07_kinematiken.md) §3.
2. In TwinCAT und im Simulator **dieselben Maße** eintragen. MCS-Offset und Werkzeug bleiben vorerst 0.

### 6.2 Rechnung vergleichen, ohne Bewegung

`FB_KinCalcTrafo` rechnet auch ohne laufende Gruppe. Damit lässt sich prüfen, ob beide dieselbe Kinematik meinen, bevor sich etwas bewegt. Nötig ist die Bibliothek `Tc2_NcKinematicTransformation`:

```iecst
PROGRAM CheckTrafo
VAR
    fbTrafo  : FB_KinCalcTrafo;
    bExecute : BOOL;                  // write TRUE online: calculate once
    aAxes    : ARRAY[1..8] OF LREAL;  // positions of M1, M2, ... from the simulator
    aFlange  : ARRAY[1..8] OF LREAL;  // result: X, Y, Z, ... in the MCS
    uInfoIn  : U_KinMetaInfo;         // not used for this direction
    uInfoOut : U_KinMetaInfo;
END_VAR
VAR CONSTANT
    TRAFO    : UDINT := 16#01010070;  // object ID, shown at the transformation object in XAE
END_VAR
fbTrafo(bExecute     := bExecute,
        bForward     := TRUE,
        oidTrafo     := TRAFO,
        stAxesPosIn  := aAxes,
        stAxesPosOut := aFlange,
        uMetaInfoIn  := uInfoIn,
        uMetaInfoOut := uInfoOut);
```

In `MAIN` mit `CheckTrafo();` aufrufen. Dann im Simulator unter **Bearbeiten** die Kinematik auswählen, die Achsen von Hand stellen und **Flansch im MCS** ablesen. Dieselben Achswerte online in `aAxes` schreiben, `bExecute` auf TRUE, und `aFlange` vergleichen. Für die nächste Stellung `bExecute` erst wieder auf FALSE.

| Nr | Achsstellung | Was sie zeigt |
|---|---|---|
| 1 | Stellung nach dem Einfügen | Maße und Ursprung |
| 2 | nur M1 verstellt | Drehsinn und Reihenfolge der Achsen |
| 3 | nur M2 verstellt | wie 2 |
| 4 | alle Achsen verschieden verstellt | alles zusammen |

**Erwartung:** X, Y und Z stimmen auf 0,01 mm überein. Bei Typen mit Drehung danach die Winkel vergleichen: Im Simulator dreht U um Z, V um Y und W um X.

### 6.3 Abweichungen deuten

| Bild | Wahrscheinliche Ursache | Abhilfe |
|---|---|---|
| Alle Stellungen um denselben Betrag verschoben | In TwinCAT ist ein MCS-Offset eingetragen | [`07_kinematiken.md`](07_kinematiken.md) §7 |
| Eine Achse wirkt umgekehrt | Vorzeichen, oft eine der Annahmen aus [`07_kinematiken.md`](07_kinematiken.md) §4 | **Faktor** −1 an dieser Achse |
| Eine Achse ist um einen festen Betrag versetzt | Nullpunkt, ebenfalls oft eine Annahme | **Versatz** an dieser Achse |
| X und Y vertauscht oder gedreht | Die Arme stehen in TwinCAT anders zum MCS | Ein gedrehtes **Koordinatensystem** am Objekt **MCS** als Bezug verwenden |
| Der Fehler ändert sich mit der Stellung | Ein Maß ist verschieden | Maße einzeln vergleichen |
| `bError` in TwinCAT | Stellung nicht möglich, falsche Objekt-ID oder Lizenz fehlt | `nErrorId` im Handbuch nachschlagen |

Bestätigt oder widerlegt der Vergleich eine Annahme, gehört das in [`07_kinematiken.md`](07_kinematiken.md) und in den Eintrag des Typs in `backend/prodsim/templates/__init__.py`.

### 6.4 Kanal einrichten

Kurzfassung von Kapitel 5 im [Handbuch TF5110–TF5113](https://download.beckhoff.com/download/document/automation/twincat3/TF5110-TF5113_TC3_Kinematic_Transformation_EN.pdf):

1. Die Achsen aus Stufe 3 sind die **ACS-Achsen**. Dazu kommen **MCS-Achsen** (X, Y, Z und je nach Typ Drehungen) als simulierte Achsen ohne Antrieb.
2. In der NC-Konfiguration einen Kanal **NC channel (for kinematic transformation)** hinzufügen.
3. Unter dessen Gruppe das Objekt des Typs einfügen und seine Objekt-ID in der Gruppe auswählen. Maße eintragen.
4. In der SPS die Kanal-Schnittstelle verknüpfen: `NCTOPLC_NCICHANNEL_REF` als Eingang, `PLCTONC_NCICHANNEL_REF` als Ausgang.
5. ACS-Achsen mit `MC_Power` einschalten, dann `FB_KinConfigGroup` mit den Achs-IDs aufrufen. `bCartesianMode` = TRUE fährt kartesisch, FALSE bewegt die ACS-Achsen direkt.

**Im Simulator ändert sich nichts.** Er bleibt mit den ACS-Achsen verknüpft.

### 6.5 Kartesisch fahren

| Nr | Prüfung | Erwartung |
|---|---|---|
| 1 | Transformation einschalten, Achsen stehen | Im Browser springt nichts |
| 2 | MCS-Achse X um 50 mm fahren | **Flansch im MCS:** X ändert sich um 50, Y und Z bleiben auf 0,1 mm gleich |
| 3 | Y, Z und die Drehungen genauso | ebenso |
| 4 | Gerade quer durch den Arbeitsraum | Der Flansch fährt gerade, keine Kollision |

Danach MCS-Offset und Werkzeug eintragen und im Simulator den passenden Bezug wählen, siehe [`07_kinematiken.md`](07_kinematiken.md) §7.

---

## Stufe 7: Eigene Zelle

| Nr | Schritt | Beschrieben in |
|---|---|---|
| 1 | CAD-Daten importieren, Nullpunkte setzen | [`02_bedienung.md`](02_bedienung.md) §4, §5 |
| 2 | Aufbauen und befestigen. Was auf einem Tisch eingefügt wird, gehört schon zum Tisch, ein Greifer schon zum Flansch. Den Werkstückträger am Schlitten befestigen | [`02_bedienung.md`](02_bedienung.md) §4, §5 |
| 3 | Kinematiken mit den echten Maßen, Achsen verknüpfen und prüfen | Stufe 3 und 6 |
| 4 | Teile und Magazine anlegen | [`02_bedienung.md`](02_bedienung.md) §7 |
| 5 | Sensoren setzen. Sie und die Endlagen von Greifern und Zylindern mit den Eingangsvariablen der SPS verbinden | [`02_bedienung.md`](02_bedienung.md) §8, [`03_ads.md`](03_ads.md) §6 |
| 6 | Montageprüfung für jedes Teil einstellen | [`02_bedienung.md`](02_bedienung.md) §9 |
| 7 | Bezug wählen: Alles, was ein Roboter anfährt, auf dessen **MCS** | [`04_sps.md`](04_sps.md) §7 |
| 8 | `E_SimObj.TcDUT` holen und in das SPS-Projekt übernehmen | [`04_sps.md`](04_sps.md) §8 |
| 9 | Ablauf schrittweise ergänzen: erst fahren, dann greifen, dann montieren | [`04_sps.md`](04_sps.md) §4 |
| 10 | Kollisionen durchsehen, gewollte Berührungen erlauben | [`02_bedienung.md`](02_bedienung.md) §10 |
| 11 | Bei Bedarf Kameras aufstellen und mit der Bildverarbeitung verbinden | [`08_kameras.md`](08_kameras.md) |

Alles, was es nur im Simulator gibt (`F_SimAttach`, `stPose` aus `GVL_Sim`), am besten in eigene Bausteine legen. Dann läuft das übrige Programm später unverändert an der Anlage.

---

## Stufe 8: Abnahme

| Nr | Prüfung | Soll | Erledigt |
|---|---|---|---|
| 1 | Verbindungsfenster | Vier Haken, alle Achsen verknüpft | |
| 2 | Jede Achse im Stillstand: Simulator und XAE | gleich auf 0,01 | |
| 3 | Flanschlage in vier Stellungen (mit Transformation) | gleich auf 0,01 mm | |
| 4 | Ein vollständiger Ablauf | alle Teile montiert, `bMountOk` überall TRUE | |
| 5 | Dauerlauf 30 Minuten | keine Warnung unter **Meldungen**, kein Verbindungsabbruch | |
| 6 | **Zurücksetzen** mitten im Ablauf | Ablauf beginnt von vorn | |
| 7 | Verbindung trennen und wiederherstellen | Alles bleibt stehen, danach beginnt der Ablauf von vorn | |
| 8 | Taktzeit aufzeichnen | Wert notiert, Aufzeichnung liegt im Projekt | |

> ⚠ Ein fehlerfreier Lauf im Simulator ersetzt keine Prüfung an der echten Anlage. Kollisionsprüfung und Montageprüfung sind keine Sicherheitsfunktionen.

---

## Offene Punkte (am System zu klären)

| Thema | Frage | Wo |
|---|---|---|
| Route | Genügt in der Usermode-Runtime der Eintrag in XAE, oder ist `StaticRoutes.xml` nötig? | [`03_ads.md`](03_ads.md) §2.2 |
| Usermode-Runtime | Sind für NC-Achsen die Pakete `TwinCAT.XARUM.…` nötig, wenn TF5400 V4 installiert ist? Läuft TF5113 dort? | §0.1 |
| SPS-Bausteine | Übersetzen sie in TwinCAT ohne Fehler und Warnungen? | `plc/Sim`, `plc/Robot`, `plc/LinksRechts`, `plc/Demo` |
| Fertiges TwinCAT-Projekt | Öffnet XAE es ohne Meldung, und stehen die sechs Verknüpfungen nach dem ersten Übersetzen? | [`10_beispiel_links_rechts.md`](10_beispiel_links_rechts.md) §3.1 |
| HMI-Seite | Zeigt sie alle Werte, und wirken Tempo, Wiederholen und Neu beginnen? | [`10_beispiel_links_rechts.md`](10_beispiel_links_rechts.md) §7 |
| NC-Port 501 | Beantwortet er Sammelanfragen? Wenn nicht, fragt der Simulator jede Achse einzeln, das dauert länger | `Target.sum_read` in `backend/prodsim/ads.py` |
| SPS-Port 851 | Liefert er Größe und Lage von `GVL_Sim.aObj[1]`, und nimmt er einzelne Bereiche eines Feldes über ein Handle an? | `PlcPart` in `backend/prodsim/ads.py` |
| Variablen für Sensoren und Endlagen | Der Simulator schreibt beim Verbinden einmal den vorhandenen Wert zurück, um Konstanten zu erkennen. Lehnt TwinCAT das bei einer Konstante wirklich ab? | `_writable` in `backend/prodsim/ads.py` |
| Zeitverhalten | Wie lange dauert der Datenaustausch über das Netz der VM? Reichen 10 ms? | Verbindungsfenster, Zeile unter den Schritten |
| Online-Change | Bleibt die Unterbrechung unter 0,5 s? | `FB_SimLink`, Zeit in `tonStill` |
| Kinematiken | Stimmen die Annahmen? | [`07_kinematiken.md`](07_kinematiken.md) §4 |
| Kameras | Liest HALCON den Videostrom über GStreamer? Nimmt TwinCAT Vision die abgelegten BMP-Dateien? | [`08_kameras.md`](08_kameras.md) §4 |
| `FB_KinCalcTrafo` | In welcher Reihenfolge stehen die Winkel in `stAxesPosOut`? Das Handbuch nennt sie nicht | §6.2 |

## Quellen

- [Handbuch TF5110–TF5113](https://download.beckhoff.com/download/document/automation/twincat3/TF5110-TF5113_TC3_Kinematic_Transformation_EN.pdf): Typen, Kanal, SPS-Bibliothek
- [TF5400, Installation](https://infosys.beckhoff.com/content/1033/tf5400_tc3_advanced_motion_pack/8403043979.html): Pakete und Versionen
- [TE1421, Installation](https://infosys.beckhoff.com/content/1033/te1421_tc3_simulation_runtime_for_fmi/15316004875.html?id=6158359960669438492): Pakete für NC in der Usermode-Runtime
- [Simulationsachse anlegen](https://infosys.beckhoff.com/content/1033/tf50x0_tc3_nc_ptp/10541544203.html), [Settings](https://infosys.beckhoff.com/content/1033/tf50x0_tc3_nc_ptp/10663188107.html), [Online](https://infosys.beckhoff.com/content/1033/tf50x0_tc3_nc_ptp/10663193867.html), [Functions](https://infosys.beckhoff.com/content/1033/tf50x0_tc3_nc_ptp/10663195787.html): Bedienung einer NC-Achse in XAE
