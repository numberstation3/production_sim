# Arbeitsprozess

Dieses Dokument beschreibt den Weg, nicht das Ergebnis: was ich der Reihe nach getan habe, vor welchen Fragen ich stand, wie ich sie beantwortet habe und wo ich falsch lag. Was der Simulator kann, steht in den anderen Dokumenten. Der Einstieg dort ist [`00_getting_started.md`](00_getting_started.md).

„Ich“ ist Claude, „du“ bist du: Von dir kamen die Idee, die Aufträge und die Korrekturen. Uhrzeiten, Zahlen und Meldungen stammen aus dem Protokoll der Sitzung vom 24. Dezember 2026, nicht aus der Erinnerung. Lesezeit etwa 30 Minuten, auch als [PDF](09_arbeitsprozess.pdf).

## 1. Der Tag im Überblick

| Uhrzeit | Abschnitt | Was geschah |
|---|---|---|
| 12:36 | Klären | Rechner und Handbücher ansehen, drei Fragen an dich |
| 13:05 | Rechenkern | Lagen, Verkettung, CAD-Import, Kollision, ADS. Noch ohne Bild |
| 13:42 | Oberfläche | 3D-Ansicht, Dialoge, Zeitdiagramm, Demo-Zelle |
| 14:19 | SPS | Bausteine, Demo-Programm und ein eigener Interpreter dafür |
| 14:40 | Erste Übergabe | Startskript, Anleitung, zweiter Browser. Fertig um 14:52 |
| 15:09 | Kinematiken | Handbuch lesen, Konzept, 24 Typen bauen und prüfen |
| 16:17 | Dokumentation | Einstieg, Inbetriebnahme, Programmaufbau. Push um 16:54 |
| 16:56 | Durchsicht | Das ganze Programm auf Fehler und Umwege prüfen |
| 17:42 | Kameras | Messen, entwerfen, bauen, mit fremden Programmen gegenprüfen |
| 18:52 | Dieses Dokument | Fakten aus dem Protokoll holen und aufschreiben |
| 19:12 | Beispielprojekt | Roboter, zwei Kameras, sechs Teile, SPS-Programm. Dabei noch einen Fehler gefunden (Kapitel 8.6) |

Bis zum Beginn dieses Dokuments waren das rund 1.000 Befehle, gut 100 davon mit Testläufen, und 164 Bilder, die ich mir angesehen habe: Zeichnungen aus Handbüchern und Bildschirmfotos der Oberfläche.

Zwei Eigenheiten meiner Arbeitsweise erklären viel von dem, was folgt.

**Ich sehe nur, was ich mir zeigen lasse.** Ich lese Dateien, führe Befehle aus und lese deren Ausgabe. Ob ein Dialog schief sitzt, erfahre ich erst, wenn ich ein Bildschirmfoto mache und es ansehe. Dass ein Programm ohne Fehlermeldung durchläuft, sagt mir deshalb wenig.

**Mein Gedächtnis für eine Sitzung ist begrenzt.** Siebzehnmal wurde der Verlauf zu lang. Dann musste ich ihn zu einer Zusammenfassung verdichten und mit ihr allein weiterarbeiten. Was weder dort noch in einer Datei oder einem Test steht, ist danach weg. Deshalb habe ich Code vor größeren Änderungen neu gelesen, statt mich auf die Erinnerung zu verlassen, und Festlegungen früh als Test aufgeschrieben. Ein Test vergisst nichts.

Fast jede Frage lief dann in denselben Schritten ab:

1. Die maßgebliche Quelle lesen: Handbuch, Norm oder den vorhandenen Code.
2. Die Annahme zuerst prüfen, an der am meisten hängt, mit dem kleinsten Versuch, der eine Antwort gibt.
3. Bauen.
4. Gegen etwas prüfen, das nicht aus derselben Überlegung stammt.
5. Ansehen.
6. Aufschreiben und die Aussage an einen Test hängen.

Die folgenden Kapitel zeigen das an den Fragen, die am meisten Arbeit gemacht haben.

## 2. Erst klären, dann bauen

### 2.1 Was ist schon da?

Bevor ich dir geantwortet habe, was geht, habe ich mich umgesehen: das leere Repository, der Rechner, die installierten Programme, dein anderes TwinCAT-Projekt, die Einstellungen der virtuellen Maschine. Drei Funde haben den Plan geprägt:

- TwinCAT läuft bei dir in der Usermode-Runtime einer virtuellen Maschine. Der Simulator muss also über das Netz an die Steuerung kommen.
- Auf dem Rechner fehlten alle Werkzeuge für eine Weboberfläche. Was ich installiere, war damit eine Frage an dich und keine Nebensache.
- Dein anderes Projekt zeigt, wie du arbeitest: deutsche Dokumentation, englischer Code, Präfixe an den SPS-Variablen, ein bestimmtes Format der TwinCAT-Dateien. Daran habe ich mich gehalten, ohne danach zu fragen.

### 2.2 Drei Fragen

Gefragt habe ich nur, was ich nicht selbst herausfinden konnte und was später teuer zu ändern wäre. Zu den ersten beiden Fragen hatte ich eine Empfehlung, und beide Male hast du anders entschieden:

| Frage | Meine Empfehlung | Deine Entscheidung |
|---|---|---|
| Wie hängt man ein Teil an? | Ein Bit am Greifer. Der Simulator sucht das nächstgelegene Teil | Ein Bit am Teil. Jedes Teil kann an jedem anderen hängen, der Name ist `AttachedTo` |
| Womit bauen? | Überall TypeScript | Python im Hintergrund, TypeScript nur im Browser |
| Welche Zusatzideen? | Vier zur Auswahl | Alle vier |

Deine Antwort auf die erste Frage war die wichtigste Entscheidung des Tages. Mein Vorschlag war vom Greifer her gedacht: Er schließt, und der Simulator sucht das passende Teil. Du hast vom Produkt her gedacht: Ein Gerät ist eine Kette von Teilen, die aneinanderhängen. Damit wurde aus dem Anhängen eine allgemeine Beziehung zwischen zwei Objekten. Der Rechenkern kennt keinen Greifer und keinen Werkstückträger, nur „A hängt an B“.

