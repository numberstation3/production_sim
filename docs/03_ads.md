# Verbindung zu TwinCAT

Nachschlagewerk zu Route, Einstellungen und Fehlersuche. Die Reihenfolge für das erste Mal steht in [`05_inbetriebnahme.md`](05_inbetriebnahme.md).

> **Stand:** Der ADS-Teil ist gegen eine nachgebildete Steuerung getestet, die auf Protokollebene antwortet. **Mit echtem TwinCAT ist er noch nicht ausprobiert.** Abschnitt 2 beruht auf der Beckhoff-Dokumentation.

## 1. Was übertragen wird

| Gegenstelle | ADS-Port | Gelesen | Geschrieben |
|---|---|---|---|
| NC | 501 | Name, Einheit und Position jeder verknüpften Achse | nichts |
| SPS | 851 | verknüpfte Variablen, Befehle in `GVL_Sim` | Zustände in `GVL_Sim`, zusätzliche Sensorvariablen |

NC und SPS sind voneinander unabhängig. Ohne SPS-Programm bewegen sich die Achsen trotzdem, und ohne NC funktionieren Zylinder und Greifer an SPS-Variablen.

Der Simulator schreibt **nie** in die NC. Er kann keine Achse bewegen.

## 2. Route eintragen

Der Rechner mit dem Simulator braucht in TwinCAT eine Route. Die Werte in diesem Abschnitt sind ein Beispiel für TwinCAT in einer VMware-VM mit NAT und den Simulator auf dem Rechner darunter:

| Angabe | Beispiel | Woher |
|---|---|---|
| IP-Adresse des Simulator-Rechners | `192.168.164.1` | aus Sicht der VM, unter Linux `ip addr show vmnet8` |
| AmsNetId des Simulators | `192.168.164.1.1.1` | IP-Adresse mit angehängtem `.1.1` |
| IP-Adresse des TwinCAT-Rechners | `192.168.164.128` | in der VM `ipconfig` |
| AmsNetId der Laufzeit | `199.4.42.250.1.1` | Voreinstellung der Usermode-Runtime. Bei der Kernel-Runtime die des Rechners |

### 2.1 Route im Router von TwinCAT

In XAE unter **SYSTEM → Routes → Static Routes → Add…** von Hand ausfüllen (die Suche findet den Simulator nicht):

| Feld | Wert |
|---|---|
| Route Name | frei, zum Beispiel `Simulator` |
| AmsNetId | `192.168.164.1.1.1` |
| Transport Type | TCP_IP |
| Address Info | `192.168.164.1`, als IP Address |
| Target Route | Static |
| Remote Route | None |

### 2.2 Zusätzlich bei der Usermode-Runtime

