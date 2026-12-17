
import csv
import matplotlib.pyplot as plt

from matplotlib.widgets import Button

from Conveyor.Conveyor_Belt import Conveyor_Belt


class LivePlot:

    STATUS_COLORS = {
        0: "gray",
        1: "green",
        2: "royalblue",
        3: "red"
    }

    STATUS_LABELS = Conveyor_Belt.STATUS_TEXT

    def __init__(self):

        plt.ion()

        self.fig, axes = plt.subplots(
            5,
            1,
            sharex=True,
            figsize=(10, 9)
        )

        self.ax1, self.ax2, self.ax3, self.ax4, self.ax5 = axes

        self.fig.subplots_adjust(
            top=0.9,
            bottom=0.14,
            left=0.2,
            hspace=0.35
        )

        # Grid voltage
        self.line_u, = self.ax1.plot(
            [],
            [],
            label="Grid voltage [V]"
        )

        # Motor power
        self.line_pe, = self.ax2.plot(
            [],
            [],
            "r",
            label="Electrical power of motor [W]"
        )

        self.line_pm, = self.ax2.plot(
            [],
            [],
            "g",
            label="Mechanical power of motor [W]"
        )

        # Motor speed
        self.line_v, = self.ax3.plot(
            [],
            [],
            "b",
            label="Current speed of motor [m/s]"
        )

        # Product weight
        self.line_w, = self.ax4.step(
            [],
            [],
            "m",
            where="post",
            label="Weight [kg]"
        )

        # Sensor status
        self.line_s, = self.ax5.step(
            [],
            [],
            "k",
            where="post",
            label="Sensor status"
        )

        self.ax5.set_ylim(-0.5, 3.5)

        self.ax5.set_yticks(
            list(self.STATUS_LABELS)
        )

        self.ax5.set_yticklabels(
            list(self.STATUS_LABELS.values()),
            fontsize=8
        )

        self.ax5.set_xlabel(
            "Simulation time [s]"
        )

        for ax in axes:
            ax.legend(loc="upper left")
            ax.grid()

        # Large status display
        self.status_text = self.fig.text(
            0.5,
            0.95,
            "Status: -",
            ha="center",
            va="center",
            fontsize=16,
            fontweight="bold",
            bbox=dict(
                boxstyle="round",
                facecolor="lightgray",
                edgecolor="gray"
            )
        )

        self.button = None
        self._last_weight = 0.0

    # ---------- Product button ----------

    def add_weight_button(self, callback):
        """Add button to place a product."""

        ax = self.fig.add_axes(
            [0.35, 0.03, 0.3, 0.06]
        )

        self.button = Button(
            ax,
            "Produkt auflegen"
        )

        def on_click(event):

            accepted, weight = callback()

            if accepted:

                self._last_weight = weight

                print(
                    f"Produkt aufgelegt, Gewicht = {weight:.2f} kg"
                )

            else:

                print(
                    "Band belegt - Produkt wird nicht aufgelegt."
                )

        self.button.on_clicked(on_click)

    # ---------- Status display ----------

    def show_status(self, code, text):

        color = self.STATUS_COLORS.get(
            code,
            "orange"
        )

        self.status_text.set_text(
            f"Status: {text}"
        )

        self.status_text.get_bbox_patch().set_facecolor(
            color
        )

        self.status_text.set_color("white")

        # Button appearance depending on belt status
        if self.button is not None:

            free = (code == 0)

            self.button.label.set_text(
                f"Produkt auflegen (zuletzt {self._last_weight:.2f})"
                if free
                else f"Band belegt (Status {code})"
            )

            face = (
                "lightgreen"
                if free
                else "lightgray"
            )

            self.button.color = face
            self.button.hovercolor = face
            self.button.ax.set_facecolor(face)

    # ---------- Update graphs ----------

    def update(self, history):

        t = history["time"]

        self.line_u.set_data(
            t,
            history["Grid_Supply_In"]
        )

        self.line_pe.set_data(
            t,
            history["Electrical_Power_Motor"]
        )

        self.line_pm.set_data(
            t,
            history["Mechanical_Power_Motor"]
        )

        self.line_v.set_data(
            t,
            history["Current_Speed_Motor"]
        )

        self.line_w.set_data(
            t,
            history["Weight_In"]
        )

        self.line_s.set_data(
            t,
            history["Sensor_Status_Out"]
        )

        for ax in (
            self.ax1,
            self.ax2,
            self.ax3,
            self.ax4
        ):

            ax.relim()
            ax.autoscale_view()

        self.ax5.relim()

        self.ax5.autoscale_view(
            scaley=False
        )

        plt.pause(0.001)

    # ---------- GUI pause ----------

    def pause(self, seconds):
        plt.pause(seconds)

    # ---------- Keep window open ----------

    def keep_open(self):

        plt.ioff()
        plt.show()


# ---------- Save CSV ----------

def save_csv(path, history):

    columns = list(history)

    with open(
        path,
        "w",
        newline=""
    ) as f:

        writer = csv.writer(f)

        writer.writerow(columns)

        writer.writerows(
            zip(*(history[c] for c in columns))
        )
