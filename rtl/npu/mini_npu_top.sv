`default_nettype none

// Mini-NPU Step 4 debug engine.
// Fixed tested configuration: R=4, C=4, T_K=4. Other sizes are unverified.
module mini_npu_top #(
    parameter int unsigned R   = 4,
    parameter int unsigned C   = 4,
    parameter int unsigned T_K = 4
) (
    input  logic                    clk,
    input  logic                    rst_n,

    input  logic                    start,
    input  logic [31:0]             M,
    input  logic [31:0]             K,
    input  logic [31:0]             N,
    output logic                    busy,
    output logic                    done,
    output logic                    error,
    output logic [3:0]              error_code,

    input  logic                    a_in_valid,
    output logic                    a_in_ready,
    input  logic signed [7:0]       a_in_data,
    input  logic                    a_in_last,

    input  logic                    b_in_valid,
    output logic                    b_in_ready,
    input  logic signed [7:0]       b_in_data,
    input  logic                    b_in_last,

    output logic                    out_valid,
    input  logic                    out_ready,
    output logic signed [31:0]      out_data,
    output logic [31:0]             out_m0,
    output logic [31:0]             out_n0,
    output logic [31:0]             out_row,
    output logic [31:0]             out_col,
    output logic                    out_last
);

    localparam int unsigned A_ELEMS = R * T_K;
    localparam int unsigned B_ELEMS = T_K * C;
    localparam logic [31:0] R_U32 = R;
    localparam logic [31:0] C_U32 = C;
    localparam logic [31:0] TK_U32 = T_K;
    localparam logic [31:0] K_LIMIT = 32'd131071;
    localparam logic [31:0] EXECUTE_LAST = T_K + ((R > C) ? R : C) - 2;
    localparam logic [31:0] DRAIN_LAST = ((R < C) ? R : C) - 2;

    localparam logic [3:0] ERR_NONE     = 4'd0;
    localparam logic [3:0] ERR_DIMENSION = 4'd1;
    localparam logic [3:0] ERR_A_FRAME  = 4'd2;
    localparam logic [3:0] ERR_B_FRAME  = 4'd3;
    localparam logic [3:0] ERR_INTERNAL = 4'd4;

    typedef enum logic [2:0] {
        S_IDLE,
        S_LOAD,
        S_EXECUTE,
        S_DRAIN,
        S_WRITEBACK,
        S_DONE,
        S_ERROR
    } state_t;

    state_t state;

    logic [31:0] m_reg;
    logic [31:0] k_reg;
    logic [31:0] n_reg;
    logic [31:0] m0;
    logic [31:0] n0;
    logic [31:0] k0;

    logic signed [7:0] a_buffer [0:A_ELEMS-1];
    logic signed [7:0] b_buffer [0:B_ELEMS-1];
    logic signed [31:0] out_buffer [0:R*C-1];

    logic [31:0] a_count;
    logic [31:0] b_count;
    logic a_tile_done;
    logic b_tile_done;

    logic [31:0] execute_cycle;
    logic [31:0] drain_count;
    logic writeback_loaded;

    logic                   a_feed_valid [0:R-1];
    logic signed [7:0]      a_feed_data  [0:R-1];
    logic                   b_feed_valid [0:C-1];
    logic signed [7:0]      b_feed_data  [0:C-1];
    logic signed [31:0]     accumulators [0:R-1][0:C-1];
    logic array_clear;

    logic dimensions_valid;
    logic a_accept;
    logic b_accept;
    logic a_final_beat;
    logic b_final_beat;
    logic a_frame_error;
    logic b_frame_error;
    logic [31:0] valid_rows;
    logic [31:0] valid_cols;
    logic last_tile_element;
    logic last_matrix_tile;

    assign dimensions_valid = (M != 0) && (K != 0) && (N != 0) &&
                              (K <= K_LIMIT);

    assign a_in_ready = (state == S_LOAD) && !a_tile_done;
    assign b_in_ready = (state == S_LOAD) && !b_tile_done;
    assign a_accept = a_in_valid && a_in_ready;
    assign b_accept = b_in_valid && b_in_ready;
    assign a_final_beat = (a_count == A_ELEMS - 1);
    assign b_final_beat = (b_count == B_ELEMS - 1);
    assign a_frame_error = a_accept && (a_in_last != a_final_beat);
    assign b_frame_error = b_accept && (b_in_last != b_final_beat);

    always_comb begin
        if ((m_reg - m0) >= R_U32) begin
            valid_rows = R_U32;
        end else begin
            valid_rows = m_reg - m0;
        end

        if ((n_reg - n0) >= C_U32) begin
            valid_cols = C_U32;
        end else begin
            valid_cols = n_reg - n0;
        end
    end

    assign last_tile_element = (out_row == valid_rows - 1) &&
                               (out_col == valid_cols - 1);
    assign last_matrix_tile = ((m_reg - m0) <= R_U32) &&
                              ((n_reg - n0) <= C_U32);

    // Clear exactly once per output tile, never between its K tiles.
    assign array_clear = ((state == S_IDLE) && start && dimensions_valid) ||
                         ((state == S_WRITEBACK) && writeback_loaded &&
                          out_ready && last_tile_element && !last_matrix_tile);

    always_comb begin
        busy = (state != S_IDLE) && (state != S_DONE) && (state != S_ERROR);
        done = (state == S_DONE);

        out_valid = (state == S_WRITEBACK) && writeback_loaded;
        out_data  = 32'sd0;
        out_m0    = m0;
        out_n0    = n0;
        out_last  = 1'b0;

        if (out_valid) begin
            out_data = out_buffer[(out_row * C) + out_col];
            out_last = last_tile_element && last_matrix_tile;
        end
    end

    // Row and column feeder skew aligns matching k values at every PE.
    always_comb begin
        for (int unsigned r = 0; r < R; r++) begin
            a_feed_valid[r] = 1'b0;
            a_feed_data[r]  = 8'sd0;
            if ((state == S_EXECUTE) && (execute_cycle >= r) &&
                (execute_cycle < (r + T_K))) begin
                a_feed_valid[r] = 1'b1;
                a_feed_data[r]  = a_buffer[(r * T_K) + execute_cycle - r];
            end
        end

        for (int unsigned c = 0; c < C; c++) begin
            b_feed_valid[c] = 1'b0;
            b_feed_data[c]  = 8'sd0;
            if ((state == S_EXECUTE) && (execute_cycle >= c) &&
                (execute_cycle < (c + T_K))) begin
                b_feed_valid[c] = 1'b1;
                b_feed_data[c]  = b_buffer[((execute_cycle - c) * C) + c];
            end
        end
    end

    systolic_array #(
        .R (R),
        .C (C)
    ) array_i (
        .clk        (clk),
        .rst_n      (rst_n),
        .clear      (array_clear),
        .a_in_valid (a_feed_valid),
        .a_in_data  (a_feed_data),
        .b_in_valid (b_feed_valid),
        .b_in_data  (b_feed_data),
        .acc_out    (accumulators)
    );

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            state            <= S_IDLE;
            m_reg            <= 32'd0;
            k_reg            <= 32'd0;
            n_reg            <= 32'd0;
            m0               <= 32'd0;
            n0               <= 32'd0;
            k0               <= 32'd0;
            a_count          <= 32'd0;
            b_count          <= 32'd0;
            a_tile_done      <= 1'b0;
            b_tile_done      <= 1'b0;
            execute_cycle    <= 32'd0;
            drain_count      <= 32'd0;
            writeback_loaded <= 1'b0;
            out_row          <= 32'd0;
            out_col          <= 32'd0;
            error            <= 1'b0;
            error_code       <= ERR_NONE;

            for (int unsigned i = 0; i < A_ELEMS; i++) begin
                a_buffer[i] <= 8'sd0;
            end
            for (int unsigned i = 0; i < B_ELEMS; i++) begin
                b_buffer[i] <= 8'sd0;
            end
            for (int unsigned i = 0; i < R*C; i++) begin
                out_buffer[i] <= 32'sd0;
            end
        end else begin
            case (state)
                S_IDLE: begin
                    if (start) begin
                        if (dimensions_valid) begin
                            m_reg            <= M;
                            k_reg            <= K;
                            n_reg            <= N;
                            m0               <= 32'd0;
                            n0               <= 32'd0;
                            k0               <= 32'd0;
                            a_count          <= 32'd0;
                            b_count          <= 32'd0;
                            a_tile_done      <= 1'b0;
                            b_tile_done      <= 1'b0;
                            writeback_loaded <= 1'b0;
                            state            <= S_LOAD;
                        end else begin
                            error      <= 1'b1;
                            error_code <= ERR_DIMENSION;
                            state      <= S_ERROR;
                        end
                    end
                end

                S_LOAD: begin
                    if (a_accept) begin
                        a_buffer[a_count] <= a_in_data;
                        a_count <= a_count + 1;
                        if (a_final_beat) begin
                            a_tile_done <= 1'b1;
                        end
                    end

                    if (b_accept) begin
                        b_buffer[b_count] <= b_in_data;
                        b_count <= b_count + 1;
                        if (b_final_beat) begin
                            b_tile_done <= 1'b1;
                        end
                    end

                    if (a_frame_error) begin
                        error      <= 1'b1;
                        error_code <= ERR_A_FRAME;
                        state      <= S_ERROR;
                    end else if (b_frame_error) begin
                        error      <= 1'b1;
                        error_code <= ERR_B_FRAME;
                        state      <= S_ERROR;
                    end else if ((a_tile_done || (a_accept && a_final_beat)) &&
                                 (b_tile_done || (b_accept && b_final_beat))) begin
                        execute_cycle <= 32'd0;
                        state         <= S_EXECUTE;
                    end
                end

                S_EXECUTE: begin
                    if (execute_cycle == EXECUTE_LAST) begin
                        drain_count <= 32'd0;
                        state       <= S_DRAIN;
                    end else begin
                        execute_cycle <= execute_cycle + 1;
                    end
                end

                S_DRAIN: begin
                    if (drain_count == DRAIN_LAST) begin
                        if ((k_reg - k0) > TK_U32) begin
                            // Preserve partial sums for the next K tile.
                            k0          <= k0 + T_K;
                            a_count     <= 32'd0;
                            b_count     <= 32'd0;
                            a_tile_done <= 1'b0;
                            b_tile_done <= 1'b0;
                            state       <= S_LOAD;
                        end else begin
                            writeback_loaded <= 1'b0;
                            state            <= S_WRITEBACK;
                        end
                    end else begin
                        drain_count <= drain_count + 1;
                    end
                end

                S_WRITEBACK: begin
                    if (!writeback_loaded) begin
                        // Copy after the final DRAIN edge, so the last MAC is included.
                        for (int unsigned r = 0; r < R; r++) begin
                            for (int unsigned c = 0; c < C; c++) begin
                                out_buffer[(r * C) + c] <= accumulators[r][c];
                            end
                        end
                        out_row          <= 32'd0;
                        out_col          <= 32'd0;
                        writeback_loaded <= 1'b1;
                    end else if (out_valid && out_ready) begin
                        if (last_tile_element) begin
                            writeback_loaded <= 1'b0;
                            if (last_matrix_tile) begin
                                state <= S_DONE;
                            end else begin
                                if ((n_reg - n0) > C_U32) begin
                                    n0 <= n0 + C;
                                end else begin
                                    n0 <= 32'd0;
                                    m0 <= m0 + R;
                                end
                                k0          <= 32'd0;
                                a_count     <= 32'd0;
                                b_count     <= 32'd0;
                                a_tile_done <= 1'b0;
                                b_tile_done <= 1'b0;
                                state       <= S_LOAD;
                            end
                        end else if (out_col == valid_cols - 1) begin
                            out_col <= 32'd0;
                            out_row <= out_row + 1;
                        end else begin
                            out_col <= out_col + 1;
                        end
                    end
                end

                S_DONE: begin
                    state <= S_IDLE;
                end

                S_ERROR: begin
                    // Sticky until synchronous active-low reset.
                    state <= S_ERROR;
                end

                default: begin
                    error      <= 1'b1;
                    error_code <= ERR_INTERNAL;
                    state      <= S_ERROR;
                end
            endcase
        end
    end

endmodule

`default_nettype wire
