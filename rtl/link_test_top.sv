`default_nettype none

// Test wrapper exposing both sides of the link so cocotb can inject faults.
module link_test_top (
    input  logic        clk,
    input  logic        rst_n,

    input  logic        app_valid,
    output logic        app_ready,
    input  logic [31:0] app_data,
    input  logic        app_last,

    output logic        tx_frame_valid,
    input  logic        tx_frame_ready,
    output logic [31:0] tx_frame_data,
    output logic        tx_frame_last,

    input  logic        rx_frame_valid,
    output logic        rx_frame_ready,
    input  logic [31:0] rx_frame_data,
    input  logic        rx_frame_last,

    output logic        rx_ack_valid,
    output logic [7:0]  rx_ack_seq,
    input  logic        tx_ack_valid,
    input  logic [7:0]  tx_ack_seq,

    output logic        out_valid,
    input  logic        out_ready,
    output logic [31:0] out_data,
    output logic        out_last,

    output logic [31:0] tx_packets_accepted,
    output logic [31:0] tx_frame_attempts,
    output logic [31:0] tx_retransmissions,
    output logic [31:0] rx_packets_accepted,
    output logic [31:0] rx_duplicates_suppressed,
    output logic [31:0] rx_crc_errors,
    output logic [31:0] rx_invalid_headers,
    output logic [31:0] rx_delivered_words
);
    reliable_link_tx tx_i (
        .clk(clk), .rst_n(rst_n),
        .app_valid(app_valid), .app_ready(app_ready),
        .app_data(app_data), .app_last(app_last),
        .frame_valid(tx_frame_valid), .frame_ready(tx_frame_ready),
        .frame_data(tx_frame_data), .frame_last(tx_frame_last),
        .ack_valid(tx_ack_valid), .ack_seq(tx_ack_seq),
        .stat_packets_accepted(tx_packets_accepted),
        .stat_frame_attempts(tx_frame_attempts),
        .stat_retransmissions(tx_retransmissions)
    );

    reliable_link_rx rx_i (
        .clk(clk), .rst_n(rst_n),
        .frame_valid(rx_frame_valid), .frame_ready(rx_frame_ready),
        .frame_data(rx_frame_data), .frame_last(rx_frame_last),
        .ack_valid(rx_ack_valid), .ack_seq(rx_ack_seq),
        .app_valid(out_valid), .app_ready(out_ready),
        .app_data(out_data), .app_last(out_last),
        .stat_packets_accepted(rx_packets_accepted),
        .stat_duplicates_suppressed(rx_duplicates_suppressed),
        .stat_crc_errors(rx_crc_errors),
        .stat_invalid_headers(rx_invalid_headers),
        .stat_delivered_words(rx_delivered_words)
    );
endmodule

`default_nettype wire
