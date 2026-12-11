package Conveyor_Belt
  package User_Information
    annotation(
      Documentation(info = "<html>
  <p>
  This Open Modelica Library contains all mechanical and electrical components built inside a classic industrial conveyor belt.
  </p>
  
  </html>"),
      Icon(graphics = {Ellipse(pattern = LinePattern.None, fillPattern = FillPattern.Solid, extent = {{-100, -100}, {100, 100}}), Polygon(origin = {-4.167, -15}, fillColor = {255, 255, 255}, pattern = LinePattern.None, fillPattern = FillPattern.Solid, points = {{-15.833, 20}, {-15.833, 30}, {14.167, 40}, {24.167, 20}, {4.167, -30}, {14.167, -30}, {24.167, -30}, {24.167, -40}, {-5.833, -50}, {-15.833, -30}, {4.167, 20}, {-5.833, 20}, {-15.833, 20}}, smooth = Smooth.Bezier), Ellipse(origin = {7.5, 56.5}, fillColor = {255, 255, 255}, pattern = LinePattern.None, fillPattern = FillPattern.Solid, extent = {{-12.5, -12.5}, {12.5, 12.5}})}),
      Diagram(graphics));
  end User_Information;

  class Motors
    // This class includes all motors used for the conveyor belt.

    model Rotational_Direct_Drive_Motor
      //Inputs
      input Real Current(unit = "A");
      input Real Voltage(unit = "V");
      //Outputs
      output Real Mechanical_Power(unit = "W");
      output Real Electrical_Power(unit = "W");
      output Real Motor_speed(unit = "r/min");
      //Model parameters of the rotational motor
      parameter Real Power_factor_phi = 0.85;
      //Power Factor phi of a large asynchronous motor
      parameter Real Energy_conversion_efficiency = 0.88;
      //Almost Ideal motor
      parameter Real slip = 0.02;
      parameter Real pole_number = 2;
      parameter Real f_nominal(unit = "1/s") = 50;
      //input Real Torque(unit= "Nm")=0;
      //parameter Real Angular_velocity(unit= "Rad/s")=0;
      //parameter Real Acceleration_Torque(unit= "Rad/s^2")=0;
      //parameter Real Linear_Force(unit= "N")=0;
      //parameter Real Mass(unit= "kg");
    equation
      Electrical_Power = sqrt(3)*Current*Voltage*Power_factor_phi;
      Mechanical_Power = Energy_conversion_efficiency*Electrical_Power;
      Motor_speed = (60*f_nominal/pole_number)*(1 - slip);
      
    end Rotational_Direct_Drive_Motor;
    annotation(
      Diagram(graphics),
      Icon(graphics = {Rectangle(lineColor = {147, 220, 220}, fillColor = {248, 248, 248}, fillPattern = FillPattern.HorizontalCylinder, extent = {{-100, -100}, {100, 100}}, radius = 25), Rectangle(lineColor = {128, 128, 128}, extent = {{-100, -100}, {100, 100}}, radius = 25), Line(origin = {-2, 46}, points = {{-83, -66}, {-63, -66}}), Line(origin = {29, 48}, points = {{36, -68}, {56, -68}}), Line(origin = {-2, 49}, points = {{-83, -29}, {-63, -29}}), Line(origin = {29, 52}, points = {{36, -32}, {56, -32}}), Line(origin = {-2, 49}, points = {{-73, -9}, {-73, -29}}), Line(origin = {29, 52}, points = {{46, -12}, {46, -32}}), Line(origin = {0, -47.5}, points = {{-75, 27.5}, {-75, -27.5}, {75, -27.5}, {75, 27.5}}), Rectangle(origin = {13.51, 76.98}, lineColor = {99, 99, 99}, fillColor = {255, 255, 255}, fillPattern = FillPattern.HorizontalCylinder, extent = {{-63.51, -126.98}, {36.49, -26.98}}, radius = 10), Rectangle(origin = {13.5135, 76.9841}, lineColor = {64, 64, 64}, extent = {{-63.5135, -126.984}, {36.4865, -26.9841}}, radius = 10), Rectangle(origin = {-3, 73.0769}, lineColor = {64, 64, 64}, fillColor = {192, 192, 192}, fillPattern = FillPattern.HorizontalCylinder, extent = {{-87, -83.0769}, {-47, -63.0769}}), Rectangle(origin = {22.3077, 70}, lineColor = {64, 64, 64}, fillColor = {192, 192, 192}, fillPattern = FillPattern.HorizontalCylinder, extent = {{27.6923, -80}, {67.6923, -60}})}));
  end Motors;

  class Belt
  end Belt;

  class Sensors
  end Sensors;

  class Electrical_Components
      model Power_Supply
      //This is for the conversion of power for the motor from the grid
    equation

    end Power_Supply;

    model Frequency_Converter
    equation

    end Frequency_Converter;
  end Electrical_Components;

  class Electrical_Connectors
  end Electrical_Connectors;

  class Mechanical_Connectors
  end Mechanical_Connectors;
end Conveyor_Belt;
