import json
import socket
import time


class BlenderLink:
    """Sends simulation data to Blender. Never raises into the simulation loop."""

    def __init__(self, host="127.0.0.1", port=5005, retry_interval=2.0):
        self.host = host
        self.port = port
        self.retry_interval = retry_interval
        self.sock = None
        self._last_attempt = 0.0

    def _connect(self):
        if time.time() - self._last_attempt < self.retry_interval:
            return False
        self._last_attempt = time.time()
        try:
            self.sock = socket.create_connection((self.host, self.port), timeout=0.5)
            self.sock.settimeout(0.5)
            print("Connected to Blender.")
            return True
        except OSError:
            return False          # Blender not running (yet) - try again later

    def _close_socket(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None

    def _send(self, message):
        if self.sock is None and not self._connect():
            return
        try:
            line = json.dumps(message, default=str) + "\n"
            self.sock.sendall(line.encode("utf-8"))
        except OSError:
            print("Blender connection lost - will retry.")
            self._close_socket()

    def send_state(self, t, speed, p_el, p_mech, status):
        self._send({
            "type": "state",
            "t": float(t),
            "speed": float(speed),
            "P_el": float(p_el),
            "P_mech": float(p_mech),
            "status": status,
        })

    def send_event(self, name):
        self._send({"type": "event", "name": name})

    def close(self):
        self._close_socket()