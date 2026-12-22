"""Decodifica di stati zona e messaggi (Contact ID) della centrale iAlarm-MK.

Modulo puro Python (nessuna dipendenza da Home Assistant) così da poter essere
testato da solo.
"""

from __future__ import annotations

from typing import Any

# --- Bitmask dello stato di una zona (valore restituito da GetByWay) ----------
ZONE_IN_USE = 1 << 0
ZONE_ALARM = 1 << 1
ZONE_BYPASS = 1 << 2
ZONE_FAULT = 1 << 3  # zona aperta / in anomalia
ZONE_LOW_BATTERY = 1 << 4
ZONE_LOSS = 1 << 5  # perdita di supervisione (sensore non comunica)

# Chiavi di stato "sintetico" di una zona, in ordine di priorità
ZONE_STATUSES = [
    "alarm",
    "open",
    "lost",
    "bypassed",
    "low_battery",
    "closed",
    "inactive",
    "unknown",
]

# Tipi di zona (indice = valore Type restituito da GetZone)
ZONE_TYPES = ["NO", "DE", "SI", "IN", "FO", "HO24", "FI", "KE", "GAS", "WT"]
ZONE_TYPE_DEVICE_CLASS = {"GAS": "gas", "WT": "moisture", "FI": "smoke"}

STATUS_ICONS = {
    "alarm": "mdi:bell-alert",
    "open": "mdi:door-open",
    "lost": "mdi:signal-off",
    "bypassed": "mdi:shield-off-outline",
    "low_battery": "mdi:battery-alert",
    "closed": "mdi:door-closed",
    "inactive": "mdi:minus-circle-outline",
    "unknown": "mdi:help-circle-outline",
}

STATUS_EMOJI = {
    "alarm": "🚨",
    "open": "🟠",
    "lost": "📡",
    "bypassed": "⏭️",
    "low_battery": "🪫",
    "closed": "🟢",
    "inactive": "⚪",
    "unknown": "❔",
}

STRINGS: dict[str, dict[str, str]] = {
    "it": {
        "alarm": "Allarme",
        "open": "Aperto",
        "lost": "Non comunica",
        "bypassed": "Esclusa",
        "low_battery": "Batteria scarica",
        "closed": "Chiuso",
        "inactive": "Non attiva",
        "unknown": "Sconosciuto",
        "battery_low_suffix": "batteria scarica",
        "all_ok": "Tutto chiuso",
        "sensors_disabled": "Controllo sensori disattivato",
        "no_sensors": "Nessun sensore",
        "open_n": "aperti",
        "alarm_n": "in allarme",
        "lost_n": "non comunicano",
        "bypassed_n": "esclusi",
        "battery_n": "batteria scarica",
        "summary_name": "Riepilogo sensori",
        "last_event_name": "Ultimo evento",
        "diag_name": "Diagnostica centrale",
        "status_suffix": "stato",
        "battery_suffix": "batteria",
        "devices_sensors": "Sensori iAlarm-MK",
        "diag_ok": "OK",
        "diag_degraded": "Problemi di comunicazione",
        "diag_down": "Centrale non raggiungibile",
        "no_events": "Nessun evento ricevuto",
        "col_sensor": "Sensore",
        "col_status": "Stato",
        "col_notes": "Note",
        "restore": "Ripristino",
        "previous": "Evento precedente",
        "unknown_event": "Evento sconosciuto",
        "cat_alarm": "Allarme",
        "cat_tamper": "Manomissione",
        "cat_fire": "Incendio",
        "cat_medical": "Emergenza medica",
        "cat_panic": "Panico",
        "cat_trouble": "Anomalia",
        "cat_battery": "Batteria",
        "cat_power": "Alimentazione",
        "cat_comm": "Comunicazione",
        "cat_arm": "Inserimento",
        "cat_disarm": "Disinserimento",
        "cat_bypass": "Esclusione",
        "cat_test": "Test",
        "cat_other": "Altro",
        "cat_info": "Informazione",
    },
    "en": {
        "alarm": "Alarm",
        "open": "Open",
        "lost": "Not responding",
        "bypassed": "Bypassed",
        "low_battery": "Low battery",
        "closed": "Closed",
        "inactive": "Not in use",
        "unknown": "Unknown",
        "battery_low_suffix": "low battery",
        "all_ok": "All closed",
        "sensors_disabled": "Sensor monitoring disabled",
        "no_sensors": "No sensors",
        "open_n": "open",
        "alarm_n": "in alarm",
        "lost_n": "not responding",
        "bypassed_n": "bypassed",
        "battery_n": "low battery",
        "summary_name": "Sensors summary",
        "last_event_name": "Last event",
        "diag_name": "Panel diagnostics",
        "status_suffix": "status",
        "battery_suffix": "battery",
        "devices_sensors": "iAlarm-MK sensors",
        "diag_ok": "OK",
        "diag_degraded": "Communication problems",
        "diag_down": "Panel unreachable",
        "no_events": "No event received",
        "col_sensor": "Sensor",
        "col_status": "Status",
        "col_notes": "Notes",
        "restore": "Restore",
        "previous": "Previous event",
        "unknown_event": "Unknown event",
        "cat_alarm": "Alarm",
        "cat_tamper": "Tamper",
        "cat_fire": "Fire",
        "cat_medical": "Medical emergency",
        "cat_panic": "Panic",
        "cat_trouble": "Trouble",
        "cat_battery": "Battery",
        "cat_power": "Power",
        "cat_comm": "Communication",
        "cat_arm": "Arming",
        "cat_disarm": "Disarming",
        "cat_bypass": "Bypass",
        "cat_test": "Test",
        "cat_other": "Other",
        "cat_info": "Information",
    },
}


