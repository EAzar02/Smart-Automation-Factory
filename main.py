import time
import socket

from asyncua.sync import Client
from asyncua import ua


import config
from Conveyor.motor import RotationalDirectDriveMotor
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
    if "run" in nodes:
        nodes["run"].write_value(
            ua.DataValue(ua.Variant(True, ua.VariantType.Boolean)))


# ---------- Main program ----------

def main():
    motor = RotationalDirectDriveMotor()

    wait_for_server(config.HOST, config.PORT)
    time.sleep(1)                         # give the server a moment to start
    client = Client(f"opc.tcp://{config.HOST}:{config.PORT}")
    client.connect()
    print("Connected to OpenModelica.")

    try:
        nodes = {}
        collect_nodes(client.nodes.objects, nodes)
        print("Found variables:", sorted(nodes))

        motor.connect(nodes)
        time_node = nodes.get("time")

        plot = LivePlot()
        start_simulation(nodes)
        start = time.perf_counter()

        while True:
            try:
                if time_node is not None:
                    t = time_node.read_value()
                else:
                    t = time.perf_counter() - start
                inputs, outputs = motor.step(t)
            except Exception:
                print("Connection closed – simulation finished.")
                break

            print(f"t={t:6.2f} s  I={inputs['Current']:5.2f} A  "
                  f"U={inputs['Voltage']:5.1f} V  "
                  f"P={outputs['Electrical_Power']:7.2f} W")
            plot.update(motor.history)
            time.sleep(config.DT)

    finally:
        try:
            client.disconnect()
        except Exception:
            pass
        save_csv(config.CSV_FILE, motor.history)
        print("CSV saved to:", config.CSV_FILE)

    plot.keep_open()


if __name__ == "__main__":
    main()