# Kameras

Eine virtuelle Kamera liefert das Livebild der Zelle an ein Bildverarbeitungsprogramm deiner Wahl. Damit lässt sich zum Beispiel testen, ob ein Algorithmus die Teile auf einem Tray findet und den Greifpunkt richtig berechnet, bevor es Kamera und Anlage gibt.

- Jede Kamera ist im Netz ein eigenes Gerät mit eigenem Port. Dort gibt es das Livebild im Browser, den Videostrom über HTTP oder RTSP, Einzelbilder und die Kameradaten.
- Es dürfen beliebig viele sein. Gerechnet wird nur, solange jemand zusieht oder ein Bild abholt.
- Eine Kamera ist ein Objekt wie jedes andere. Sie hängt fest an Tisch oder Welt, oder sie fährt am Roboter mit.
- Das Bild folgt dem Kameramodell von OpenCV. Die Werte einer echten, kalibrierten Kamera lassen sich eintragen.

> **Stand:** Auf einem Linux-Rechner geprüft mit OpenCV 5.1 (HTTP und RTSP), GStreamer 1.24 (RTSP) und VLC 3.0 (HTTP). **HALCON und TwinCAT Vision sind noch nicht ausprobiert.**

![Eine Kamera über dem Tray mit den Platinen, rechts ihr Livebild](bilder/kamera.png)

## 1. Das erste Bild

Zwei fertig eingerichtete Kameras, eine davon am Greifer, hat das Beispiel „Links nach rechts“ ([`10_beispiel_links_rechts.md`](10_beispiel_links_rechts.md)). So kommt eine eigene Kamera in die Demo-Zelle:

1. `./start.sh --demo` starten und auf **Bearbeiten** schalten.
2. Links `Tray Platine` anklicken.
3. **Einfügen → Kamera** wählen und die Werte übernehmen. Die Kamera hängt jetzt 500 mm über dem Tray und schaut nach unten. Rechts erscheint ihr Livebild.
4. Der Knopf `localhost:8101` öffnet das Livebild in einem eigenen Browserfenster.
5. Im Projektordner `uv run examples/pick.py` starten. Das Beispiel holt ein Bild ab, sucht die sechs Platinen und gibt ihre Lage in der Welt aus (§5).

## 2. Einfügen und ausrichten

| Vorher ausgewählt | Platz der neuen Kamera |
|---|---|
| ein Objekt, zum Beispiel ein Tray | im Arbeitsabstand senkrecht darüber, befestigt am selben Tisch |
| ein Roboter oder sein Greifer | 70 mm neben der Mitte des Flansches. Sie fährt mit |
| eine Kamera | 70 mm daneben mit derselben Blickrichtung, zum Beispiel für ein Stereopaar |
| nichts | im Arbeitsabstand über einem freien Platz |

**befestigt an** entscheidet wie bei jedem Objekt, ob die Kamera steht oder mitfährt.

Zum Ausrichten gibt es drei Wege:

- **Pfeilkreuz** oder Zahlen unter **Lage**, wie bei jedem Objekt.
- **Blick der 3D-Ansicht übernehmen:** erst die Ansicht so drehen, wie die Kamera schauen soll, dann den Knopf drücken.
- **Kalibrierte Werte** eintragen. Das Koordinatensystem des Objekts ist zugleich das der Kamera, seine Lage sind also die extrinsischen Parameter:

| Koordinatensystem | Bedeutung |
|---|---|
| Nullpunkt | Projektionszentrum: der Punkt, in dem sich alle Sehstrahlen treffen |
| Z | Blickrichtung |
| X und Y | im Bild nach rechts und nach unten |

OpenCV und HALCON legen ihre Achsen genauso. Mit U = 0, V = 0, W = 180 schaut die Kamera senkrecht nach unten, und X der Welt zeigt im Bild nach rechts.

In der 3D-Ansicht zeigen Linien das Sichtfeld bis zum Arbeitsabstand, das kleine Dreieck daran markiert den oberen Bildrand. Gehäuse und Linien sind nur eine Hilfe für dich: Sie erscheinen in keinem Kamerabild, und die Kollisionsprüfung kennt sie nicht.

