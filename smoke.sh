#!/usr/bin/env bash
# registry MCP 冒烟: 全只读 + 一次永久有效的拒因回传(E999 断号), 真库零写入
# MCP stdio 坑: 尾部 sleep 保持 stdin, 否则 server 在 tools/call 完成前 EOF 死掉
# 指到沙盒跑写路径: MSYS2_ENV_CONV_EXCL=REG_BASE REG_BASE=/tmp/registry-append-sb ./smoke.sh
set -u
cd "$(dirname "$0")"
out=$({ tr -d '\r' <<'J'
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"smoke","version":"0"}}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/list"}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"next_e_number","arguments":{}}}
{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"registry_spec","arguments":{}}}
{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"check_registry","arguments":{}}}
{"jsonrpc":"2.0","id":6,"method":"tools/call","params":{"name":"append_evidence","arguments":{"e":["E999","2026-12-04","smoke","断号拒因回传验证","-","-","-","-","-","-","-","-"]}}}
J
sleep 20; } | .venv/Scripts/python.exe server.py)
echo "$out" | tail -6
echo "$out" | grep -q '"isError":true' && { echo 'SMOKE FAIL: 工具抛错'; exit 1; }
echo "$out" | grep -q 'ALL CHECKS PASSED' || { echo 'SMOKE FAIL: checker 不绿'; exit 1; }
echo "$out" | grep -q 'E 编号断裂' || { echo 'SMOKE FAIL: 拒因未回传'; exit 1; }
echo 'SMOKE OK'
