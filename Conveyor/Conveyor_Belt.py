
import random
from asyncua import ua


class Conveyor_Belt:
    """Python counterpart of Conveyor_Belt (OpenModelica model)."""

    INPUTS = (
        "Grid_Supply_In",
        "Weight_In",
        "New_Product_Trigger"
    )

    OUTPUTS = (
        "Electrical_Power_Motor",
        "Mechanical_Power_Motor",
        "Current_Speed_Motor",
        "Sensor_Status_Out",
        "Total_Product_Amount"
    )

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

        self.weight_setpoint = 0.0
        self.new_product_trigger = 0.0

        self.history = {
            "time": [],
            **{n: [] for n in self.INPUTS + self.OUTPUTS}
        }

    # ---------- OPC UA connection ----------

    def connect(self, all_nodes):
        """Maps OPC UA nodes to model variables."""

        for name in self.INPUTS + self.OUTPUTS:
            full_name = self.prefix + name

            if full_name not in all_nodes:
                raise KeyError(
                    f"'{full_name}' not found on the server."
                )

            self._nodes[name] = all_nodes[full_name]

    # ---------- Status ----------

    @classmethod
    def status_code(cls, value):
        """Convert sensor value into an integer status code."""

        return int(round(float(value)))

    @classmethod
    def status_text(cls, value):
        code = cls.status_code(value)
        return cls.STATUS_TEXT.get(
            code, f"Unknown status ({code})"
        )

    def belt_is_free(self):
        """Check whether the conveyor belt is free."""

        value = self._nodes["Sensor_Status_Out"].read_value()

        return self.status_code(value) == 0

    # ---------- Product placement ----------

    def place_product(self):
        """
        Place a new product only if the belt is free.

        Returns:
            (accepted, weight)
        """

        if not self.belt_is_free():
            return False, self.weight_setpoint

        self.weight_setpoint = round(
            random.uniform(
                self.WEIGHT_MIN,
                self.WEIGHT_MAX
            ),
            2
        )

        self.new_product_trigger = 1.0

        return True, self.weight_setpoint

    # ---------- Simulation cycle ----------

    def setpoints(self, t):
        return {
            "Grid_Supply_In": 400.0,
            "Weight_In": self.weight_setpoint,
            "New_Product_Trigger": self.new_product_trigger
        }

    def write_inputs(self, values):
        """Write input values to OpenModelica via OPC UA."""

        for name, value in values.items():
            self._nodes[name].write_value(
                ua.Variant(
                    float(value),
                    ua.VariantType.Double
                )
            )

    def read_outputs(self):
        """Read output values from OpenModelica."""

        return {
            n: self._nodes[n].read_value()
            for n in self.OUTPUTS
        }

    def step(self, t):
        """Execute one simulation cycle."""

        inputs = self.setpoints(t)

        self.write_inputs(inputs)
        outputs = self.read_outputs()

        # Reset trigger after one cycle
        self.new_product_trigger = 0.0

        # Store simulation history
        self.history["time"].append(t)

        for name, value in {**inputs, **outputs}.items():
            self.history[name].append(value)

        return inputs, outputs