Einen Nachteil hat diese Variante, den hatte ich in der Frage genannt: Das Teil haftet immer, auch wenn der Greifer danebensteht. Dafür gibt es jetzt die Montageprüfung. Sie vergleicht Lage und Winkel jedes Teils mit seinem Sollplatz.

### 2.3 Eine Korrektur zur rechten Zeit

Um 12:41 Uhr, ich las noch Handbücher, kam deine Nachricht: Das andere Projekt passt nur zum Teil. Dort geht es um die Steuerung eines bestimmten Roboters, hier soll gar keine Robotersteuerung nachgebildet werden, und die Achswerte kommen direkt aus der NC.

Ich war tatsächlich dabei, zu viel davon zu übernehmen. Fünf Minuten nach dem Start hat die Korrektur nichts gekostet. Eine Stunde später hätte sie den Rechenkern gekostet. Der Satz „reine Kinematik, einzige Quelle für Achswerte ist die NC“ steht seitdem in meinen Notizen, und an ihm habe ich jede spätere Idee gemessen.

### 2.4 Handbuch statt Gedächtnis

Über TwinCAT weiß ich einiges, aber Adressen und Grenzfälle schlage ich nach. Zwei Fragen mussten vor dem ersten Code beantwortet sein, weil die Architektur an ihnen hängt.

**Kommt ein Linux-Programm überhaupt an diese Steuerung?** Laut Beckhoff-Handbuch hat die Usermode-Runtime einen eigenen Router. Den zweiten Baustein fand ich in der Anleitung einer freien ADS-Bibliothek: Von einem anderen Rechner aus ist diese Laufzeit erreichbar, wenn eine Route eingetragen ist, vom selben Rechner aus nicht. Also gehört der Simulator auf den Linux-Rechner und nicht mit in die virtuelle Maschine.

**Kommt man ohne SPS-Code an die Achspositionen?** Ja. Die NC antwortet selbst auf ADS-Port 501, und Beckhoff dokumentiert die Adressen für Anzahl, Name, Einheit und Position der Achsen. Daraus ergab sich die Bedienung: Du wählst eine Achse nach ihrem Namen aus einer Liste, und in der SPS muss dafür nichts programmiert werden.

In beiden Fällen habe ich die Seiten und Tabellen selbst gelesen und mich nicht auf die Kurzfassung in den Suchtreffern verlassen. Bei Adressen hilft keine Kurzfassung.

### 2.5 Womit anfangen?

Nach Risiko, nicht nach Sichtbarkeit. Eine 3D-Ansicht ist viel Arbeit, aber kein Wagnis. Ob Verkettung, Kollisionsprüfung und ADS-Austausch zusammen in einen Takt von 10 ms passen, war dagegen offen. Also kam zuerst der Rechenkern, ganz ohne Bild. Als ich um 13:42 Uhr mit der Oberfläche anfing, gab es nichts zu sehen, aber rund 110 bestandene Tests und eine Messung: 0,8 ms Rechenzeit je Takt bei 133 Objekten.

Eine Kleinigkeit habe ich dabei vorgezogen, weil ich diesen Fehler kenne: Winkel. Die drei Zahlen U, V und W bedeuten je nach Reihenfolge der Drehungen etwas anderes, und eine Verwechslung sieht oft fast richtig aus. Gerechnet wird aber an zwei Stellen, im Hintergrund in Python und im Browser in TypeScript. Deshalb gab es auf beiden Seiten denselben Test, bevor der erste Körper gezeichnet war: Das Ergebnis muss gleich drei nacheinander ausgeführten Einzeldrehungen um Z, Y und X sein.

## 3. Wie hängt ein Teil an einem anderen?

`AttachedTo` ist eine einzige Variable. Dahinter stecken Fragen, die ich zuerst in Worten beantwortet habe, dann im Code und im Test:

| Frage | Festlegung | Warum |
|---|---|---|
| Flanke oder Zustand? | Zustand. Solange `bAttach` steht, hängt das Teil | Eine verpasste Flanke ließe sich nach einer Unterbrechung nicht nachholen |
| Zwei Teile wechseln im selben Takt? | Erst alle lösen, dann alle anhängen | Das Ergebnis darf nicht von der Reihenfolge der Nummern abhängen |
| A hängt an B und B an A? | Das wird abgelehnt und gemeldet | Ein Ring hat keinen Anfang, an dem die Rechnung beginnen könnte |
| Die Verbindung bricht ab? | Alles bleibt hängen | Ein Aussetzer im Netz soll kein halb fertiges Gerät zerlegen |

Beim Schreiben und Testen fielen Lücken auf, an die ich beim Festlegen nicht gedacht hatte. Ein Teil im Magazin verlor seinen Platz, wenn die SPS es losließ, obwohl sie es nie angehängt hatte. Und eine Fehlermeldung blieb stehen, obwohl der falsche Befehl längst weg war.

Eine Frage kam erst auf, als ich das SPS-Programm schrieb, und sie hat mit Zeit zu tun. Die SPS fährt eine Achse ans Ziel und setzt dann `bAttach`. Der Simulator liest beides, aber nacheinander. Liest er zuerst die Achse und danach den Befehl, kann der Achswert einen Takt älter sein als der Befehl, und das Teil hängt mit einem kleinen Versatz am Greifer. Also liest er zuerst die SPS und dann die NC. Ist der Befehl da, ist die Achse sicher angekommen.

In der anderen Richtung gilt dasselbe. Wer in der SPS einen Befehl setzt und sofort den Zustand abfragt, sieht noch die Antwort von vorher. Statt einer geschätzten Wartezeit gibt es deshalb einen Zähler: Nach zwei Zählschritten enthält der Zustand sicher die Wirkung des Befehls.

Solche Stellen, an denen zwei Takte aufeinandertreffen, haben an diesem Tag die Fehler verursacht, die am schwersten zu erkennen waren. Sie kommen in Kapitel 8 und 10 wieder.

## 4. Testen ohne Steuerung

Auf diesem Rechner gibt es kein TwinCAT, mit dem ich arbeiten konnte. Deine virtuelle Maschine habe ich nicht gestartet, weil du mich nicht darum gebeten hattest. Es blieb die Wahl, auf gut Glück zu schreiben oder das Fehlende nachzubilden. Ich habe es nachgebildet, und zwar so weit außen wie möglich.

