`default_nettype none

// One signed INT8 multiply-accumulate cell with an exact INT32 accumulator.
module mac_pe (
    input  logic                    clk,
    input  logic                    rst_n,
    input  logic                    clear,

    input  logic                    a_in_valid,
    input  logic signed [7:0]       a_in_data,
    input  logic                    b_in_valid,
    input  logic signed [7:0]       b_in_data,

    output logic                    a_out_valid,
    output logic signed [7:0]       a_out_data,
    output logic                    b_out_valid,
    output logic signed [7:0]       b_out_data,

    output logic signed [31:0]      acc_out
);

    logic signed [15:0] product;
    assign product = a_in_data * b_in_data;

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            a_out_valid <= 1'b0;
            a_out_data  <= 8'sd0;
            b_out_valid <= 1'b0;
            b_out_data  <= 8'sd0;
            acc_out     <= 32'sd0;
        end else if (clear) begin
            a_out_valid <= 1'b0;
            a_out_data  <= 8'sd0;
            b_out_valid <= 1'b0;
            b_out_data  <= 8'sd0;
            acc_out     <= 32'sd0;
        end else begin
            // Valid bits distinguish a real zero value from an empty bubble.
            a_out_valid <= a_in_valid;
            b_out_valid <= b_in_valid;

            if (a_in_valid) begin
                a_out_data <= a_in_data;
            end else begin
                a_out_data <= 8'sd0;
            end

            if (b_in_valid) begin
                b_out_data <= b_in_data;
            end else begin
                b_out_data <= 8'sd0;
            end

            if (a_in_valid && b_in_valid) begin
                acc_out <= acc_out + {{16{product[15]}}, product};
            end
        end
    end

endmodule

`default_nettype wire
