import time
import socket

from asyncua.sync import Client
from asyncua import ua

import config
from SmartAutomation.Conveyor_Belt import Conveyor_Belt
from SmartAutomation.results import LivePlot, save_csv
from SmartAutomation.blender_link import BlenderLink


# Send state to Blender at most every 20 ms of simulation time (50 Hz).
# Button events are always sent immediately.
BLENDER_SEND_INTERVAL = 0.02


# ---------- Blender feed ----------

class BlenderFeed:
    """Wraps BlenderLink so that visualization problems never affect the simulation."""

    def __init__(self, link, interval):
        self.link = link
        self.interval = interval
        self.last_t = None
        self._error_reported = False

    def state(self, t, speed, p_el, p_mech, status):
        # Skip messages that are too close to the previous one.
        # A negative difference (simulation restarted) always sends.
        if self.last_t is not None and 0.0 <= t - self.last_t < self.interval:
            return
        self.last_t = t
        self._call(self.link.send_state, t, speed, p_el, p_mech, status)

    def event(self, name):
        self._call(self.link.send_event, name)

    def belt_report(self):
        """(products on the belt, products existing in Blender), or None if unknown."""
        try:
            return self.link.belt_report()
        except Exception:
            return None

    def close(self):
        try:
            self.link.close()
        except Exception:
            pass

    def _call(self, func, *args):
        try:
            func(*args)
        except Exception as exc:
            if not self._error_reported:
                print(f"Blender link error (simulation keeps running): {exc}")
                self._error_reported = True


def to_status_int(status_code):
    """Send numeric status codes as int so they match the keys in Blender's STATUS_COLORS."""
    try:
        return int(status_code)
    except (TypeError, ValueError):
        return status_code


# ---------- OPC UA connection ----------

def wait_for_server(host, port, timeout=600):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1):
                return
        except OSError:
            print("Waiting for simulation in OMEdit ...")
            time.sleep(1)
    raise RuntimeError("No OPC UA server found. Was the simulation started in "
                       "OMEdit with '-embeddedServer=opc-ua'?")


def collect_nodes(node, found, depth=0):
    if depth > 5:
        return
    for child in node.get_children():
        name = child.read_browse_name().Name
        if name == "Server":          # skip the server's standard info
            continue
        found.setdefault(name, child)
        collect_nodes(child, found, depth + 1)


def start_simulation(nodes):
    node = nodes.get("OpenModelica.run")
    if node is not None:
        node.write_value(ua.Variant(True, ua.VariantType.Boolean))


# ---------- Main program ----------

def main():
    print("main.py wird ausgeführt")
    Conveyor_Belt_Unit = Conveyor_Belt()

    wait_for_server(config.HOST, config.PORT)
    time.sleep(1)                         # give the server a moment to start
    client = Client(f"opc.tcp://{config.HOST}:{config.PORT}")
    client.connect()
    print("Connected to OpenModelica.")

    plot = None
    feed = BlenderFeed(BlenderLink(config.BLENDER_HOST, config.BLENDER_PORT),
                       BLENDER_SEND_INTERVAL)
    print(f"Blender link target: {config.BLENDER_HOST}:{config.BLENDER_PORT} "
          f"(connects when the Blender script is running)")
    try:
        nodes = {}
        collect_nodes(client.nodes.objects, nodes)
        print("Found variables:", sorted(nodes))

        Conveyor_Belt_Unit.connect(nodes)
        time_node = nodes.get("time")

        def place_product_and_notify():
            # Only tell Blender about products the model actually accepted
            accepted, weight = Conveyor_Belt_Unit.place_product()
            if accepted:
                feed.event("product_placed")
            return accepted, weight       # the plot button expects (accepted, weight)

        plot = LivePlot()
        plot.add_weight_button(place_product_and_notify)
        start_simulation(nodes)
        start = time.perf_counter()
        t = 0.0

        while True:
            try:
                if time_node is not None:
                    t = time_node.read_value()
                else:
                    t = time.perf_counter() - start
                Conveyor_Belt_Unit.update_from_blender(feed.belt_report())
                inputs, outputs = Conveyor_Belt_Unit.step(t)
            except Exception as exc:
                print(f"Fehler bei Simulationszeit {t}:")
                print(f"{type(exc).__name__}: {exc}")
                break

            status_value = outputs["Sensor_Status_Out"]
            status_code = Conveyor_Belt.status_code(status_value)
            status_text = Conveyor_Belt.status_text(status_value)
            total = Conveyor_Belt.total_amount(outputs["Total_Product_Amount"])

            feed.state(
                t,
                outputs["Current_Speed_Motor"],
                outputs["Electrical_Power_Motor"],
                outputs["Mechanical_Power_Motor"],
                to_status_int(status_code),
            )

            print(f"t={t:7.2f} s  "
                  f"U={inputs['Grid_Supply_In']:5.1f} V  "
                  f"m={inputs['Weight_In']:5.2f}  "
                  f"Pel={outputs['Electrical_Power_Motor']:8.2f} W  "
                  f"Pmech={outputs['Mechanical_Power_Motor']:8.2f} W  "
                  f"v={outputs['Current_Speed_Motor']:5.2f} m/s  "
                  f"Status={status_code} ({status_text})  "
                  f"Total={total}")

            plot.show_status(status_code, status_text,
                             busy=Conveyor_Belt_Unit.is_busy())
            plot.show_counter(total)
            plot.update(Conveyor_Belt_Unit.history)
            plot.pause(config.DT)

    finally:
        try:
            client.disconnect()
        except Exception:
            pass
        feed.close()
        save_csv(config.CSV_FILE, Conveyor_Belt_Unit.history)
        print("CSV saved to:", config.CSV_FILE)

    if plot is not None:
        plot.keep_open()


if __name__ == "__main__":
    main()