def lang_of(language: str | None) -> str:
    """Return the supported language key ('it' or 'en')."""
    return "it" if (language or "").lower().startswith("it") else "en"


def tr(lang: str, key: str) -> str:
    return STRINGS.get(lang, STRINGS["en"]).get(key, STRINGS["en"].get(key, key))


# Categorie degli eventi della centrale (tipi dell'entità evento)
CATEGORIES = [
    "alarm", "tamper", "fire", "medical", "panic", "trouble", "battery", "power",
    "comm", "arm", "disarm", "bypass", "test", "info", "other",
]


# --- Decodifica stato zona ----------------------------------------------------
def decode_zone_state(value: Any) -> dict[str, Any]:
    """Scompone il valore grezzo di una zona nei suoi flag e in uno stato sintetico."""
    try:
        raw = int(value)
    except (TypeError, ValueError):
        return {
            "raw": None,
            "in_use": False,
            "alarm": False,
            "bypassed": False,
            "open": False,
            "low_battery": False,
            "lost": False,
            "status": "unknown",
        }

    flags = {
        "raw": raw,
        "in_use": bool(raw & ZONE_IN_USE),
        "alarm": bool(raw & ZONE_ALARM),
        "bypassed": bool(raw & ZONE_BYPASS),
        "open": bool(raw & ZONE_FAULT),
        "low_battery": bool(raw & ZONE_LOW_BATTERY),
        "lost": bool(raw & ZONE_LOSS),
    }

    if raw == 0:
        status = "inactive"
    elif flags["alarm"]:
        status = "alarm"
    elif flags["open"]:
        status = "open"
    elif flags["lost"]:
        status = "lost"
    elif flags["bypassed"]:
        status = "bypassed"
    elif flags["low_battery"]:
        status = "low_battery"
    else:
        status = "closed"
    flags["status"] = status
    return flags


def zone_notes(flags: dict[str, Any], lang: str) -> str:
    """Note aggiuntive (problemi secondari) oltre allo stato principale."""
    notes = []
    status = flags["status"]
    if flags["low_battery"] and status != "low_battery":
        notes.append(tr(lang, "battery_low_suffix"))
    if flags["bypassed"] and status != "bypassed":
        notes.append(tr(lang, "bypassed"))
    if flags["lost"] and status != "lost":
        notes.append(tr(lang, "lost"))
    return ", ".join(notes)


