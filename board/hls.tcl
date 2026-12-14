open_project -reset kernel
set_top mv
add_files board/mv.cpp
open_solution -reset sol -flow_target vivado
set_part xc7z020clg484-2
create_clock -period 10
csynth_design
export_design -format ip_catalog
exit
