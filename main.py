import time
import socket

from asyncua.sync import Client
from asyncua import ua

import config
from Conveyor.Conveyor_Belt import Conveyor_Belt
from Conveyor.results import LivePlot, save_csv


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
    try:
        nodes = {}
        collect_nodes(client.nodes.objects, nodes)
        print("Found variables:", sorted(nodes))

        Conveyor_Belt_Unit.connect(nodes)
        time_node = nodes.get("time")

        plot = LivePlot()
        plot.add_weight_button(Conveyor_Belt_Unit.place_product)
        start_simulation(nodes)
        start = time.perf_counter()
        t = 0.0

        while True:
            try:
                if time_node is not None:
                    t = time_node.read_value()
                else:
                    t = time.perf_counter() - start
                inputs, outputs = Conveyor_Belt_Unit.step(t)
            except Exception as exc:
                print(f"Fehler bei Simulationszeit {t}:")
                print(f"{type(exc).__name__}: {exc}")
                break

            status_value = outputs["Sensor_Status_Out"]
            status_code = Conveyor_Belt.status_code(status_value)
            status_text = Conveyor_Belt.status_text(status_value)
            total = Conveyor_Belt.total_amount(outputs["Total_Product_Amount"])

            print(f"t={t:7.2f} s  "
                  f"U={inputs['Grid_Supply_In']:5.1f} V  "
                  f"m={inputs['Weight_In']:5.2f}  "
                  f"Pel={outputs['Electrical_Power_Motor']:8.2f} W  "
                  f"Pmech={outputs['Mechanical_Power_Motor']:8.2f} W  "
                  f"v={outputs['Current_Speed_Motor']:5.2f} m/s  "
                  f"Status={status_code} ({status_text})  "
                  f"Total={total}")

            plot.show_status(status_code, status_text)
            plot.show_counter(total)
            plot.update(Conveyor_Belt_Unit.history)
            plot.pause(config.DT)

    finally:
        try:
            client.disconnect()
        except Exception:
            pass
        save_csv(config.CSV_FILE, Conveyor_Belt_Unit.history)
        print("CSV saved to:", config.CSV_FILE)

    if plot is not None:
        plot.keep_open()


if __name__ == "__main__":
    main()