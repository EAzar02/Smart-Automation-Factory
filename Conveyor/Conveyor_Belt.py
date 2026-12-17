import random
from asyncua import ua


class Conveyor_Belt:
    """Python counterpart of Conveyor_Belt (OpenModelica model)."""

    INPUTS = (
        "Grid_Supply_In",
        "Weight_In",
        "New_Product_Trigger",
    )

    OUTPUTS = (
        "Electrical_Power_Motor",
        "Mechanical_Power_Motor",
        "Current_Speed_Motor",
        "Sensor_Status_Out",
        "Total_Product_Amount",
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

        # State for "forget the old weight"
        self._awaiting_arrival = False   # product requested, sensor has not reported it yet
        self._product_on_belt = False    # sensor has reported a product (status != 0)

        self.history = {
            "time": [],
            **{n: [] for n in self.INPUTS + self.OUTPUTS},
        }

    # ---------- OPC UA connection ----------

    def connect(self, all_nodes):
        """Maps OPC UA nodes to model variables."""
        for name in self.INPUTS + self.OUTPUTS:
            full_name = self.prefix + name
            if full_name not in all_nodes:
                raise KeyError(f"'{full_name}' not found on the server.")
            self._nodes[name] = all_nodes[full_name]

    # ---------- Status / counter ----------

    @classmethod
    def status_code(cls, value):
        """Convert sensor value into an integer status code."""
        return int(round(float(value)))

    @classmethod
    def status_text(cls, value):
        code = cls.status_code(value)
        return cls.STATUS_TEXT.get(code, f"Unknown status ({code})")

    @staticmethod
    def total_amount(value):
        """Convert Total_Product_Amount (int/float) into an integer count."""
        return int(round(float(value)))

    def belt_is_free(self):
        """True if Sensor_Status_Out == 0 (read live from the server)."""
        value = self._nodes["Sensor_Status_Out"].read_value()
        return self.status_code(value) == 0

    # ---------- Product placement ----------

    def place_product(self):
        """
        Place a new product only if Sensor_Status_Out == 0 and no product
        is still on its way to the sensor. The new weight replaces any
        old weight.

        Returns:
            (accepted, weight)
        """
        if self._awaiting_arrival or not self.belt_is_free():
            return False, self.weight_setpoint

        self.weight_setpoint = round(
            random.uniform(self.WEIGHT_MIN, self.WEIGHT_MAX), 2)
        self.new_product_trigger = 1.0
        self._awaiting_arrival = True

        return True, self.weight_setpoint

    def _update_weight_memory(self, outputs):
        """Forget the old weight as soon as the belt is free again."""
        code = self.status_code(outputs["Sensor_Status_Out"])

        if code != 0:
            # Sensor sees a product: it has arrived and is on the belt
            self._awaiting_arrival = False
            self._product_on_belt = True
        elif self._product_on_belt:
            # Status back to 0 after a product was on the belt -> it left
            self.weight_setpoint = 0.0
            self._product_on_belt = False

    # ---------- Simulation cycle ----------

    def setpoints(self, t):
        return {
            "Grid_Supply_In": 400.0,
            "Weight_In": self.weight_setpoint,
            "New_Product_Trigger": self.new_product_trigger,
        }

    def write_inputs(self, values):
        """Write input values to OpenModelica via OPC UA."""
        for name, value in values.items():
            self._nodes[name].write_value(
                ua.Variant(float(value), ua.VariantType.Double))

    def read_outputs(self):
        """Read output values from OpenModelica."""
        return {n: self._nodes[n].read_value() for n in self.OUTPUTS}

    def step(self, t):
        """Execute one simulation cycle."""
        inputs = self.setpoints(t)

        self.write_inputs(inputs)
        outputs = self.read_outputs()

        # Trigger is a one-cycle pulse
        self.new_product_trigger = 0.0

        # Forget the old weight once the belt is empty again
        self._update_weight_memory(outputs)

        # Store simulation history
        self.history["time"].append(t)
        for name, value in {**inputs, **outputs}.items():
            self.history[name].append(value)

        return inputs, outputs