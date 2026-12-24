# Bedienung

## 1. Aufteilung des Fensters

| Bereich | Inhalt |
|---|---|
| Oben | Projekt, Rückgängig und Wiederholen, **Bearbeiten / Live**, **Taktzeit**, **Meldungen**, Verbindung zu TwinCAT |
| Links | Alle Objekte als Baum. Was eingerückt ist, bewegt sich mit dem Objekt darüber mit |
| Mitte | 3D-Ansicht |
| Rechts | Eigenschaften des ausgewählten Objekts. Ist nichts ausgewählt: Kollisionsprüfung und SPS-Aufzählung des Projekts |

**Bearbeiten** und **Live** sind zwei getrennte Zustände:

- Unter **Bearbeiten** baust du die Zelle auf. Jede Änderung wird sofort gespeichert.
- Im **Live**-Betrieb folgen die Achsen TwinCAT, und die SPS bewegt die Teile. Der Aufbau ist gesperrt. Beim Zurückschalten steht die Zelle wieder so da, wie du sie aufgebaut hast.

## 2. Maus und Tasten

| Maus in der Ansicht | Wirkung |
|---|---|
| Linke Taste ziehen | Ansicht drehen |
| Rechte oder mittlere Taste ziehen | Ansicht verschieben |
| Rad | zur Mausposition hin zoomen |
| Klick auf ein Objekt | auswählen. Bei Robotern und anderen Vorlagen wählt der erste Klick das Ganze, der zweite das einzelne Teil |

| Taste | Wirkung |
|---|---|
| `W` / `E` | Bewegen / Drehen |
| `N` | nur den Nullpunkt bewegen, der Körper bleibt stehen |
| `1` `2` `3` `4` | Schräg, Oben, Vorn, Rechts |
| `F` | alles zeigen |
| `Strg+Z` / `Strg+Y` | Rückgängig / Wiederholen |
| `Strg+D` | Verdoppeln, mit allem, was daran befestigt ist |
| `Entf` | Löschen, mit allem, was daran befestigt ist |
| `Leertaste` | Aufzeichnung abspielen und anhalten |
| `Esc` | Aktion abbrechen, sonst Auswahl aufheben |

Zahlenfelder rechnen kleine Ausdrücke aus, zum Beispiel `120+35/2`. Die Pfeiltasten ändern den Wert um 1, mit der Umschalttaste um 10, mit Alt um 0,1.

## 3. Projekte

Ein Klick auf den Projektnamen öffnet die Liste: öffnen, neu anlegen, kopieren. Unter **Beispiele** starten zwei fertige Projekte ohne TwinCAT, die Demo-Zelle und „Links nach rechts“ ([`10_beispiel_links_rechts.md`](10_beispiel_links_rechts.md)). Jedes Projekt ist ein Ordner unter `projects/` und lässt sich als Ganzes weitergeben. Kopien enthalten keine Aufzeichnungen.

## 4. Objekte einfügen

**Einfügen** bietet Vorlagen an:

| Gruppe | Vorlagen |
|---|---|
| Kinematik | **Roboter, Delta, SCARA …** mit allen Typen der TwinCAT-Transformation, Linearachse, Rundtisch, Parallelgreifer |
| Aufbau | Arbeitstisch, Quader, Zylinder, Koordinatensystem |
| Material | Magazin / Tray, Teilesenke |
| Sensorik | Lichtschranke, Bereichssensor, Kamera |

**Roboter, Delta, SCARA …** öffnet eine Übersicht mit 24 Typen. Nach der Auswahl erscheinen Skizze und Maße, getrennt nach **Maße wie in TwinCAT** und **Nur im Simulator**. Was jeder Typ bedeutet, steht in [`07_kinematiken.md`](07_kinematiken.md).

![Maße eines Delta-Roboters](bilder/kinematik_eingabe.png)

Die Maße von Kinematiken und Tischen lassen sich später unter **Maße** ändern.

**Wo ein neues Objekt steht:** auf einem freien Platz in der Bildmitte. Steht dort schon etwas, zum Beispiel ein Tisch, dann steht es darauf und ist daran befestigt. Ein Parallelgreifer kommt gleich an den Flansch, wenn ein Roboter ohne Greifer ausgewählt ist oder es nur einen solchen Roboter gibt. Eine Kamera hängt über dem ausgewählten Objekt oder sitzt am ausgewählten Roboter.

**STEP und STL:** Datei in die Ansicht ziehen oder **STEP / STL** drücken.

| Auswahl | Bedeutung |
|---|---|
| ein Objekt | Die ganze Baugruppe bewegt sich zusammen. Lässt sich später unter **Körper** in Einzelteile zerlegen |
| Einzelteile | Jedes Teil der Baugruppe wird ein eigenes Objekt mit seinem Namen aus der Datei |
| Einheit (nur STL) | STL-Dateien enthalten keine Einheit. Die angezeigte Größe zeigt, ob die Wahl stimmt |
| in der Bildmitte | Das Teil steht auf dem, was dort zu sehen ist, und ist daran befestigt |
| Koordinaten der Datei | Der Nullpunkt der Datei liegt im Nullpunkt der Welt. Passend, wenn mehrere Dateien aus derselben Konstruktion kommen |