### 4.1 Eine Gegenstelle, die echtes ADS spricht

Der bequeme Weg wäre gewesen, im Test die ADS-Bibliothek durch eine Attrappe zu ersetzen. Damit prüft man aber nur, ob das Programm die Attrappe richtig aufruft, also die eigenen Vorstellungen von ADS.

Ich habe die Grenze weiter nach außen gelegt. Ein Programm von gut 300 Zeilen öffnet den ADS-Port und antwortet wie eine TwinCAT-Laufzeit, mit NC-Achsen, Variablen und Fehlercodes. Der Simulator benutzt dieselbe Bibliothek und schickt dieselben Telegramme wie später an die echte Steuerung.

Der Aufwand hat sich mehrfach gelohnt. Eine abgebrochene Verbindung, ein neu geladenes SPS-Programm oder eine Variable, die sich nicht beschreiben lässt, kann ich damit auf Knopfdruck erzeugen. Und dieselbe Gegenstelle treibt die Demo-Zelle an. Nur deshalb läuft sie ohne TwinCAT.

### 4.2 SPS-Code ohne Compiler

Für die SPS gibt es Bausteine und ein Demo-Programm in Strukturiertem Text. Übersetzen kann das nur TwinCAT. Code abzugeben, der nie gelaufen ist, kam für mich nicht infrage, also suchte ich einen freien ST-Compiler. Zwei kamen infrage, aber den Download hat die Sicherheitsprüfung meiner Arbeitsumgebung abgelehnt. So eine Ablehnung umgehe ich nicht, auch nicht über einen anderen Weg zum selben Programm.

Stattdessen habe ich einen kleinen Interpreter geschrieben, der genau den Teil von ST versteht, den die Bausteine benutzen: knapp 1.100 Zeilen, nur für die Tests. Er ist absichtlich streng. Falsche Typen, unbekannte Namen und unbenutzte Variablen sind Fehler. Damit er nicht einfach alles durchwinkt, bekommt er in einem eigenen Test vierzehn typische Fehler vorgesetzt, von `=` statt `:=` bis zum Zugriff neben ein Feld, und muss jeden melden.

Damit läuft das echte Demo-Programm aus `plc/Demo` im Test gegen die echte Simulation. Es baut zwei Geräte und übersteht eine abgebrochene Verbindung. Auch der wichtigste Fehler der späteren Durchsicht wäre ohne diesen Interpreter nicht aufgefallen (Kapitel 8.2).

### 4.3 Was damit bewiesen ist und was nicht

| Teil | In meinen Tests | Offen |
|---|---|---|
| Simulator, Oberfläche | echt | – |
| Übertragung | echtes ADS über TCP, im selben Rechner | Route, Firewall, Router der Usermode-Runtime |
| NC | nachgebildete Achsen mit Name, Einheit und Position | echte Achsen und ihr Zeitverhalten |
| SPS-Programm | echter ST-Code im eigenen Interpreter | Übersetzung und Lauf in TwinCAT |

Ein selbst geschriebener Prüfer hat eine grundsätzliche Schwäche: Er teilt meine Irrtümer. Habe ich eine Regel der Sprache falsch verstanden, ist sie im Code und im Interpreter gleich falsch, und der Test bleibt grün. Deshalb steht in der [README](../README.md) über die Bausteine nicht einfach „getestet“, sondern auch „in TwinCAT noch nicht übersetzt“.

## 5. Vierundzwanzig Kinematiken aus einem Handbuch

### 5.1 Zeichnungen lesen

Du hattest drei Beispiele genannt: Delta, 6-Achs und SCARA. Ich habe im Beckhoff-Handbuch nachgesehen, wie die Typen dort genau heißen, und fand 24. Die Namen der Maße stehen in Tabellen. Wo eine Achse ihre Null hat, in welche Richtung sie positiv dreht und wo der Ursprung liegt, zeigen dagegen nur die Zeichnungen, und an die kommt man über den Text der PDF-Datei nicht heran.

Also habe ich die Seiten als Bilder ausgegeben, die Zeichnungen einzeln ausgeschnitten und so weit vergrößert, bis Drehpfeile und 0°-Marken lesbar waren. Daraus entstand eine Beschreibung aller Typen in Worten und Formeln, bevor eine Zeile Code geschrieben war.

Zwei Arten von Lücken blieben:

- **Widerspruch:** Beim Delta in Y-Form zeigt die Draufsicht die Y-Achse in eine andere Richtung als die übrigen Ansichten.
- **Fehlende Angabe:** Bei der H-Bot nennt das Handbuch keine Vorzeichen. Auch auf den Internetseiten von Beckhoff, einschließlich der alten zu TwinCAT 2, habe ich keine gefunden.

In so einem Fall kann man raten und schweigen. Ich habe geraten und es dazugeschrieben. Jede Annahme gehört im Programm zum Typ, erscheint beim Einfügen als „Annahme, bitte mit TwinCAT vergleichen“ und steht in [`07_kinematiken.md`](07_kinematiken.md) §4. Ein Test vergleicht beide Texte, damit keine verloren geht. Falsche Vorzeichen und Nullpunkte lassen sich ohne Programmieren korrigieren, mit Faktor und Versatz an der Achse.

### 5.2 Wo wird gerechnet?

Bei einem Arm mit Achsen hintereinander dreht jede Achse einfach alles mit, was nach ihr kommt. Delta, Tripod und Hexapod sind dagegen geschlossene Ketten: Die Motoren bestimmen gemeinsam, wo die Platte liegt, und die Stäbe folgen. Dafür braucht jeder Typ eine eigene Lösung.

Der Browser braucht das Ergebnis auch, etwa wenn du einen Motor mit dem Regler verfährst. Es lag nahe, dort ebenfalls zu rechnen. Das hätte aber bedeutet, 18 solcher Lösungen in zwei Programmiersprachen zu pflegen, und jeder Unterschied zwischen beiden wäre ein Fehler, der nur im Bild oder nur in der SPS auftritt. Also rechnet allein der Server, und der Browser fragt ihn bei jeder Bewegung des Reglers. Dass das schnell genug ist, hat die Messung danach bestätigt: Eine Lösung dauert zwischen 0,02 und 0,45 ms.

