"""Constants for the iAlarm-MK integration."""

DOMAIN = "ialarm-mk"
ATTR_CODE_DISARM_REQUIRED = "code_disarm_required"
ATTR_CODE_MODE_CHANGE_REQUIRED = "code_mode_change_required"
ATTR_SENSOR_INSTALL_ENABLED = "sensor_install_enabled"

# Evento pubblicato sul bus di Home Assistant per ogni messaggio push della centrale
EVENT_IALARM = f"{DOMAIN}_event"
EVENT_HISTORY_SIZE = 20

# Dominio delle azioni (il DOMAIN con il trattino non è utilizzabile in <domain>.<name>)
SERVICE_DOMAIN = "ialarm_mk"

# Giorni consecutivi senza comunicazione dopo i quali viene aperta una segnalazione (Riparazioni)
ISSUE_MIN_LOSS_DAYS = 3

# Logo servito da Home Assistant (immagine del pannello allarme)
ICON_URL = "/ialarm_mk_static/icon.png"

# Segnale interno per l'entità evento (formattato con il MAC della centrale)
SIGNAL_PANEL_EVENT = DOMAIN + "_panel_event_{}"