Die Usermode-Runtime hat einen eigenen Router. Soll sie von einem anderen Rechner aus erreichbar sein, gehört die Route laut Beckhoff auch in ihre eigene Datei `3.1\StaticRoutes.xml` im ProgramData-Verzeichnis der Runtime ([FAQ](https://infosys.beckhoff.com/content/1031/tc170x_tc3_usermode_runtime/16309329035.html)). Bei der voreingestellten Instanz ist das:

```
C:\ProgramData\Beckhoff\TwinCAT\3.1\Runtimes\UmRT_Default\3.1\StaticRoutes.xml
```

```xml
<?xml version="1.0" encoding="UTF-8"?>
<TcConfig xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <RemoteConnections>
    <Route>
      <Name>Simulator</Name>
      <Address>192.168.164.1</Address>
      <NetId>192.168.164.1.1.1</NetId>
      <Type>TCP_IP</Type>
      <Flags>64</Flags>
    </Route>
  </RemoteConnections>
</TcConfig>
```

Gibt es die Datei schon, nur den `<Route>`-Block ergänzen. Danach die Runtime beenden und neu starten, damit ihr Router die Datei liest.

### 2.3 Windows-Firewall

Eingehende Verbindungen auf TCP 48898 müssen erlaubt sein. Falls eine Regel fehlt, in einer PowerShell als Administrator:

```powershell
New-NetFirewallRule -DisplayName "ADS vom Simulator" -Direction Inbound -Protocol TCP -LocalPort 48898 -RemoteAddress 192.168.164.1 -Action Allow
```

## 3. Einstellungen im Simulator

Oben rechts auf die Verbindungsanzeige klicken. Die Einstellungen gehören zum Projekt und sind im Live-Betrieb gesperrt.

| Feld | Bedeutung |
|---|---|
| Mit TwinCAT verbinden | schaltet ADS ein. Ohne den Haken lassen sich die Achsen von Hand bewegen |
| IP-Adresse des TwinCAT-Rechners | `192.168.164.128` im Beispiel |
| AmsNetId der Laufzeit | `199.4.42.250.1.1` bei der Usermode-Runtime |
| Eigene AmsNetId | leer lassen. Der Simulator nimmt die eigene IP-Adresse mit `.1.1`, so wie in der Route |
| Port der NC, Port der SPS | 501 und 851 |
| Zykluszeit | 10 ms. Schneller als die SPS-Task bringt nichts |
| Globale Variablenliste | `GVL_Sim` |

In den beiden **Beispielen** steht als IP-Adresse `127.0.0.1`, dort antwortet die nachgebildete Steuerung. Mit der Adresse des TwinCAT-Rechners arbeitet dieselbe Zelle mit dem echten Programm aus `plc/Demo` oder `plc/LinksRechts`.

## 4. Fehlersuche

Das Fenster zeigt vier Schritte. Der erste mit einem Warnzeichen ist die Ursache.

| Meldung | Ursache | Abhilfe |
|---|---|---|
| Keine Antwort von … TCP-Port 48898 | Rechner aus, falsche IP-Adresse oder Firewall | Rechner anpingen, §2.3 |
| … ist geschlossen | Der Rechner antwortet, aber es läuft kein TwinCAT-Router | TwinCAT starten |
| Der Router von TwinCAT beantwortet keine ADS-Anfragen | Es fehlt die Route zum Simulator, oder ihre AmsNetId stimmt nicht | §2.1 und §2.2. Die erwartete AmsNetId steht in der Meldung |
| Der Router antwortet, kennt aber die AmsNetId … nicht | falsche AmsNetId der Laufzeit, oder die Usermode-Runtime läuft nicht | AmsNetId im Fenster der Runtime ablesen. War die übliche beim Start belegt, zählt die Runtime das zweite Byte hoch, zum Beispiel `199.5.42.250.1.1` |
| Keine NC gefunden | Config-Modus oder keine NC-Konfiguration | Konfiguration aktivieren, Run-Modus |
| NC-Achse „…“ gibt es nicht | Name weicht ab oder die Achse ist deaktiviert | Achse aus der Liste neu auswählen |
| Für „…“ ist noch nichts ausgewählt | Als Quelle ist NC-Achse oder SPS-Variable eingestellt, aber der Name fehlt | Achse oder Variable auswählen, oder auf **Handbetrieb** stellen |
| Auf Port 851 läuft kein SPS-Programm | SPS nicht geladen, oder das Projekt hat einen anderen Port | Port im SPS-Projekt nachsehen |
| SPS läuft, aber ohne GVL_Sim | Die Bausteine aus `plc/Sim` fehlen im Projekt | [`04_sps.md`](04_sps.md) §1 |
| … GVL_Sim ist anders aufgebaut … | Bausteine und Simulator haben verschiedene Stände. NC-Achsen und einzelne Variablen laufen weiter, Anhängen und Zustände nicht | `plc/Sim` neu übernehmen |
| … ein anderer Simulator schreibt schon in GVL_Sim | Zwei Simulatoren sind mit derselben SPS verbunden. Der zweite liest nur mit: Achsen bewegen sich, Teile und Sensoren nicht | Einen von beiden beenden, der andere übernimmt nach etwa zwei Sekunden |
| SPS-Variable „…“ gibt es nicht | Name weicht ab, oder das Programm ist nicht geladen | Variable aus der Liste neu auswählen |
| SPS-Variable „…“ gehört schon zu „…“ | Zwei Sensoren sollen dieselbe Variable schreiben | jedem Sensor eine eigene Variable geben |
| SPS-Variable „…“ lässt sich nicht beschreiben | Ein Sensor soll zum Beispiel in eine Konstante schreiben | andere Variable wählen |

Reißt die Verbindung ab, bleibt alles stehen, wo es ist. Der Simulator verbindet sich alle zwei Sekunden neu. Zeit und Grund der letzten Unterbrechung stehen unter den vier Schritten. Nach **Activate Configuration** oder einem Online-Change sucht er Achsen und Variablen von selbst neu.

## 5. NC-Achsen verknüpfen

1. In TwinCAT je simulierter Achse eine NC-Achse anlegen. Drehachsen brauchen die Einheit Grad, Linearachsen mm.
2. Ohne Hardware nichts verknüpfen: Der Encoder ist dann ein *Simulation Encoder*, die Istposition folgt der Sollposition.
3. Im Simulator den Roboter anklicken, unter **Verknüpfung mit TwinCAT** bei A1 die Achse auswählen und **Übrige Achsen fortzählen** drücken. Neben jedem Feld steht der Wert aus TwinCAT.

Die Verknüpfung gilt dem **Namen** der Achse. Wird sie in TwinCAT umbenannt, muss sie hier neu ausgewählt werden.

**Vorzeichen und Nullpunkt:** Jede Kinematik zählt ihre Achsen so wie die Transformation in TwinCAT. Der 6-Achs-Roboter steht bei 0 zum Beispiel gestreckt nach oben und dreht um Z, Y, Y, Z, Y, Z. Alle Typen beschreibt [`07_kinematiken.md`](07_kinematiken.md) §4.

- **Mit Transformation:** Faktor 1 und Versatz 0 lassen. Zählt die Achse anders, wird das in der NC eingestellt, denn TwinCAT rechnet mit demselben Wert.
- **Ohne Transformation:** Andere Nullstellung oder anderer Drehsinn werden in den Eigenschaften der einzelnen Achse mit **Versatz** und **Faktor** ausgeglichen.

**Startwerte:** Manche Kinematiken haben bei 0 keine mögliche Stellung, zum Beispiel Hexapod und Seilroboter. Ihre NC-Achsen müssen vor dem Live-Betrieb auf passende Werte gesetzt werden, siehe [`05_inbetriebnahme.md`](05_inbetriebnahme.md) §3.4.

**Zahnräder, Riemen, Zahnstangen:** Der Faktor rechnet auch Einheiten um. Eine Achse in Umdrehungen bekommt zum Beispiel den Faktor 360.

## 6. SPS-Variablen als Quelle

Für Achsen ohne NC, zum Beispiel pneumatische Greifer: **SPS-Variablen** wählen und den Namen eintragen, etwa `MAIN.bGreiferZu`. Erlaubt sind BOOL und alle Zahlentypen, auch Elemente eines Feldes wie `GVL_IO.aPos[3]`.

Beim Parallelgreifer bedeutet 0 offen und 1 geschlossen. Der Hub steht schon im Faktor, die Schließgeschwindigkeit unter **Tempo**. Ob der Greifer angekommen ist, meldet `bInPos` des Fingers.

**Endlagen zurückmelden:** Hat der echte Greifer Endschalter, wertet das SPS-Programm sie schon aus. Trage ihre Variablen beim Greifer unter **Endlage offen in BOOL schreiben** und **Endlage geschlossen in BOOL schreiben** ein, etwa `GVL_IO.bGreiferIstZu`. Der Simulator schreibt sie wie die Endschalter, das Programm bleibt unverändert. Bei Zylindern und anderen Achsen stehen die beiden Felder in der Achse unter **Endlagen an die SPS melden**.

- TRUE gilt ab 0,5 mm oder 0,5° vor dem Ende.
- Jede Endlage braucht eine eigene Variable, also nicht die, mit der die SPS den Greifer schließt.
- Der Simulator kennt keine Kräfte. Die Finger fahren auch mit einem Teil bis zum eingestellten Hub, und „geschlossen“ kommt. Am echten Greifer hält das Teil sie womöglich vorher auf. Ob ein Teil da ist, meldet ein Bereichssensor am TCP, siehe [`02_bedienung.md`](02_bedienung.md) §8.

## 7. Wenn die Route nicht zustande kommt

| Weg | Aufwand | Bemerkung |
|---|---|---|
| Simulator auf dem TwinCAT-Rechner starten | klein | ADS läuft dort über den Router von TwinCAT, eine Route ist nicht nötig. Im Browser des Linux-Rechners die Adresse der VM öffnen. Für Windows vorbereitet, aber noch nicht ausprobiert |
| Kernel-Runtime statt Usermode-Runtime | mittel | Nur ein Router, §2.2 entfällt. In der VM müssen Hyper-V und Kernisolierung ausgeschaltet sein |

Für den ersten Weg im Projektordner unter Windows, mit installiertem uv und Node.js:

```powershell
cd frontend; npm ci; npm run build; cd ..
uv run --project backend python -m prodsim --host 0.0.0.0
```

`--host 0.0.0.0` macht den Simulator im Netz erreichbar. Er hat keine Anmeldung, also nur in einem Netz verwenden, dem du vertraust.

## 8. Quellen

- [ADS-Spezifikation der NC](https://infosys.beckhoff.com/content/1033/tc3_ads_intro/713061899.html): Achsnamen, Einheiten und Positionen über Port 501
- [Sammelkommandos](https://infosys.beckhoff.com/content/1033/tc3_adsdll2/124835083.html): alle Werte in einer Anfrage
- [Usermode-Runtime, FAQ](https://infosys.beckhoff.com/content/1031/tc170x_tc3_usermode_runtime/16309329035.html): eigener Router, Zugriff von einem anderen Rechner, AmsNetId
- [Aufbau von StaticRoutes.xml](https://infosys.beckhoff.com/content/1031/twincat_bsd/12459254539.html), dort am Beispiel TwinCAT/BSD
