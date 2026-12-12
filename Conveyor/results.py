import csv
import matplotlib.pyplot as plt
from matplotlib.widgets import Slider

class LivePlot:
    V_MIN = 0.1   # nicht 0, sonst Division durch 0 im Motormodell

    def __init__(self):
        plt.ion()
        self.fig, (self.ax1, self.ax2, self.ax3) = plt.subplots(3, 1, sharex=True)
        self.fig.subplots_adjust(bottom=0.2)
        self.line_u, = self.ax1.plot([], [], label="Grid voltage [V]")
        self.line_pe, = self.ax2.plot([], [], "r", label="Electrical power of motor [W]")
        self.line_pm, = self.ax2.plot([], [], "g", label="Mechanical power of motor [W]")
        self.line_v, = self.ax3.plot([], [], "b", label="Current speed of motor [m/s]")
        self.ax1.legend(); self.ax2.legend()
        self.ax2.set_xlabel("Simulation time [s]")
        self.ax3.set_xlabel("Simulation time [s]")
        self.ax1.grid(); self.ax2.grid(); self.ax3.grid()
        self.slider = None

    def add_speed_slider(self, v_max, callback, v_init=0.5):
        ax = self.fig.add_axes([0.15, 0.05, 0.7, 0.04])
        self.slider = Slider(ax, "Belt speed [m/s]", self.V_MIN, v_max,
                             valinit=min(v_init, v_max))
        self.slider.on_changed(callback)

    def set_speed_limit(self, v_max):
        """Passt die Slider-Obergrenze an Speed_max_Motor an."""
        if self.slider is not None and abs(self.slider.valmax - v_max) > 1e-9:
            self.slider.valmax = v_max
            self.slider.ax.set_xlim(self.slider.valmin, v_max)

    def update(self, history):
        t = history["time"]
        self.line_u.set_data(t, history["Grid_Supply_In"])
        self.line_pe.set_data(t, history["Electrical_Power_Motor"])
        self.line_pm.set_data(t, history["Mechanical_Power_Motor"])
        self.line_v.set_data(t, history["Current_Speed_Motor"])
        for ax in (self.ax1, self.ax2, self.ax3):
            ax.relim(); ax.autoscale_view()
        plt.pause(0.001)

    def pause(self, seconds):
        plt.pause(seconds)        # hält das Fenster (Slider) bedienbar

    def keep_open(self):
        plt.ioff()
        plt.show()


def save_csv(path, history):
    columns = list(history)
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(columns)
        writer.writerows(zip(*(history[c] for c in columns)))