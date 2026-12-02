"""方向代码生成模板：builder 按方向（web/ic）生成的工程代码。

每个模板是一段带占位符的源码文本，由 builder 用题目信息替换占位符后
通过 ``art_lib.register_text`` 落盘登记为 artifact。模板均为纯本地可运行：
- web：单文件 index.html（内嵌 CSS/JS，无 CDN）+ 零依赖 Python 静态服务；
- ic：可综合的简化 RISC-V 流水线核 + iverilog testbench。
"""
from __future__ import annotations


# --------------------------------------------------------------------------- #
# web：单文件看板 / 管理系统（内嵌 CSS/JS，零 CDN 依赖）
# --------------------------------------------------------------------------- #
WEB_INDEX_TEMPLATE = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>__TITLE__</title>
<style>
  :root { --primary: __PRIMARY__; --primary-soft: __PRIMARY_SOFT__; --bg:#f7f8fa; --card:#fff; --text:#1a1a1a; --muted:#6b7280; --border:#e8eaed; }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; background: var(--bg); color: var(--text); }
  .topbar { display:flex; align-items:center; gap:16px; padding:14px 24px; background:var(--card); border-bottom:1px solid var(--border); position:sticky; top:0; z-index:10; }
  .logo { width:32px; height:32px; border-radius:8px; background:var(--primary); color:#fff; display:flex; align-items:center; justify-content:center; font-weight:700; }
  .brand { font-weight:700; font-size:15px; }
  .spacer { flex:1; }
  .nav a { color:var(--muted); text-decoration:none; font-size:13px; margin-left:18px; }
  .nav a.active { color:var(--primary); font-weight:600; }
  .wrap { max-width:1080px; margin:0 auto; padding:24px; }
  h1 { font-size:20px; margin-bottom:4px; }
  .sub { color:var(--muted); font-size:13px; margin-bottom:22px; }
  .stats { display:grid; grid-template-columns:repeat(4,1fr); gap:14px; margin-bottom:22px; }
  .stat { background:var(--card); border:1px solid var(--border); border-radius:12px; padding:16px 18px; }
  .stat .k { color:var(--muted); font-size:12px; margin-bottom:8px; }
  .stat .v { font-size:24px; font-weight:700; }
  .stat .v span { font-size:12px; color:var(--primary); font-weight:600; margin-left:6px; }
  .grid { display:grid; grid-template-columns:1.6fr 1fr; gap:14px; }
  .card { background:var(--card); border:1px solid var(--border); border-radius:12px; padding:18px 20px; }
  .card h2 { font-size:14px; margin-bottom:14px; }
  .bars { display:flex; align-items:flex-end; gap:10px; height:180px; padding-top:10px; }
  .bar { flex:1; background:var(--primary-soft); border-radius:6px 6px 0 0; position:relative; min-height:4px; transition:height .4s; }
  .bar:hover { background:var(--primary); }
  .bar .lb { position:absolute; bottom:-20px; left:0; right:0; text-align:center; font-size:11px; color:var(--muted); }
  table { width:100%; border-collapse:collapse; font-size:13px; margin-top:14px; }
  th, td { text-align:left; padding:9px 10px; border-bottom:1px solid var(--border); }
  th { color:var(--muted); font-weight:600; font-size:12px; }
  .tag { display:inline-block; padding:2px 9px; border-radius:999px; font-size:11px; background:var(--primary-soft); color:var(--primary); }
  form { display:flex; gap:10px; margin-top:16px; }
  input, select, button { font:inherit; padding:8px 12px; border:1px solid var(--border); border-radius:8px; }
  input:focus, select:focus { outline:none; border-color:var(--primary); }
  button { background:var(--primary); color:#fff; border:none; cursor:pointer; font-weight:600; }
  button:hover { opacity:.9; }
  .foot { text-align:center; color:var(--muted); font-size:12px; padding:26px; }
  @media (max-width:760px){ .stats{grid-template-columns:1fr 1fr;} .grid{grid-template-columns:1fr;} }
</style>
</head>
<body>
  <header class="topbar">
    <div class="logo">G</div>
    <div class="brand">__TITLE__</div>
    <div class="spacer"></div>
    <nav class="nav"><a class="active" href="#">总览</a><a href="#">数据</a><a href="#">关于</a></nav>
  </header>
  <div class="wrap">
    <h1>__TITLE__</h1>
    <div class="sub">__SUBTYPE__ · 演示数据（仅用于跑通流程，非真实业务数据）</div>
    <div class="stats" id="stats"></div>
    <div class="grid">
      <div class="card">
        <h2>指标趋势</h2>
        <div class="bars" id="chart"></div>
      </div>
      <div class="card">
        <h2>数据录入</h2>
        <form id="form">
          <input id="f-name" placeholder="名称" required>
          <input id="f-val" type="number" placeholder="数值" required>
          <button type="submit">添加</button>
        </form>
        <table>
          <thead><tr><th>名称</th><th>数值</th><th>状态</th></tr></thead>
          <tbody id="tbody"></tbody>
        </table>
      </div>
    </div>
  </div>
  <div class="foot">__TITLE__ · 由 gradswarm 生成</div>
<script>
  var SEED = __SEED__;
  function mulberry32(a){return function(){a|=0;a=a+0x6D2B79F5|0;var t=Math.imul(a^a>>>15,1|a);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296;};}
  var rnd = mulberry32(SEED);
  var labels = ['1月','2月','3月','4月','5月','6月','7月','8月'];
  var items = labels.map(function(l,i){ return {name:l, value:Math.round(30 + rnd()*70)}; });
  var total = items.reduce(function(s,x){return s+x.value;},0);
  var avg = Math.round(total/items.length);
  var max = Math.max.apply(null, items.map(function(x){return x.value;}));
  function render(){
    document.getElementById('stats').innerHTML =
      '<div class="stat"><div class="k">总计</div><div class="v">'+total+'<span>项</span></div></div>'+
      '<div class="stat"><div class="k">均值</div><div class="v">'+avg+'<span>/月</span></div></div>'+
      '<div class="stat"><div class="k">峰值</div><div class="v">'+max+'<span>最高</span></div></div>'+
      '<div class="stat"><div class="k">样本</div><div class="v">'+items.length+'<span>条</span></div></div>';
    document.getElementById('chart').innerHTML = items.map(function(x){
      var h = Math.round(x.value/max*100);
      return '<div class="bar" style="height:'+h+'%"><span class="lb">'+x.name+'</span></div>';
    }).join('');
    document.getElementById('tbody').innerHTML = items.map(function(x){
      return '<tr><td>'+x.name+'</td><td>'+x.value+'</td><td><span class="tag">正常</span></td></tr>';
    }).join('');
  }
  document.getElementById('form').addEventListener('submit', function(e){
    e.preventDefault();
    var n = document.getElementById('f-name').value.trim();
    var v = parseInt(document.getElementById('f-val').value,10);
    if(!n || isNaN(v)) return;
    items.push({name:n, value:v});
    total += v; avg = Math.round(total/items.length);
    max = Math.max.apply(null, items.map(function(x){return x.value;}));
    render(); this.reset();
  });
  render();
</script>
</body>
</html>
'''

WEB_SERVER_TEMPLATE = r'''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""__TITLE__ —— 零依赖静态服务（演示用）。

启动后浏览器打开 http://127.0.0.1:PORT 即可查看 __TITLE__。
仅用于跑通流程与截图，非生产环境。
"""
import os
import sys
from http.server import HTTPServer, SimpleHTTPRequestHandler

PORT = int(os.environ.get("PORT", "8766"))
ROOT = os.path.dirname(os.path.abspath(__file__))


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print(f"[web] 服务已启动：http://127.0.0.1:{PORT}  （目录 {ROOT}）")
    print(f"[web] 按 Ctrl+C 停止。")
    HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
'''


# --------------------------------------------------------------------------- #
# ic：简化 RISC-V 三级流水核 + testbench（可综合 / 可仿真）
# --------------------------------------------------------------------------- #
IC_CORE_TEMPLATE = r'''// __TITLE__
// 简化三级流水 RISC-V 核（教学演示，可综合；非完整 RISC-V 实现）。
// 流水级：取指(IF) -> 译码(ID) -> 执行(EX)。
`timescale 1ns/1ps

module riscv_core #(
    parameter DATA_W = 32,
    parameter ADDR_W = 10
)(
    input  wire                 clk,
    input  wire                 rst_n,
    // 指令存储器（组合读，演示用）
    input  wire [DATA_W-1:0]    imem_rdata,
    output wire [ADDR_W-1:0]    imem_addr,
    // 数据存储器
    input  wire [DATA_W-1:0]    dmem_rdata,
    output wire                 dmem_we,
    output wire [ADDR_W-1:0]    dmem_addr,
    output wire [DATA_W-1:0]    dmem_wdata
);

    // ---- 取指级 ----
    reg  [ADDR_W-1:0] pc;
    reg  [DATA_W-1:0] if_instr;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            pc <= 0;
            if_instr <= 0;
        end else begin
            pc <= pc + 1;
            if_instr <= imem_rdata;
        end
    end
    assign imem_addr = pc;

    // ---- 译码级 ----
    reg  [DATA_W-1:0] id_instr;
    reg  [ADDR_W-1:0] id_pc;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            id_instr <= 0;
            id_pc    <= 0;
        end else begin
            id_instr <= if_instr;
            id_pc    <= pc;
        end
    end

    wire [6:0]  opcode = id_instr[6:0];
    wire [4:0]  rd     = id_instr[11:7];
    wire [4:0]  rs1    = id_instr[19:15];
    wire [4:0]  rs2    = id_instr[24:20];
    wire [2:0]  funct3 = id_instr[14:12];
    wire [6:0]  funct7 = id_instr[31:25];

    // 寄存器堆
    reg [DATA_W-1:0] rf [0:31];
    integer i;

    // ---- 执行级 ----
    reg [DATA_W-1:0] ex_result;
    reg              ex_we;
    reg [ADDR_W-1:0] ex_addr;
    reg [DATA_W-1:0] ex_wdata;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            ex_result <= 0;
            ex_we     <= 0;
            ex_addr   <= 0;
            ex_wdata  <= 0;
            for (i = 0; i < 32; i = i + 1) rf[i] <= 0;
        end else begin
            ex_we    <= 0;
            ex_addr  <= 0;
            ex_wdata <= 0;
            case (opcode)
                7'b0110011: begin // R 型：ADD/SUB/AND/OR
                    case (funct3)
                        3'b000: ex_result <= (funct7[5] ? rf[rs1] - rf[rs2] : rf[rs1] + rf[rs2]);
                        3'b111: ex_result <= rf[rs1] & rf[rs2];
                        3'b110: ex_result <= rf[rs1] | rf[rs2];
                        default: ex_result <= 0;
                    endcase
                    if (rd != 0) rf[rd] <= ex_result;
                end
                7'b0010011: begin // I 型：ADDI/ANDI
                    if (funct3 == 3'b000) ex_result <= rf[rs1] + $signed(id_instr[31:20]);
                    else if (funct3 == 3'b111) ex_result <= rf[rs1] & {20'b0, id_instr[31:20]};
                    if (rd != 0) rf[rd] <= ex_result;
                end
                7'b0000011: begin // LOAD（简化，忽略地址偏移）
                    ex_we    <= 0;
                    ex_addr  <= rf[rs1][ADDR_W-1:0];
                    ex_result <= dmem_rdata;
                    if (rd != 0) rf[rd] <= dmem_rdata;
                end
                7'b0100011: begin // STORE（简化）
                    ex_we    <= 1;
                    ex_addr  <= rf[rs1][ADDR_W-1:0];
                    ex_wdata <= rf[rs2];
                end
                default: ex_result <= 0;
            endcase
        end
    end

    assign dmem_we    = ex_we;
    assign dmem_addr  = ex_addr;
    assign dmem_wdata = ex_wdata;

endmodule
'''

IC_TB_TEMPLATE = r'''// __TITLE__ —— testbench
`timescale 1ns/1ps

module tb;
    reg  clk;
    reg  rst_n;
    reg  [31:0] imem [0:63];
    reg  [31:0] imem_rdata;
    wire [9:0]  imem_addr;
    reg  [31:0] dmem_rdata;
    wire        dmem_we;
    wire [9:0]  dmem_addr;
    wire [31:0] dmem_wdata;

    riscv_core dut (
        .clk(clk), .rst_n(rst_n),
        .imem_rdata(imem_rdata), .imem_addr(imem_addr),
        .dmem_rdata(dmem_rdata), .dmem_we(dmem_we),
        .dmem_addr(dmem_addr), .dmem_wdata(dmem_wdata)
    );

    // 载入演示程序：ADDI x1,x0,5; ADDI x2,x0,7; ADD x3,x1,x2
    initial begin
        imem[0] = 32'h00500093; // addi x1, x0, 5
        imem[1] = 32'h00700113; // addi x2, x0, 7
        imem[2] = 32'h002081b3; // add  x3, x1, x2
        imem[3] = 32'h00000013; // nop
        dmem_rdata = 0;
    end

    always #5 clk = ~clk;
    initial begin
        clk = 0; rst_n = 0;
        #12 rst_n = 1;
        #200 begin
            $display("$finish called at %0t", $realtime);
            $finish;
        end
    end

    always @(posedge clk) begin
        imem_rdata <= imem[imem_addr];
        if (dmem_we)
            $display("[TB] 周期 %0t：STORE addr=%0d data=%0d", $time, dmem_addr, dmem_wdata);
    end

    initial begin
        $dumpfile("wave.vcd");
        $dumpvars(0, tb);
        $display("[TB] 波形已导出到 wave.vcd");
    end
endmodule
'''


# --------------------------------------------------------------------------- #
# 动态 IC 模板：DDS / UART（按题目关键词路由，不再只有 RISC-V）
# --------------------------------------------------------------------------- #
DDS_CORE_TEMPLATE = r'''// __TITLE__
// 参数化 DDS 直接数字频率合成器（教学演示，可综合，自包含无需外部存储器）。
`timescale 1ns/1ps

module dds_core #(
    parameter PHASE_W = 32,
    parameter ADDR_W  = 12,
    parameter DATA_W  = 8
)(
    input  wire                  clk,
    input  wire                  rst_n,
    input  wire [PHASE_W-1:0]    ftw,       // 频率控制字
    input  wire [1:0]            wave_sel,  // 0=三角 1=方波 2=正弦近似
    output reg  [DATA_W-1:0]     wave_out
);
    reg [PHASE_W-1:0] phase;
    wire [ADDR_W-1:0] addr;
    wire [DATA_W-1:0] amp;
    wire [DATA_W-1:0] tri_w;
    wire [DATA_W-1:0] sq_w;
    wire [DATA_W-1:0] sine_w;

    assign addr = phase[PHASE_W-1 -: ADDR_W];
    assign amp  = addr[ADDR_W-1 -: DATA_W];

    // 相位累加器
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) phase <= {PHASE_W{1'b0}};
        else        phase <= phase + ftw;
    end

    // 三角波 / 方波 / 正弦近似（自包含，不依赖外部 mem）
    assign tri_w  = addr[ADDR_W-1] ? ({DATA_W{1'b1}} - amp) : amp;
    assign sq_w   = addr[ADDR_W-1] ? {DATA_W{1'b1}} : {DATA_W{1'b0}};
    assign sine_w = tri_w ^ (amp >> 1);

    always @(*) begin
        case (wave_sel)
            2'd1: wave_out = sq_w;
            2'd2: wave_out = sine_w;
            default: wave_out = tri_w;
        endcase
    end
endmodule
'''

DDS_TB_TEMPLATE = r'''// __TITLE__ —— testbench
`timescale 1ns/1ps

module tb;
    reg clk;
    reg rst_n;
    reg [31:0] ftw;
    reg [1:0]  wave_sel;
    wire [7:0] wave_out;

    dds_core #(.PHASE_W(32), .ADDR_W(12), .DATA_W(8)) dut (
        .clk(clk), .rst_n(rst_n), .ftw(ftw),
        .wave_sel(wave_sel), .wave_out(wave_out)
    );

    always #5 clk = ~clk;
    initial begin
        clk = 0; rst_n = 0; ftw = 32'd85899; wave_sel = 0;
        #12 rst_n = 1;
        #400 begin
            $display("$finish called at %0t", $realtime);
            $finish;
        end
    end

    initial begin
        $dumpfile("wave.vcd");
        $dumpvars(0, tb);
        $display("[TB] DDS 仿真开始，波形导出 wave.vcd");
    end
endmodule
'''


UART_CORE_TEMPLATE = r'''// __TITLE__
// 参数化 UART 并转串发送器（教学演示，可综合，状态机实现）。
`timescale 1ns/1ps

module uart_core #(
    parameter CLKS_PER_BIT = 10
)(
    input  wire       clk,
    input  wire       rst_n,
    input  wire [7:0] tx_byte,
    input  wire       tx_start,
    output reg        tx,
    output reg        tx_busy
);
    localparam IDLE=0, START=1, DATA=2, STOP=3;
    reg [1:0] state;
    reg [15:0] clk_cnt;
    reg [2:0] bit_idx;
    reg [7:0] data_buf;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= IDLE; tx <= 1; tx_busy <= 0;
            clk_cnt <= 0; bit_idx <= 0; data_buf <= 0;
        end else begin
            case (state)
                IDLE: begin
                    tx <= 1; tx_busy <= 0; clk_cnt <= 0; bit_idx <= 0;
                    if (tx_start) begin
                        data_buf <= tx_byte; tx_busy <= 1; state <= START;
                    end
                end
                START: begin
                    tx <= 0;
                    if (clk_cnt == CLKS_PER_BIT-1) begin
                        clk_cnt <= 0; state <= DATA;
                    end else clk_cnt <= clk_cnt + 1;
                end
                DATA: begin
                    tx <= data_buf[bit_idx];
                    if (clk_cnt == CLKS_PER_BIT-1) begin
                        clk_cnt <= 0;
                        if (bit_idx == 7) begin bit_idx <= 0; state <= STOP; end
                        else bit_idx <= bit_idx + 1;
                    end else clk_cnt <= clk_cnt + 1;
                end
                STOP: begin
                    tx <= 1;
                    if (clk_cnt == CLKS_PER_BIT-1) begin
                        tx_busy <= 0; state <= IDLE;
                    end else clk_cnt <= clk_cnt + 1;
                end
            endcase
        end
    end
endmodule
'''

UART_TB_TEMPLATE = r'''// __TITLE__ —— testbench
`timescale 1ns/1ps

module tb;
    reg clk;
    reg rst_n;
    reg [7:0] tx_byte;
    reg tx_start;
    wire tx;
    wire tx_busy;

    uart_core #(.CLKS_PER_BIT(10)) dut (
        .clk(clk), .rst_n(rst_n), .tx_byte(tx_byte),
        .tx_start(tx_start), .tx(tx), .tx_busy(tx_busy)
    );

    always #5 clk = ~clk;
    initial begin
        clk = 0; rst_n = 0; tx_byte = 8'h55; tx_start = 0;
        #12 rst_n = 1;
        #20 tx_start = 1;
        #10 tx_start = 0;
        #1200 begin
            $display("$finish called at %0t", $realtime);
            $finish;
        end
    end

    initial begin
        $dumpfile("wave.vcd");
        $dumpvars(0, tb);
        $display("[TB] UART 发送仿真开始，波形导出 wave.vcd");
    end
endmodule
'''


def select_ic_kind(title: str) -> str:
    """按题目关键词识别 IC 工程类型；未命中时回退通用 RISC-V。"""
    if any(k in title for k in ("DDS", "频率合成", "信号发生器", "信号源", "波形")):
        return "dds"
    if any(k in title.upper() for k in ("UART", "串口", "串行通信")):
        return "uart"
    return "riscv"


def render_ic_core_by_kind(kind: str, title: str) -> str:
    if kind == "dds":
        return DDS_CORE_TEMPLATE.replace("__TITLE__", title)
    if kind == "uart":
        return UART_CORE_TEMPLATE.replace("__TITLE__", title)
    return render_ic_core(title)


def render_ic_tb_by_kind(kind: str, title: str) -> str:
    if kind == "dds":
        return DDS_TB_TEMPLATE.replace("__TITLE__", title)
    if kind == "uart":
        return UART_TB_TEMPLATE.replace("__TITLE__", title)
    return render_ic_tb(title)


def render_web_index(title: str, subtype: str, beauty: str, seed: int) -> str:
    """按美观程度选择主色，渲染 index.html。"""
    palette = {
        "minimal": ("#3b82f6", "#e8f1ff"),
        "modern": ("#6c5ce7", "#f0edff"),
        "premium": ("#8b5cf6", "#f3edff"),
    }
    primary, primary_soft = palette.get(beauty, palette["modern"])
    return (
        WEB_INDEX_TEMPLATE
        .replace("__TITLE__", title)
        .replace("__SUBTYPE__", subtype)
        .replace("__PRIMARY__", primary)
        .replace("__PRIMARY_SOFT__", primary_soft)
        .replace("__SEED__", str(seed))
    )


def render_web_server(title: str) -> str:
    return WEB_SERVER_TEMPLATE.replace("__TITLE__", title)


def render_ic_core(title: str) -> str:
    return IC_CORE_TEMPLATE.replace("__TITLE__", title)


def render_ic_tb(title: str) -> str:
    return IC_TB_TEMPLATE.replace("__TITLE__", title)

WEB_APP_TEMPLATE = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>__APP_NAME__</title>
<style>
  :root { --primary: __PRIMARY__; --primary-soft: __PRIMARY_SOFT__; --bg:#f7f8fa; --card:#fff; --text:#1a1a1a; --muted:#6b7280; --border:#e8eaed; }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; background: var(--bg); color: var(--text); }
  .topbar { display:flex; align-items:center; gap:16px; padding:14px 24px; background:var(--card); border-bottom:1px solid var(--border); position:sticky; top:0; z-index:10; }
  .logo { width:32px; height:32px; border-radius:8px; background:var(--primary); color:#fff; display:flex; align-items:center; justify-content:center; font-weight:700; font-size:12px; }
  .brand { font-weight:700; font-size:15px; }
  .spacer { flex:1; }
  .nav a { color:var(--muted); text-decoration:none; font-size:13px; margin-left:18px; }
  .nav a.active { color:var(--primary); font-weight:600; }
  .wrap { max-width:1080px; margin:0 auto; padding:24px; }
  h1 { font-size:20px; margin-bottom:4px; }
  .sub { color:var(--muted); font-size:13px; margin-bottom:22px; }
  .stats { display:grid; grid-template-columns:repeat(4,1fr); gap:14px; margin-bottom:22px; }
  .stat { background:var(--card); border:1px solid var(--border); border-radius:12px; padding:16px 18px; }
  .stat .k { color:var(--muted); font-size:12px; margin-bottom:8px; }
  .stat .v { font-size:24px; font-weight:700; }
  .stat .v span { font-size:12px; color:var(--primary); font-weight:600; margin-left:6px; }
  .grid { display:grid; grid-template-columns:1.4fr 1fr; gap:14px; align-items:start; }
  .card { background:var(--card); border:1px solid var(--border); border-radius:12px; padding:18px 20px; }
  .card h2 { font-size:14px; margin-bottom:14px; }
  .bars { display:flex; align-items:flex-end; gap:10px; height:190px; padding-top:10px; }
  .bar { flex:1; background:var(--primary-soft); border-radius:6px 6px 0 0; position:relative; min-height:4px; transition:height .4s; }
  .bar:hover { background:var(--primary); }
  .bar .lb { position:absolute; bottom:-20px; left:0; right:0; text-align:center; font-size:11px; color:var(--muted); }
  table { width:100%; border-collapse:collapse; font-size:13px; margin-top:14px; }
  th, td { text-align:left; padding:9px 10px; border-bottom:1px solid var(--border); }
  th { color:var(--muted); font-weight:600; font-size:12px; }
  .tag { display:inline-block; padding:2px 9px; border-radius:999px; font-size:11px; background:var(--primary-soft); color:var(--primary); }
  form { display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-top:6px; }
  .fld { display:flex; flex-direction:column; gap:4px; }
  .fld span { font-size:12px; color:var(--muted); }
  input { font:inherit; padding:8px 10px; border:1px solid var(--border); border-radius:8px; }
  input:focus { outline:none; border-color:var(--primary); }
  button { grid-column:1 / -1; padding:9px 14px; border:none; border-radius:8px; background:var(--primary); color:#fff; font-weight:600; cursor:pointer; }
  button:hover { opacity:.9; }
  .empty { color:var(--muted); font-size:13px; padding:14px 0; }
  .foot { text-align:center; color:var(--muted); font-size:12px; padding:26px; }
  @media (max-width:760px){ .stats{grid-template-columns:1fr 1fr;} .grid{grid-template-columns:1fr;} form{grid-template-columns:1fr;} }
</style>
</head>
<body>
  <header class="topbar">
    <div class="logo" aria-hidden="true">GS</div>
    <div class="brand">__APP_NAME__</div>
    <div class="spacer"></div>
    <nav class="nav">__NAV__</nav>
  </header>
  <div class="wrap">
    <h1>__APP_NAME__</h1>
    <div class="sub">__SUB__</div>
    <div class="stats" id="stats"></div>
    <div class="grid">
      <div class="card">
        <h2>__CHART_TITLE__</h2>
        <div class="bars" id="chart" role="img" aria-label="__CHART_TITLE__：近 8 周数量分布"></div>
      </div>
      <div class="card">
        <h2>__FORM_TITLE__</h2>
        <form id="form">__FORM_FIELDS__</form>
        <table>
          <thead><tr>__TABLE_HEAD__</tr></thead>
          <tbody id="tbody"></tbody>
        </table>
      </div>
    </div>
  </div>
  <div class="foot">__APP_NAME__ · 演示数据（非真实业务数据）· 由 gradswarm 生成</div>
<script>
  var SEED = __SEED__;
  var STATS = __STATS__;
  var COLUMNS = __COLUMNS__;
  var FIELDS = __FIELDS__;
  var ROWS = __ROWS__;
  var LABELS = __LABELS__;
  var VALUES = __VALUES__;
  function mulberry32(a){return function(){a|=0;a=a+0x6D2B79F5|0;var t=Math.imul(a^a>>>15,1|a);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296;};}
  var rnd = mulberry32(SEED);
  if (!VALUES || !VALUES.length) {
    VALUES = LABELS.map(function(){ return Math.round(10 + rnd()*40); });
  }
  function esc(s){ return String(s == null ? "" : s).replace(/[&<>"]/g, function(c){ return ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;"})[c]; }); }
  function render(){
    var maxV = Math.max.apply(null, VALUES.concat([1]));
    document.getElementById('stats').innerHTML = STATS.map(function(s){
      return '<div class="stat"><div class="k">'+esc(s.label)+'</div><div class="v">'+esc(s.value)+'<span>'+esc(s.unit || "")+'</span></div></div>';
    }).join('');
    document.getElementById('chart').innerHTML = LABELS.map(function(l,i){
      var h = Math.round(VALUES[i]/maxV*100);
      return '<div class="bar" style="height:'+h+'%"><span class="lb">'+esc(l)+'</span></div>';
    }).join('');
    var tbody = document.getElementById('tbody');
    if (!ROWS.length) { tbody.innerHTML = '<tr><td class="empty" colspan="'+COLUMNS.length+'">暂无记录，使用右侧表单新增一条。</td></tr>'; return; }
    tbody.innerHTML = ROWS.map(function(row){
      return '<tr>' + COLUMNS.map(function(c){
        var v = row[c.key];
        var isStatus = /状态|status/i.test(c.key + c.label);
        return '<td>' + (isStatus ? '<span class="tag">'+esc(v)+'</span>' : esc(v)) + '</td>';
      }).join('') + '</tr>';
    }).join('');
  }
  document.getElementById('form').addEventListener('submit', function(e){
    e.preventDefault();
    var row = {};
    var missing = false;
    FIELDS.forEach(function(f){
      var el = document.getElementById('f-' + f.key);
      var v = el ? el.value.trim() : "";
      if (f.required && !v) missing = true;
      row[f.key] = v;
    });
    if (missing) return;
    ROWS.unshift(row);
    render();
    this.reset();
  });
  render();
</script>
</body>
</html>
'''


def render_web_app(spec: dict, beauty: str, seed: int) -> str:
    """按业务规格渲染单文件前端：表头、字段、示例行都来自 spec，而非写死“名称/数值”。"""
    import json as _json

    palette = {
        "minimal": ("#3b82f6", "#e8f1ff"),
        "modern": ("#6c5ce7", "#f0edff"),
        "premium": ("#8b5cf6", "#f3edff"),
    }
    primary, primary_soft = palette.get(beauty, palette["modern"])

    columns = spec.get("columns") or []
    fields = spec.get("form_fields") or []
    nav = "".join(
        f'<a class="{"active" if i == 0 else ""}" href="#">{item}</a>'
        for i, item in enumerate(spec.get("nav") or ["总览"])
    )
    form_fields = "".join(
        f'<label class="fld"><span>{f.get("label", f.get("key"))}</span>'
        f'<input id="f-{f.get("key")}" name="{f.get("key")}" placeholder="{f.get("placeholder", "")}"'
        f'{" required" if f.get("required", True) else ""}></label>'
        for f in fields
    )
    table_head = "".join(f"<th>{c.get('label', c.get('key'))}</th>" for c in columns)

    def j(value) -> str:
        return _json.dumps(value, ensure_ascii=False)

    return (
        WEB_APP_TEMPLATE
        .replace("__APP_NAME__", spec.get("app_name", "网页应用"))
        .replace("__SUB__", spec.get("subtitle", "演示数据（仅用于跑通流程，非真实业务数据）"))
        .replace("__NAV__", nav)
        .replace("__CHART_TITLE__", spec.get("chart_title", "近 8 周趋势"))
        .replace("__FORM_TITLE__", spec.get("form_title", "新增记录"))
        .replace("__FORM_FIELDS__", form_fields)
        .replace("__TABLE_HEAD__", table_head)
        .replace("__PRIMARY__", primary)
        .replace("__PRIMARY_SOFT__", primary_soft)
        .replace("__STATS__", j(spec.get("stats") or []))
        .replace("__COLUMNS__", j(columns))
        .replace("__FIELDS__", j(fields))
        .replace("__ROWS__", j(spec.get("rows") or []))
        .replace("__LABELS__", j(spec.get("chart_labels") or []))
        .replace("__VALUES__", j(spec.get("chart_values") or []))
        .replace("__SEED__", str(seed))
    )