**Echtes Gehäuse:** Soll auch die Kollisionsprüfung die Kamera kennen, importierst du ihre CAD-Datei, legst den Nullpunkt in das Projektionszentrum und wählst **Funktion hinzufügen → Kamera**.

## 3. Eigenschaften

Voreingestellt ist eine übliche Industriekamera mit 1440 × 1080 Pixeln zu 3,45 µm und einem Objektiv mit 8 mm Brennweite.

| Feld | Bedeutung |
|---|---|
| Breite, Höhe | Bildgröße in Pixeln, 64 bis 5120 in Schritten von 8 |
| Bilder/s | So viele liefert der Videostrom höchstens. Was der Rechner schafft, steht in §9 |
| Brennweite, Pixelgröße | aus den Datenblättern von Objektiv und Kamera. Daraus folgen fx und fy |
| Abstand | Arbeitsabstand. Dafür gelten die Angaben darunter zu Sichtfeld und Auflösung. Auf das Bild wirkt er sich nur beim Ringlicht aus |
| Graustufen | Einzelbilder haben dann nur einen Kanal |
| fx, fy, cx, cy | Kameramatrix in Pixeln. (0, 0) ist die Mitte des Pixels oben links |
| k1, k2, p1, p2, k3 | Verzeichnung, Formel und Reihenfolge wie in OpenCV |
| Helligkeit | wirkt wie die Belichtungszeit, 1 ist normal. Was zu hell wird, ist weiß |
| Ringlicht | Licht rund um das Objektiv. Bei 1 ist es im Arbeitsabstand so hell wie das Hauptlicht |
| Rauschen | Standardabweichung in Grauwerten von 0 bis 255 |
| Port für HTTP und RTSP | Adresse dieser Kamera. Eine neue Kamera bekommt den nächsten freien Port ab 8101 |

**Eine echte Kamera nachbilden:** Das Ergebnis von `cv2.calibrateCamera` passt ohne Umrechnung in diese Felder. Als Gegenprobe wurde eine simulierte Kamera mit 24 Bildern einer Schachbrettplatte kalibriert. Dabei kamen die eingestellten Werte wieder heraus: fx 1699,2 statt 1700, cx 731,1 statt 731, k1 −0,2098 statt −0,21.

