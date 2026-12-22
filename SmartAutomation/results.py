import csv
import matplotlib.pyplot as plt
from matplotlib.widgets import Button

from SmartAutomation.Conveyor_Belt import Conveyor_Belt


class LivePlot:
    STATUS_COLORS = {0: "gray", 1: "green", 2: "royalblue", 3: "red"}
    STATUS_LABELS = Conveyor_Belt.STATUS_TEXT

    def __init__(self):
        plt.ion()
        self.fig, axes = plt.subplots(5, 1, sharex=True, figsize=(10, 9))
        self.ax1, self.ax2, self.ax3, self.ax4, self.ax5 = axes
        self.fig.subplots_adjust(top=0.9, bottom=0.14, left=0.2, hspace=0.35)

        self.line_u, = self.ax1.plot([], [], label="Grid voltage [V]")
        self.line_pe, = self.ax2.plot([], [], "r", label="Electrical power of motor [W]")
        self.line_pm, = self.ax2.plot([], [], "g", label="Mechanical power of motor [W]")
        self.line_v, = self.ax3.plot([], [], "b", label="Current speed of motor [m/s]")
        self.line_w, = self.ax4.step([], [], "m", where="post", label="Weight")
        self.line_s, = self.ax5.step([], [], "k", where="post", label="Sensor status")

        self.ax5.set_ylim(-0.5, 3.5)
        self.ax5.set_yticks(list(self.STATUS_LABELS))
        self.ax5.set_yticklabels(list(self.STATUS_LABELS.values()), fontsize=8)
        self.ax5.set_xlabel("Simulation time [s]")

        for ax in axes:
            ax.legend(loc="upper left")
            ax.grid()

        # large status display at the top center
        self.status_text = self.fig.text(
            0.5, 0.95, "Status: -", ha="center", va="center",
            fontsize=16, fontweight="bold",
            bbox=dict(boxstyle="round", facecolor="lightgray", edgecolor="gray"))

        # product counter at the top right
        self.counter_text = self.fig.text(
            0.98, 0.95, "Total products: 0", ha="right", va="center",
            fontsize=14, fontweight="bold",
            bbox=dict(boxstyle="round", facecolor="lightyellow", edgecolor="goldenrod"))

        self.button = None
        self._last_weight = 0.0

    def add_weight_button(self, callback):
        """callback() must return (accepted, weight)."""
        ax = self.fig.add_axes([0.35, 0.03, 0.3, 0.06])
        self.button = Button(ax, "Produkt auflegen")   # keep a reference!

        def on_click(event):
            accepted, weight = callback()
            if accepted:
                self._last_weight = weight
                print(f"Produkt aufgelegt, Gewicht = {weight:.2f}")
            else:
                print("Band belegt - Produkt wird nicht aufgelegt.")

        self.button.on_clicked(on_click)

    def show_status(self, code, text, busy=False):
        """busy: a product was placed and has not left the belt yet, even if the
        sensor currently reports status 0."""
        color = self.STATUS_COLORS.get(code, "orange")
        self.status_text.set_text(f"Status: {text}")
        self.status_text.get_bbox_patch().set_facecolor(color)
        self.status_text.set_color("white")

        # enable / disable the button visually depending on the status
        if self.button is not None:
            free = (code == 0) and not busy
            if free:
                label = f"Produkt auflegen (zuletzt {self._last_weight:.2f})"
            elif code == 0:
                label = "Band belegt (Produkt unterwegs)"
            else:
                label = f"Band belegt (Status {code})"
            self.button.label.set_text(label)
            face = "lightgreen" if free else "lightgray"
            self.button.color = face
            self.button.hovercolor = face
            self.button.ax.set_facecolor(face)

    def show_counter(self, amount):
        self.counter_text.set_text(f"Total products: {amount}")

    def update(self, history):
        t = history["time"]
        self.line_u.set_data(t, history["Grid_Supply_In"])
        self.line_pe.set_data(t, history["Electrical_Power_Motor"])
        self.line_pm.set_data(t, history["Mechanical_Power_Motor"])
        self.line_v.set_data(t, history["Current_Speed_Motor"])
        self.line_w.set_data(t, history["Weight_In"])
        self.line_s.set_data(t, history["Sensor_Status_Out"])
        for ax in (self.ax1, self.ax2, self.ax3, self.ax4):
            ax.relim(); ax.autoscale_view()
        self.ax5.relim(); self.ax5.autoscale_view(scaley=False)   # y stays fixed
        plt.pause(0.001)

    def pause(self, seconds):
        plt.pause(seconds)        # keeps the window (button) responsive

    def keep_open(self):
        plt.ioff()
        plt.show()


def save_csv(path, history):
    columns = list(history)
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(columns)
        writer.writerows(zip(*(history[c] for c in columns)))