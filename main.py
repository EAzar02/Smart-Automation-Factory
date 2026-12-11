import time
import math
import csv
import os
from fmpy import read_model_description, extract
from fmpy.fmi2 import FMU2Slave
import matplotlib.pyplot as plt

# --- FMU laden ---
ordner = os.path.dirname(os.path.abspath(__file__))
fmu_file = os.path.join(ordner, "Rotational_Direct_Drive_Motor.fmu")
csv_file = os.path.join(ordner, "ergebnis.csv")

md = read_model_description(fmu_file)
vr = {v.name: v.valueReference for v in md.modelVariables}

for v in md.modelVariables:
    print(f"{v.name:20s} causality={v.causality}")

fmu = FMU2Slave(guid=md.guid,
                unzipDirectory=extract(fmu_file),
                modelIdentifier=md.coSimulation.modelIdentifier,
                instanceName="motor")
fmu.instantiate()
fmu.setupExperiment(startTime=0.0)
fmu.enterInitializationMode()
fmu.exitInitializationMode()

def live_werte(t):
    """Hier deine echten Live-Werte einsetzen (Sensor, GUI, Netzwerk ...)."""
    current = 2.0 + 0.5 * math.sin(t)   # A
    voltage = 24.0                       # V
    return current, voltage

# --- Plot vorbereiten ---
zeiten, ströme, spannungen, leistungen = [], [], [], []

plt.ion()
fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True)
linie_i, = ax1.plot([], [], label="Strom [A]")
linie_u, = ax1.plot([], [], label="Spannung [V]")
linie_p, = ax2.plot([], [], "r", label="Leistung [W]")
ax1.legend(); ax2.legend()
ax2.set_xlabel("Zeit [s]")
ax1.grid(); ax2.grid()

# --- EINE Simulationsschleife ---
t, dt, t_end = 0.0, 1.0, 30.0
start = time.perf_counter()

try:
    while t < t_end:
        current, voltage = live_werte(t)
        fmu.setReal([vr["Current"], vr["Voltage"]], [current, voltage])
        fmu.doStep(currentCommunicationPoint=t, communicationStepSize=dt)
        power = fmu.getReal([vr["Electrical_Power"]])[0]
        print(f"t={t:5.2f} s  I={current:5.2f} A  U={voltage:5.1f} V  P={power:7.2f} W")

        zeiten.append(t); ströme.append(current)
        spannungen.append(voltage); leistungen.append(power)
        linie_i.set_data(zeiten, ströme)
        linie_u.set_data(zeiten, spannungen)
        linie_p.set_data(zeiten, leistungen)
        for ax in (ax1, ax2):
            ax.relim(); ax.autoscale_view()
        plt.pause(0.001)

        t += dt
        rest = (start + t) - time.perf_counter()
        if rest > 0:
            time.sleep(rest)

finally:
    # Wird immer ausgeführt – auch bei Strg+C oder Fehler
    fmu.terminate()
    fmu.freeInstance()

    with open(csv_file, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time", "Current", "Voltage", "Electrical_Power"])
        w.writerows(zip(zeiten, ströme, spannungen, leistungen))
    print("CSV gespeichert unter:", csv_file)

# --- Plot offen lassen, bis das Fenster geschlossen wird ---
plt.ioff()
plt.show()