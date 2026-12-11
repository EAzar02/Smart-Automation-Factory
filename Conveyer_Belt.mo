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
    
      Real Motor_speed(unit = "m/s");
      Real Current(unit = "A");
      Real Voltage(unit = "V");
      Real Angular_speed(unit = "rad/s");
      
      //Model parameters of the rotational motor --> Almost Ideal motor
      Real Speed_max(unit= "m/s");
      parameter Real Power_factor_phi = 0.85; //Power Factor phi of a large asynchronous motor
      parameter Real Energy_conversion_efficiency = 0.88;
      Real frequency_set(unit= "Hz");
      parameter Real Electrical_Power_Nominal(unit "W")= 1500;
      parameter Real slip = 0.02;
      parameter Real pole_number = 2;
      parameter Real motor_radius(unit= "m")= 0.15;
      parameter Real gear_train = 20;
      //Outputs
      output Real Mechanical_Power(unit = "W");
      output Real Electrical_Power(unit = "W");
  //Connectors
      Mechanical_Connectors.SpeedInput speedInput annotation(
        Placement(transformation(origin = {0, 48}, extent = {{-10, -10}, {10, 10}}), iconTransformation(origin = {0, 98}, extent = {{-10, -10}, {10, 10}})));
    Electrical_Connectors.FrequencyOutput frequencyOutput annotation(
        Placement(transformation(origin = {-22, -8}, extent = {{-10, -10}, {10, 10}}), iconTransformation(origin = {-60, -100}, extent = {{-10, -10}, {10, 10}})));
    Electrical_Connectors.VoltageInput voltageInput annotation(
        Placement(transformation(origin = {54, -20}, extent = {{-10, -10}, {10, 10}}), iconTransformation(origin = {60, -100}, extent = {{-10, -10}, {10, 10}})));
      equation
      Speed_max = 50 * 2 * Modelica.Constants.pi * motor_radius * ((1 - slip)/ (gear_train * pole_number));
      Motor_speed = if speedInput.Speed > Speed_max then Speed_max else speedInput.Speed; 
      frequency_set = (Motor_speed * 60 * gear_train * pole_number)/(2 * Modelica.Constants.pi * motor_radius * 60 * (1-slip));
      frequencyOutput.frequency = frequency_set;  
      Voltage = voltageInput.Voltage;
      Current = if Voltage == 0 then 0 else Electrical_Power_Nominal/(sqrt(3)*Voltage*Power_factor_phi*Energy_conversion_efficiency);
      Electrical_Power = sqrt(3)*Current*Voltage*Power_factor_phi;
      Mechanical_Power = Energy_conversion_efficiency*Electrical_Power;
      Angular_speed = (Motor_speed/motor_radius)*gear_train;
      
    end Rotational_Direct_Drive_Motor;
    annotation(
      Diagram(graphics),
      Icon(graphics = {Rectangle(lineColor = {147, 220, 220}, fillColor = {248, 248, 248}, fillPattern = FillPattern.HorizontalCylinder, extent = {{-100, -100}, {100, 100}}, radius = 25), Rectangle(lineColor = {128, 128, 128}, extent = {{-100, -100}, {100, 100}}, radius = 25), Line(origin = {-2, 46}, points = {{-83, -66}, {-63, -66}}), Line(origin = {29, 48}, points = {{36, -68}, {56, -68}}), Line(origin = {-2, 49}, points = {{-83, -29}, {-63, -29}}), Line(origin = {29, 52}, points = {{36, -32}, {56, -32}}), Line(origin = {-2, 49}, points = {{-73, -9}, {-73, -29}}), Line(origin = {29, 52}, points = {{46, -12}, {46, -32}}), Line(origin = {0, -47.5}, points = {{-75, 27.5}, {-75, -27.5}, {75, -27.5}, {75, 27.5}}), Rectangle(origin = {13.51, 76.98}, lineColor = {99, 99, 99}, fillColor = {255, 255, 255}, fillPattern = FillPattern.HorizontalCylinder, extent = {{-63.51, -126.98}, {36.49, -26.98}}, radius = 10), Rectangle(origin = {13.5135, 76.9841}, lineColor = {64, 64, 64}, extent = {{-63.5135, -126.984}, {36.4865, -26.9841}}, radius = 10), Rectangle(origin = {-3, 73.0769}, lineColor = {64, 64, 64}, fillColor = {192, 192, 192}, fillPattern = FillPattern.HorizontalCylinder, extent = {{-87, -83.0769}, {-47, -63.0769}}), Rectangle(origin = {22.3077, 70}, lineColor = {64, 64, 64}, fillColor = {192, 192, 192}, fillPattern = FillPattern.HorizontalCylinder, extent = {{27.6923, -80}, {67.6923, -60}})}));
  end Motors;

  class Belt
  model Conveyor_Belt
  //Simulating the conveyor belt
  parameter Real Belt_speed(unit= "m/s") = 1.5;
  //Conenctors
  Mechanical_Connectors.SpeedOutput speedOutput annotation(
        Placement(transformation(origin = {8, 2}, extent = {{-10, -10}, {10, 10}}), iconTransformation(origin = {-2, -100}, extent = {{-10, -10}, {10, 10}})));
  equation
  
  speedOutput.Speed = Belt_speed;
  
  end Conveyor_Belt;
  end Belt;

  class Sensors
  end Sensors;

  class Electrical_Components
      model Power_Supply
      //This is for the conversion of power for the motor from the grid
      
      //inputs
      input Real Grid_Voltage(unit= "V");
      
      //Parameters
      parameter Real Loss= 0.99;
  //Connectors
      Electrical_Connectors.VoltageOutput voltageOutput annotation(
        Placement(transformation(origin = {0, 4}, extent = {{-10, -10}, {10, 10}}), iconTransformation(origin = {0, 98}, extent = {{-10, -10}, {10, 10}})));
    equation
      voltageOutput.Voltage = Grid_Voltage * Loss;

    end Power_Supply;

    model Frequency_Converter
    //Frequency Converter for the motor
    
    //Parameters
    parameter Real f_Nominal(unit= "Hz")= 50; 
    Real Voltage_In(unit= "V");
    Real Voltage_Out(unit= "V");
    Real f_In(unit= "Hz");
  //Connectors
    Electrical_Connectors.VoltageInput voltageInput annotation(
        Placement(transformation(origin = {26, 56}, extent = {{-10, -10}, {10, 10}}), iconTransformation(origin = {0, -98}, extent = {{-10, -10}, {10, 10}})));
  Electrical_Connectors.FrequencyInput frequencyInput annotation(
        Placement(transformation(origin = {-8, 0}, extent = {{-10, -10}, {10, 10}}), iconTransformation(origin = {-58, 98}, extent = {{-10, -10}, {10, 10}})));
  Electrical_Connectors.VoltageOutput voltageOutput annotation(
        Placement(transformation(origin = {44, -42}, extent = {{-10, -10}, {10, 10}}), iconTransformation(origin = {60, 100}, extent = {{-10, -10}, {10, 10}})));
    
    equation
    Voltage_In = voltageInput.Voltage;
    f_In = frequencyInput.frequency;
    Voltage_Out = Voltage_In * (f_In/f_Nominal);
    voltageOutput.Voltage = min(Voltage_In, Voltage_Out);
    
    end Frequency_Converter;
  end Electrical_Components;

  class Electrical_Connectors
   