def summarize_zones(zones: list[dict[str, Any]], lang: str) -> dict[str, Any]:
    """Costruisce riepilogo e tabella markdown a partire da una lista di zone.

    Ogni zona: {"name": str, "flags": dict (da decode_zone_state)}.
    """
    counts = {
        "total": len(zones),
        "open": 0,
        "alarm": 0,
        "lost": 0,
        "bypassed": 0,
        "low_battery": 0,
    }
    names: dict[str, list[str]] = {k: [] for k in ("open", "alarm", "lost", "bypassed", "low_battery")}
    for z in zones:
        f = z["flags"]
        for key in names:
            if f[key]:
                counts[key] += 1
                names[key].append(z["name"])

    parts = []
    if counts["alarm"]:
        parts.append(f"{counts['alarm']} {tr(lang, 'alarm_n')}")
    if counts["open"]:
        parts.append(f"{counts['open']} {tr(lang, 'open_n')}")
    if counts["lost"]:
        parts.append(f"{counts['lost']} {tr(lang, 'lost_n')}")
    if counts["bypassed"]:
        parts.append(f"{counts['bypassed']} {tr(lang, 'bypassed_n')}")
    if counts["low_battery"]:
        parts.append(f"{counts['low_battery']} {tr(lang, 'battery_n')}")

    if not zones:
        state = tr(lang, "no_sensors")
    elif parts:
        state = ", ".join(parts)
    else:
        state = tr(lang, "all_ok")

    lines = [
        f"| {tr(lang, 'col_sensor')} | {tr(lang, 'col_status')} | {tr(lang, 'col_notes')} |",
        "|:--|:--|:--|",
    ]
    # Prima i sensori con problemi, poi gli altri in ordine alfabetico
    order = {s: i for i, s in enumerate(ZONE_STATUSES)}
    for z in sorted(zones, key=lambda z: (order.get(z["flags"]["status"], 99), z["name"].lower())):
        st = z["flags"]["status"]
        lines.append(
            f"| {z['name']} | {STATUS_EMOJI[st]} {tr(lang, st)} | {zone_notes(z['flags'], lang)} |"
        )
    return {
        "state": state,
        "counts": counts,
        "names": names,
        "markdown": "\n".join(lines),
    }


