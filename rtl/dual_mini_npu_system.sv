`default_nettype none

// Demonstration system: NPU0 output crosses the reliable link into NPU1.
// The Project 1 NPU modules are used unchanged.
module dual_mini_npu_system (
    input  logic        clk,
    input  logic        rst_n,

    input  logic        npu0_start,
    input  logic [31:0] npu0_M,
    input  logic [31:0] npu0_K,
    input  logic [31:0] npu0_N,
    output logic        npu0_busy,
    output logic        npu0_done,
    output logic        npu0_error,
    output logic [3:0]  npu0_error_code,
    input  logic        npu0_a_valid,
    output logic        npu0_a_ready,
    input  logic signed [7:0] npu0_a_data,
    input  logic        npu0_a_last,
    input  logic        npu0_b_valid,
    output logic        npu0_b_ready,
    input  logic signed [7:0] npu0_b_data,
    input  logic        npu0_b_last,

    input  logic        npu1_start,
    input  logic [31:0] npu1_M,
    input  logic [31:0] npu1_K,
    input  logic [31:0] npu1_N,
    output logic        npu1_busy,
    output logic        npu1_done,
    output logic        npu1_error,
    output logic [3:0]  npu1_error_code,
    input  logic        npu1_b_valid,
    output logic        npu1_b_ready,
    input  logic signed [7:0] npu1_b_data,
    input  logic        npu1_b_last,

    output logic        out_valid,
    input  logic        out_ready,
    output logic signed [31:0] out_data,
    output logic [31:0] out_m0,
    output logic [31:0] out_n0,
    output logic [31:0] out_row,
    output logic [31:0] out_col,
    output logic        out_last,

    output logic [31:0] tx_packets_accepted,
    output logic [31:0] tx_frame_attempts,
    output logic [31:0] tx_retransmissions,
    output logic [31:0] rx_packets_accepted,
    output logic [31:0] rx_duplicates_suppressed,
    output logic [31:0] rx_crc_errors,
    output logic [31:0] rx_invalid_headers,
    output logic [31:0] rx_delivered_words,

    output logic [31:0] npu0_out_m0,
    output logic [31:0] npu0_out_n0,
    output logic [31:0] npu0_out_row,
    output logic [31:0] npu0_out_col,
    output logic [31:0] link_last_word,
    output logic        link_message_last
);
    logic npu0_out_valid;
    logic npu0_out_ready;
    logic signed [31:0] npu0_out_data;
    logic npu0_out_last;

    logic tx_frame_valid;
    logic tx_frame_ready;
    logic [31:0] tx_frame_data;
    logic tx_frame_last;
    logic rx_ack_valid;
    logic [7:0] rx_ack_seq;

    logic link_app_valid;
    logic link_app_ready;
    logic [31:0] link_app_data;
    logic link_app_last;

    assign link_last_word = link_app_data;
    assign link_message_last = link_app_last;

    mini_npu_top #(.R(4), .C(4), .T_K(4)) npu0_i (
        .clk(clk), .rst_n(rst_n),
        .start(npu0_start), .M(npu0_M), .K(npu0_K), .N(npu0_N),
        .busy(npu0_busy), .done(npu0_done), .error(npu0_error), .error_code(npu0_error_code),
        .a_in_valid(npu0_a_valid), .a_in_ready(npu0_a_ready),
        .a_in_data(npu0_a_data), .a_in_last(npu0_a_last),
        .b_in_valid(npu0_b_valid), .b_in_ready(npu0_b_ready),
        .b_in_data(npu0_b_data), .b_in_last(npu0_b_last),
        .out_valid(npu0_out_valid), .out_ready(npu0_out_ready),
        .out_data(npu0_out_data), .out_m0(npu0_out_m0), .out_n0(npu0_out_n0),
        .out_row(npu0_out_row), .out_col(npu0_out_col),
        .out_last(npu0_out_last)
    );

    reliable_link_tx tx_i (
        .clk(clk), .rst_n(rst_n),
        .app_valid(npu0_out_valid), .app_ready(npu0_out_ready),
        .app_data(npu0_out_data), .app_last(npu0_out_last),
        .frame_valid(tx_frame_valid), .frame_ready(tx_frame_ready),
        .frame_data(tx_frame_data), .frame_last(tx_frame_last),
        .ack_valid(rx_ack_valid), .ack_seq(rx_ack_seq),
        .stat_packets_accepted(tx_packets_accepted),
        .stat_frame_attempts(tx_frame_attempts),
        .stat_retransmissions(tx_retransmissions)
    );

    reliable_link_rx rx_i (
        .clk(clk), .rst_n(rst_n),
        .frame_valid(tx_frame_valid), .frame_ready(tx_frame_ready),
        .frame_data(tx_frame_data), .frame_last(tx_frame_last),
        .ack_valid(rx_ack_valid), .ack_seq(rx_ack_seq),
        .app_valid(link_app_valid), .app_ready(link_app_ready),
        .app_data(link_app_data), .app_last(link_app_last),
        .stat_packets_accepted(rx_packets_accepted),
        .stat_duplicates_suppressed(rx_duplicates_suppressed),
        .stat_crc_errors(rx_crc_errors),
        .stat_invalid_headers(rx_invalid_headers),
        .stat_delivered_words(rx_delivered_words)
    );

    // Fixed demonstration adapter: one 4x4 result tile becomes one A tile.
    logic [4:0] a_beat_count;
    logic npu1_a_last;
    assign npu1_a_last = (a_beat_count == 5'd15);

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            a_beat_count <= 5'd0;
        end else if (link_app_valid && link_app_ready) begin
            if (npu1_a_last) begin
                a_beat_count <= 5'd0;
            end else begin
                a_beat_count <= a_beat_count + 5'd1;
            end
        end
    end

    mini_npu_top #(.R(4), .C(4), .T_K(4)) npu1_i (
        .clk(clk), .rst_n(rst_n),
        .start(npu1_start), .M(npu1_M), .K(npu1_K), .N(npu1_N),
        .busy(npu1_busy), .done(npu1_done), .error(npu1_error), .error_code(npu1_error_code),
        .a_in_valid(link_app_valid), .a_in_ready(link_app_ready),
        .a_in_data(link_app_data[7:0]), .a_in_last(npu1_a_last),
        .b_in_valid(npu1_b_valid), .b_in_ready(npu1_b_ready),
        .b_in_data(npu1_b_data), .b_in_last(npu1_b_last),
        .out_valid(out_valid), .out_ready(out_ready),
        .out_data(out_data), .out_m0(out_m0), .out_n0(out_n0),
        .out_row(out_row), .out_col(out_col), .out_last(out_last)
    );
endmodule

`default_nettype wire
