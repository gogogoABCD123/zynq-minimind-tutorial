module blinky (
    input  wire clk,
    output reg  led
);
    reg [25:0] counter;

    always @(posedge clk) begin
        counter <= counter + 1'b1;
        led     <= counter[25];
    end
endmodule
