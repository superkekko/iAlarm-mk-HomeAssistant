# Copyright (C) 2022, ServiceA3
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.
# Modified in 2026 by superkekko: decoded zone states, Contact ID events, event log reading,
# bypass control, connection diagnostics and non-blocking I/O. Original code by ServiceA3.

from .pyialarmmk import iAlarmMkClient, iAlarmMkPushClient
import asyncio
import logging
import socket
import threading
import time
from logging import Logger

from ..events import (
    ZONE_TYPES,
    ZONE_TYPE_DEVICE_CLASS,
    build_event,
    cid_to_panel_status,
    decode_zone_state,
)

class iAlarmMkInterface:
    """
    Interface with pyialarmmk library.
    """

    ARMED_AWAY = 0
    DISARMED = 1
    ARMED_STAY = 2
    CANCEL = 3
    TRIGGERED = 4
    ALARM_ARMING = 5
    UNAVAILABLE = 6

    ZONE_NOT_USED = 0
    ZONE_IN_USE = 1 << 0
    ZONE_ALARM = 1 << 1
    ZONE_BYPASS = 1 << 2
    ZONE_FAULT = 1 << 3
    ZONE_LOW_BATTERY = 1 << 4
    ZONE_LOSS = 1 << 5

    IALARMMK_P2P_DEFAULT_PORT = 18034
    # Server cloud usato dall'app iAlarm MK (schermata "Server": ip.ialarm.it, porta 18034).
    # Se il nome non si risolve si usa l'ultimo indirizzo IP noto.
    IALARMMK_P2P_DEFAULT_HOSTNAME = "ip.ialarm.it"
    IALARMMK_P2P_DEFAULT_HOST = "47.91.74.102"

    @classmethod
    def _resolve_default_host(cls, logger=None) -> str:
        try:
            return socket.gethostbyname(cls.IALARMMK_P2P_DEFAULT_HOSTNAME)
        except OSError as err:
            if logger:
                logger.debug(
                    "iAlarm-MK unable to resolve %s (%s), using %s",
                    cls.IALARMMK_P2P_DEFAULT_HOSTNAME,
                    err,
                    cls.IALARMMK_P2P_DEFAULT_HOST,
                )
            return cls.IALARMMK_P2P_DEFAULT_HOST

    def __init__(
        self,
        uid: str,
        pwd: str,
        host: str,
        port: int,
        query_sensor: bool = False,
        hass=None,
        logger : Logger =None,
    ):
        self.threadID = "iAlarmMK-Thread"
        self.host = iAlarmMkInterface._resolve_default_host(logger)
        self.port = iAlarmMkInterface.IALARMMK_P2P_DEFAULT_PORT
        self.uid = uid
        self.pwd = pwd
        self.query_sensor = query_sensor

        self.ialarmmkClient = iAlarmMkClient(self.host, self.port, self.uid, self.pwd)

        self.callback = None
        self.polling_callback = None
        self.event_callback = None
        self.hass = hass
        self.logger = logger or logging.getLogger(__name__)
        self.language = "it"

        self.subscribed = False
        self.pollingActive = False

        # Diagnostica
        self.sensors_loaded = False  # True se l'elenco sensori è stato letto con successo
        self.push_connected = False
        self.last_push = None  # epoch ultimo messaggio push ricevuto
        self.last_poll = None  # epoch ultimo polling riuscito
        self.last_poll_error = None
        self.last_error = None
        self.consecutive_failures = 0

        self.logger.debug("iAlarm-MK Interface initialized")

        self.sensors = {}
        self.sensor_number = 0
        self.sensors_status = []
        self._io_lock = threading.Lock()  # una sola sessione alla volta verso la centrale
        self.log_debug = {}
        self.dev_info = {}  # versione/tipo centrale (dal login)
        self.sys_config = {}  # parametri di sistema (GetSys)

        self._get_status()
        
        if self.query_sensor:
            self._init_sensors()
        
        # self._get_sensors_status()

    def set_callback(self, callback):
        self.callback = callback

    def set_polling_callback(self, callback):
        self.polling_callback = callback

    def set_event_callback(self, callback):
        self.event_callback = callback

    def set_language(self, language):
        self.language = language

    @property
    def available(self) -> bool:
        """False solo dopo diversi tentativi di polling consecutivi falliti."""
        return self.consecutive_failures < 3

    def _record_failure(self, error) -> None:
        self.consecutive_failures += 1
        self.last_error = f"{type(error).__name__}: {error}" if error else "errore sconosciuto"
        self.last_poll_error = self.last_error

    def _record_success(self) -> None:
        self.consecutive_failures = 0
        self.last_poll = time.time()
        self.last_poll_error = None

    async def subscribe(self):
        if self.subscribed:
            return
        
        self.subscribed = True
        disconnect_time = 60 * 5
        self.logger.debug("iAlarm-MK Subscribe started")
        
        while True:
            loop = asyncio.get_running_loop()
            on_con_lost = loop.create_future()
            try:
                transport, protocol = await loop.create_connection(
                    lambda: iAlarmMkPushClient(
                        self.host,
                        self.port,
                        self.uid,
                        self.set_status,
                        loop,
                        on_con_lost,
                        self.logger,
                    ),
                    self.host,
                    self.port,
                )
            except OSError as e:
                # Cloud non raggiungibile: ritenta invece di terminare il task
                self.push_connected = False
                self.last_error = f"push: {type(e).__name__}: {e}"
                self.logger.debug("iAlarm-MK push connection failed: %s", e)
                self.subscribed = False
                await asyncio.sleep(30)
                continue

            self.push_connected = True
            try:
                await asyncio.sleep(disconnect_time)
            except Exception as e:
                self.logger.debug(e)
                pass
            finally:
                transport.close()
                transport = None
                self.push_connected = False
                self.subscribed = False
                self.logger.debug("iAlarm-MK Subscribe Timeout, reconnecting...")
                await asyncio.sleep(1)
                
        self.logger.debug("iAlarm-MK Subscribe stopped")

    async def polling(self):
        """Periodically poll the alarm sensors and invoke the polling callback if set.

        This method sleeps for 5 seconds between polls, updates sensor status,
        and calls the polling callback if it is defined.
        """
        self.logger.debug("iAlarm-MK Polling started")
        while True:
            try:
                if self.query_sensor is False:
                    self.logger.debug("iAlarm-MK Polling stopped")
                    return

                await asyncio.sleep(5)

                if self.sensor_number > 0:
                    self._get_sensors_status()
                    if self.polling_callback is not None:
                        self.polling_callback()
                else:
                    self.logger.debug("iAlarm-MK No sensors to poll")
            except:
                self.logger.debug("iAlarm-MK Polling exception")
                
    async def polling_once(self):
        """Poll the alarm sensors once to update their status."""
        try:
            if self.query_sensor is False or self.sensor_number == 0:
                self.logger.debug("iAlarm-MK Polling stopped")
                return
        
            def _poll_sync():
                # Se è in corso un'altra operazione (es. lettura registro) salta il giro
                if not self._io_lock.acquire(blocking=False):
                    return None
                try:
                    client = iAlarmMkClient(self.host, self.port, self.uid, self.pwd)
                    try:
                        client.login()
                        return client.GetByWay()
                    finally:
                        client.logout()
                finally:
                    self._io_lock.release()

            states = await asyncio.to_thread(_poll_sync)
            if states is None:
                self.logger.debug("iAlarm-MK poll skipped: panel busy")
                return
            for sensor_id, sensor in self.sensors.items():
                if sensor["index"] < len(states):
                    self.sensors[sensor_id]["state"] = states[sensor["index"]]

            del states
            self._record_success()
            await asyncio.sleep(0)
        except Exception as err:
            self._record_failure(err)
            self.logger.debug("iAlarm-MK Unable to poll once", exc_info=True)
        
        
        #self.logger.debug("iAlarm-MK polling once started")
        #
        #
        #if self.query_sensor is False:
        #    self.logger.debug("iAlarm-MK No query sensor set, skipping polling")
        #    return

        #if self.sensor_number > 0:
        #    self._get_sensors_status()
        #else:
        #    self.logger.debug("iAlarm-MK No sensors to poll")

    def _get_status(self):
        try:
            self.ialarmmkClient.login()
            self.status = self.ialarmmkClient.GetAlarmStatus().get("DevStatus")
            try:
                client = getattr(self.ialarmmkClient, "client", None) or {}
                self.dev_info = {
                    "version": client.get("DevVersion"),
                    "type": client.get("DevType"),
                }
                sys_cfg = self.ialarmmkClient.GetSys() or {}
                self.sys_config = {
                    k: v for k, v in sys_cfg.items() if k != "Err" and v is not None
                }
            except Exception:
                self.logger.debug("iAlarm-MK Unable to read panel info", exc_info=True)
            self.ialarmmkClient.logout()
        except Exception as err:
            self.status = self.UNAVAILABLE
            self.last_error = f"{type(err).__name__}: {err}"
            self.logger.debug("iAlarm-MK Unable to get status", exc_info=True)

    def get_status(self):
        return self.status

    def get_sensors(self):
        return self.sensors

    def _init_sensors(self):
        try:
            self.ialarmmkClient.login()
            sensors = self.ialarmmkClient.GetSensor()
            zones = self.ialarmmkClient.GetZone()
            states = self.ialarmmkClient.GetByWay()
            self.ialarmmkClient.logout()
            for index, s in enumerate(sensors):
                if s and len(s) > 0:
                    zone = zones[index] if index < len(zones) else {}
                    if not isinstance(zone, dict):
                        zone = {"Name": str(zone)}
                    zone.setdefault("Name", f"Zona {index + 1}")
                    zone_type = None
                    try:
                        zone_type = ZONE_TYPES[int(zone.get("Type"))]
                    except (TypeError, ValueError, IndexError):
                        pass
                    entry = {
                        "id": s,
                        "zone": zone,
                        "state": states[index] if index < len(states) else None,
                        "index": index,
                        "zone_type": zone_type,
                    }
                    device_class = ZONE_TYPE_DEVICE_CLASS.get(zone_type)
                    if device_class:
                        entry["class"] = device_class
                    self.sensors[s] = entry
                    self.sensor_number += 1

            self.query_sensor = self.sensor_number > 0
            self.sensors_loaded = True
        except Exception as e:
            self.last_error = f"{type(e).__name__}: {e}"
            self.logger.debug("iAlarm-MK Unable to initialize sensors", exc_info=True)

    def _get_sensors_status(self):
        try:
            self.ialarmmkClient.login()
            states = self.ialarmmkClient.GetByWay()
            self.ialarmmkClient.logout()

            for sensor_id, sensor in self.sensors.items():
                if sensor["index"] < len(states):
                    self.sensors[sensor_id]["state"] = states[sensor["index"]]
        except Exception:
            self.logger.debug("iAlarm-MK Unable to get sensors status", exc_info=True)
            return None

    def get_sensor_status(self, id):
        try:
            return self.sensors[id]["state"]
        except:
            return None

    def get_log(self, max_entries: int = 100):
        """Legge le righe più recenti del registro eventi (bloccante).

        Legge a pagine; se una pagina non arriva restituisce quanto già letto.
        Dettagli diagnostici in self.log_debug.
        """
        debug = {"stage": "lock", "pages": 0, "entries": 0, "total": None, "error": None}
        self.log_debug = debug
        entries = []
        with self._io_lock:
            client = iAlarmMkClient(self.host, self.port, self.uid, self.pwd)
            try:
                debug["stage"] = "login"
                client.login()
                offset = 0
                while offset < max_entries:
                    debug["stage"] = f"page@{offset}"
                    page = client.GetLogPage(offset)
                    debug["pages"] += 1
                    if not isinstance(page, dict):
                        debug["error"] = f"risposta inattesa: {type(page).__name__}"
                        break
                    total = page.get("Total")
                    ln = page.get("Ln") or 0
                    debug["total"] = total
                    debug["keys"] = sorted(str(k) for k in page.keys())[:12]
                    got = [page.get(f"L{i}") for i in range(ln) if f"L{i}" in page]
                    entries.extend(got)
                    offset += ln
                    if ln == 0 or (isinstance(total, int) and offset >= total):
                        break
                debug["stage"] = "done"
            except Exception as err:
                debug["error"] = f"{type(err).__name__}: {err}"
                if not entries:
                    raise
            finally:
                debug["entries"] = len(entries)
                client.logout()
        return entries

    def set_bypass(self, sensor_id, enabled: bool) -> None:
        """Esclude/include una zona (bloccante)."""
        index = self.sensors[sensor_id]["index"]
        with self._io_lock:
            client = iAlarmMkClient(self.host, self.port, self.uid, self.pwd)
            try:
                client.login()
                client.SetByWay(index + 1, enabled)
            finally:
                client.logout()

    def get_sensor_flags(self, id):
        """Stato decodificato (flag + stato sintetico) di un sensore."""
        return decode_zone_state(self.get_sensor_status(id))

    def is_sensor_open(self, id):
        """True se il sensore è aperto/in anomalia (bit FAULT dello stato zona)."""
        try:
            return self.get_sensor_flags(id)["open"]
        except Exception:
            return None

    def set_status(self, status):
        """Gestisce un messaggio push della centrale (dict con almeno 'Cid')."""
        self.last_push = time.time()
        self.consecutive_failures = 0
        if not isinstance(status, dict):
            self.logger.debug("iAlarm-MK unexpected push payload: %s", status)
            return

        try:
            new_status = cid_to_panel_status(status.get("Cid"))
            if new_status is not None:
                self.status = new_status

            if self.event_callback is not None:
                self.event_callback(build_event(status, self.language))
        except Exception:
            self.logger.debug("iAlarm-MK Unable to process push event", exc_info=True)

        if self.callback is not None:
            self.callback(self.status)

    def cancel_alarm(self) -> None:
        try:
            self.ialarmmkClient.login()
            self.ialarmmkClient.SetAlarmStatus(3)
            self._set_status(self.DISARMED)
            self.ialarmmkClient.logout()
        except:
            pass

    def arm_stay(self) -> None:
        try:
            self.ialarmmkClient.login()
            self.ialarmmkClient.SetAlarmStatus(2)
            self._set_status(self.ARMED_STAY)
            self.ialarmmkClient.logout()
        except:
            self.logger.debug("iAlarm-MK Unable to arm home", exc_info=True)


    def disarm(self) -> None:
        try:
            self.ialarmmkClient.login()
            self.ialarmmkClient.SetAlarmStatus(1)
            self._set_status(self.DISARMED)
            self.ialarmmkClient.logout()
        except:
            self.logger.debug("iAlarm-MK Unable to disarm", exc_info=True)


    def arm_away(self) -> None:
        try:
            self.ialarmmkClient.login()
            self.ialarmmkClient.SetAlarmStatus(0)
            self._set_status(self.ALARM_ARMING)
            self.ialarmmkClient.logout()
        except:
            self.logger.debug("iAlarm-MK Unable to arm away", exc_info=True)


    def _set_status(self, status):
        if self.hass is not None:
            asyncio.run_coroutine_threadsafe(
                self.async_set_status(status), self.hass.loop
            ).result()

    async def async_set_status(self, status):
        self.callback(status)
        pass

    def get_mac(self) -> str:
        self.ialarmmkClient.login()
        network_info = self.ialarmmkClient.GetNet()
        self.ialarmmkClient.logout()
        mac = ""
        if network_info is not None:
            mac = network_info.get("Mac", "")

        if mac:
            return mac
        else:
            raise ConnectionError(
                "An error occurred trying to connect to the alarm "
                "system or received an unexpected reply"
            )
