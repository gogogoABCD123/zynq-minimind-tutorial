# Zynq-7020 (xc7z020clg400-1) clock and LED pin constraints.
# Pins below were verified against the installed xc7z020clg400-1 device data:
#   U7  - IS_GENERAL_PURPOSE=1, IS_CLK_CAPABLE=1
#   V5  - IS_GENERAL_PURPOSE=1
# Replace these with the pins from your own board schematic before programming
# hardware; they are valid for the part but not necessarily wired to your LEDs.
set_property -dict {PACKAGE_PIN U7 IOSTANDARD LVCMOS33} [get_ports clk]
create_clock -period 10.000 -name sys_clk [get_ports clk]

set_property -dict {PACKAGE_PIN V5 IOSTANDARD LVCMOS33} [get_ports led]