**Werte aus HALCON** passen nicht direkt. HALCON rechnet die Verzeichnung vom verzeichneten zum geraden Bild ([Referenz](https://www.mvtec.com/doc/halcon/11/en/camera_calibration.html)), OpenCV umgekehrt. Wer mit HALCON arbeitet, kalibriert die simulierte Kamera am besten dort neu.

## 4. Bild abholen

Die Adresse steht in den Eigenschaften der Kamera. Für die erste Kamera, auf demselben Rechner:

| Adresse | Inhalt |
|---|---|
| `http://localhost:8101/` | Seite mit dem Livebild |
| `http://localhost:8101/image.png` | Einzelbild, aufgenommen **nach** der Anfrage. Auch `image.bmp` und `image.jpg` |
| `http://localhost:8101/stream.mjpg` | Videostrom über HTTP (MJPEG). `stream.mjpg?fps=5` begrenzt ihn auf 5 Bilder/s |
| `rtsp://localhost:8101/` | derselbe Videostrom über RTSP |
| `http://localhost:8101/info.json` | Bildgröße, Kameramatrix, Verzeichnung und Lage der Kamera |

**Einzelbild oder Videostrom?** Zum Messen und Greifen ist `image.png` richtig. Es ist verlustfrei und zeigt sicher einen Zustand nach der Anfrage, wie eine Kamera mit Trigger. Der Videostrom ist mit JPEG komprimiert und liegt etwa 60 ms zurück. Er passt für alles, was laufend beobachtet wird.

| Programm | So geht es | Stand |
|---|---|---|
| Browser | `http://localhost:8101/` | geprüft |
| OpenCV | `cv2.VideoCapture("http://localhost:8101/stream.mjpg")`, ebenso mit der Adresse `rtsp://localhost:8101/` | geprüft |
| VLC | **Medien → Netzwerkstream öffnen**, `http://localhost:8101/stream.mjpg` | geprüft |
| GStreamer | Kette mit `rtspsrc`, siehe unten | geprüft |
| HALCON | über die [Schnittstelle zu GStreamer](https://docs.mvtec.com/interfaces/index.html), oder Einzelbilder als Datei ablegen und mit `read_image` lesen | nicht ausprobiert |
| TwinCAT Vision | Livebilder nimmt es von GigE-Vision-Kameras, für Tests liest es auch [Bilddateien](https://infosys.beckhoff.com/content/1033/tf7xxx_tc3_vision/5498153099.html) (BMP) | nicht ausprobiert |

GStreamer, zum Beispiel für ein Fenster mit dem Livebild:

```
gst-launch-1.0 rtspsrc location=rtsp://localhost:8101/ latency=0 ! rtpjpegdepay ! jpegdec ! videoconvert ! autovideosink
```

Einzelbild als Datei, hier auf einem Windows-Rechner mit TwinCAT (§8):

```
curl.exe -o C:\Bilder\kamera.bmp http://192.168.164.1:8101/image.bmp
```

## 5. Beispiel: vom Bild zum Greifpunkt

[`examples/pick.py`](../examples/pick.py) findet die Platinen der Demo-Zelle. Nach den Schritten aus §1 gibt es aus:

```
$ uv run examples/pick.py
X  446.00   Y  -68.02   U   0.00°
X  354.00   Y  -68.02   U   0.00°
X  446.00   Y   10.00   U   0.00°
X  354.00   Y   10.00   U   0.00°
X  446.00   Y   88.02   U   0.00°
X  354.00   Y   88.02   U   0.00°
```

![Kamerabild mit den gefundenen Umrissen und Mittelpunkten](bilder/griffpunkt.png)

`uv` lädt OpenCV beim ersten Mal von selbst. Das Programm arbeitet in drei Schritten:

1. `info.json` und `image.png` abholen.
2. Die grünen Flächen suchen. Jede ergibt einen Umriss in Pixeln.
3. Den Umriss in die Welt umrechnen, davon Mitte und Drehung bestimmen.

Der dritte Schritt gilt für jede Kamera, auch für schräge und solche mit Verzeichnung:

```python
def to_world(pixels, info):
    """Points in the picture -> points in the plane Z = HEIGHT."""
    pixels = np.array(pixels, float).reshape(-1, 1, 2)
    matrix, distortion = np.array(info["camera_matrix"]), np.array(info["distortion"])
    camera = np.array(info["pose"]["matrix"])  # pose of the camera in the world
    straight = cv2.undistortPoints(pixels, matrix, distortion)[:, 0]
    rays = np.column_stack([straight, np.ones(len(straight))]) @ camera[:3, :3].T
    way = (HEIGHT - camera[2, 3]) / rays[:, 2]
    return camera[:3, 3] + rays * way[:, None]
```

Ein Pixel allein legt nur einen Sehstrahl fest. Erst die bekannte Höhe der Teile (`HEIGHT`) macht daraus einen Punkt. Stimmt sie nicht, liegen die Ergebnisse umso weiter daneben, je weiter ein Teil vom Bildmittelpunkt entfernt ist.

**Koordinaten für den Roboter:** `info.json` nennt die Lage der Kamera bezogen auf das Objekt, das in ihren Eigenschaften unter **In der SPS → Lage (stPose) bezogen auf** steht. Mit dem **MCS** des Roboters kommen die Greifpunkte gleich in den Koordinaten heraus, mit denen die Transformation rechnet. `HEIGHT` zählt dann ebenfalls ab dem MCS.

**Kamera am Roboter:** Bild und Lage sind zwei Abfragen. Sie gehören nur zusammen, wenn der Roboter dabei steht.

## 6. Ergebnis prüfen

Der Simulator kennt die wahre Lage jedes Teils:

| Adresse | Antwort |
|---|---|
| `http://localhost:8000/api/objects/41/pose` | Lage von Objekt 41 in der Welt |
| `http://localhost:8000/api/objects/41/pose?to=52` | dieselbe Lage im Koordinatensystem von Objekt 52, hier der Kamera |

```json
{"x":354.0,"y":-68.0,"z":813.0,"u":0.0,"v":0.0,"w":0.0}
```

**Viele Lagen auf einmal:** [`examples/check.py`](../examples/check.py) legt das Tray unter **Bearbeiten** an 50 zufällige Stellen, sucht jedes Mal die Platinen und vergleicht mit der Wahrheit. Das dauert etwa zehn Sekunden, am Ende steht das Tray wieder am alten Platz. Ein Lauf ergab zum Beispiel:

```
$ uv run examples/check.py
50 Lagen, 300 Platinen gefunden, 0 nicht
Abweichung im Mittel 0.059 mm, höchstens 0.156 mm und 0.20°
```

Ein Pixel ist hier 0,22 mm groß. Auf demselben Weg zeigt sich, ab wann ein Algorithmus versagt: mit **Rauschen**, anderer **Helligkeit**, einer schräg stehenden Kamera oder einem kleineren Bild.

## 7. Zusammenspiel mit der SPS

1. Die SPS fährt den Roboter in Position und sagt dem Bildverarbeitungsprogramm „jetzt aufnehmen“. Sie nimmt dafür denselben Weg wie später an der Anlage, zum Beispiel ADS oder TCP/IP.
2. Das Programm holt `image.png`, rechnet und gibt die Koordinaten zurück.
3. Die SPS fährt das Ziel an und hängt das Teil mit `bAttach` an, siehe [`04_sps.md`](04_sps.md) §4. Seine Nummer kennt das Bild nicht. Sie kommt von einem Bereichssensor am Greifer, siehe [`02_bedienung.md`](02_bedienung.md) §8.

Auch in der SPS ist die Kamera ein Objekt: `GVL_Sim.aObj[n].stPose` enthält ihre Lage.

## 8. Von einem anderen Rechner aus

Ohne weitere Angabe sind Oberfläche und Kameras nur auf dem eigenen Rechner erreichbar. Für den Zugriff aus einer VM oder von einem anderen Rechner:

```
./start.sh --host 0.0.0.0
```

Statt `localhost` gilt dann die Adresse des Simulator-Rechners, im Beispiel aus [`03_ads.md`](03_ads.md) §2 also `http://192.168.164.1:8101/`. Läuft dort eine Firewall, muss sie TCP 8000 und die Ports der Kameras durchlassen. RTSP braucht keine weiteren Ports, auch die Bilder kommen über diese eine Verbindung.

> ⚠ Es gibt keine Anmeldung. Nur in einem Netz verwenden, dem du vertraust.

## 9. Geschwindigkeit

Höchste Bildrate einer einzelnen Kamera, gemessen auf einem Notebook mit 8 Prozessorkernen:

| Bildgröße | mit Grafikkarte (Intel Iris Xe) | nur mit dem Prozessor |
|---|---|---|
| 640 × 480 | 57 Bilder/s | 14 Bilder/s |
| 1440 × 1080 | 42 Bilder/s | 3 Bilder/s |
| 1440 × 1080 mit Verzeichnung | 33 Bilder/s | 1,5 Bilder/s |
| 2448 × 2048 | 20 Bilder/s | 1 Bild/s |

- Mehrere Kameras teilen sich die Leistung. Vier Kameras mit 1440 × 1080 Pixeln schafften je 13 Bilder/s.
- Ein Einzelbild mit 1440 × 1080 Pixeln dauert 30 ms, ohne Grafikkarte 0,2 s.
- Die Kameras laufen in einem eigenen Prozess mit niedriger Priorität. Auch bei vier beobachteten Kameras hielt die Simulation ihren Takt von 10 ms. Ohne Grafikkarte kam einer von hundert Zyklen 10 ms zu spät.
- Bei mehreren Grafikkarten wählt `GLCONTEXT_DEVICE_INDEX=1 ./start.sh` die zweite.

## 10. Was das Bild nicht zeigt

Die Geometrie stimmt: Lage, Sichtfeld, Verzeichnung und Verdeckung sind wie bei der eingestellten Kamera. Das Aussehen ist einfacher als auf einem Foto:

| Im Simulator | Im echten Bild |
|---|---|
| ein Hauptlicht von schräg vorn mit Schatten, gleichmäßiges Umgebungslicht, Ringlicht | mehrere Lampen, Fenster, Halbschatten |
| matte Flächen in der Farbe aus der CAD-Datei, STL-Teile einfarbig | Glanz auf Metall, Spiegelungen, Durchsichtiges, Aufdrucke, Kratzer |
| überall scharf, auch in Bewegung | begrenzte Schärfentiefe, Bewegungsunschärfe |

Ablauf, Koordinaten und Rechenweg lassen sich also gut testen. **Schwellwerte und Farben gehören am Ende mit echten Bildern eingestellt.**

Weitere Grenzen:

- **RTSP endet bei 2040 Pixeln** Breite oder Höhe, so verlangt es das Format für JPEG-Bilder. Größere liest nur GStreamer. Über HTTP geht jede Größe.
- **Aufzeichnungen:** Beim Abspielen zeigen die Kameras weiter den Live-Zustand.
- **Kein Tiefenbild.** Die Kamera liefert nur Farbe oder Graustufen.
- **Kein GigE Vision.** Das Protokoll braucht neben dem Bild eine eigene Steuerung über Register und eine Gerätebeschreibung in XML. Das lohnt sich erst, wenn ein Programm weder HTTP noch RTSP noch Dateien lesen kann.

## 11. Fehlersuche

Meldungen stehen anstelle des Livebilds in den Eigenschaften der Kamera, im Baum erscheint ein Warnzeichen.

| Beobachtung | Ursache und Abhilfe |
|---|---|
| Der Port … lässt sich nicht öffnen | Ein anderes Programm oder ein zweiter Simulator benutzt ihn. Anderen Port eintragen. Wird er frei, verschwindet die Meldung nach zwei Sekunden von selbst |
| Den Port … benutzt schon „…“ | Zwei Kameras hätten denselben Port. Eine freie Nummer wählen |
| Mit dieser Verzeichnung faltet sich das Bild am Rand | Die Werte passen nicht zum Bildwinkel, oft durch ein falsches Vorzeichen oder vertauschte Werte. Die Reihenfolge ist k1, k2, p1, p2, k3 |
| Die Grafik für die Kamerabilder startet nicht | OpenGL 3.3 fehlt. Unter Ubuntu und Linux Mint die Pakete `libgl1`, `libegl1` und `libgl1-mesa-dri` installieren |
| Der Kameraprozess ist abgebrochen | Er startet von selbst neu. Der Grund steht im Terminal, in dem der Simulator läuft |
| Livebild im Browser, aber kein Bild von einem anderen Rechner | `--host 0.0.0.0` fehlt, oder die Firewall lässt den Port der Kamera nicht durch (§8) |
| OpenCV öffnet RTSP, liefert aber kein Bild | Bild größer als 2040 Pixel. HTTP nehmen |
| `check.py` endet mit „HTTP Error 400“ | Der Live-Betrieb ist an. Auf **Bearbeiten** schalten |
| `pick.py` findet nichts | Die Farbgrenzen passen nicht zum Teil, oder es liegt nicht ganz im Bild |

## 12. Ideen für später

- **Auslösen durch die SPS:** ein Bit in `GVL_Sim`, das ein Bild aufnimmt und bereitstellt.
- **Tiefenbild** für 3D-Kameras.
- **Kalibrierplatte** als Vorlage, um auch die Kalibrierung zu üben.
- **GigE Vision** auf Grundlage der freien Bibliothek Aravis, die eine nachgebildete Kamera mitbringt.
