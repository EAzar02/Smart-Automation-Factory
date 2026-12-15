import random
from asyncua import ua


class Conveyor_Belt:
    """Python counterpart of Conveyor_Belt (OpenModelica model)."""

    INPUTS = ("Grid_Supply_In", "Weight_In")
    OUTPUTS = ("Electrical_Power_Motor", "Mechanical_Power_Motor",
               "Current_Speed_Motor", "Sensor_Status_Out")

    WEIGHT_MIN = 0.0
    WEIGHT_MAX = 6.0

    STATUS_TEXT = {
        0: "No Product on Belt",
        1: "Product A on Belt",
        2: "Product B on Belt",
        3: "Defect Product on Belt",
    }

    def __init__(self, prefix=""):
        self.prefix = prefix
        self._nodes = {}
        self.weight_setpoint = 0.0         # wird vom Button gesetzt
        self.history = {"time": [], **{n: [] for n in self.INPUTS + self.OUTPUTS}}

    def connect(self, all_nodes):
        """Maps the OPC UA nodes of the server to the model variables."""
        for name in self.INPUTS + self.OUTPUTS:
            full_name = self.prefix + name
            if full_name not in all_nodes:
                raise KeyError(f"'{full_name}' not found on the server.")
            self._nodes[name] = all_nodes[full_name]

    # ---------- GUI-Schnittstelle ----------
    def generate_weight(self):
        """Erzeugt ein Zufallsgewicht (0..6, 2 Nachkommastellen) und merkt es sich."""
        self.weight_setpoint = round(
            random.uniform(self.WEIGHT_MIN, self.WEIGHT_MAX), 2)
        return self.weight_setpoint

    @classmethod
    def status_code(cls, value):
        """Wandelt den gelesenen Wert (int/float/bool) in einen Statuscode um."""
        return int(round(float(value)))

    @classmethod
    def status_text(cls, value):
        code = cls.status_code(value)
        return cls.STATUS_TEXT.get(code, f"Unbekannter Status ({code})")

    # ---------- Zyklus ----------
    def setpoints(self, t):
        return {
            "Grid_Supply_In": 400.0,             # V
            "Weight_In": self.weight_setpoint,   # Gewicht vom Button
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