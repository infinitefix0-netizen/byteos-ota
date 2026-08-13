# ByteOS OTA-Server

Ein winziger Update-Server für ByteOS-Apps. Du lädst über eine Website ein APK
mit Version und Beschreibung hoch; die OTA-App auf den Geräten holt es sich von
selbst und installiert es still.

Keine Fremdbibliotheken — nur Python-Standardbibliothek. Läuft auf jedem Hoster.

---

## Öffentlich schalten — drei Wege

Ich kann den Server nicht selbst öffentlich machen (dafür braucht es ein Konto
und einen Login, den nur du hast). Aussuchen, **einmal** anmelden, fertig:

### A) Render (empfohlen, dauerhaft, kostenlos)

1. Lege den Ordner `ota/server` in ein GitHub-Repo.
2. Auf <https://render.com> mit GitHub anmelden.
3. **New → Blueprint → dein Repo**. Render liest `render.yaml`.
4. Es fragt nach `BYTEOS_OTA_TOKEN` — denk dir ein Passwort aus, trag es ein.
5. **Apply.** Nach ~2 Minuten hast du eine URL wie
   `https://byteos-ota.onrender.com`.

Die kostenlose Stufe schläft nach Leerlauf ein und braucht beim ersten Aufruf
~30 s zum Aufwachen — für Updates völlig egal.

### B) Railway / Fly.io / Koyeb

Alle verstehen das `Dockerfile`. Repo verbinden, Umgebungsvariable
`BYTEOS_OTA_TOKEN` setzen, deployen.

### C) Eigenes Gerät + Tunnel (ohne Konto, aber nur solange dein PC läuft)

```bash
BYTEOS_OTA_TOKEN=meingeheimnis python3 server.py     # Terminal 1
```
```bash
# Cloudflare-Schnelltunnel, gibt eine öffentliche https-URL ohne Anmeldung:
cloudflared tunnel --url http://localhost:8080        # Terminal 2
```
Die URL lebt, solange beide Terminals laufen. Gut zum Ausprobieren, nichts für
Dauerbetrieb.

---

## Lokal ausprobieren

```bash
BYTEOS_OTA_TOKEN=test123 python3 server.py
```
Dann <http://localhost:8080> im Browser öffnen.

---

## Wie es funktioniert

| Route | Zweck |
|---|---|
| `GET /` | Upload-Website (dunkel, ByteOS-Stil) |
| `POST /api/upload` | APK entgegennehmen — **braucht das Token** |
| `GET /api/manifest` | JSON-Katalog aller Apps — die OTA-App fragt das ab |
| `GET /api/download/<datei>` | APK ausliefern |
| `GET /health` | Für den Hoster, meldet „ok" |

**Token:** Nur wer `BYTEOS_OTA_TOKEN` kennt, kann hochladen. Herunterladen darf
jeder — die Geräte brauchen kein Geheimnis, und die APKs liegen ohnehin auf
ihnen. Ohne gesetztes Token sind Uploads komplett gesperrt (der Server sagt das
auch), damit niemand versehentlich einen offenen Server betreibt.

**Warum ein Token Pflicht ist:** Ohne ihn wäre der Server eine Fernsteuerung —
wer die Adresse findet, spielt still Apps auf alle Geräte. Das Token ist die
Wand dazwischen. Wähl ein langes, zufälliges.

## Daten

Alles liegt in `data/`: die hochgeladenen APKs und `manifest.json`. Auf Render
sorgt der `disk`-Eintrag in `render.yaml` dafür, dass das einen Neustart
überlebt; mit Docker das Volume `/app/data`.
