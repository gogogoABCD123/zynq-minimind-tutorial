# Minimal Zynq-7020 example: counter plus blinking LED output constraint.
# Part: xc7z020clg400-1 (Zynq-7020, CLG400). Pin assignment lives in blinky.xdc.
set part_name xc7z020clg400-1
set project_dir "blinky"
set run_dir "runs/$project_dir"

create_project -force $project_dir $run_dir -part $part_name
set_property target_language Verilog [current_project]

add_files /scripts/examples/blinky.v
add_files -norecurse -fileset constrs_1 /scripts/examples/blinky.xdc

launch_runs synth_1 -jobs 4
wait_on_run synth_1
open_run synth_1

report_utilization -file "blinky_utilization.rpt"
report_timing_summary -file "blinky_timing.rpt"
write_checkpoint -force "blinky.dcp"

puts "SYNTH_DONE"
