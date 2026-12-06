`default_nettype none

// Reliable-link receiver: check CRC, ACK, suppress duplicates, and deliver in order.
module reliable_link_rx (
    input  logic        clk,
    input  logic        rst_n,

    input  logic        frame_valid,
    output logic        frame_ready,
    input  logic [31:0] frame_data,
    input  logic        frame_last,

    output logic        ack_valid,
    output logic [7:0]  ack_seq,

    output logic        app_valid,
    input  logic        app_ready,
    output logic [31:0] app_data,
    output logic        app_last,

    output logic [31:0] stat_packets_accepted,
    output logic [31:0] stat_duplicates_suppressed,
    output logic [31:0] stat_crc_errors,
    output logic [31:0] stat_invalid_headers,
    output logic [31:0] stat_delivered_words
);
    typedef enum logic [1:0] {
        S_RECEIVE,
        S_CHECK,
        S_ACK,
        S_DELIVER
    } state_t;

    state_t state;
    logic [31:0] header_reg;
    logic [31:0] payload [0:3];
    logic [15:0] received_crc;
    logic [2:0]  beat_index;
    logic [2:0]  deliver_index;
    logic [7:0]  expected_sequence;
    logic        deliver_after_ack;

    logic [7:0] header_sequence;
    logic [2:0] header_length;
    logic       header_message_last;
    logic       header_valid;
    logic       crc_ok;
    logic       sequence_is_expected;
    logic       sequence_is_duplicate;

    function automatic logic [15:0] crc16_update(
        input logic [15:0] crc_in,
        input logic [31:0] data
    );
        logic [15:0] crc;
        logic incoming;
        logic top;
        begin
            crc = crc_in;
            for (int bit_index = 31; bit_index >= 0; bit_index--) begin
                incoming = data[bit_index];
                top = crc[15];
                crc = {crc[14:0], incoming ^ top};
                if (top) begin
                    crc = crc ^ 16'h1021;
                end
            end
            return crc;
        end
    endfunction

    function automatic logic [15:0] packet_crc(
        input logic [31:0] header,
        input logic [31:0] p0,
        input logic [31:0] p1,
        input logic [31:0] p2,
        input logic [31:0] p3
    );
        logic [15:0] crc;
        begin
            crc = 16'hffff;
            crc = crc16_update(crc, header);
            crc = crc16_update(crc, p0);
            crc = crc16_update(crc, p1);
            crc = crc16_update(crc, p2);
            crc = crc16_update(crc, p3);
            return crc;
        end
    endfunction

    assign header_sequence = header_reg[31:24];
    assign header_length = header_reg[23:21];
    assign header_message_last = header_reg[20];
    assign header_valid = (header_reg[19:0] == 20'd0) &&
                          (header_length >= 3'd1) &&
                          (header_length <= 3'd4);
    assign crc_ok = header_valid &&
                    (packet_crc(header_reg, payload[0], payload[1], payload[2], payload[3]) == received_crc);
    assign sequence_is_expected = (header_sequence == expected_sequence);
    assign sequence_is_duplicate = (header_sequence == (expected_sequence - 8'd1));

    always_comb begin
        frame_ready = (state == S_RECEIVE);
        ack_valid = (state == S_ACK);
        ack_seq = header_sequence;
        app_valid = (state == S_DELIVER);
        app_data = payload[deliver_index[1:0]];
        app_last = (deliver_index == (header_length - 3'd1)) && header_message_last;
    end

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            state <= S_RECEIVE;
            header_reg <= 32'd0;
            received_crc <= 16'd0;
            beat_index <= 3'd0;
            deliver_index <= 3'd0;
            expected_sequence <= 8'd0;
            deliver_after_ack <= 1'b0;
            stat_packets_accepted <= 32'd0;
            stat_duplicates_suppressed <= 32'd0;
            stat_crc_errors <= 32'd0;
            stat_invalid_headers <= 32'd0;
            stat_delivered_words <= 32'd0;
            for (int index = 0; index < 4; index++) begin
                payload[index] <= 32'd0;
            end
        end else begin
            unique case (state)
                S_RECEIVE: begin
                    if (frame_valid && frame_ready) begin
                        unique case (beat_index)
                            3'd0: header_reg <= frame_data;
                            3'd1: payload[0] <= frame_data;
                            3'd2: payload[1] <= frame_data;
                            3'd3: payload[2] <= frame_data;
                            3'd4: payload[3] <= frame_data;
                            3'd5: received_crc <= frame_data[15:0];
                            default: begin end
                        endcase

                        if (frame_last || (beat_index == 3'd5)) begin
                            beat_index <= 3'd0;
                            state <= S_CHECK;
                        end else begin
                            beat_index <= beat_index + 3'd1;
                        end
                    end
                end

                S_CHECK: begin
                    deliver_index <= 3'd0;
                    deliver_after_ack <= 1'b0;
                    if (!crc_ok) begin
                        if (!header_valid) begin
                            stat_invalid_headers <= stat_invalid_headers + 32'd1;
                        end else begin
                            stat_crc_errors <= stat_crc_errors + 32'd1;
                        end
                        state <= S_RECEIVE;
                    end else if (sequence_is_expected) begin
                        expected_sequence <= expected_sequence + 8'd1;
                        deliver_after_ack <= 1'b1;
                        stat_packets_accepted <= stat_packets_accepted + 32'd1;
                        state <= S_ACK;
                    end else if (sequence_is_duplicate) begin
                        stat_duplicates_suppressed <= stat_duplicates_suppressed + 32'd1;
                        state <= S_ACK;
                    end else begin
                        state <= S_RECEIVE;
                    end
                end

                S_ACK: begin
                    if (deliver_after_ack) begin
                        state <= S_DELIVER;
                    end else begin
                        state <= S_RECEIVE;
                    end
                end

                S_DELIVER: begin
                    if (app_valid && app_ready) begin
                        stat_delivered_words <= stat_delivered_words + 32'd1;
                        if (deliver_index == (header_length - 3'd1)) begin
                            deliver_index <= 3'd0;
                            state <= S_RECEIVE;
                        end else begin
                            deliver_index <= deliver_index + 3'd1;
                        end
                    end
                end

                default: begin
                    state <= S_RECEIVE;
                end
            endcase
        end
    end
endmodule

`default_nettype wire