# --- Messaggi Contact ID ------------------------------------------------------
# codice evento (3 cifre) -> (categoria, descrizione IT, descrizione EN)
# Il Cid ricevuto è <qualificatore><codice>: 1 = nuovo evento, 3 = ripristino,
# 6 = evento precedente. Per i codici 4xx (apertura/chiusura) 1 = disinserimento
# e 3 = inserimento.
CID_CODES: dict[int, tuple[str, str, str]] = {
    # Allarmi medici / personali
    100: ("medical", "Emergenza medica", "Medical emergency"),
    101: ("medical", "Chiamata di emergenza personale", "Personal emergency"),
    102: ("medical", "Mancata comunicazione periodica", "Fail to report in"),
    # Incendio
    110: ("fire", "Allarme incendio", "Fire alarm"),
    111: ("fire", "Allarme fumo", "Smoke alarm"),
    112: ("fire", "Allarme combustione", "Combustion alarm"),
    113: ("fire", "Allarme flusso d'acqua", "Water flow alarm"),
    114: ("fire", "Allarme calore", "Heat alarm"),
    115: ("fire", "Pulsante antincendio", "Pull station"),
    116: ("fire", "Allarme condotto", "Duct alarm"),
    117: ("fire", "Allarme fiamma", "Flame alarm"),
    118: ("fire", "Allarme incendio vicino", "Near alarm"),
    # Panico
    120: ("panic", "Allarme panico", "Panic alarm"),
    121: ("panic", "Allarme coercizione", "Duress"),
    122: ("panic", "Allarme panico silenzioso", "Silent panic"),
    123: ("panic", "Allarme panico sonoro", "Audible panic"),
    124: ("panic", "Coercizione (accesso)", "Duress - access granted"),
    125: ("panic", "Coercizione (uscita)", "Duress - egress granted"),
    # Intrusione
    130: ("alarm", "Allarme intrusione", "Burglary alarm"),
    131: ("alarm", "Allarme perimetrale", "Perimeter alarm"),
    132: ("alarm", "Allarme interno", "Interior alarm"),
    133: ("alarm", "Allarme 24 ore", "24-hour alarm"),
    134: ("alarm", "Allarme ingresso/uscita (ritardato)", "Entry/exit alarm"),
    135: ("alarm", "Allarme giorno/notte", "Day/night alarm"),
    136: ("alarm", "Allarme esterno", "Outdoor alarm"),
    137: ("tamper", "Allarme manomissione / sabotaggio", "Tamper alarm"),
    138: ("alarm", "Allarme zona vicina", "Near alarm"),
    139: ("alarm", "Verifica intrusione", "Intrusion verifier"),
    # Allarmi generici
    140: ("alarm", "Allarme generico", "General alarm"),
    141: ("alarm", "Polling loop aperto", "Polling loop open"),
    142: ("alarm", "Polling loop in corto", "Polling loop short"),
    143: ("trouble", "Guasto modulo di espansione", "Expansion module failure"),
    144: ("tamper", "Manomissione sensore", "Sensor tamper"),
    145: ("tamper", "Manomissione modulo di espansione", "Expansion module tamper"),
    146: ("alarm", "Allarme silenzioso antiintrusione", "Silent burglary"),
    147: ("trouble", "Guasto supervisione sensore", "Sensor supervision failure"),
    # Gas / acqua / temperatura
    150: ("alarm", "Allarme 24 ore non intrusione", "24-hour non-burglary"),
    151: ("alarm", "Rilevato gas", "Gas detected"),
    152: ("alarm", "Allarme refrigerazione", "Refrigeration"),
    153: ("alarm", "Perdita riscaldamento", "Loss of heat"),
    154: ("alarm", "Perdita d'acqua", "Water leakage"),
    155: ("alarm", "Rottura filo", "Foil break"),
    156: ("alarm", "Guasto sensore giorno", "Day trouble"),
    157: ("alarm", "Livello gas basso", "Low bottled gas level"),
    158: ("alarm", "Temperatura alta", "High temperature"),
    159: ("alarm", "Temperatura bassa", "Low temperature"),
    161: ("alarm", "Perdita flusso d'aria", "Loss of air flow"),
    162: ("alarm", "Monossido di carbonio", "Carbon monoxide detected"),
    163: ("alarm", "Livello serbatoio", "Tank level"),
    # Anomalie di sistema
    300: ("trouble", "Anomalia di sistema", "System trouble"),
    301: ("power", "Mancanza rete 230V (alimentazione)", "AC power loss"),
    302: ("battery", "Batteria di centrale scarica", "System low battery"),
    303: ("trouble", "Errore checksum RAM", "RAM checksum bad"),
    304: ("trouble", "Errore checksum ROM", "ROM checksum bad"),
    305: ("trouble", "Riavvio del sistema", "System reset"),
    306: ("info", "Programmazione centrale modificata", "Panel program changed"),
    307: ("trouble", "Autodiagnosi fallita", "Self-test failure"),
    308: ("info", "Arresto del sistema", "System shutdown"),
    309: ("battery", "Test batteria fallito", "Battery test failure"),
    310: ("trouble", "Guasto messa a terra", "Ground fault"),
    311: ("battery", "Batteria assente / scollegata", "Battery missing"),
    312: ("power", "Sovraccarico alimentatore", "Power supply overcurrent"),
    313: ("info", "Reset da installatore", "Engineer reset"),
    # Sirene / relè
    320: ("trouble", "Guasto sirena / relè", "Sounder / relay trouble"),
    321: ("trouble", "Guasto sirena 1", "Bell 1 trouble"),
    322: ("trouble", "Guasto sirena 2", "Bell 2 trouble"),
    323: ("trouble", "Guasto relè di allarme", "Alarm relay trouble"),
    324: ("trouble", "Guasto relè di guasto", "Trouble relay"),
    325: ("trouble", "Guasto relè di inversione", "Reversing relay"),
    # Periferiche
    330: ("trouble", "Guasto periferica", "System peripheral trouble"),
    331: ("trouble", "Guasto loop di polling aperto", "Polling loop open"),
    332: ("trouble", "Guasto loop di polling in corto", "Polling loop short"),
    333: ("trouble", "Guasto modulo di espansione", "Expansion module failure"),
    334: ("trouble", "Guasto ripetitore", "Repeater failure"),
    335: ("trouble", "Stampante locale senza carta", "Local printer paper out"),
    336: ("trouble", "Guasto stampante locale", "Local printer failure"),
    337: ("power", "Alimentazione modulo espansione scollegata", "Expansion module DC loss"),
    338: ("battery", "Batteria modulo espansione scarica", "Expansion module low battery"),
    339: ("trouble", "Ripristino modulo espansione", "Expansion module reset"),
    341: ("tamper", "Manomissione modulo espansione", "Expansion module tamper"),
    342: ("power", "Mancanza rete modulo espansione", "Expansion module AC loss"),
    343: ("trouble", "Guasto autotest modulo espansione", "Expansion module self-test fail"),
    344: ("trouble", "Disturbo ricevitore RF", "RF receiver jam detect"),
    # Comunicazione
    350: ("comm", "Errore di comunicazione", "Communication trouble"),
    351: ("comm", "Guasto linea telefonica 1", "Telco 1 fault"),
    352: ("comm", "Guasto linea telefonica 2", "Telco 2 fault"),
    353: ("comm", "Guasto trasmettitore radio a lungo raggio", "Long-range radio xmitter fault"),
    354: ("comm", "Mancata comunicazione con la centrale operativa", "Failure to communicate event"),
    355: ("comm", "Perdita supervisione radio", "Loss of radio supervision"),
    356: ("comm", "Perdita polling centrale", "Loss of central polling"),
    357: ("comm", "Guasto trasmettitore radio a lungo raggio", "Long-range radio VSWR problem"),
    # Guasti protezione / sensori
    370: ("trouble", "Guasto circuito di protezione", "Protection loop"),
    371: ("trouble", "Circuito di protezione aperto", "Protection loop open"),
    372: ("trouble", "Circuito di protezione in corto", "Protection loop short"),
    373: ("trouble", "Guasto circuito antincendio", "Fire loop trouble"),
    374: ("trouble", "Errore uscita zona (EOL)", "Exit error trouble"),
    375: ("trouble", "Guasto zona panico", "Panic zone trouble"),
    376: ("trouble", "Guasto zona rapina", "Hold-up zone trouble"),
    377: ("trouble", "Guasto swinger (limite allarmi)", "Swinger trouble"),
    378: ("trouble", "Guasto zona a segno incrociato", "Cross-zone trouble"),
    380: ("trouble", "Guasto sensore", "Sensor trouble"),
    381: ("trouble", "Perdita comunicazione sensore", "Loss of supervision - RF"),
    382: ("trouble", "Perdita supervisione sensore RPM", "Loss of supervision - RPM"),
    383: ("tamper", "Manomissione sensore", "Sensor tamper"),
    384: ("battery", "Batteria sensore wireless scarica", "RF transmitter low battery"),
    385: ("trouble", "Rilevatore di fumo: sensibilità alta", "Smoke detector high sensitivity"),
    386: ("trouble", "Rilevatore di fumo: sensibilità bassa", "Smoke detector low sensitivity"),
    387: ("trouble", "Rilevatore intrusione: sensibilità alta", "Intrusion detector high sensitivity"),
    388: ("trouble", "Rilevatore intrusione: sensibilità bassa", "Intrusion detector low sensitivity"),
    389: ("trouble", "Guasto autotest sensore", "Detector self-test failed"),
    391: ("trouble", "Guasto supervisione sensore", "Sensor watch trouble"),
    392: ("trouble", "Errore di deriva di compensazione", "Drift compensation error"),
    393: ("trouble", "Manutenzione sensore richiesta", "Maintenance alert"),
    # Apertura / chiusura (inserimento / disinserimento)
    400: ("arm", "Inserimento / disinserimento", "Open/close"),
    401: ("arm", "da utente", "by user"),
    402: ("arm", "di gruppo", "group"),
    403: ("arm", "automatico", "automatic"),
    404: ("arm", "con ritardo", "late"),
    405: ("arm", "rinviato", "deferred"),
    406: ("disarm", "Allarme annullato dall'utente", "Alarm cancelled by user"),
    407: ("arm", "da remoto", "remote"),
    408: ("arm", "rapido", "quick"),
    409: ("arm", "da chiave", "by keyswitch"),
    441: ("arm", "parziale (stay)", "armed stay"),
    442: ("arm", "parziale da chiave", "keyswitch armed stay"),
    # Controllo accessi / esclusioni
    450: ("trouble", "Eccezione apertura/chiusura", "Exception open/close"),
    451: ("trouble", "Inserimento anticipato", "Early open/close"),
    452: ("trouble", "Inserimento in ritardo", "Late open/close"),
    453: ("trouble", "Mancato disinserimento", "Failed to open"),
    454: ("trouble", "Mancato inserimento", "Failed to close"),
    455: ("trouble", "Inserimento automatico fallito", "Auto-arm failed"),
    456: ("arm", "Inserimento parziale", "Partial arm"),
    457: ("trouble", "Errore uscita utente", "User exit error"),
    458: ("info", "Utente presente sul posto", "User on premises"),
    459: ("alarm", "Allarme recente dopo inserimento", "Recent close"),
    461: ("trouble", "Codice errato inserito", "Wrong code entry"),
    462: ("info", "Codice valido inserito", "Legal code entry"),
    463: ("info", "Riarmo dopo allarme", "Re-arm after alarm"),
    464: ("info", "Inserimento automatico ritardato", "Auto-arm time extended"),
    465: ("info", "Reset panico", "Panic alarm reset"),
    466: ("info", "Servizio on/off", "Service on/off premises"),
    # Esclusioni
    570: ("bypass", "Zona esclusa", "Zone bypass"),
    571: ("bypass", "Zona antincendio esclusa", "Fire bypass"),
    572: ("bypass", "Zona 24 ore esclusa", "24-hour zone bypass"),
    573: ("bypass", "Zona rapina esclusa", "Burglary bypass"),
    574: ("bypass", "Esclusione di gruppo", "Group bypass"),
    575: ("bypass", "Esclusione swinger", "Swinger bypass"),
    576: ("bypass", "Zona di accesso in shunt", "Access zone shunt"),
    577: ("bypass", "Punto di accesso escluso", "Access point bypass"),
    # Test
    601: ("test", "Test manuale di comunicazione", "Manual trigger test report"),
    602: ("test", "Test periodico di comunicazione", "Periodic test report"),
    603: ("test", "Test periodico RF", "Periodic RF transmission"),
    604: ("test", "Test antincendio", "Fire test"),
    605: ("test", "Stato: evento di test", "Status report to follow"),
    606: ("test", "Ascolto in", "Listen-in to follow"),
    607: ("test", "Test di camminata", "Walk test mode"),
    608: ("test", "Test di presenza sistema", "System trouble present"),
    609: ("test", "Test video trasmettitore attivo", "Video transmitter active"),
    611: ("test", "Punto testato OK", "Point tested OK"),
    612: ("test", "Punto non testato", "Point not tested"),
    613: ("test", "Zona intrusione testata", "Intrusion zone walk tested"),
    614: ("test", "Zona incendio testata", "Fire zone walk tested"),
    615: ("test", "Zona panico testata", "Panic zone walk tested"),
    616: ("test", "Richiesta di assistenza", "Service request"),
}