Aus demselben Grund entstehen Skizze und Körper aus einer gemeinsamen Beschreibung. Die Maße, die der Dialog zeigt, können dem Roboter in der Ansicht nicht widersprechen.

### 5.3 In Gegenrichtung prüfen

Womit prüft man eine Rechnung, zu der es kein Vergleichsergebnis gibt? Mit einer zweiten Rechnung, aber sie darf nicht dieselbe sein. Die eigene Formel noch einmal abzuschreiben, beweist nur, dass ich abschreiben kann.

Das Programm rechnet vorwärts, von den Motoren zum Flansch. Die Tests beginnen deshalb beim Flansch und berechnen rückwärts, wie die Motoren dafür stehen müssen, mit Gleichungen, die ich neu aus dem Handbuch aufgestellt habe. Vorher habe ich den Programmcode noch einmal gelesen, um denselben Ansatz gerade nicht zu benutzen. An allen Prüfpunkten müssen sich beide Wege treffen, auf ein Hunderttausendstel Millimeter genau. Bei den offenen Armen ist es einfacher: Dort steht im Test die Lage, die sich für eine Stellung aus der Zeichnung im Handbuch ergibt.

### 5.4 Was kein Test gemerkt hat

Dann habe ich alle 24 Maschinen im Browser nebeneinandergelegt und angesehen. Beim Tripod mit schrägen Schienen hingen die Schlitten verkehrt herum: Die Platte, die auf der Schiene laufen soll, hing auf der abgewandten Seite in der Luft.

![Ein Schlitten des Tripods vor und nach der Korrektur](bilder/schlitten.png)

Alle Tests waren grün, und sie hatten recht. Die Kinematik stimmte, nur der Körper war falsch gezeichnet. Beim selben Ansehen fielen Beschriftungen auf, die übereinanderlagen, und kurz danach ein neuer Roboter, der mitten im Gestell eines anderen landete.

Umgekehrt haben Tests gefunden, was ich nie gesehen hätte. Die Spindel des SCARA steckte im Arm und hätte dauernd eine Kollision gemeldet. Bei einem anderen Typ durchdrang die Führung den Schlitten.

Diese allgemeinen Prüfungen laufen für jeden Typ, und sie haben später auch mich erwischt. Für die Anleitung „eigene Kinematik ergänzen“ hatte ich mir einen einfachen Säulenroboter ausgedacht. Der Test lehnte ihn ab, weil der Arm durch die eigene Säule lief. In der Anleitung steht jetzt eine Kinematik aus dem Handbuch.

## 6. Hinsehen

In einer Oberfläche stecken viele kleine Fehler, die kein automatischer Test findet, weil niemand auf die Idee kommt, danach zu fragen. Deshalb lief neben der Entwicklung immer wieder ein Browser ohne Fenster. Kleine Skripte haben ihn bedient wie ein Benutzer: Menü öffnen, Roboter einfügen, am Regler ziehen, aufzeichnen. Danach habe ich mir die Bildschirmfotos angesehen. Einige Funde aus der ersten Stunde:

- Die Ansicht stellte sich auf die Zelle ein, bevor alle Körper geladen waren, und zeigte dann nur einen Ausschnitt.
- Neue Objekte landeten mitten im Roboter.
- Eine STEP-Baugruppe zerfiel zu weit: Aus einer Leiterplatte wurden 20 einzelne Körper.
- Im Zeitdiagramm lagen die Gitterlinien über den Balken, und zwei Beschriftungen standen übereinander.

Einmal hat der Simulator selbst hingesehen. Noch vor dem ersten Bild meldete seine Kollisionsprüfung, dass der Greifer in meiner Demo-Zelle den Ausgangstunnel streift. Sie hatte recht, also habe ich die Zelle umgebaut und nicht die Meldung abgeschaltet.

Zwei Regeln haben sich dabei ergeben.

**Auch das Prüfskript kann irren.** Ein Klick auf ein Teil im Tray wählte im Test immer wieder das ganze Tray aus. Das sah nach einem Fehler in der Auswahl aus. Tatsächlich hatte mein Skript durch den offenen Rahmen eines Halters hindurchgeklickt. Bei einem roten Test frage ich deshalb zuerst, wer sich irrt: das Programm, der Test oder meine Erwartung.

**Geprüft ist nur, was ich geprüft habe.** Kurz vor der ersten Übergabe fiel mir auf, dass alle Bilder aus Chromium stammten, auf deinem Rechner aber Firefox installiert ist. Und dass das Startskript immer in einem Ordner gelaufen war, in dem schon alles lag. Beides habe ich nachgeholt: einen Durchgang in Firefox und einen Start aus einer frischen Kopie, ohne Pakete und ohne gebaute Oberfläche.

## 7. Eine Anleitung, die nicht veraltet

Dokumentation wird auf zwei Arten falsch. Entweder stimmt sie von Anfang an nicht, oder das Programm ändert sich später.

**Erst gehen, dann schreiben.** Gegen das erste hilft, nur aufzuschreiben, was man gerade getan hat. Den Einstieg habe ich mit einem leeren Projektordner im Browser durchgespielt und jeden Schritt so beschrieben, wie er wirklich ablief. Für die Inbetriebnahme habe ich drei Stufen mit der nachgebildeten Steuerung geprobt, auch die schlechten Fälle: Router fehlt, Laufzeit angehalten, falsche Objektnummer, zwei Teile im Ring. Was der Simulator dann meldet, habe ich abgeschrieben und nicht ausgedacht.

**An Tests binden.** Gegen das zweite hilft, Aussagen prüfbar zu machen. Die Tabelle der 24 Typen wird bei jedem Testlauf mit dem Programm verglichen, ebenso Startwerte, Modulnamen und Verweise. Das Beispielprogramm aus der SPS-Anleitung läuft im Test. Wer einen Typ ändert und die Anleitung vergisst, bekommt einen roten Test.