connector VoltageInput
      Modelica.Units.SI.Voltage Voltage;
      annotation(
        Icon(graphics = {Ellipse(lineColor = {255, 0, 0}, fillColor = {255, 126, 14}, fillPattern = FillPattern.Sphere, lineThickness = 5, extent = {{-95, 95}, {95, -95}})}));
    end VoltageInput;

    connector VoltageOutput
    
    Modelica.Units.SI.Voltage Voltage;
    annotation(
        Icon(graphics = {Ellipse(lineColor = {255, 0, 0}, fillColor = {255, 126, 14}, fillPattern = FillPattern.Sphere, lineThickness = 5, extent = {{-95, 95}, {95, -95}})}));
    end VoltageOutput;

    connector FrequencyInput
  Modelica.Units.SI.Frequency frequency;
    annotation(
        Icon(graphics = {Ellipse(lineColor = {255, 0, 0}, fillColor = {255, 126, 14}, fillPattern = FillPattern.Sphere, lineThickness = 5, extent = {{-95, 95}, {95, -95}})}));
    end FrequencyInput;

    connector FrequencyOutput
    Modelica.Units.SI.Frequency frequency;
    annotation(
        Icon(graphics = {Ellipse(lineColor = {255, 0, 0}, fillColor = {255, 126, 14}, fillPattern = FillPattern.Sphere, lineThickness = 5, extent = {{-95, 95}, {95, -95}})}));
    
    end FrequencyOutput;
  end Electrical_Connectors;

  class Mechanical_Connectors
     
