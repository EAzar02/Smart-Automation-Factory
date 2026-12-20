import json
import socket
import threading
import time
from collections import deque


class BlenderLink:
    """Sends simulation data to Blender without ever blocking the simulation loop.

    send_state() / send_event() only store the data (microseconds). A background
    thread connects, reconnects and does the actual socket work.

    - state:  only the latest one matters, older unsent ones are replaced
    - events: kept in order and delivered after (re)connect, but dropped if they
              are older than EVENT_MAX_AGE (a product spawned seconds late would
              be wrong anyway)
    """

    EVENT_MAX_AGE = 3.0      # s

    def __init__(self, host="127.0.0.1", port=5005, retry_interval=1.0):
        self.host = host
        self.port = port
        self.retry_interval = retry_interval

        self.sock = None
        self._last_attempt = 0.0

        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._state = None                       # latest unsent state message
        self._events = deque(maxlen=100)         # (timestamp, message)

        self._belt_products = None               # products on the belt, as reported by Blender
        self._belt_time = 0.0
        self._belt_tracked = 0

        self._thread = threading.Thread(target=self._run, name="BlenderLink", daemon=True)
        self._thread.start()

    # ---------- public API (called from the simulation loop) ----------

    def send_state(self, t, speed, p_el, p_mech, status):
        msg = {
            "type": "state",
            "t": float(t),
            "speed": float(speed),
            "P_el": float(p_el),
            "P_mech": float(p_mech),
            "status": status,
        }
        with self._lock:
            self._state = msg
        self._wake.set()

    def send_event(self, name):
        with self._lock:
            self._events.append((time.time(), {"type": "event", "name": name}))
        self._wake.set()

    def belt_report(self, max_age=2.0):
        """(products on the belt, products still existing in Blender) as last
        reported by Blender, or None if Blender is not connected or has not
        reported recently."""
        with self._lock:
            n, tracked, ts = self._belt_products, self._belt_tracked, self._belt_time
        if self.sock is None or n is None or time.time() - ts > max_age:
            return None
        return n, tracked

    def products_on_belt(self, max_age=2.0):
        report = self.belt_report(max_age)
        return None if report is None else report[0]

    def close(self):
        self._stop.set()
        self._wake.set()
        self._thread.join(timeout=1.0)
        self._close_socket()

    # ---------- background thread ----------

    def _run(self):
        while not self._stop.is_set():
            self._wake.wait(timeout=self.retry_interval)
            self._wake.clear()
            if self._stop.is_set():
                break

            with self._lock:
                events = list(self._events)
                self._events.clear()
                state, self._state = self._state, None

            now = time.time()
            events = [(ts, m) for ts, m in events if now - ts <= self.EVENT_MAX_AGE]
            if not events and state is None:
                continue

            if self.sock is None and not self._connect():
                self._put_back(events)           # Blender not there (yet)
                continue

            payload = [m for _, m in events]
            if state is not None:
                payload.append(state)
            data = "".join(json.dumps(m, default=str) + "\n" for m in payload)
            try:
                self.sock.sendall(data.encode("utf-8"))
            except OSError:
                print("Blender connection lost - will retry.")
                self._close_socket()
                self._put_back(events)

    def _reader(self, sock):
        """Reads messages from Blender (currently: how many products are on the belt)."""
        buf = b""
        while not self._stop.is_set() and self.sock is sock:
            try:
                data = sock.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if not data:
                break
            buf += data
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    msg = json.loads(line.decode("utf-8"))
                    if msg.get("type") == "belt":
                        count = int(msg["products"])
                        tracked = int(msg.get("tracked", count))
                        with self._lock:
                            self._belt_products = count
                            self._belt_tracked = tracked
                            self._belt_time = time.time()
                except (ValueError, KeyError, TypeError):
                    continue
        if self.sock is sock:
            print("Blender connection closed.")
            self._close_socket()

    def _put_back(self, events):
        """Return undelivered events to the front of the queue, keeping their order."""
        with self._lock:
            self._events.extendleft(reversed(events))

    def _connect(self):
        if time.time() - self._last_attempt < self.retry_interval:
            return False
        self._last_attempt = time.time()
        try:
            sock = socket.create_connection((self.host, self.port), timeout=0.5)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)   # no Nagle delay
            sock.settimeout(0.5)
            self.sock = sock
            threading.Thread(target=self._reader, args=(sock,),
                             name="BlenderLinkReader", daemon=True).start()
            print("Connected to Blender.")
            return True
        except OSError:
            return False          # Blender not running (yet) - try again later

    def _close_socket(self):
        with self._lock:
            self._belt_products = None
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