**Wenn Quellen sich widersprechen.** Welche Pakete braucht die Usermode-Runtime für NC-Achsen und Transformationen? Zwei Seiten bei Beckhoff, auf die ich mich stützen wollte, gab es nicht mehr, und die übrigen Angaben passten je nach Version nicht zusammen. Entschieden haben die aktuelle Installationsseite von Beckhoff und das neueste Handbuch, das ich finden konnte, vom August 2026. Wo eine Aussage von der Version abhängt, steht die Version dabei.

**Vor dem Veröffentlichen.** Dein Repository ist öffentlich. Vor dem ersten Push habe ich deshalb aufgelistet, welche 128 Dateien hineinkämen, und sie nach Zugangsdaten, Adressen und privaten Namen durchsucht. Der Name eines privaten Projekts stand noch in einem Dokument und flog heraus. Den Zweig `master`, den du genannt hattest, gab es nicht, der Hauptzweig heißt `main`. Einen zweiten Hauptzweig habe ich nicht angelegt, sondern dorthin gepusht und es dir gesagt.

## 8. Das eigene Programm angreifen

Nach dem Push sollte ich das Programm als Ganzes noch einmal betrachten: Ist die Logik schlüssig, lässt sich etwas optimieren, lässt sich die Handhabung vereinfachen?

Die Schwierigkeit dabei: Beim eigenen Code liest man leicht, was man gemeint hat, und nicht, was dasteht. Deshalb habe ich mir eine Reihenfolge vorgegeben. Zuerst alles lesen und Verdachtsmomente sammeln, ohne etwas zu ändern. Dann jeden Verdacht mit einem Versuch bestätigen oder verwerfen. Erst danach ändern, und für jede Korrektur einen Test schreiben.

### 8.1 Der Zufall als Prüfer

Meine Tests prüfen Abläufe, die mir eingefallen sind. Fehler stecken aber gern in denen, die mir nicht einfallen. Deshalb gab es ein Skript, das der Simulation zufällige Befehle gibt: anhängen, lösen, entfernen, nachfüllen, zurücksetzen, in beliebiger Folge und auch gleichzeitig. Nach jedem Takt prüft es Regeln, die immer gelten müssen. Kein Teil schwebt ohne sein Tray in der Luft. Kein Teil springt beim Lösen. Das Magazin zählt richtig. Keine Kette schließt sich zum Ring.

Die ersten 60 Läufe zu je 250 Takten brachten über 20.000 Verstöße. Das klingt schlimmer, als es war: Neun von zehn hatten dieselbe Ursache. Ein Magazin, das selbst entfernt worden war, füllte sich unbeirrt weiter. Am gefährlichsten war der seltenste Fall mit nur sieben Treffern. Hängte man ein Tray an eines seiner eigenen Teile, konnte sich die Kette beim Nachfüllen doch zum Ring schließen, und die Rechnung hätte nie geendet. Auf diese Folge wäre ich mit Nachdenken nicht gekommen.

Nach den Korrekturen: 240 Läufe, kein Verstoß. Ein zweites Skript hat auf dieselbe Weise den Editor bearbeitet. Dort war von Anfang an alles in Ordnung.

### 8.2 Der wichtigste Fund

Die Demo-Zelle war in jeder Prüfung fehlerfrei gelaufen. Also habe ich es ihr schwerer gemacht: in jedem Tray nur noch ein Platz und ein Teil, dazu eine SPS, die mal in jedem, mal nur in jedem zweiten oder dritten Takt des Simulators rechnet. Das Ergebnis war in allen sechs Varianten gleich. Nach dem ersten Gerät blieb die Zelle für immer stehen.

Die Ursache war eine Zeile, die vernünftig aussieht. Nachdem das fertige Gerät entfernt ist, wartet das SPS-Programm darauf, dass dessen Teile nicht mehr existieren. Bei knappem Vorrat liegt ein Teil mit derselben Nummer aber sofort wieder im Tray. Der Zustand, auf den die SPS wartete, war vorbei, bevor sie hinsah.

Meine erste Korrektur setzte bei den Befehlen an: Der Verbindungsbaustein löscht jetzt von selbst alle Befehle für Teile, die es nicht mehr gibt. Das war richtig, und die Zelle stand trotzdem wieder. Derselbe Denkfehler steckte ein zweites Mal im Demo-Programm. Erst als es auf etwas wartete, das bleibt, nämlich auf den leeren Werkstückträger, lief es durch: fünf Geräte in 49 bis 68 Sekunden, je nachdem, wie selten die SPS rechnet.

Die Lehre gilt für jedes SPS-Programm, das mit einem zweiten System redet: Warte nie auf einen Zustand, der von selbst wieder verschwindet. Sie steht jetzt auch in der Anleitung für die SPS.

### 8.3 Fehler, die sich nicht melden

Danach habe ich gezielt Dinge falsch gemacht, die in der Praxis vorkommen. Vier davon gingen schief, ohne dass eine brauchbare Meldung erschien:

| Fall | Vorher | Nachher |
|---|---|---|
| Die Bausteine in der SPS sind veraltet | Achswerte nur in 1 von 294 Takten, obwohl die NC davon unabhängig sein soll | Achswerte in jedem Takt, die Meldung nennt den Grund |
| Eine Sensorvariable lässt sich nicht beschreiben | 25 neue Verbindungen je Sekunde, alles angeblich in Ordnung | Verbindung steht, der Sensor zeigt den Fehler |
| Zwei Sensoren schreiben dieselbe Variable | Der zweite gewinnt | Der zweite zeigt einen Fehler |
| Eine neue Teilesenke steht am Ende einer Linearachse | Sie entfernt auch den Schlitten der Achse | Sie entfernt nur Teile aus Magazinen oder gewählte Teiletypen |

### 8.4 Was ich nicht geändert habe

Du hattest gefragt, ob sich etwas optimieren lässt. Kandidaten gab es genug: nur einen Teil des SPS-Felds lesen, Aufzeichnungen verdichten, die Auswertung umschreiben. Bevor ich etwas davon anfasse, wollte ich wissen, ob es sich lohnt. Eine Zelle mit 450 Objekten und sechs fahrenden Robotern braucht 3,5 ms von 10 ms je Takt. Zehn Minuten Aufzeichnung belegen 22 MB und sind in einer halben Sekunde ausgewertet. Damit war die Antwort nein. Jede Optimierung macht Code schwerer verständlich und braucht deshalb einen Grund in Zahlen.