connector SpeedInput
      input Modelica.Units.SI.Velocity Speed;
      annotation(
        Icon(graphics = {Ellipse(lineColor = {0, 170, 0}, fillColor = {94, 170, 23}, fillPattern = FillPattern.Sphere, lineThickness = 5, extent = {{-95, 95}, {95, -95}})}));
    end SpeedInput;

    connector SpeedOutput
       input Modelica.Units.SI.Velocity Speed;
          annotation(
            Icon(graphics = {Ellipse(lineColor = {0, 170, 0}, fillColor = {94, 170, 23}, fillPattern = FillPattern.Sphere, lineThickness = 5, extent = {{-95, 95}, {95, -95}})}));
    end SpeedOutput;
  end Mechanical_Connectors;

  model Conveyor_Belt
  Electrical_Components.Power_Supply power_Supply annotation(
      Placement(transformation(origin = {0, -86}, extent = {{-10, -10}, {10, 10}})));
  Electrical_Components.Frequency_Converter frequency_Converter annotation(
      Placement(transformation(origin = {0, -38}, extent = {{-10, -10}, {10, 10}})));
  Motors.Rotational_Direct_Drive_Motor rotational_Direct_Drive_Motor annotation(
      Placement(transformation(origin = {0, 16}, extent = {{-10, -10}, {10, 10}})));
  Belt.Conveyor_Belt conveyor_Belt annotation(
      Placement(transformation(origin = {0, 66}, extent = {{-10, -10}, {10, 10}})));
  
  input Real Grid_Supply_In(unit= "V");
  output Real Electrical_Power_Out(unit= "W");
  output Real Mechanical_Power_Out(unit= "W");
  equation
  connect(power_Supply.voltageOutput, frequency_Converter.voltageInput) annotation(
      Line(points = {{0, -76}, {0, -48}}, color = {255, 0, 0}));
  connect(frequency_Converter.frequencyInput, rotational_Direct_Drive_Motor.frequencyOutput) annotation(
      Line(points = {{-6, -28}, {-6, 6}}, color = {255, 0, 0}));
  connect(frequency_Converter.voltageOutput, rotational_Direct_Drive_Motor.voltageInput) annotation(
      Line(points = {{6, -28}, {6, 6}}, color = {255, 0, 0}));
  connect(rotational_Direct_Drive_Motor.speedInput, conveyor_Belt.speedOutput) annotation(
      Line(points = {{0, 26}, {0, 56}}, color = {0, 170, 0}));
  
  //For OPCUA
  
  power_Supply.Grid_Voltage = Grid_Supply_In;
  rotational_Direct_Drive_Motor.Electrical_Power = Electrical_Power_Out;
  rotational_Direct_Drive_Motor.Mechanical_Power = Mechanical_Power_Out;
  
  end Conveyor_Belt;


end Conveyor_Belt;