def _openclose_text(qualifier: int, code: int, lang: str) -> str | None:
    """Testo per i codici di apertura/chiusura (4xx)."""
    base = {
        401: ("da utente", "by user"),
        402: ("di gruppo", "group"),
        403: ("automatico", "automatic"),
        404: ("in ritardo", "late"),
        405: ("rinviato", "deferred"),
        407: ("da remoto (app/cloud)", "remote (app/cloud)"),
        408: ("rapido", "quick"),
        409: ("da chiave", "by keyswitch"),
    }
    idx = 0 if lang == "it" else 1
    if code == 406:
        return CID_CODES[406][1 + idx]
    if code in (441, 442):
        how = CID_CODES[code][1 + idx]
        if qualifier == 3:
            return (f"Inserimento {how}" if lang == "it" else f"Armed - {how}")
        return ("Disinserimento da stato parziale" if lang == "it" else "Disarmed from stay")
    if code in base:
        how = base[code][idx]
        if qualifier == 3:
            return f"Inserimento {how}" if lang == "it" else f"Armed ({how})"
        return f"Disinserimento {how}" if lang == "it" else f"Disarmed ({how})"
    return None


def parse_cid(cid: Any) -> tuple[int, int] | None:
    """Return (qualifier, code) from a Cid like 1401 -> (1, 401)."""
    try:
        value = int(str(cid).strip())
    except (TypeError, ValueError):
        return None
    return value // 1000, value % 1000