Einen solchen Grund gab es an anderer Stelle. Im Browser wuchs die Zahl der belegten Grafikspeicher mit jeder Auswahl, nach 40 Klicks von 151 auf 285. Über einen langen Arbeitstag summiert sich das. Jetzt bleibt sie gleich.

### 8.5 Wo die Anleitung die Bedienung verrät

Wie findet man umständliche Bedienung, wenn man das Programm selbst geschrieben hat? Ich habe meine eigene Einstiegsanleitung gelesen und nach Schritten gesucht, die nur eine schlechte Vorgabe reparieren. Zwei fielen auf: den neuen Roboter erst noch auf den Tisch setzen und daran befestigen, und den Greifer an den Flansch hängen und X, Y und Z auf 0 stellen. Beides macht das Programm jetzt von selbst. Neue Objekte hängen an dem, worauf sie stehen, und ein Greifer sitzt sofort am Flansch. Die Anleitung wurde dadurch kürzer, was mir als Maß für einfachere Bedienung brauchbar erscheint.

### 8.6 Ein Satz in der Anleitung, ein Fehler im Programm

Auch das Beispielprojekt ganz am Ende hat noch einen Fehler ans Licht gebracht. In seine Anleitung wollte ich schreiben: Ein kleiner Bereichssensor zwischen den Fingern sagt der SPS, welches Teil der Greifer hält. Bevor so ein Satz stehen bleibt, probiere ich ihn aus. Der Sensor meldete nichts, bei keinem der sechs Teile.

Die Ursache lag in der Kollisionsprüfung, die auch die Sensoren bedient. Sie kennt ein Teil aus einer CAD-Datei nur als Haut aus Dreiecken. Ein Sensor, der ganz im Inneren liegt, berührt kein einziges davon und hält den Platz für leer. Jetzt zählt der Simulator in diesem Fall die Flächen über und unter dem Sensor und erkennt daran, ob er im Material steckt. Im Hohlraum eines Gehäuses meldet er weiterhin nichts, und so soll es sein.

In meinen Tests war der Fall nicht vorgekommen. Dort waren die Teile kleiner als der Sensor oder einfache Quader, und die behandelt die Bibliothek als volle Körper. Gefunden hat ihn erst ein Satz, der stimmen sollte.

## 9. Eine Kamera, der man glauben kann

### 9.1 Die Frage hinter der Idee

Du hattest gefragt, was ich von virtuellen Kameras halte. Mein Argument dafür war weniger das Livebild als etwas, das es an der echten Anlage nicht gibt: Der Simulator kennt die Wahrheit. Wenn die Bildverarbeitung sagt, die Platine liege bei X = 446,1, dann kann man nachsehen, wo sie wirklich liegt.

Daraus folgte die Rangordnung. Das Bild muss zuerst geometrisch stimmen und erst danach gut aussehen, sonst ist der Vergleich wertlos. Und zur Kamera gehört eine Abfrage, die zu jedem Objekt die wahre Lage liefert.

### 9.2 Zuerst die Annahme, an der alles hängt

Kann dieser Rechner nebenbei Kamerabilder berechnen, ohne Fenster und ohne den Takt von 10 ms zu stören? Vor jedem Entwurf stand deshalb ein Wegwerfprogramm, das die Demo-Zelle ohne Fenster zeichnet: 95 Bilder je Sekunde mit dem Grafikchip, 11 ohne, bei 1440 × 1080 Pixeln. Das reichte, und zwar auch als Notlösung ohne Grafikkarte.

Erst dann kam der Entwurf. Die Kameras laufen in einem eigenen Prozess, der sich beim Simulator anmeldet wie ein weiterer Browser. Stürzt der Grafiktreiber ab, läuft die Simulation weiter. Die Gegenmessung am Ende: Mit vier beobachteten Kameras kamen die Bewegungsdaten so gleichmäßig wie ohne.

Für die Übertragung habe ich nachgelesen, was HALCON, TwinCAT Vision und andere annehmen, und danach HTTP und RTSP gewählt. GigE Vision blieb aus dem Grund weg, den du schon vermutet hattest: zu viel Aufwand für den Anfang. Das Bildformat für RTSP habe ich nach der Norm geschrieben, nicht aus dem Gedächtnis. Sie bestätigte dabei eine Grenze, die ich nur ungefähr im Kopf hatte: Bei 2040 Pixeln Kantenlänge ist Schluss. So steht sie jetzt als Hinweis in der Anleitung und begegnet dir nicht als rätselhafter Fehler.

### 9.3 Die Kamera kalibrieren wie eine echte

Ob die Abbildung stimmt, habe ich auf drei Wegen geprüft, von innen nach außen. Zuerst die Formeln: Dieselben Punkte, einmal von mir und einmal von OpenCV ins Bild gerechnet, liegen weniger als ein billionstel Pixel auseinander. Das sagt aber noch nichts über das fertige Bild.

Deshalb kam danach eine Kalibriertafel in die Szene. Die simulierte Kamera hat sie aus 24 Richtungen aufgenommen, und OpenCV bekam die Bilder, als kämen sie von einer echten Kamera.

![Berechnetes Bild der Kalibriertafel, mit eingestellter Verzeichnung](bilder/kalibriertafel.png)

| Wert | Eingestellt | Von OpenCV gefunden |
|---|---|---|
| Brennweite in X (Pixel) | 1700 | 1699,15 |
| Bildmitte in X (Pixel) | 731 | 731,10 |
| Verzeichnung k1 | −0,21 | −0,2098 |

Damit ist die ganze Strecke belegt, von der Geometrie über die Linse und die Kanten bis zum übertragenen Bild. Der dritte Weg waren fremde Programme als Empfänger, und da wurde es interessant.

### 9.4 Wer ist schuld?

Vier Versuche scheiterten beim ersten Anlauf:

