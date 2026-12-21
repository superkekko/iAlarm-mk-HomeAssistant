# Changelog

## 1.1.0
- Stato zone decodificato (aperta, allarme, esclusa, batteria scarica, non comunica) e correzione dei valori 17/25.
- Riepilogo sensori, sensore batteria per zona, ultimo evento, registro della centrale, diagnostica, salute dei sensori.
- Decodifica di oltre 150 codici Contact ID ed evento `ialarm-mk_event` sul bus di Home Assistant.
- Segnalazioni in Riparazioni per sensori che non comunicano da giorni o con batteria scarica.
- Azioni `ialarm_mk.get_log` e `ialarm_mk.local_probe` (verifica in sola lettura della centrale in rete locale); switch sperimentali di esclusione zona; logo e icona.
- Il server cloud viene risolto dal nome usato dall'app (`ip.ialarm.it`, porta 18034) con ripiego sull'ultimo IP noto.
- Correzioni: I/O non bloccante all'avvio, ritento se il cloud non risponde, pulizia entità, timeout, riconnessione push.
