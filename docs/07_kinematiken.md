# Kinematiken

Der Simulator hat für jeden Typ der TwinCAT 3 Kinematic Transformation (TF5111 bis TF5113) eine Vorlage, insgesamt 24. Dieses Dokument sagt zu jeder, welche Achsen sie hat, wo sie bei 0 steht, wo der Ursprung ihrer Maschinenkoordinaten liegt und was noch mit TwinCAT zu vergleichen ist.

> **Stand:** Alle Typen sind nach dem [Handbuch TF5110–TF5113](https://download.beckhoff.com/download/document/automation/twincat3/TF5110-TF5113_TC3_Kinematic_Transformation_EN.pdf) (Version 2.3.6) gebaut und mit getrennt aufgestellten Gleichungen geprüft. **Mit der echten Transformation ist noch keiner verglichen.** Wo das Handbuch etwas offen lässt, steht in §4 eine Annahme. Wie der Vergleich geht, beschreibt [`05_inbetriebnahme.md`](05_inbetriebnahme.md) in Stufe 6.

## 1. Einfügen und Maße eintragen

1. **Einfügen → Roboter, Delta, SCARA …** öffnet die Übersicht aller Typen.
2. Typ anklicken. Die Skizze zeigt Achsen, Maße und Ursprung und ändert sich mit den Zahlen.
3. Unter **Maße wie in TwinCAT** dieselben Zahlen eintragen wie im Transformationsobjekt in XAE. Die Namen sind gleich. Unter **Nur im Simulator** stehen Höhe, Hub und Aussehen.

![Die Typen zur Auswahl](bilder/kinematiken.png)

Später lassen sich die Maße in den Eigenschaften unter **Maße** ändern. Greifer am Flansch und Verknüpfungen mit TwinCAT bleiben dabei erhalten.

## 2. Achsen, MCS und Flansch

| In TwinCAT | Im Simulator |
|---|---|
| ACS-Achsen (die Motoren) | Achsen `M1`, `M2`, … in derselben Reihenfolge, beim 6-Achs-Roboter `A1` … `A6` |
| MCS (Maschinenkoordinaten) | Objekt **MCS**. Sein Nullpunkt ist der Ursprung der Transformation ohne MCS-Offset |
| Kartesische Position ohne Werkzeug | Objekt **Flansch**, beim 6-Achs-Roboter `A6`. Die Zahlen stehen in den Eigenschaften unter **Flansch im MCS** |
| Werkzeug (Tool Offset) | Ein Objekt am Flansch, zum Beispiel der `TCP` des Greifers |

- Verknüpft werden immer die **ACS-Achsen**. Die MCS-Achsen X, Y, Z … sind in TwinCAT reine Rechenachsen.
- **Faktor 1 und Versatz 0 lassen.** Der Simulator braucht dieselben Achswerte wie die Transformation.
- Drehachsen haben die Einheit Grad, Linearachsen Millimeter.

**Geschlossene Kinematiken:** Bei Roboterarmen und 5-Achs-Portalen hängt jede Achse an der vorigen. Bei allen anderen Typen bestimmen die Motoren gemeinsam, wo Stäbe, Seile und Plattform stehen. Deshalb gilt dort:

- Von Hand bewegen lassen sich nur die Motoren. Alle anderen Teile folgen ihnen.
- Nicht jede Kombination von Achswerten ist möglich. Passt eine nicht zu den Maßen, bleiben die Teile stehen. **Meldungen** nennt die Kinematik, und in der SPS steht bei ihr und beim Flansch `nError = 3`.
- An den Flansch lassen sich Greifer und Teile hängen wie an jedes andere Objekt.

## 3. Übersicht

| Vorlage | Typ in TwinCAT | Produkt | Achsen |
|---|---|---|---|
| **Roboterarme** | | | |
| 6-Achs-Roboter | Six Axis Articulated (S_CBBCBC) | TF5113 | A1–A6 ° |
| SCARA-Roboter | 4D-SCARA (S_CCZC) | TF5112 | M1–M2 °, M3 mm, M4 ° |
| Schwenkarm auf Linearachse | 4D-Kinematics Type 6 (S_XCZC) | TF5112 | M1 mm, M2 °, M3 mm, M4 ° |
| Dreigelenkarm | 3D-Kinematics Type 8 (S_CCC) | TF5112 | M1–M3 ° |
| **Delta und Tripod** | | | |
| Delta-Roboter | 3D-Delta Type 1 (P_3C) | TF5112 | M1–M3 ° |
| Delta-Roboter mit Kardangelenken | 3D-Delta Type 2 (P_3C2) | TF5112 | M1–M3 ° |
| Delta-Roboter, T-Form | 3D-Delta T Type 3 (P_3C3) | TF5112 | M1–M3 ° |
| Delta-Roboter, Y-Form | 3D-Delta Y Type 4 (P_3C4) | TF5112 | M1–M3 ° |
| Tripod, senkrechte Schienen | 3D-Tripod Type 1 (P_3Z) | TF5112 | M1–M3 mm |
| Tripod, schräge Schienen | 3D-Tripod Type 2 (P_3L) | TF5112 | M1–M3 mm |
| **Ebene Kinematiken** | | | |
| Zweiarm-Roboter | 2D-Kinematics Type 1 (P_2C) | TF5111 | M1–M2 ° |
| Zweiarm-Roboter mit Platte | 2D-Kinematics Type 2 (P_2C2) | TF5111 | M1–M2 ° |
| Parallelogramm-Arm | 2D-Kinematics Type 3 (S_CC) | TF5111 | M1–M2 ° |
| H-Bot | 2D-Kinematics H-Bot (P_2Y) | TF5111 | M1–M2 mm |
| Kurbelantrieb | 2D-Kinematics Type 5 (S_CC) | TF5111 | M1–M2 ° |
| Zwei-Schlitten-Kinematik | 2D-Kinematics Type 6 (P_2X) | TF5111 | M1–M2 mm |
| Scherenkinematik | 2D-Scissor Type 1 (P_2X) | TF5111 | M1–M2 mm |
| **Seilroboter** | | | |
| Seilroboter, 3 Seile | 3D-Cable Kinematics Type 2 (P_3L) | TF5112 | M1–M3 mm |
| Seilroboter, 3 Doppelseile | 3D-Cable Kinematics Type 1 (P_3Z) | TF5112 | M1–M3 mm |
| Seilroboter, 4 Seile | 4D-Cable-Kinematics (P_4L) | TF5112 | M1–M4 mm |
| **Plattform und 5 Achsen** | | | |
| Stewart-Plattform (Hexapod) | 6D-Stewart Platform (P_6L) | TF5113 | M1–M6 mm |
| Schwenksäule mit 2 Zylindern | 3D-Kinematics Type 7 (PXX SZ) | TF5112 | M1–M3 mm |
| 5-Achs-Portal, Typ 2 | 5D-Kinematics Type 2 (XYZab) | TF5113 | M1–M3 mm, M4–M5 ° |
| 5-Achs-Portal, Typ 3 | 5D-Kinematics Type 3 (XYZAB) | TF5113 | M1–M3 mm, M4–M5 ° |

TF5113 darf Beckhoff aus rechtlichen Gründen nicht mit dem Paket TF5400 ausliefern, es wird über den Vertrieb bezogen. Im Simulator funktionieren diese Typen auch ohne das Produkt, denn er braucht nur Achswerte.

## 4. Nullstellung, Ursprung und Annahmen

Richtungen beziehen sich auf das MCS. Z zeigt nach oben, wenn nichts anderes dabeisteht.

**Annahme** heißt: Das Handbuch sagt an dieser Stelle nichts oder widerspricht sich, und der Simulator musste sich entscheiden. Weicht TwinCAT davon ab, hilft oft ein Faktor −1 oder ein Versatz an der betroffenen Achse.

### 4.1 Roboterarme

| Vorlage | Achswerte | Ursprung des MCS |
|---|---|---|
| 6-Achs-Roboter | Bei 0 gestreckt nach oben. Die Achsen drehen um Z, Y, Y, Z, Y, Z | Auf Achse A1, in Höhe von Achse A2. Bei 0 hat der Flansch dieselben Richtungen |
| SCARA-Roboter | Bei 0 gestreckt entlang X. M3 zählt nach oben, 0 ist die oberste Stellung | In Achse M1. Der Flansch zeigt nach unten, sein Z also auch |
| Schwenkarm auf Linearachse | M1 fährt in X, M3 in Z. Bei M2 = 0 zeigt der Arm in X | In Achse M2, wenn M1 auf 0 steht |
| Dreigelenkarm | Bei 0 gestreckt entlang X. Alle Achsen drehen um Z | In Achse M1 |

Gestreckt sind diese Arme **singulär**, der Schwenkarm bei M2 = ±90°. TwinCAT kann solche Stellungen nur im Achsbetrieb anfahren, nicht kartesisch.

> **Annahme SCARA-Roboter:** Gear coupling: Eine positive Drehung von M4 hebt hier den Flansch. Das Handbuch nennt das Vorzeichen nicht.

### 4.2 Delta und Tripod

| Vorlage | Achswerte | Ursprung des MCS |
|---|---|---|
| Delta-Roboter, auch mit Kardangelenken | Bei 0 steht der Oberarm waagerecht nach außen, positiv geht er nach unten | In der Mitte, in Höhe der Motorachsen. Arm 1 zeigt in X, die anderen stehen bei 120° und 240°. Der Flansch hat ein negatives Z |
| Delta-Roboter, T-Form | wie oben | In der Mitte zwischen Arm 1 (+Y) und Arm 3 (−Y). Arm 2 steht bei −X und darf höher liegen |
| Delta-Roboter, Y-Form | wie oben | In der Mitte, in Höhe der Motorachsen. Arm 1 steht bei +X, Arm 2 und 3 stehen gegenüber |
| Tripod, senkrechte Schienen | Höhe des oberen Gelenks über dem MCS, positiv nach oben | Dort, worauf sich X und Y der drei Schienen beziehen |
| Tripod, schräge Schienen | Weg nach oben entlang der Schiene. 0 ist nur ein gedachter Punkt | Im gedachten Punkt, in dem sich die Bahnen der drei Gelenke treffen |

> **Annahme Delta-Roboter mit Kardangelenken:** Die erste Achse jedes Kardangelenks liegt hier parallel zur Motorachse.
>
> **Annahme Delta-Roboter, Y-Form:** Arm 2 steht hier auf der Seite +Y. Im Handbuch widersprechen sich die Ansichten.
>
> **Annahme Tripod, senkrechte Schienen:** Das Maß TCP displacement zeigt hier für jeden Arm zu seiner Schiene.
>
> **Annahme Tripod, schräge Schienen:** Die erste Achse jedes Kardangelenks liegt hier waagerecht und quer zur Schiene.

### 4.3 Ebene Kinematiken

Sie bewegen sich in der Ebene X/Y des MCS, die im Raum senkrecht steht.

| Vorlage | Achswerte | Ursprung und Richtung des MCS |
|---|---|---|
| Zweiarm-Roboter, auch mit Platte | Bei 0 stehen beide Oberarme waagerecht nach außen, positiv gehen sie nach unten. M1 sitzt links bei −X | In der Mitte zwischen den Motoren. X nach rechts, Y nach oben |
| Parallelogramm-Arm | Beide Winkel zählen von der X-Richtung aus. Der Unterarm behält seine Richtung, wenn sich nur M1 dreht | In den Motorachsen. Von vorn gesehen zeigt X nach links und Y nach unten, wie im Handbuch |
| H-Bot | Weg des Riemens | Wo beide Motoren auf 0 stehen. X nach rechts, Y nach unten |
| Kurbelantrieb | Bei 0 steht der Zapfen oben, bei 90° in Richtung X. M1 bewegt in X, M2 in Y | siehe Annahme. X nach rechts, Y nach oben |
| Zwei-Schlitten-Kinematik | Weg entlang X. M1 ist der untere Schlitten, M2 der obere | X entlang der Schienen, Y nach oben |
| Scherenkinematik | Weg entlang X, beide Schlitten auf derselben Schiene | Auf der Linie der Gelenke. X entlang der Schiene, Y nach unten |

> **Annahme Zweiarm-Roboter mit Platte:** Die Greiferplatte bleibt hier immer waagerecht.
>
> **Annahme Parallelogramm-Arm:** Der Flansch behält hier immer seine Richtung. Das Handbuch sagt dazu nichts.
>
> **Annahme H-Bot:** Das Handbuch nennt die Vorzeichen der Motoren nicht. Hier gilt X = (M1 − M2) / 2 und Y = (M1 + M2) / 2. Andere Fälle ergibt der Faktor −1 an einer Achse.
>
> **Annahme Kurbelantrieb:** X = 0 gilt hier bei M1 = 0°, Y = 0 bei M2 = 90°.
>
> **Annahme Zwei-Schlitten-Kinematik:** Y = 0 liegt hier in der Mitte zwischen den beiden Schienen.

### 4.4 Seilroboter

| Vorlage | Achswerte | Ursprung des MCS |
|---|---|---|
| Seilroboter, 3 Seile | Länge des Seils von der Aufhängung bis zum TCP | Dort, worauf sich die Aufhängungen (Hook) beziehen |
| Seilroboter, 3 Doppelseile | Länge des Seils, länger = tiefer | In der Mitte zwischen den drei Aufhängungen. **Z zeigt nach unten** |
| Seilroboter, 4 Seile | Länge des Seils von der Aufhängung bis zur Plattform | Dort, worauf sich die Aufhängungen (Hook) beziehen |

> **Annahme Seilroboter, 3 Doppelseile:** Achswert ist hier die freie Seillänge von der Umlenkrolle bis zur Plattform. Jede Ecke pendelt nur nach innen und außen.
>
> **Annahme Seilroboter, 4 Seile:** Die Plattform bleibt hier waagerecht, frei sind X, Y, Z und die Drehung um Z.

### 4.5 Plattform und 5 Achsen

| Vorlage | Achswerte | Ursprung des MCS |
|---|---|---|
| Stewart-Plattform (Hexapod) | Ganze Länge des Zylinders von Gelenk zu Gelenk | In der Mitte der unteren Gelenke. X zeigt zwischen Gelenk 1 und 2 |
| Schwenksäule mit 2 Zylindern | M1 und M2: ganze Länge der Zylinder. M3: ganze Länge der Säule | Dort, worauf sich die Fußpunkte (Hook) beziehen |
| 5-Achs-Portal, Typ 2 | M1, M2, M3 fahren in X, Y, Z. M4 dreht positiv um −X, M5 um −Y | siehe Annahme. Der Flansch zeigt nach unten, sein Z also auch |
| 5-Achs-Portal, Typ 3 | wie Typ 2, aber M4 dreht positiv um +X, M5 um +Y | wie Typ 2 |

> **Annahme Schwenksäule mit 2 Zylindern:** M3 zählt hier ab dem Fußpunkt der Säule. Die Säule neigt sich erst um X, dann um Y.
>
> **Annahme 5-Achs-Portal, Typ 2 und Typ 3:** Der Ursprung liegt hier in der Anlagefläche von M4, wenn M1, M2 und M3 auf 0 stehen.

## 5. Typen, die nicht bei 0 starten können

NC-Achsen stehen nach dem Anlegen meist auf 0. Diese Typen kennen dort keine brauchbare Stellung. Ihre Achsen brauchen **vor dem ersten Live-Betrieb** Werte, die zu den Maßen passen:

| Vorlage | Warum nicht 0 | Startwerte bei den voreingestellten Maßen |
|---|---|---|
| Tripod, senkrechte Schienen | Die Plattform läge unter der Maschine | M1–M3 = 610 |
| Tripod, schräge Schienen | 0 liegt außerhalb der Schienen | M1–M3 = 390 |
| Scherenkinematik | Beide Schlitten stünden am selben Platz | M1 = 60, M2 = 540 |
| Seilroboter, 3 Seile | Ein Seil hat immer eine Länge | M1 = 598,4, M2 = 596,3, M3 = 598,4 |
| Seilroboter, 3 Doppelseile | wie oben | M1–M3 = 461,9 |
| Seilroboter, 4 Seile | wie oben | M1–M4 = 650,8 |
| Stewart-Plattform (Hexapod) | Ein Zylinder hat immer eine Länge | M1–M6 = 450 |
| Schwenksäule mit 2 Zylindern | wie oben | M1 = 487,3, M2 = 487,3, M3 = 512 |

Für eigene Maße zeigt die Vorlage nach dem Einfügen eine passende Stellung, **Achswerte kopieren** legt sie als SPS-Text in die Zwischenablage. Wie die NC-Achsen auf diese Werte kommen, steht in [`05_inbetriebnahme.md`](05_inbetriebnahme.md) §3.4.

## 6. Portale ohne eigene Vorlage

Ein kartesisches Portal braucht keine Transformation. Im Simulator entsteht es aus Linearachsen, die aneinanderhängen:

1. Erste **Linearachse** einfügen. Sie fährt in X.
2. Zweite **Linearachse** einfügen und bei **befestigt an** den `Schlitten` der ersten wählen. Mit X, Y, Z = 0 und U = 90 sitzt sie darauf und fährt in Y.
3. Dritte **Linearachse** genauso am `Schlitten` der zweiten befestigen. Mit V = −90 fährt sie nach oben.

Auch die *Static Transformation* aus TF5110 ändert daran nichts: Sie rechnet nur zwischen zwei kartesischen Systemen um. Verknüpft werden die Achsen, die in TwinCAT die Motoren bewegen.

Jede andere serielle Kinematik lässt sich genauso zusammenstellen, auch aus CAD-Teilen mit **Funktion hinzufügen → Achse**.

## 7. MCS-Offset und Werkzeug

Das Objekt **MCS** entspricht der Transformation ohne Offsets. Sind in TwinCAT welche eingetragen, gibt es im Simulator ein passendes Bezugsobjekt:

| In TwinCAT | Im Simulator |
|---|---|
| **MCS Offset**, zum Beispiel Z-shift = Abstand bis zur Aufstellfläche | Als Bezug das Objekt der ganzen Kinematik wählen. Sein Nullpunkt liegt in der Aufstellfläche |
| **MCS Offset** mit anderen Werten | Ein **Koordinatensystem** am Objekt **MCS** befestigen und X, Y, Z mit umgekehrtem Vorzeichen eintragen |
| **Tool Offset** (Extension X, Y, Z) | Objekt am Flansch mit denselben Zahlen, zum Beispiel ein **Koordinatensystem** oder der `TCP` des Greifers |

Den Bezug wählt man bei jedem Objekt unter **In der SPS → Lage (stPose) bezogen auf**. Die SPS liest dann dieselben Koordinaten, die sie der NC als Ziel gibt.

## 8. Versionen

Mit TwinCAT 3.1 Build 4026 und TF5400 ab V3.3.57 sind alle Typen aus TF5111 und TF5112 dabei, die einfachen Typen auch in deutlich älteren Ständen. Die Mindestversion jedes Typs steht im Handbuch am Ende seines Abschnitts in Kapitel 6.

## 9. Eigene Transformation

TwinCAT erlaubt eigene Transformationen als C++-Modul (Handbuch, Kapitel 7). Die passende Kinematik kommt mit etwa 40 Zeilen in den Simulator. Das Beispiel aus dem Handbuch, eine Linearachse mit Schwenkarm, ist in [`06_programmaufbau.md`](06_programmaufbau.md) §12 vollständig durchgeführt.