def describe_cid(cid: Any, lang: str = "it") -> dict[str, str]:
    """Decodifica un Cid in categoria e descrizione leggibile."""
    parsed = parse_cid(cid)
    if parsed is None:
        return {"category": "other", "description": f"{tr(lang, 'unknown_event')} ({cid})"}
    qualifier, code = parsed
    idx = 1 if lang == "it" else 2

    if 400 <= code <= 409 or code in (441, 442):
        text = _openclose_text(qualifier, code, lang)
        if text:
            if code == 406:
                category = "disarm"
            else:
                category = "arm" if qualifier == 3 else "disarm"
            return {"category": category, "description": text}

    entry = CID_CODES.get(code)
    if entry is None:
        return {
            "category": "other",
            "description": f"{tr(lang, 'unknown_event')} (Cid {cid})",
        }

    category, text = entry[0], entry[idx]
    if qualifier == 3:
        text = f"{tr(lang, 'restore')}: {text[0].lower() + text[1:]}" if text else text
    elif qualifier == 6:
        text = f"{tr(lang, 'previous')}: {text[0].lower() + text[1:]}" if text else text
    return {"category": category, "description": text}


def cid_to_panel_status(cid: Any) -> int | None:
    """Mappa un Cid sullo stato della centrale.

    0 = inserita (away), 1 = disinserita, 2 = parziale (stay), 4 = allarme.
    Ritorna None se l'evento non cambia lo stato della centrale.
    """
    parsed = parse_cid(cid)
    if parsed is None:
        return None
    qualifier, code = parsed
    if qualifier == 1:
        if code in (401, 402, 403, 406, 407, 408, 409, 441, 442):
            return 1
        if 100 <= code <= 139:
            return 4
    elif qualifier == 3:
        if code in (441, 442):
            return 2
        if code in (401, 402, 403, 407, 408, 409):
            return 0
    return None