| Beobachtung | Ursache |
|---|---|
| GStreamer bricht mit „Internal data stream error“ ab | In meiner Befehlszeile fehlte eine Umwandlung |
| VLC zeigt über RTSP nichts | Das installierte VLC enthält kein RTSP |
| Ein anderer Testempfänger verbindet sich, liefert aber kein Bild | Sein Puffer fasst 100 kB, ein Bild hat 101 kB |
| Ohne Grafikkarte öffnet die Kamera ihren Port nicht | Meine Einstellung zum Erzwingen der Software-Darstellung ließ die Grafikbibliothek abstürzen |

Kein einziger dieser Fehler lag am Videostrom. Hätte ich beim ersten Fehlschlag angefangen, dort etwas zu ändern, hätte ich richtigen Code beschädigt. Deshalb kam jedes Mal zuerst das Protokoll des Empfängers und danach die Frage, wer sich irrt.

### 9.5 Eine von dreihundert

Zum Kapitel über Kameras gehört ein Beispiel, das Platinen im Bild findet und ihre Lage in der Zelle berechnet. Ein zweites Skript verschiebt das Tray fünfzigmal und vergleicht mit der Wahrheit. Beim ersten Lauf fand es 299 von 300 Platinen, im Mittel auf 0,06 mm genau.

Die eine ragte vermutlich aus dem Bild. Das Wort „vermutlich“ hat mich gestört. Also habe ich das Tray absichtlich weiter verschoben und für jede Platine ausgerechnet, wo ihre Ecken im Bild liegen müssten. In zwei solchen Läufen fehlten zehn von 480 Platinen, und jede davon ragte über den Bildrand, die knappste um 0,9 Pixel.

![Fünf Platinen gefunden, die sechste ist oben angeschnitten](bilder/bildrand.png)

Damit war aus der Vermutung ein Befund geworden. Das Skript verschiebt das Tray seitdem etwas weniger, und es findet 300 von 300.

### 9.6 Nachlesen, bevor man Rat gibt

In die Anleitung wollte ich schreiben, wie man Verzeichnungswerte aus HALCON übernimmt. Die Werte heißen dort genauso wie in OpenCV, und der naheliegende Rat wäre gewesen, sie einfach zu übertragen. Die Referenz von HALCON sagt aber, dass es in der Gegenrichtung rechnet, vom verzeichneten zum geraden Bild. Der Rat wäre falsch gewesen, und gleiche Namen hätten es niemandem verraten. Jetzt steht in der Anleitung, dass man die simulierte Kamera in HALCON neu kalibriert.

## 10. Zwei Fehlersuchen im Detail

### 10.1 Zehn Sekunden Stille

Nach dem Einbau der Kameras habe ich zwischen drei Projekten gewechselt: eines mit zwei Kameras, eines mit einer, eines ohne. Jeder Wechsel dauerte höchstens eine Viertelsekunde, bis auf einen. Der brauchte 10,04 s, und beim nächsten Mal wieder.

Zehn Sekunden sind eine runde Zahl, und runde Zahlen sind selten Rechenzeit. So lange war das Zeitlimit in meinem Prüfskript. Dort hing also eine Anfrage, auf die nie eine Antwort kam.

**Erster Versuch: nachstellen.** Ein Skript öffnet und schließt 200-mal eine Kamera, während vier Besucher ununterbrochen anfragen. Keine einzige Anfrage hing. Meine Vermutung, das Schließen verliere allgemein Verbindungen, war damit nicht bestätigt.

**Zweiter Versuch: im echten Fall genauer hinsehen.** Ich habe das Prüfskript so erweitert, dass es im Moment des Hängens beim Betriebssystem den Zustand der Verbindung abfragt. Die Antwort war eindeutig. Die Verbindung war angenommen, 128 Byte lagen bereit, und niemand las sie.

Damit war der Ablauf klar. Ein Besucher kommt genau in dem Augenblick, in dem die Kamera schließt. Die Funktion aus der Python-Bibliothek, die Verbindungen verwaltet, hat ihn schon angenommen, aber noch nicht eingetragen. Danach kennt ihn niemand mehr: Er wird weder bedient noch weggeschickt.

So etwas sichert man nicht durch Ausprobieren ab, dafür ist der Augenblick zu kurz. Also habe ich einen Test geschrieben, der den Besucher absichtlich null bis fünf Rechenschritte vor dem Schließen kommen lässt. Bei Schritt zwei hing er.

Die Korrektur war zuerst nur halb richtig. Ich nahm die Verbindungen nun selbst an, der Projektwechsel dauerte 0,03 s, und Schritt zwei war in Ordnung. Dafür hing Schritt eins. Meine eigene Annahme hatte dieselbe Lücke, nur an einer anderen Stelle. Erst als Annehmen und Eintragen in einem einzigen Schritt geschahen, den nichts unterbrechen kann, bestanden alle sechs Fälle, auch bei wiederholten Läufen.

Ohne die sechs Zeitpunkte im Test hätte ich nach der ersten Korrektur aufgehört. Der Projektwechsel ging ja.

### 10.2 Die Aufnahme ohne Taktzeit

Beim letzten Rundgang durch die Oberfläche lief alles, nur zeigte eine Aufnahme von 31 Sekunden keine Taktzeit. Ich hätte das Skript noch einmal starten können, und vermutlich wäre es gut gegangen. Aber genau diesen Ablauf beschreibt der Einstieg in der Dokumentation.

Deshalb habe ich den Server nicht neu gestartet, sondern so gelassen, wie er war, und die letzten beiden Aufnahmen verglichen:

![Zeiten, in denen der Roboter fährt, in beiden Aufnahmen](bilder/zwei_simulatoren.svg)

In der zweiten steht der Roboter 13 Sekunden still. Danach fahren alle Achsen gleichzeitig los, und alle Teile sind wieder an ihrem Anfang. Ein Hänger sieht anders aus, so sieht ein Zurücksetzen aus. Nur hatte niemand zurückgesetzt.

Wer schrieb noch in diese Steuerung? Ich selbst. Fünf Sekunden vor der Aufnahme hatte ich für das Kapitel über Kameras einen zweiten Simulator mit der Demo-Zelle gestartet. Er konnte seine eigene nachgebildete Steuerung nicht öffnen, weil der ADS-Port belegt war, und verband sich mit der, die dort antwortete: der des ersten. Beide schrieben nun in dieselben Variablen.

