import random
import time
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

    # How long Blender may take to show a placed product before we fall back
    # to the sensor-based logic (s)
    EXTERNAL_GRACE = 3.0

    STATUS_TEXT = {
        0: "No Product on Belt",
        1: "Product A on Belt",
        2: "Product B on Belt",
        3: "Defect Product on Belt",
    }

    def __init__(self, prefix=""):
        self.prefix = prefix
        self._nodes = {}

        self.weight_setpoint = 0.0       # value written to Weight_In
        self.product_weight = 0.0        # weight of the current product (the 'real' weight)
        self.new_product_trigger = 0.0

        # State for "forget the old weight"
        self._awaiting_arrival = False   # product requested, sensor has not reported it yet
        self._product_on_belt = False    # sensor has reported a product (status != 0)

        # State for tracking by Blender
        self._ext_active = False         # Blender is responsible for 'product left'
        self._ext_seen = False           # Blender has shown the product at least once
        self._ext_deadline = 0.0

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

    def is_busy(self):
        """True while a placed product has not left the belt yet (placement is refused)."""
        return self._ext_active or self._awaiting_arrival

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
        if self._ext_active or self._awaiting_arrival or not self.belt_is_free():
            return False, self.weight_setpoint

        self.product_weight = round(
            random.uniform(self.WEIGHT_MIN, self.WEIGHT_MAX), 2)
        self.weight_setpoint = self.product_weight
        self.new_product_trigger = 1.0
        self._awaiting_arrival = True
        self._ext_active = True
        self._ext_seen = False
        self._ext_deadline = time.monotonic() + self.EXTERNAL_GRACE

        return True, self.weight_setpoint

    def _update_weight_memory(self, outputs):
        """Forget the old weight as soon as the belt is free again."""
        code = self.status_code(outputs["Sensor_Status_Out"])

        if code != 0:
            # Sensor sees a product: it has arrived and is on the belt
            self._awaiting_arrival = False
            self._product_on_belt = True
        elif self._product_on_belt and not self._ext_active:
            # Status back to 0 after a product was on the belt -> it left
            # (only used when Blender is not tracking the product)
            self.weight_setpoint = 0.0
            self.product_weight = 0.0
            self._product_on_belt = False

    # ---------- Tracking by Blender ----------

    def update_from_blender(self, report):
        """
        report = (on_belt, tracked) from Blender, or None if Blender is not
        connected / not reporting.
            on_belt: products lying on the belt surface right now
            tracked: products that still exist in Blender (on the belt or lifted off)

        Works like a weight sensor: Weight_In is the product's weight while it lies
        on the belt and 0 while it is lifted off (robot arm, ...). When the product is
        gone for good (deleted / reached the end), the weight is cleared and the belt
        is free again. If Blender never shows the product (or goes away), the
        sensor-based logic takes over again.
        """
        if not self._ext_active:
            return
        if report is None:
            self._ext_active = False
            self.weight_setpoint = self.product_weight   # sensor logic decides from here
            return
        on_belt, tracked = report
        if tracked > 0:
            self._ext_seen = True
            self.weight_setpoint = self.product_weight if on_belt > 0 else 0.0
        elif self._ext_seen:
            self._finish_product()
        elif time.monotonic() > self._ext_deadline:
            self._ext_active = False

    def _finish_product(self):
        self.weight_setpoint = 0.0
        self.product_weight = 0.0
        self._awaiting_arrival = False
        self._product_on_belt = False
        self._ext_active = False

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
