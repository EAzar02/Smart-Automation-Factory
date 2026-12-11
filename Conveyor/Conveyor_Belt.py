import math
from asyncua import ua
from distro import name


class Conveyor_Belt:
    """Python counterpart of Conveyor_Belt.Motors.Rotational_Direct_Drive_Motor."""

    INPUTS = ("Grid_Supply_In",)
    OUTPUTS = ("Electrical_Power_Out","Mechanical_Power_Out",)

    def __init__(self, prefix=""):
        # prefix: needed if the motor later becomes part of a larger model
        # (e.g. "motor1."). The exact name is shown in "Found variables".
        self.prefix = prefix
        self._nodes = {}
        self.history = {"time": [], **{n: [] for n in self.INPUTS + self.OUTPUTS}}

    def connect(self, all_nodes):
        """Maps the OPC UA nodes of the server to the motor variables."""
        for name in self.INPUTS + self.OUTPUTS:
            full_name = self.prefix + name
            if full_name not in all_nodes:
                raise KeyError(f"'{full_name}' not found on the server.")
            self._nodes[name] = all_nodes[full_name]
            if name == "Grid_Supply_In":
                print("Grid_Supply_In AccessLevel:",
                    self._nodes[name].get_access_level())

                print("Grid_Supply_In UserAccessLevel:",
                    self._nodes[name].get_user_access_level())

    def setpoints(self, t):
        """Insert your real live values here (sensor, GUI, network ...)."""
        return {
            "Grid_Supply_In": 400,                       # V
        }

    def write_inputs(self, values):
        for name, value in values.items():
            variant = ua.Variant(
                float(value),
                ua.VariantType.Double
            )

            self._nodes[name].write_value(variant)

    def read_outputs(self):
        return {name: self._nodes[name].read_value() for name in self.OUTPUTS}

    def step(self, t):
        """One cycle: write setpoints, read results, store history."""
        inputs = self.setpoints(t)
        self.write_inputs(inputs)
        outputs = self.read_outputs()

        self.history["time"].append(t)
        for name, value in {**inputs, **outputs}.items():
            self.history[name].append(value)
        return inputs, outputs