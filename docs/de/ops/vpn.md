# VPN

Optional: das eigene VPN des Vereins (WireGuard) als Container neben Vereinsheim. Damit erreichen Eingeladene die Verwaltung von überall, obwohl sie zum Internet hin geschlossen bleibt. Der Vorstand lädt per QR-Code ein und sperrt Zugänge in der App: [Einstellungen › VPN](../guide/settings.md#vpn). Ohne den Container läuft alles wie bisher, und ein selbst betriebenes WireGuard funktioniert weiter ([Installation](installation.md#wireguard-oder-lan-für-die-verwaltung)).

## Voraussetzungen

- Ein Server mit einem Namen, der aus dem Internet zu ihm führt (`VH_SITE`), oder ein anderer Name bzw. eine Adresse für das VPN (`VH_VPN_HOST`).
- Ein **UDP**-Port, der aus dem Internet erreichbar ist: `51820`. Zu Hause oder im Vereinsheim im Router an den Server weiterleiten, bei einem Anbieter in dessen Firewall öffnen. Ohne gültigen Schlüssel antwortet er niemandem.
- Linux mit WireGuard im Kernel (jede aktuelle Distribution). Fehlt es dort, wie auf manchen NAS, nimmt der Container das langsamere Programm von WireGuard; dafür muss es das Gerät `/dev/net/tun` geben.

## Einschalten

1. In der `.env`:

    ```sh
    COMPOSE_FILE=compose.yaml:compose.vpn.yaml
    VH_ADMIN_URL=https://<VH_SITE>:8443/admin
    ```

    (Windows: `;` statt `:`; mit Mailserver oder Docs auch deren Dateien nennen.) `VH_ADMIN_BIND` bleibt `127.0.0.1`, oder die LAN-Adresse, wenn die Verwaltung auch im LAN des Vereins genutzt wird: Das VPN erreicht Caddy innerhalb von Docker. Mit veröffentlichten Images oder eigener Registry auch `compose.vpn.yaml` neben `compose.yaml` legen.
2. `docker compose up -d` (baut der Server selbst: `docker compose up -d --build`). `docker compose ps` zeigt den Container `vpn` als *healthy*.
3. Der erste Zugang, solange noch niemand die Verwaltung erreicht:

    ```sh
    docker compose exec app python -m app.cli vpn-invite "Annas Handy"
    ```

    zeigt den QR-Code im Terminal (das Fenster groß genug ziehen) und dasselbe als Text für einen Rechner. Mit einem Benutzernamen dahinter gehört der Zugang zu diesem Konto.
4. Den Code mit der WireGuard-App scannen, die Verbindung einschalten, `VH_ADMIN_URL` öffnen, den ersten Verwaltungsnutzer anlegen. Alle anderen werden in der App eingeladen. Dort unter *Einstellungen › VPN* auch dem ersten Zugang sein Konto geben, damit er mit ihm endet.

## Was durch den Tunnel geht

| | |
|---|---|
| Erreichbar | `VH_SITE` mit der öffentlichen Seite und der Verwaltung, sonst nichts: kein anderer Container, kein anderer Rechner im Netz des Servers, kein anderes Gerät im VPN |
| Übriger Verkehr des Geräts | geht seinen eigenen Weg, am VPN vorbei |
| Namen | Solange das VPN an ist, fragt das Gerät den Namensdienst des VPN. Er beantwortet `VH_SITE` mit der Adresse im VPN und reicht jede andere Frage an die Namensserver des Servers weiter. Er führt kein Protokoll |
| Was gespeichert wird | je Zugang das Konto, der Name des Geräts, sein öffentlicher Schlüssel und wann es zuletzt verbunden war. Der private Schlüssel steht nur im QR-Code |

Die App schreibt in das Volume `vpn-config`, wer sich verbinden darf; der Container übernimmt eine Änderung in etwa zwei Sekunden und meldet sich in `vpn-state`. Ein Zugang ruht auch, solange sein Konto deaktiviert ist oder keine Rolle hat, und geht mit dem Konto.

## Einstellungen

| Einstellung | Vorgabe | Hinweis |
|---|---|---|
| `VH_VPN_HOST` | `VH_SITE` | Name oder Adresse in den QR-Codes |
| `VH_VPN_PORT` | `51820` | UDP-Port am Server, auch in den QR-Codes |
| `VH_VPN_BIND` | `0.0.0.0` | Adresse, auf der der Port lauscht |
| `VH_VPN_CLIENTS` | `10.13.13` | Adressen im VPN (die ersten drei Zahlen) |
| `VH_VPN_NET` | `172.31.254` | privates Netz zwischen VPN und Caddy; nur ändern, wenn es kollidiert |

Nach einer Änderung der ersten, zweiten oder vierten neue QR-Codes erstellen: In den alten stehen die alten Werte. Wer `VH_ADMIN_NETS` enger fasst, muss `172.31.254.0/24` darin lassen: Caddy sieht alle aus dem VPN unter der dortigen Adresse des Containers.

## Sicherung

Der Schlüssel des Servers und die Zugänge gehören zur Sicherung von Vereinsheim (der Schlüssel mit `VH_DATA_KEY` verschlüsselt). Wird auf dem laufenden Server eine Sicherung eingespielt, bleiben die Zugänge, wie sie jetzt sind: Niemand wird ausgesperrt, und wer gesperrt ist, bleibt gesperrt. Auf einem **neuen Server** die Sicherung auf der Befehlszeile einspielen, bevor dort ein Zugang erstellt wird ([Daten, Schlüssel und Sicherungen](data.md)): Dann gelten die früher ausgegebenen QR-Codes wieder, sofern der Name darin zum neuen Server führt.

## Wenn es nicht klappt

- **Die App sagt „noch nicht“, obwohl WireGuard an ist:** WireGuard zeigt keinen Fehler, wenn niemand antwortet. Prüfen, ob der UDP-Port offen und weitergeleitet ist und ob `VH_SITE` von außen zu diesem Server führt. Mit mobilen Daten testen, nicht im WLAN des Vereins.
- **WireGuard ist verbunden, aber die Seite öffnet sich nicht:** nach einer Minute neu laden (Browser merken sich die vorige Adresse). „Privates DNS“ (Android) und „Sicheres DNS“ (Browser) mit festem Anbieter gehen am Namensdienst des VPN vorbei: auf automatisch oder aus stellen.
- **Die Seite öffnet sich, sagt aber, die Verwaltung sei hier nicht erreichbar:** Sie wurde ohne den Port geöffnet; die Adresse aus `VH_ADMIN_URL` nehmen.
- **`docker compose logs vpn`** sagt, wenn der Container seinen Tunnel nicht aufbauen kann.
