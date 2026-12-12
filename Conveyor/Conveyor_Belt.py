import math
from asyncua import ua
from distro import name


class Conveyor_Belt:
    """Python counterpart of Conveyor_Belt (OpenModelica model)."""

    INPUTS = ("Grid_Supply_In", "Belt_Speed_In")
    OUTPUTS = ("Electrical_Power_Motor", "Mechanical_Power_Motor", "Speed_max_Motor","Current_Speed_Motor")

    def __init__(self, prefix=""):
        self.prefix = prefix
        self._nodes = {}
        self.belt_speed_setpoint = 0.5     # m/s, wird vom Slider gesetzt
        self.history = {"time": [], **{n: [] for n in self.INPUTS + self.OUTPUTS}}

    def connect(self, all_nodes):
        """Maps the OPC UA nodes of the server to the model variables."""
        for name in self.INPUTS + self.OUTPUTS:
            full_name = self.prefix + name
            if full_name not in all_nodes:
                raise KeyError(f"'{full_name}' not found on the server.")
            self._nodes[name] = all_nodes[full_name]

    # ---------- GUI-Schnittstelle ----------
    def set_belt_speed(self, v):
        self.belt_speed_setpoint = float(v)

    def read_speed_max(self):
        return float(self._nodes["Speed_max_Motor"].read_value())

    # ---------- Zyklus ----------
    def setpoints(self, t):
        v_max = self.read_speed_max()
        v = min(max(self.belt_speed_setpoint, 0.0), v_max)   # Begrenzung
        return {
            "Grid_Supply_In": 400.0,   # V
            "Belt_Speed_In": v,        # m/s
        }

    def write_inputs(self, values):
        for name, value in values.items():
            self._nodes[name].write_value(
                ua.Variant(float(value), ua.VariantType.Double))

    def read_outputs(self):
        return {n: self._nodes[n].read_value() for n in self.OUTPUTS}

    def step(self, t):
        """One cycle: write setpoints, read results, store history."""
        inputs = self.setpoints(t)
        self.write_inputs(inputs)
        outputs = self.read_outputs()

        self.history["time"].append(t)
        for name, value in {**inputs, **outputs}.items():
            self.history[name].append(value)
        return inputs, outputs