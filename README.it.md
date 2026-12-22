<p align="center"><img src="custom_components/ialarm-mk/brand/icon@2x.png" width="160" alt="iAlarm MK"></p>

🇮🇹 Italiano · [🇬🇧 English](README.md)

# iAlarm MK per Home Assistant

Integrazione personalizzata per le centrali antifurto **iAlarm MK** (app **iAlarm MK**): pannello allarme, stato di tutti i
sensori, messaggi della centrale decodificati, registro eventi e controllo dello stato di salute dei sensori
(batteria scarica, sensori che non comunicano). Comunicazione tramite il cloud della centrale, con aggiornamenti
in tempo reale (push).

> Progetto non ufficiale e non affiliato al produttore. Nome e logo iAlarm MK appartengono ai rispettivi proprietari.

## Installazione

**HACS (repository personalizzato)** — HACS → ⋮ → *Repository personalizzati* → aggiungi
`https://github.com/superkekko/ialarm-mk-homeassistant` come *Integrazione*, installa e riavvia Home Assistant.

**Manuale** — copia la cartella `custom_components/ialarm-mk` in `config/custom_components/` e riavvia.

Poi: *Impostazioni → Dispositivi e servizi → Aggiungi integrazione → iAlarm-MK* (l'integrazione compare come «iAlarm-MK»), inserendo l'**ID centralina** e la
password dell'app iAlarm MK. Per vedere i sensori lascia attiva l'opzione **«Controlla lo stato sensori»** (modificabile in seguito
dalle opzioni dell'integrazione).

## Cosa ottieni

| Entità | Descrizione |
|---|---|
| Pannello allarme `iAlarm-MK` | Pannello allarme (inserimento totale/parziale, disinserimento). Attributi: zone aperte, in allarme, con batteria scarica, ultimo evento |
| `binary_sensor.ialarmmk_<zona>_<id>` | Una per sensore: aperto/chiuso. Lo stato completo (Chiuso, Aperto, Allarme, Non comunica, Esclusa, Batteria scarica) è nell'attributo `status_text`, con i flag decodificati (`open`, `alarm`, `bypassed`, `low_battery`, `lost`, `raw_state`, `zone_number`) |
| `binary_sensor.<zona>_batteria` | Batteria scarica del sensore (diagnostica) |
| `sensor.ialarmmk_sensors_summary` | Riepilogo a colpo d'occhio («Tutto chiuso», «1 aperti, 1 batteria scarica»), con tabella `markdown` pronta per Lovelace |
| `sensor.ialarmmk_last_event` | Ultimo messaggio ricevuto dalla centrale, decodificato (italiano/inglese), con gli ultimi 20 eventi |
| `event.ialarmmk_panel_events` | Entità evento: ogni messaggio della centrale compare qui (e nella cronologia) con la categoria come tipo di evento (`alarm`, `arm`, `battery`…) e `description`, `cid`, `zone_name` come attributi. Stessi dati dell'evento `ialarm-mk_event` sul bus |
| `sensor.ialarmmk_event_log` | Registro eventi memorizzato nella centrale (lo stesso elenco dell'app), con zona/utente |
| `sensor.ialarmmk_sensor_health` | Sensori con problemi: giorni consecutivi senza comunicazione, batteria scarica |
| `sensor.ialarmmk_diagnostics` | Stato del collegamento con la centrale, ultimo errore, versione e configurazione della centrale |
| `switch.ialarmmk_<zona>_<id>_bypass` | *Sperimentale, disabilitato di default.* Esclusione della zona |

Il registro è disponibile anche come azione: `ialarm_mk.get_log` (Strumenti per sviluppatori → Azioni), che restituisce le righe decodificate.

### Card Lovelace

```yaml
type: markdown
title: Sensori antifurto
content: >
  **{{ states('sensor.ialarmmk_sensors_summary') }}**

  {{ state_attr('sensor.ialarmmk_sensors_summary', 'markdown') }}
```

### Messaggi della centrale come trigger

Anche l'entità `event.ialarmmk_panel_events` può fare da trigger. Ogni messaggio ricevuto genera l'evento `ialarm-mk_event` con `category` (`alarm`, `tamper`, `fire`, `medical`, `panic`,
`trouble`, `battery`, `power`, `comm`, `arm`, `disarm`, `bypass`, `test`, `info`), `description`, `cid` e i dati grezzi:

```yaml
trigger:
  - platform: event
    event_type: ialarm-mk_event
    event_data:
      category: tamper
action:
  - service: notify.notify
    data:
      message: "Antifurto: {{ trigger.event.data.description }}"
```

Sono decodificati oltre 150 codici Contact ID (intrusione, incendio, panico, gas, acqua, manomissione, mancanza rete,
batteria, perdita comunicazione sensori, inserimenti/disinserimenti, esclusioni, test) con il relativo ripristino.

### Salute dei sensori

La centrale verifica i sensori una volta al giorno. L'integrazione conta i giorni consecutivi di «perdita comunicazione»
dal registro e apre una segnalazione in **Impostazioni → Riparazioni** dopo 3 giorni (o in caso di batteria scarica);
si chiude da sola quando il sensore torna a rispondere. Un sensore che non risponde per giorni è tipicamente a batteria
esaurita. Notifica sul telefono:

```yaml
alias: Antifurto - sensore con problemi
trigger:
  - platform: numeric_state
    entity_id: sensor.ialarmmk_sensor_health
    above: 0
action:
  - service: notify.notify
    data:
      title: Antifurto
      message: "{{ state_attr('sensor.ialarmmk_sensor_health', 'summary') }}"
```

## Compatibilità

Funziona tramite il cloud iAlarm MK, quindi è pensata per le centrali registrate nell'app **iAlarm MK** (ID + password).

**Come si collega:** è la centrale stessa a collegarsi al server cloud del produttore **`ip.ialarm.it`** (attualmente
`47.91.74.102`), porta TCP **18034** (lo stesso server e porta che l'app mostra nella schermata *Server*). Home Assistant
si collega allo stesso server con ID e password della centrale. La centrale non ascolta su nessuna porta locale, quindi
una modalità solo locale non è possibile: servono la connessione a internet e il servizio del produttore attivo. Il nome
del server viene risolto all'avvio; se non si risolve, si usa l'ultimo IP noto.
Testata su: **iAlarm MK7** (la centrale riporta `panel_type` 0, `panel_version` 104). Altri modelli e firmware non sono
verificati: se funziona sul tuo, apri una issue indicando il modello e i valori `panel_type` / `panel_version` negli
attributi di `sensor.ialarmmk_diagnostics`.

## Note

* Il significato dei bit di stato delle zone è dedotto dal comportamento della libreria: controlla `raw_state` mentre
  apri e chiudi un sensore, e segnala eventuali differenze aprendo una issue.
* I giorni di perdita comunicazione sono calcolati sulle ultime 100 righe del registro, quindi sono un minimo.
* Gli switch di esclusione zona sono sperimentali e non sono stati verificati su tutte le centrali.
* Il dominio dell'azione è `ialarm_mk` (con underscore) perché il dominio dell'integrazione contiene un trattino.

## Contribuire

Il ramo `main` è protetto: le modifiche arrivano tramite **pull request** e richiedono l'approvazione del proprietario (vedi `.github/CODEOWNERS` e `.github/ruleset-main.json`).
Apri una *issue* per bug o richieste, allegando i log di debug (`logger: custom_components.ialarm-mk: debug`) senza
password o ID centralina.

## Licenza e crediti

* Codice dell'integrazione: **MIT** — © 2025 ServiceA3, © 2026 superkekko (modifiche). Vedi [LICENSE](LICENSE).
* Libreria `custom_components/ialarm-mk/libpyialarmmk`: **GNU GPL v3** — © 2022 ServiceA3, © 2018 Andrea Tuccia, con
  modifiche del 2026. Vedi [la licenza](custom_components/ialarm-mk/libpyialarmmk/LICENSE). Poiché l'integrazione include
  e usa questa libreria, la distribuzione dell'insieme deve rispettare anche i termini della GPLv3 (conservare le note di
  copyright e le licenze, indicare le modifiche, rendere disponibile il sorgente).
* Il logo iAlarm MK è marchio dei rispettivi titolari ed è usato solo per identificare il prodotto; non è coperto dalle
  licenze sopra.
