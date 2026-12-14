create_project -force mini mini -part xc7z020clg484-2
set_property ip_repo_paths [file normalize kernel/sol/impl/ip] [current_project]
update_ip_catalog
create_bd_design sys
set ps [create_bd_cell -type ip -vlnv xilinx.com:ip:processing_system7:5.5 ps]
set_property -dict [list CONFIG.PCW_CRYSTAL_PERIPHERAL_FREQMHZ 33.333333 CONFIG.PCW_USE_M_AXI_GP0 1 CONFIG.PCW_USE_S_AXI_HP0 1 CONFIG.PCW_FPGA0_PERIPHERAL_FREQMHZ 100 CONFIG.PCW_UIPARAM_DDR_PARTNO {MT41K256M16 RE-125} CONFIG.PCW_UIPARAM_DDR_BUS_WIDTH {16 Bit} CONFIG.PCW_UIPARAM_DDR_FREQ_MHZ 400 CONFIG.PCW_SD0_PERIPHERAL_ENABLE 1 CONFIG.PCW_SD0_SD0_IO {MIO 40 .. 45} CONFIG.PCW_SD0_GRP_CD_ENABLE 1 CONFIG.PCW_SD0_GRP_CD_IO {MIO 47} CONFIG.PCW_PRESET_BANK1_VOLTAGE {LVCMOS 3.3V}] $ps
foreach i {DDR FIXED_IO} {make_bd_intf_pins_external [get_bd_intf_pins ps/$i]}
create_bd_cell -type ip -vlnv xilinx.com:hls:mv:1.0 mv
create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset:5.0 rst
set_property CONFIG.C_EXT_RESET_HIGH 0 [get_bd_cells rst]
proc wire {a b} {connect_bd_net [get_bd_pins $a] [get_bd_pins $b]}
proc bus {a b} {connect_bd_intf_net [get_bd_intf_pins $a] [get_bd_intf_pins $b]}
foreach pin {ps/M_AXI_GP0_ACLK ps/S_AXI_HP0_ACLK mv/ap_clk rst/slowest_sync_clk} {wire ps/FCLK_CLK0 $pin}
wire ps/FCLK_RESET0_N rst/ext_reset_in
wire rst/peripheral_aresetn mv/ap_rst_n
foreach {name master slave} {control ps/M_AXI_GP0 mv/s_axi_bus data mv/m_axi_ram ps/S_AXI_HP0} {
    create_bd_cell -type ip -vlnv xilinx.com:ip:smartconnect:1.0 $name
    set_property CONFIG.NUM_SI 1 [get_bd_cells $name]
    wire ps/FCLK_CLK0 $name/aclk
    wire rst/interconnect_aresetn $name/aresetn
    bus $master $name/S00_AXI
    bus $name/M00_AXI $slave
}
assign_bd_address -offset 0x43c00000 -range 64K [get_bd_addr_segs mv/s_axi_bus/*]
assign_bd_address
validate_bd_design
save_bd_design
set bd [get_files sys.bd]
set_property synth_checkpoint_mode None $bd
generate_target all $bd
add_files [make_wrapper -files $bd -top]
set_property top sys_wrapper [current_fileset]
write_hw_platform -fixed -force -file mini.xsa
synth_design -top sys_wrapper -part xc7z020clg484-2
opt_design
place_design
route_design
report_utilization -file area.rpt
report_timing_summary -file timing.rpt
if {[get_property SLACK [get_timing_paths]] < 0} {error timing}
write_bitstream -force mini.bit
