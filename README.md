# Soly-Simulator

Simulator für PV- und Batterieereignisse der Soly-Pipeline, eingebunden als
Git-Submodul unter `Soly/simulator/`. Er schreibt synthetische v1-Rohmessungen
als UTF-8-JSONL mit LF. Nur Ingestion erzeugt Ticks und sendet an Kafka.

## Reproduzierbare Messdaten

Nach [Einrichtung](#entwicklungsbefehle) im Simulator-Verzeichnis ausführen.
Unter Windows `.venv/Scripts/python.exe` anstelle von `.venv/bin/python` verwenden.

### Zwei Beispielminuten bei Tag und Nacht

```bash
.venv/bin/python -m soly_simulator --scenario day-night --output day-night.jsonl
```

Das Szenario schreibt 16 deterministische v1-Rohmessungen für dieselbe Anlage
am 21. August 2026 in der Zeitzone `Europe/Berlin` (MESZ, UTC+02:00).
`--seed` und `--count` gelten für den Standardgenerator und sind mit diesem
Szenario nicht kombinierbar.

| Minute (MESZ) | Minute (UTC) | PV (Wh) | Haus (Wh) | Ladung (Wh) | Entladung (Wh) | Einspeisung (Wh) | Netzbezug (Wh) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 12:00 | 10:00 | 60 | 10 | 40 | 0 | 10 | 0 |
| 22:00 | 20:00 | 0 | 10 | 0 | 10 | 0 | 0 |

Um 12:00 Uhr liefern acht Snapshots die Anfangswerte. Um 12:01 Uhr gehen alle
Leistungswerte auf null. Um 22:00 Uhr liefert nur der Akku wieder Leistung.
Die Nullwerte zwischen den Szenen dienen als synthetische Pause und bilden
keinen gemessenen Tagesverlauf ab.

Für den Ingestion-Replay das [Demoprofil](contracts/v1/examples/sensor-profile.json)
und die folgenden Optionen verwenden. Eine Metadatendatei entfällt.
Das exklusive Ende um 22:01 Uhr MESZ begrenzt die Auswertung auf die
letzte vollständige Beispielminute. Die fünf zusätzlichen Ticks schließen
die Zeitfenster, und `--speed 0` spielt ohne Wartezeit ab.

```bash
--installation-id demo_001 --start 2026-08-21T10:00:00Z --end 2026-08-21T20:01:00Z --speed 0 --drain-ticks 5
```

### Messdaten mit Seed und Anzahl

```bash
.venv/bin/python -m soly_simulator --output demo.jsonl --seed 42 --count 5
.venv/bin/python -m soly_simulator --output million.jsonl
```

Der zweite Aufruf verwendet Seed 42 und 1.000.000 Änderungen. Dazu kommen
immer acht explizite Snapshots mit `valid_from` zum Start. `--count 0` schreibt
nur diese Snapshots. Pro weiterer Minute ändern sich PV, Netz, Akku und beide
Shellys gemeinsam. Deshalb akzeptiert `--count` nur Vielfache von fünf zwischen
0 und 20.969.589.590 einschließlich. Ungültige Werte führen zu Exitcode 2,
bevor der Simulator die Zieldatei anlegt.

Die Zieldatei muss neu sein. Der Simulator schreibt zeilenweise und komprimiert
bei der Endung `.gz` direkt mit gzip, etwa für `--output demo.jsonl.gz`.
Bei gleichem Seed und gleicher Anzahl ist das JSONL bytegleich. Der gzip-Header
enthält keinen Dateinamen und als Zeitstempel immer 0.

### Replay-Zeitraum

Das exklusive Ende liegt `1 + count / 5` Minuten nach dem Start am
01.01.2026 um 00:00 UTC. Für den Standardlauf ist das `2026-05-19T21:21:00Z`.
Mit `--drain-ticks 5` sendet Ingestion ab dem Ende fünf weitere Ticks im
Abstand von zehn Sekunden. Die Obergrenze für `--count` lässt Platz für die
letzte vollständige Messminute ab `9999-12-31T23:58:00Z` und den letzten
Tick um `23:59:40Z`. Der Nachlauf verlängert den Auswertungszeitraum nicht.

### Beispiel mit 13 Zeilen

Für den ersten Aufruf im Ingestion-Replay das [Demoprofil](contracts/v1/examples/sensor-profile.json)
mit folgenden Optionen verwenden. Eine Metadatendatei entfällt.

```bash
--installation-id demo_001 --start 2026-01-01T00:00:00Z --end 2026-01-01T00:02:00Z --drain-ticks 5
```

| Minute (UTC) | PV (kW) | Netz (kW) | Akku (W) | Haus (W) |
| --- | ---: | ---: | ---: | ---: |
| 00:00 bis 00:01 | 0 | 1,8 | 1200 | 600 |
| 00:01 bis 00:02 | 1,2 | −1,8 | −1200 | 600 |

In der ersten Minute lädt der Akku bei PV = 0 aus dem Netz. Von 30 Wh Bezug
gehen 20 Wh in den Akku und 10 Wh ins Haus. In der zweiten Minute liefern PV
und Akku je 20 Wh. Das Haus verbraucht 10 Wh, 30 Wh gehen ins Netz.
Die Hausleistung ergibt sich aus PV + Netz − Akku in Watt.

Pro Minutenpaar wählt der Seed 600, 900 oder 1200 W Lade- und Entladeleistung.
Beide Shelly-Werte zeigen je die Hälfte. Die SOC-Startwerte (je 50 %) und
die Wallbox (0 W) bleiben als Kontext konstant. Das Beispiel dient der
Bilanzprüfung. Es modelliert weder Kapazitätsgrenzen noch einen Tagesverlauf.

## Entwicklungsbefehle

Voraussetzung für lokale Entwicklung: **Python 3.12.x**. `dev.sh` (POSIX-Shell unter Linux) und `dev.ps1`
(Windows PowerShell 5.1 oder PowerShell 7) delegieren an `scripts/dev.py` mit
Python-Standardbibliothek. Lokal sind alle 3.12-Patchversionen zugelassen.
**CI und Docker bleiben auf Python 3.12.15 festgelegt**; Locks und Image-Pins
werden nicht verändert. Jeder Checkout besitzt eine eigene `.venv`; Aktivierung
ist unnötig. Die Befehle bestimmen den Repository-Pfad selbst. Auch ein Aufruf aus
einem anderen Verzeichnis oder ein Checkout-Pfad mit Leerzeichen funktioniert:

```bash
"/pfad mit Leerzeichen/Soly-Simulator/dev.sh" setup
"/pfad mit Leerzeichen/Soly-Simulator/dev.sh" check
```

Im Repository unter Unix:

```bash
./dev.sh setup
./dev.sh check
./dev.sh format
```

Unter Windows PowerShell (mit Python 3.12.x):

```powershell
.\dev.ps1 setup
.\dev.ps1 check
.\dev.ps1 format
# Aus einem anderen Verzeichnis:
& 'C:\Projekte mit Leerzeichen\Soly-Simulator\dev.ps1' check
```

| Befehl | Wirkung |
|---|---|
| `setup` | Erstellt oder verwendet `.venv`, installiert vorhandene Hash-Locks und prüft Abhängigkeiten. Erneut ausführbar; keine Lock-Neuauflösung. |
| `check` | `pip check`, pytest, Ruff-Linting, Ruff-Formatprüfung und mypy einschließlich `scripts/`; stoppt beim ersten Fehler. |
| `format` | Schreibt ausdrücklich Ruff-Formatänderungen in Projektdateien. |
| `docker-smoke` | Baut `linux/amd64` als `soly-simulator:dev-smoke` und führt den vorhandenen isolierten Container-Smoke-Test aus. |

`check` formatiert keine Dateien und legt Tool-Caches/Bytecode nicht im Checkout
an. Externe Fehlercodes werden weitergegeben. Kein Befehl aktualisiert Submodule,
löscht lokale Daten oder verändert globale Systemeinstellungen.

`docker-smoke` überspringt die lokale `.venv` und verwendet einen Host-Interpreter;
`SOLY_PYTHON` bleibt als ausdrückliche Vorgabe vorrangig.

Interpreterwahl: `SOLY_PYTHON` (ein vollständiger Dateipfad, keine zusätzlichen
Argumente), vorhandene `.venv`, dann `python3.12`/`python3`/`python` unter Unix;
PowerShell versucht vor den Python-Befehlen zusätzlich `py -3.12`. Eine ungeeignete
Python-Version oder unvollständige `.venv` führt zu einem Hinweis, nicht zum
Löschen/Ersetzen. Bei Bedarf die vorhandene Umgebung zuerst selbst prüfen und
beiseitelegen. Einen bestimmten Interpreter auswählen:

```bash
SOLY_PYTHON='/pfad zu Python/bin/python3.12' ./dev.sh setup
```

```powershell
$env:SOLY_PYTHON = 'C:\Pfad zu Python\python.exe'
.\dev.ps1 setup
```


**Unter Linux und Windows getestet:** Die Entwicklungsbefehle verwenden lokal
Python 3.12.x und dieselben Hash-Locks. Unter Linux laufen sie über `dev.sh`,
unter Windows über `dev.ps1` mit Windows PowerShell 5.1 oder PowerShell 7.
`dev.ps1` findet Python über `py -3.12`, sofern weder `SOLY_PYTHON` noch eine
vorhandene `.venv` Vorrang haben. Ergebnisse und Plattformen stehen im Abschnitt
[Validierung von SOLY-18](#validierung-von-soly-18).

Falls die lokale PowerShell-Richtlinie Skripte sperrt, die geltende Richtlinie
prüfen oder den Python-Einstieg direkt aufrufen; die Skripte ändern keine
Sicherheitseinstellungen und verwenden keinen Execution-Policy-Bypass:

```powershell
py -3.12 scripts/dev.py setup
& .\.venv\Scripts\python.exe scripts/dev.py check
```

Die CI nutzt `setup --use-current-python` und `check --use-current-python` mit dem
bereits durch Actions eingerichteten Python. Lokal erlaubt `setup` diese Option
nur in einer virtuellen Umgebung; außerhalb davon ist sie ausschließlich mit
`CI=true` vorgesehen. Normalerweise ohne diese Option arbeiten. Die Skripte und
Textdateien verwenden festgelegte Zeilenenden; Vertragsartefakte behalten über
`.gitattributes` ihre exakten Bytes.

`setup` installiert `requirements/dev.txt` mit
`--require-hashes --only-binary=:all:`, danach das eigene Paket editierbar mit
`--no-deps --no-build-isolation -e ".[dev]"`. Das Paket löst keine weiteren
Abhängigkeiten auf. `.venv/`, Caches und Build-Artefakte bleiben ignoriert.

## Struktur

```text
src/soly_simulator/  Python-Paket
tests/              Import-Smoke-Test und zukünftige Tests
docker/             Container-Smoke-Test
requirements/       Vollständige Lockdateien mit Hashes
.github/workflows/  GitHub-Actions-CI
Dockerfile          Mehrstufiger Paket-Build und Laufzeit-Image
pyproject.toml      Paketmetadaten, Abhängigkeiten und Werkzeugkonfiguration
```

## Docker

Alle Befehle benötigen nur einen Checkout von **Soly-Simulator**, kein Hauptrepo,
keine `.venv`. Der Wrapper benötigt einen Python-Interpreter (empfohlen 3.12.15);
Voraussetzung ist eine laufende
Docker Engine. Die geprüfte Zielplattform ist **linux/amd64**; andere Plattformen
sind bisher nicht verifiziert.

```bash
./dev.sh docker-smoke
# PowerShell: .\dev.ps1 docker-smoke
```

Der Standardbefehl ist vorerst ein Smoke-Test, kein fachlicher Simulator-Start.
Er prüft mit isoliertem Python (`-I`) die exakte Version **3.12.15**, den Import
von `soly_simulator` aus `site-packages` und die installierten Paketmetadaten.
Es werden keine Verzeichnisse eingebunden; der Test läuft unter einer unprivilegierten
UID außerhalb des Quellbaums und benötigt weder Netzwerk noch Zugangsdaten.
Bei einem Fehler endet der Container mit einem Fehlercode.

Das Basis-Image ist in allen Build-Stufen über Tag und Digest fixiert:

```text
python:3.12.15-slim-bookworm@sha256:6a0e06f5ba0b373d051aabd3fffb9b873f27f9a2a3a14bcbe37dee6f0e3bbc70
```

Der Digest wurde am **23. Oktober 2026** mit `docker pull` ermittelt und auf
`linux/amd64` geprüft. Der Dockerfile baut zunächst mit den festgeschriebenen
Buildwerkzeugen ein Wheel. Das Laufzeit-Image installiert nur dieses Wheel und
die Laufzeitabhängigkeiten; Buildwerkzeuge und Testwerkzeuge werden nicht aus
der Build-Stufe übernommen. `pip check` kontrolliert die Installation im Build.
Die `.dockerignore` lässt ausschließlich die benötigten Paket-, Lizenz-,
Lock- und Smoke-Test-Dateien zu. Git-Metadaten, virtuelle Umgebungen, Caches,
lokale Secrets und generierte Datensätze gelangen dadurch nicht in den Build-Kontext.

## Abhängigkeiten reproduzieren und aktualisieren

`pyproject.toml` enthält die direkten Paketabhängigkeiten sowie pytest **9.1.1**,
Ruff **0.17.2** und mypy **2.4.0**. Die Lockdateien fixieren zusätzlich die
transitiven Abhängigkeiten und erlaubten Download-Hashes:

- `requirements/build.txt`: pip, setuptools, wheel und deren Abhängigkeiten;
  direkte Vorgaben in `requirements/build.in`.
- `requirements/runtime.txt`: Laufzeitabhängigkeiten aus `pyproject.toml`.
  Aktuell ist diese Datei bis auf ihren generierten Header leer, da der Simulator
  noch keine Laufzeitabhängigkeiten hat.
- `requirements/dev.txt`: Build- und Testwerkzeuge einschließlich transitiver
  Abhängigkeiten aus `pyproject.toml` und `requirements/dev.in`.
  Colorama ist auch unter Linux enthalten, damit die pytest-Abhängigkeit für
  Windows im Lockstand erfasst ist.

Bei Installationen werden nur Wheels mit passenden Hashes akzeptiert. Das eigene
Paket wird aus dem jeweiligen Git-Stand gebaut. Ein Lockstand fixiert die externen
Eingaben, garantiert jedoch keine bitweise identischen Docker-Layer oder Wheel-Zeitstempel.

Lockdateien werden bewusst mit **Python 3.12.15** und **pip-tools 7.5.2**
aktualisiert. Dafür eine separate Umgebung anlegen und aktivieren
(`python -m venv .venv-lock`, unter Unix `source .venv-lock/bin/activate`, unter Windows `.\.venv-lock\Scripts\Activate.ps1`), dann:

```bash
python -m pip install "pip-tools==7.5.2"
python -m piptools compile --generate-hashes --allow-unsafe --strip-extras --output-file requirements/build.txt requirements/build.in
python -m piptools compile --generate-hashes --allow-unsafe --strip-extras --output-file requirements/runtime.txt pyproject.toml
python -m piptools compile --generate-hashes --allow-unsafe --strip-extras --extra dev --output-file requirements/dev.txt pyproject.toml requirements/dev.in
```

Bestehende Pins werden dabei beibehalten, soweit sie die Vorgaben erfüllen.
Für gezielte Versionswechsel die Vorgaben ändern und bei Bedarf
`--upgrade-package PAKET` ergänzen. Danach den geänderten Lockstand prüfen,
die Entwicklungsumgebung frisch installieren, alle Prüfungen ausführen und das
Docker-Image erneut bauen. Bei neuen Laufzeitabhängigkeiten beide betreffenden
Lockdateien gemeinsam aktualisieren.

## GitHub Actions

Die CI läuft bei **jedem Push auf jeden Branch** sowie bei **Pull Requests nach
`main`**. Sie installiert Python **3.12.15**, die gehashten Entwicklungsabhängigkeiten
und das eigene Paket über `setup --use-current-python`. Danach führt
`check --use-current-python` dieselben Prüfungen wie lokal aus, einschließlich
der Typprüfung von `src`, `tests` und `scripts`. Die Python-Jobs laufen unter
Ubuntu 24.04 mit `dev.sh` und PowerShell 7 über `dev.ps1`, jeweils in einem
Checkout-Pfad mit Leerzeichen. Die lokalen Prüfungen unter Linux und Windows
sind im Abschnitt [Validierung von SOLY-18](#validierung-von-soly-18) dokumentiert.

**Docker-Build und Container-Smoke-Test laufen ausschließlich bei Pushes auf
`main`**, nachdem alle Python-Prüfungen erfolgreich waren. Auf Arbeitsbranches
und in Pull Requests wird kein Docker-Image gebaut. Ein fehlgeschlagener Build
oder Smoke-Test über `./dev.sh docker-smoke` lässt den Workflow fehlschlagen. Die Actions sind über Commit-IDs
fixiert; der Workflow besitzt nur `contents: read` und benötigt keine Secrets.
Images werden nicht in eine Registry veröffentlicht.


## Validierung von SOLY-18

**Unter Linux und Windows getestet**, Stand **19. November 2026**:

| Umgebung | Vollständiges `check` |
|---|---|
| Linux x86_64, Ubuntu 22.04.5 unter WSL2, Python 3.12.16; POSIX-Shell und PowerShell 7.5.4 | 33 Tests bestanden, pip check, Ruff und mypy erfolgreich |
| Windows 10 x86_64, Python 3.12.10; Windows PowerShell 5.1 und PowerShell 7.6.9 | 26 Tests bestanden, 7 Unix-Fälle übersprungen; pip check, Ruff und mypy erfolgreich |

Frische eigenständige Checkouts in Pfaden mit Leerzeichen wurden von außerhalb
des Repository-Verzeichnisses geprüft: `setup`, erneutes `setup` mit Erhalt der
`.venv`, `check` und `format` über beide Einstiege sowie `setup/check` mit
`--use-current-python`. Inhalt und Änderungszeit der Projektdateien blieben
unverändert. Die unter Windows übersprungenen Unix-Fälle bestanden unter Linux.

Der aktuelle Container-Build und `docker-smoke` bestanden auf **linux/amd64**
mit Docker Engine 29.1.3 und der festgeschriebenen Laufzeit.

Hash-Locks, CI-Pins, Image-Digests und Vertragsartefakte blieben unverändert.
Die lokalen Paketmetadaten erlauben Python `>=3.12,<3.13`; CI und Container
verwenden weiterhin Python 3.12.15. macOS wurde nicht geprüft.

## Unterstützter Ereignisvertrag

Dieser Service unterstützt **Soly event contract v1**.

Erzeugt Rohmessungen mit unveränderten Zustandsstrings, Quellzeit und ausdrücklicher Snapshot-/Änderungskennzeichnung.
Diese Rolle beschreibt die vorgesehene Schnittstelle; die fachliche
Service-Implementierung und Laufzeitvalidierung folgen in eigenen Issues.

Die [maßgebliche Spezifikation](https://github.com/vegedy/Soly/blob/abd467e82f1bf57279ae3c14a01a765389daad90/docs/data-contract.md)
ist auf einen unveränderlichen, veröffentlichten Hauptrepo-Commit festgeschrieben.
[contracts/v1/](contracts/v1/) enthält eine identische lokale Kopie aller Schemata,
des Sensorkatalogs und der synthetischen Beispiele. Der eigenständige Checkout
benötigt dafür weder das Hauptrepo noch benachbarte Services.
[contracts/provenance.json](contracts/provenance.json) nennt unterstützte Version,
Herkunftsrepository, vollständigen Commit und SHA-256-Prüfsummen aller Dateien.
Es gibt keine Schema-Downloads beim Start und keine Laufzeitimporte aus Submodulen.

Veröffentlichte v1-Artefakte bleiben unverändert. Änderungen am Vertragsverhalten
benötigen eine neue Version; unbekannte Versionen werden künftig ausdrücklich
abgelehnt. Eine Vertragsaktualisierung übernimmt alle Artefakte und das
Herkunftsmanifest gemeinsam und wird mit den zentralen Vertragsprüfungen geprüft.
Der abschließende Hauptrepo-CI-Lauf kontrolliert die Kopie und ihre Herkunft.

## Mitarbeit und Arbeitsregeln

[AGENTS.md](AGENTS.md) enthält die kurzen Arbeitsregeln für diesen eigenständigen
Service. Die zentrale [Beitragsanleitung](https://github.com/vegedy/Soly/blob/main/CONTRIBUTING.md)
und der [Git-Workflow](https://github.com/vegedy/Soly/blob/main/Soly-Issue-und-Git-Workflow.md)
erklären Issues, SOLY-Branches, Service-PRs und die anschließende Submodule-Integration.
Die [Technologieentscheidungen](https://github.com/vegedy/Soly/blob/main/Soly-Technologieentscheidungen.md)
unterscheiden historische Auswahl und implementierten Stand.

Die CI prüft zusätzlich den lokalen Setup-Weg in einem frischen Checkout mit
Leerzeichen: Unix-Setup, erneutes PowerShell-Setup mit Erhalt der bestehenden
`.venv`, danach `check` über beide Einstiege ohne `--use-current-python`.
Alle Aufrufe dieses Jobs erfolgen außerhalb des Checkout-Verzeichnisses.