def build_event(payload: dict[str, Any] | None, lang: str = "it") -> dict[str, Any]:
    """Crea il record evento a partire dal payload push della centrale."""
    payload = payload or {}
    cid = payload.get("Cid")
    desc = describe_cid(cid, lang)
    parsed = parse_cid(cid)
    event: dict[str, Any] = {
        "cid": str(cid) if cid is not None else None,
        "code": parsed[1] if parsed else None,
        "qualifier": parsed[0] if parsed else None,
        "category": desc["category"],
        "description": desc["description"],
    }
    # Campi aggiuntivi inviati dalla centrale (Zone, Name, Time, ...) - se presenti
    for key, value in payload.items():
        if key == "Cid" or value is None:
            continue
        event[f"raw_{str(key).lower()}"] = value
    return event


# --- Registro eventi della centrale (GetLog) ----------------------------------
def _plain(value: Any) -> Any:
    """Converte i valori in tipi JSON (le date arrivano come time.struct_time)."""
    import time as _time

    if isinstance(value, _time.struct_time):
        return _time.strftime("%Y-%m-%d %H:%M:%S", value)
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def normalize_log_entry(entry: Any, lang: str = "it", zone_names: dict[int, str] | None = None) -> dict[str, Any]:
    """Trasforma una riga di GetLog in un dict leggibile, tollerando formati diversi."""
    plain = _plain(entry)
    if not isinstance(plain, dict):
        return {"description": str(plain), "raw": plain}

    lowered = {str(k).lower(): v for k, v in plain.items()}
    out: dict[str, Any] = {}

    time_value = next(
        (v for k, v in lowered.items() if k in ("time", "date", "datetime", "dt")), None
    )
    if time_value is None:
        time_value = next(
            (v for v in lowered.values() if isinstance(v, str) and len(v) >= 16 and v[:2] == "20" and v[4] in "-./"),
            None,
        )
    if time_value is not None:
        out["time"] = time_value

    cid = next((lowered[k] for k in ("cid", "event", "code", "eventcode", "evt") if k in lowered), None)
    if cid is not None and str(cid).strip().isdigit():
        desc = describe_cid(cid, lang)
        out.update(cid=str(cid), category=desc["category"], description=desc["description"])
    else:
        text = next((v for k, v in lowered.items() if isinstance(v, str) and k in ("msg", "name", "content", "text", "info")), None)
        out["description"] = text or tr(lang, "unknown_event")

    # La centrale indica il numero di zona in "Area" e il nome in "Name".
    # Per gli eventi utente (inserimento/disinserimento) Area è il numero utente.
    name_field = lowered.get("name")
    name_field = name_field if isinstance(name_field, str) and name_field.strip() else None
    zone = next((v for k, v in lowered.items() if "zone" in k or k == "area"), None)
    if name_field and name_field.lower().startswith("user"):
        out["user"] = zone if zone is not None else name_field
    elif zone is not None:
        out["zone"] = zone
        try:
            name = (zone_names or {}).get(int(zone))
        except (TypeError, ValueError):
            name = None
        name = name or name_field
        if name:
            out["zone_name"] = name
    elif name_field:
        out["zone_name"] = name_field

    out["raw"] = plain
    return out