## 5. Anordnen

Jedes Objekt hat einen Nullpunkt und eine Lage: X, Y, Z in mm und die Drehungen U, V, W in Grad um Z, Y und X (gerechnet wird Rz(U) · Ry(V) · Rx(W)). Die Werte gelten relativ zu dem Objekt, an dem es befestigt ist.

- **Pfeilkreuz ziehen**, wahlweise entlang der Weltachsen oder der Achsen des Objekts, mit einstellbarem Raster.
- **Zahlen eingeben** unter **Lage**.
- **befestigt an** wählt das übergeordnete Objekt. Das Objekt bleibt dabei an seinem Platz. Dasselbe geht durch Ziehen im Baum.
- **Auf Fläche setzen:** eine Fläche eines anderen Objekts anklicken. Der Nullpunkt springt in ihre Mitte, das Objekt ist dort befestigt.

**Nullpunkt:** CAD-Dateien haben ihren Nullpunkt oft an einer ungünstigen Stelle. Unter **Körper → Nullpunkt** gibt es:

| Knopf | Der Nullpunkt liegt danach |
|---|---|
| auf Fläche | in der Mitte der angeklickten Ebene, bei Bohrung oder Zapfen auf der Mittelachse |
| unten mittig | in der Mitte der Unterseite |
| mittig | in der Mitte des Körpers |
| wie Datei | wieder wie in der CAD-Datei |

Der Knopf **Nullpunkt** über der Ansicht (`N`) bewegt ihn frei mit dem Pfeilkreuz.

## 6. Achsen

Vorlagen bringen ihre Achsen mit. Jedes andere Objekt wird über **Funktion hinzufügen → Achse** beweglich, zum Beispiel eine Klappe aus einer CAD-Datei. **aus Zylinderfläche** übernimmt die Drehachse von einer Bohrung oder Welle.

| Einstellung | Bedeutung |
|---|---|
| Position kommt aus | Handbetrieb, NC-Achse oder SPS-Variable (Zahl oder BOOL) |
| Istposition | aus: Der Simulator folgt der Sollposition der NC |
| Faktor, Versatz | Position = Faktor × Wert + Versatz. Faktor −1 kehrt den Drehsinn um |
| Tempo | nur bei SPS-Variablen: so schnell fährt die Achse zum neuen Wert. Damit wird aus einem BOOL ein Zylinder, der Zeit braucht |
| Minimum, Maximum | Bereich des Schiebers. Werte aus TwinCAT werden nicht begrenzt |

Bei Robotern, Linearachsen, Rundtischen und Greifern stehen alle Verknüpfungen zusammen unter **Verknüpfung mit TwinCAT**. Bei Robotern genügt es, A1 auszuwählen und **Übrige Achsen fortzählen** zu drücken. Mehr dazu in [`03_ads.md`](03_ads.md) §5.

**Kinematiken:** Unter **Achsen von Hand bewegen** stehen alle Motoren mit Schiebern, darunter **Flansch im MCS**. Das ist die kartesische Position, die auch TwinCAT rechnet.

- Bei Delta, Tripod, Hexapod und anderen geschlossenen Kinematiken folgen Stäbe und Plattform den Motoren. Sie lassen sich nicht einzeln verschieben oder löschen.
- Ist eine Stellung mit den Maßen nicht möglich, bleibt alles stehen und ein Text sagt, warum.
- **Achswerte kopieren** und **Flanschlage kopieren** legen die Stellung als SPS-Text in die Zwischenablage. So entstehen Punkte ohne Abtippen.

**Eigene Robotergeometrie:** Beim Einfügen **Einfache Geometrie** ausschalten, die CAD-Datei des Roboters als Einzelteile importieren und jedes Glied an das passende Objekt der Kinematik hängen, beim 6-Achs-Roboter an A1 … A6.

## 7. Magazine und Trays

Ein Magazin ist ein Raster aus gleichen Teilen. Der erste Platz liegt im Nullpunkt.

1. Das Teil einmal als normales Objekt anlegen: importieren, Nullpunkt setzen, bei Bedarf Montageprüfung einstellen.
2. Magazin einfügen, Anzahl und Abstände eingeben.
3. Unter **Teil** dieses Objekt auswählen. Das Magazin kopiert Aussehen, Teiletyp und Montageprüfung.
4. **Teile insgesamt** legt fest, wie viele nummerierte Teile es gibt. Das müssen mehr sein als Plätze, wenn noch Teile unterwegs sind, während das Magazin schon wieder gefüllt wird.

Mit **automatisch nachfüllen** kommt nach dem letzten Teil und der Wartezeit eine neue Füllung. Ohne den Haken füllt die SPS mit `bRefill` nach. Verbrauchte Teile sind wieder frei, sobald eine Teilesenke oder die SPS sie aus der Szene genommen hat. Entnommen wird zuerst aus der obersten Lage, dort zuerst in X, dann in Y.

