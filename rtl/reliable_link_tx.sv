`default_nettype none

// Reliable-link sender: packetize, transmit, wait for ACK, and retry.
module reliable_link_tx #(
    parameter int unsigned TIMEOUT_CYCLES = 16
) (
    input  logic        clk,
    input  logic        rst_n,

    input  logic        app_valid,
    output logic        app_ready,
    input  logic [31:0] app_data,
    input  logic        app_last,

    output logic        frame_valid,
    input  logic        frame_ready,
    output logic [31:0] frame_data,
    output logic        frame_last,

    input  logic        ack_valid,
    input  logic [7:0]  ack_seq,

    output logic [31:0] stat_packets_accepted,
    output logic [31:0] stat_frame_attempts,
    output logic [31:0] stat_retransmissions
);
    typedef enum logic [1:0] {
        S_COLLECT,
        S_BUILD,
        S_SEND,
        S_WAIT_ACK
    } state_t;

    localparam logic [4:0] TIMEOUT_LAST = 5'(TIMEOUT_CYCLES - 1);

    state_t state;
    logic [31:0] payload [0:3];
    logic [2:0]  payload_count;
    logic        message_last_reg;
    logic [7:0]  sequence_reg;
    logic [31:0] header_reg;
    logic [15:0] crc_reg;
    logic [2:0]  beat_index;
    logic [4:0]  timeout_count;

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

    function automatic logic [31:0] make_header(
        input logic [7:0] sequence_number,
        input logic [2:0] payload_length,
        input logic       message_last
    );
        return {sequence_number, payload_length, message_last, 20'd0};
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

    logic [31:0] payload_word [0:3];
    always_comb begin
        for (int index = 0; index < 4; index++) begin
            payload_word[index] = (index < payload_count) ? payload[index] : 32'd0;
        end
    end

    always_comb begin
        app_ready = (state == S_COLLECT);
        frame_valid = (state == S_SEND);
        frame_last = (beat_index == 3'd5);
        frame_data = 32'd0;
        unique case (beat_index)
            3'd0: frame_data = header_reg;
            3'd1: frame_data = payload_word[0];
            3'd2: frame_data = payload_word[1];
            3'd3: frame_data = payload_word[2];
            3'd4: frame_data = payload_word[3];
            3'd5: frame_data = {16'd0, crc_reg};
            default: frame_data = 32'd0;
        endcase
    end

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            state <= S_COLLECT;
            payload_count <= 3'd0;
            message_last_reg <= 1'b0;
            sequence_reg <= 8'd0;
            header_reg <= 32'd0;
            crc_reg <= 16'd0;
            beat_index <= 3'd0;
            timeout_count <= 5'd0;
            stat_packets_accepted <= 32'd0;
            stat_frame_attempts <= 32'd0;
            stat_retransmissions <= 32'd0;
            for (int index = 0; index < 4; index++) begin
                payload[index] <= 32'd0;
            end
        end else begin
            unique case (state)
                S_COLLECT: begin
                    if (app_valid && app_ready) begin
                        payload[payload_count[1:0]] <= app_data;
                        if ((payload_count == 3'd3) || app_last) begin
                            payload_count <= payload_count + 3'd1;
                            message_last_reg <= app_last;
                            state <= S_BUILD;
                        end else begin
                            payload_count <= payload_count + 3'd1;
                        end
                    end
                end

                S_BUILD: begin
                    header_reg <= make_header(sequence_reg, payload_count, message_last_reg);
                    crc_reg <= packet_crc(
                        make_header(sequence_reg, payload_count, message_last_reg),
                        payload_word[0], payload_word[1], payload_word[2], payload_word[3]
                    );
                    beat_index <= 3'd0;
                    timeout_count <= 5'd0;
                    stat_frame_attempts <= stat_frame_attempts + 32'd1;
                    state <= S_SEND;
                end

                S_SEND: begin
                    if (frame_valid && frame_ready) begin
                        if (frame_last) begin
                            beat_index <= 3'd0;
                            timeout_count <= 5'd0;
                            state <= S_WAIT_ACK;
                        end else begin
                            beat_index <= beat_index + 3'd1;
                        end
                    end
                end

                S_WAIT_ACK: begin
                    if (ack_valid && (ack_seq == sequence_reg)) begin
                        sequence_reg <= sequence_reg + 8'd1;
                        payload_count <= 3'd0;
                        message_last_reg <= 1'b0;
                        timeout_count <= 5'd0;
                        stat_packets_accepted <= stat_packets_accepted + 32'd1;
                        state <= S_COLLECT;
                    end else if (timeout_count == TIMEOUT_LAST) begin
                        timeout_count <= 5'd0;
                        beat_index <= 3'd0;
                        stat_retransmissions <= stat_retransmissions + 32'd1;
                        stat_frame_attempts <= stat_frame_attempts + 32'd1;
                        state <= S_SEND;
                    end else begin
                        timeout_count <= timeout_count + 5'd1;
                    end
                end

                default: begin
                    state <= S_COLLECT;
                end
            endcase
        end
    end
endmodule

`default_nettype wire
