import csv
import matplotlib.pyplot as plt


class LivePlot:
    def __init__(self):
        plt.ion()
        self.fig, (self.ax1, self.ax2) = plt.subplots(2, 1, sharex=True)
        self.line_u, = self.ax1.plot([], [], label="Grid voltage [V]")
        self.line_pe, = self.ax2.plot([], [], "r", label="Electrical power [W]")
        self.line_pm, = self.ax2.plot([], [], "g", label="Mechanical power [W]")
        self.ax1.legend(); self.ax2.legend()
        self.ax2.set_xlabel("Simulation time [s]")
        self.ax1.grid(); self.ax2.grid()

    def update(self, history):
        t = history["time"]
        self.line_u.set_data(t, history["Grid_Supply_In"])
        self.line_pe.set_data(t, history["Electrical_Power_Out"])
        self.line_pm.set_data(t, history["Mechanical_Power_Out"])
        for ax in (self.ax1, self.ax2):
            ax.relim(); ax.autoscale_view()
        plt.pause(0.001)

    def keep_open(self):
        plt.ioff()
        plt.show()


def save_csv(path, history):
    columns = list(history)
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(columns)
        writer.writerows(zip(*(history[c] for c in columns)))