# --- Salute dei sensori dedotta dal registro ----------------------------------
def analyze_log(entries: list[dict[str, Any]], now) -> list[dict[str, Any]]:
    """Per ogni zona: giorni consecutivi di perdita comunicazione e batteria scarica.

    La centrale controlla i sensori una volta al giorno: ogni giorno senza risposta
    genera un evento 1381 (perdita comunicazione), 3381 quando torna a rispondere.
    `now` è un datetime; gli `entries` sono quelli normalizzati (time, cid, zone).
    """
    from datetime import datetime, timedelta

    zones: dict[Any, dict[str, Any]] = {}
    for e in entries:
        t, zone, cid = e.get("time"), e.get("zone"), str(e.get("cid") or "")
        if not t or zone is None or cid not in ("1381", "3381", "1384", "3384"):
            continue
        try:
            when = datetime.strptime(str(t)[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        z = zones.setdefault(
            zone,
            {
                "zone": zone,
                "name": e.get("zone_name"),
                "loss_days": set(),
                "last_loss": None,
                "last_restore": None,
                "last_battery_low": None,
                "last_battery_ok": None,
            },
        )
        if e.get("zone_name") and not z["name"]:
            z["name"] = e["zone_name"]
        key = {"1381": "last_loss", "3381": "last_restore", "1384": "last_battery_low", "3384": "last_battery_ok"}[cid]
        if z[key] is None or when > z[key]:
            z[key] = when
        if cid == "1381":
            z["loss_days"].add(when.date())

    result = []
    today = now.date()
    for z in zones.values():
        days = sorted(z["loss_days"], reverse=True)
        streak = 0
        prev = None
        for d in days:
            if prev is None or (prev - d) == timedelta(days=1):
                streak += 1
                prev = d
            else:
                break
        recovered = bool(z["last_restore"] and z["last_loss"] and z["last_restore"] > z["last_loss"])
        active_loss = bool(
            z["last_loss"] and not recovered and (today - z["last_loss"].date()) <= timedelta(days=1)
        )
        battery_low = bool(
            z["last_battery_low"]
            and not (z["last_battery_ok"] and z["last_battery_ok"] > z["last_battery_low"])
        )
        fmt = lambda d: d.strftime("%Y-%m-%d %H:%M:%S") if d else None  # noqa: E731
        result.append(
            {
                "zone": z["zone"],
                "name": z["name"] or f"Zona {z['zone']}",
                "active_loss": active_loss,
                "consecutive_loss_days": streak if active_loss else 0,
                "last_loss": fmt(z["last_loss"]),
                "last_restore": fmt(z["last_restore"]),
                "battery_low_reported": battery_low,
                "last_battery_low": fmt(z["last_battery_low"]),
            }
        )
    result.sort(key=lambda r: (-r["consecutive_loss_days"], str(r["name"])))
    return result
