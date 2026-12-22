# Changelog

## 1.2.0
- **Cambio dominio: `ialarm-mk` → `ialarm_mk`** (cartella, entry config, evento `ialarm_mk_event`). Per far funzionare le icone/brand di HA. Richiede di rimuovere e riconfigurare l'integrazione: entity_id e automazioni sui vecchi dati vanno ricontrollati.
- Nuova entità evento `event.ialarmmk_panel_events`: ogni messaggio della centrale compare nell'elenco entità e nella cronologia (tipo = categoria).

## 1.1.1
- Il server cloud viene risolto dal nome usato dall'app (`ip.ialarm.it`, porta 18034) con ripiego sull'ultimo IP noto (47.91.74.102).
- README: sezione Compatibilità (testata su iAlarm MK7) e spiegazione di come si collega la centrale.

## 1.1.0
- Stato zone decodificato (aperta, allarme, esclusa, batteria scarica, non comunica) e correzione dei valori 17/25.
- Riepilogo sensori, sensore batteria per zona, ultimo evento, registro della centrale, diagnostica, salute dei sensori.
- Decodifica di oltre 150 codici Contact ID ed evento `ialarm-mk_event` sul bus di Home Assistant.
- Segnalazioni in Riparazioni per sensori che non comunicano da giorni o con batteria scarica.
- Azione `ialarm_mk.get_log`; switch sperimentali di esclusione zona; logo e icona.
- Correzioni: I/O non bloccante all'avvio, ritento se il cloud non risponde, pulizia entità, timeout, riconnessione push.
