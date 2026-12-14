create_project -force initps ./initps -part xc7z020clg484-2
create_bd_design hw
set ps [create_bd_cell -type ip -vlnv xilinx.com:ip:processing_system7:5.5 ps]
set_property -dict [list CONFIG.PCW_CRYSTAL_PERIPHERAL_FREQMHZ 33.333333 CONFIG.PCW_USE_M_AXI_GP0 0 CONFIG.PCW_UIPARAM_DDR_PARTNO {MT41K256M16 RE-125} CONFIG.PCW_UIPARAM_DDR_BUS_WIDTH {16 Bit} CONFIG.PCW_UIPARAM_DDR_FREQ_MHZ 400] $ps
foreach i {DDR FIXED_IO} {make_bd_intf_pins_external [get_bd_intf_pins ps/$i]}
report_property $ps -file ps.txt
validate_bd_design
save_bd_design
generate_target all [get_files hw.bd]
puts DONE_PS