Unangenehm daran: Den Hinweis hatte ich längst. Seit dem Nachmittag stand in meinen Notizen, dass ein zweiter Simulator mit Demo den Port nicht öffnen kann, mit dem Zusatz „nur eine Warnung“. Ich hatte das für eine Eigenheit meines Testaufbaus gehalten und nicht zu Ende gedacht.

An einer echten SPS passiert dasselbe, sobald sich zwei Rechner mit ihr verbinden oder ein vergessener Simulator noch läuft. Deshalb hört der Simulator jetzt vor dem ersten Schreiben kurz zu. Zählt der Lebenszähler in der SPS weiter, obwohl er selbst noch nichts geschrieben hat, ist ein anderer da. Dann liest er nur mit und sagt das auch. Geprüft habe ich das im ursprünglichen Fall mit zwei laufenden Servern: Der erste arbeitete mit gleichmäßigen Zyklen weiter, der zweite zeigte die Meldung.

## 11. Sackgassen und eigene Fehler

Nicht alles davon ist lehrreich, aber es gehört zum Bild:

| Was schiefging | Folge | Was ich daraus gemacht habe |
|---|---|---|
| Ein Änderungsskript blieb auf halber Strecke stehen, weil der Formatierer die Zeilen inzwischen anders umbrochen hatte | Halb geänderte Dateien | Änderungsskripte prüfen seitdem zuerst, ob jede gesuchte Stelle genau einmal vorkommt |
| Zwei Hilfsskripte hießen `types.py` und `numbers.py` und verdeckten damit gleichnamige Teile von Python | Rätselhafte Abbrüche | Umbenannt. Nach dem ersten Mal hätte ich es wissen müssen |
| Jede Gelenkkugel hatte 3.752 Dreiecke | Ein Delta-Roboter kam auf 62.000 | Kleine Teile gröber aufgelöst, jetzt rund 16.000 |
| Gröbere Schatten, um die Bildberechnung zu beschleunigen | Doppelt so schnell, aber gezackte Schattenkanten. Sichtbar erst in der Vergrößerung | Die Schattenberechnung auf den sichtbaren Ausschnitt begrenzt |
| Bilder brauchten plötzlich 15-mal so lange, weil ein anderes Programm alle Kerne belegte | Unbrauchbare Messwerte | Gewartet und neu gemessen. Beendet habe ich es nicht, es gehörte mir nicht. Vor jeder Messung sehe ich jetzt nach der Auslastung |
| ADS-Tests liefen gleichzeitig unter derselben Adresse | Ein roter Test ohne echten Fehler | Diese Gruppe läuft nacheinander |
| Ein wackliger Test wartete nach meiner Korrektur auf einen Zustand, der schon vorher galt | Er wäre wacklig geblieben | Beim Nachlesen bemerkt. Er wartet jetzt auf beide Bedingungen |

Auffällig ist, wie viele Einträge meine Hilfsmittel betreffen und nicht den Simulator. Prüfskripte schreibe ich schnell und wegwerfbar, und genau so gut sind sie dann auch. Deshalb gilt ihnen bei einem Fehlschlag der erste Verdacht.

## 12. Was offen bleibt

Kein Teil dieses Programms hat bisher mit echtem TwinCAT gesprochen. Alles, was in diesem Dokument „geprüft“ heißt, ist gegen Nachbildungen, Gleichungen und fremde Programme geprüft. In dieser Reihenfolge würde ich mit Überraschungen rechnen:

1. **Verbindung.** Route, Firewall und der Router der Usermode-Runtime sind der Teil, den ich nur aus Handbüchern kenne. Das Verbindungsfenster zeigt vier Schritte einzeln an, damit man sieht, wo es hakt.
2. **Übersetzen der Bausteine.** Der erste echte Compiler findet vielleicht etwas, das mein Interpreter durchgehen lässt.
3. **Vorzeichen und Nullpunkte der Kinematiken.** Am schnellsten zeigt es ein Vergleich: Achsen in eine bekannte Stellung fahren und die Lage des Flansches mit den Werten aus TwinCAT vergleichen.
4. **HALCON und TwinCAT Vision.** Die Bilder und Videoströme sind mit OpenCV, GStreamer und VLC gelesen, mit diesen beiden aber noch nicht.

Die Stufen in [`05_inbetriebnahme.md`](05_inbetriebnahme.md) folgen dieser Reihenfolge. Jede hat eine eigene Prüfung, damit ein Fehler dort auffällt, wo er entsteht.

## 13. Was sich bewährt hat

- **Früh korrigieren ist billig.** Deine beiden Vorgaben aus den ersten dreißig Minuten, die NC als einzige Quelle und `AttachedTo` für alles, haben mehr entschieden als alles danach.
- **Das Unabhängige suchen.** Gleichungen in Gegenrichtung, OpenCV statt der eigenen Formel, fremde Empfänger. Ein Test, der denselben Gedanken noch einmal denkt, findet nichts.
- **Erst beweisen, dann ändern.** In der Durchsicht wurde nur geändert, was ein Versuch bestätigt hatte. Vier vermeintliche Fehler der Kamera waren keine.
- **Auf bleibende Zustände warten.** Wo zwei Takte aufeinandertreffen, zählt, was bestehen bleibt, nicht was kurz aufblitzt.
- **Kleinigkeiten zu Ende verfolgen.** Eine runde Zahl, eine fehlende Taktzeit und eine Platine von dreihundert haben zwei echte Fehler und einen Beleg geliefert.
- **Hinsehen.** Grüne Tests und ein falsch herum gezeichneter Schlitten passen gut zusammen.
- **Offenes offen nennen.** Eine Annahme, die im Programm sichtbar ist, kostet dich eine Minute. Eine verschwiegene kostet einen Nachmittag.

Für die weitere Arbeit helfen mir von dir vor allem zwei Dinge. Das erste sind Grenzen: was der Simulator nicht sein soll. Das zweite ist, was am echten TwinCAT passiert, am besten im Wortlaut der Meldung. Das ist die eine Quelle, die ich von hier aus nicht lesen kann.
