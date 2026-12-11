import csv
import matplotlib.pyplot as plt


class LivePlot:
    def __init__(self):
        plt.ion()
        self.fig, (self.ax1, self.ax2) = plt.subplots(2, 1, sharex=True)
        self.line_i, = self.ax1.plot([], [], label="Current [A]")
        self.line_u, = self.ax1.plot([], [], label="Voltage [V]")
        self.line_p, = self.ax2.plot([], [], "r", label="Power [W]")
        self.ax1.legend(); self.ax2.legend()
        self.ax2.set_xlabel("Simulation time [s]")
        self.ax1.grid(); self.ax2.grid()

    def update(self, history):
        t = history["time"]
        self.line_i.set_data(t, history["Current"])
        self.line_u.set_data(t, history["Voltage"])
        self.line_p.set_data(t, history["Electrical_Power"])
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