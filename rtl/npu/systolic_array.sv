`default_nettype none

// Output-stationary systolic grid. A moves right; B moves down.
// Only R=4, C=4 is implemented and smoke-tested in Step 4.
module systolic_array #(
    parameter int unsigned R = 4,
    parameter int unsigned C = 4
) (
    input  logic                    clk,
    input  logic                    rst_n,
    input  logic                    clear,

    input  logic                    a_in_valid [0:R-1],
    input  logic signed [7:0]       a_in_data  [0:R-1],
    input  logic                    b_in_valid [0:C-1],
    input  logic signed [7:0]       b_in_data  [0:C-1],

    output logic signed [31:0]      acc_out    [0:R-1][0:C-1]
);

    logic                   a_valid [0:R-1][0:C];
    logic signed [7:0]      a_data  [0:R-1][0:C];
    logic                   b_valid [0:R][0:C-1];
    logic signed [7:0]      b_data  [0:R][0:C-1];

    for (genvar r = 0; r < R; r++) begin : gen_row_links
        assign a_valid[r][0] = a_in_valid[r];
        assign a_data[r][0]  = a_in_data[r];
    end

    for (genvar c = 0; c < C; c++) begin : gen_column_links
        assign b_valid[0][c] = b_in_valid[c];
        assign b_data[0][c]  = b_in_data[c];
    end

    for (genvar r = 0; r < R; r++) begin : gen_rows
        for (genvar c = 0; c < C; c++) begin : gen_columns
            mac_pe pe (
                .clk         (clk),
                .rst_n       (rst_n),
                .clear       (clear),
                .a_in_valid  (a_valid[r][c]),
                .a_in_data   (a_data[r][c]),
                .b_in_valid  (b_valid[r][c]),
                .b_in_data   (b_data[r][c]),
                .a_out_valid (a_valid[r][c+1]),
                .a_out_data  (a_data[r][c+1]),
                .b_out_valid (b_valid[r+1][c]),
                .b_out_data  (b_data[r+1][c]),
                .acc_out     (acc_out[r][c])
            );
        end
    end

endmodule

`default_nettype wire