## 8. Sensoren und Teilesenke

| Art | Erkennt |
|---|---|
| Strahl | Teile, die ihn von seinem Nullpunkt aus in X-Richtung unterbrechen |
| Bereich | Teile, von denen etwas in einem Quader liegt. Der Nullpunkt liegt in dessen Mitte |

- **reagiert auf** beschränkt den Sensor auf bestimmte Teiletypen. Ohne Auswahl erkennt er jeden Körper, auch einen Tisch.
- Der Zustand steht in `GVL_Sim.aObj[n].bDetect`. Zusätzlich schreibt der Simulator ihn auf Wunsch in eine beliebige BOOL-Variable der SPS, auch invertiert. So bleibt das SPS-Programm dasselbe wie an der echten Anlage. Jeder Sensor braucht dafür eine eigene Variable, beim Verdoppeln bleibt das Feld in der Kopie leer.

**Welches Teil hält der Greifer?** Ein kleiner Bereichssensor, am `TCP` des Greifers befestigt, meldet die Nummer in `nObject`. Er muss schmaler sein als das gegriffene Teil, sonst sieht er auch die Finger.

**Teilesenke:** Sie nimmt ein erkanntes Produkt mit allen angehängten Teilen aus der Szene. Die Teile sind danach frei für die Magazine.

- Ohne Auswahl unter **reagiert auf** nimmt sie nur Teile aus Magazinen. Andere Objekte, zum Beispiel eine Palette, verschwinden nur, wenn ihr Typ ausgewählt ist, und kommen erst beim Zurücksetzen wieder.
- Der Werkstückträger oder Greifer, an dem das Produkt hängt, bleibt stehen.
- Die Senke meldet mindestens 0,1 s lang, so sieht es auch eine langsame SPS-Task.

**Kameras** liefern Bilder für die Bildverarbeitung und haben ein eigenes Dokument: [`08_kameras.md`](08_kameras.md).

## 9. Montageprüfung

Sie beantwortet, ob ein Teil im fertigen Produkt richtig sitzt.

1. Die Teile unter **Bearbeiten** so zusammenstellen, wie sie im Produkt sitzen.
2. Beim Teil **Funktion hinzufügen → Montageprüfung**, bei **gehört an** den Partner wählen.
3. **Jetzige Lage als Soll übernehmen** und die Toleranz einstellen.

Im Live-Betrieb gilt die Prüfung, sobald das Teil angehängt ist, auch über mehrere Glieder: Eine Platine am Platinenhalter kann gegen das Gehäuse geprüft werden. Das Ergebnis steht in den Eigenschaften und in `bMountOk` und `fMountDev`.

## 10. Kollisionsprüfung

Sie läuft im Live-Betrieb. Getroffene Körper werden rot, die Kollision steht unter **Meldungen** mit Zeit und beiden Partnern.

- Berühren ist erlaubt: Erst ab etwa 0,3 mm Überschneidung je Körper gilt es als Kollision.
- Nicht geprüft werden Körper, die sich nie gegeneinander bewegen, und ein Teil gegen das Objekt, an dem es direkt hängt.
- **Berührung erlauben** nimmt zwei Teiletypen dauerhaft aus, zum Beispiel Greiferfinger und Gehäuse. Die Ausnahmen stehen rechts, wenn nichts ausgewählt ist.
- Einzelne Objekte lassen sich unter **Körper** ganz ausnehmen.

## 11. Live-Betrieb ohne SPS

Achsen ohne Verknüpfung lassen sich auch im Live-Betrieb von Hand bewegen. Solange keine SPS mit `GVL_Sim` verbunden ist, kann man ein Teil in seinen Eigenschaften unter **Von Hand anhängen an** an ein anderes hängen. So lässt sich ein Ablauf ausprobieren, bevor es ein Programm gibt.

**Zurücksetzen** stellt alle Teile an ihren Anfang.

## 12. Aufzeichnung und Taktzeit

**Aufnehmen** und **Aufnahme beenden** stehen oben im Live-Betrieb. Danach öffnet sich **Taktzeit**:

![Taktzeit der Demo-Zelle](bilder/taktzeit.png)

- **Kennzahlen:** mittlere, kürzeste und längste Taktzeit, Zyklen, Kollisionen. Dafür meldet die SPS jeden Zyklusbeginn mit `GVL_Sim.stCtrl.bCycle`.
- **Diagramm:** Wann bewegt sich welche Achse, wann ist welcher Sensor belegt, wo hängt welches Teil. Beim Roboter lassen sich die einzelnen Achsen aufklappen. `Strg` + Mausrad vergrößert, `Umschalt` + Mausrad verschiebt, ein Klick springt im Film an diese Stelle.
- **Tabelle:** dieselben Angaben als Zahlen, mit Anteil am gewählten Zeitraum. Daran sieht man, worauf die Zelle wartet.
- **Abspielen** in der 3D-Ansicht, von 0,25-fach bis 5-fach.
