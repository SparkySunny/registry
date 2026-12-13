#!/usr/bin/env python3
"""registry MCP — 六表落表(agent 只传行数据,校验/编号/回滚全在目标工作目录的 CLI)

架构: Claude Code --stdio--> 本进程 --REG_SSH_TARGET=local 时本机直跑, 否则 ssh--> python -I <REG_BASE>/tools/append_evidence.py
逻辑真值=目标工作目录的 CLI(28 用例电池),本层零复刻零放宽——参数原样转发,拒因原样回传。
六表写入仅此一条路;手改 registry/*.csv 即违规(基线 checker 会红)。
换目标=改两侧 .mcp.json 的 REG_BASE 一行(本进程无任何目标名硬编码)。
跨目标隔离: BASE 指向哪, checker 就是那目录自己的(自定位); 目标目录不带
append_evidence.py 时写侧干净拒因(设计内), 读侧 check_registry 照常。
"""
import json, os, shutil, subprocess, sys, threading
from mcp.server.mcpserver import MCPServer

SSH_TARGET = os.environ.get('REG_SSH_TARGET', 'kali')   # 宿主机 ~/.ssh/config 别名; =local 时 REG_BASE 在本机, CLI 本机直跑不 ssh
BASE = os.environ.get('REG_BASE', '/home/kali/engagement')   # 当前目标工作目录
APPEND, CHECKER = BASE + '/tools/append_evidence.py', BASE + '/tools/check_registry.py'
# 优先钉死 Git 版 ssh: Windows PATH 会捡到 System32 内置 9.5, 它在无控制台 sshd 会话里连 -G 都挂死(实测);
# 无该路径的部署(env 未设)按 PATH 解析, 兜底原样回传路径便于诊断
_PINNED_SSH = 'E:/environment/PortableGit/usr/bin/ssh.exe'
SSH_EXE = (os.environ.get('REG_SSH_EXE')
           or (_PINNED_SSH if os.path.exists(_PINNED_SSH) else shutil.which('ssh') or _PINNED_SSH))
SSH = [SSH_EXE, '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=accept-new',
       '-o', 'LogLevel=ERROR', '-o', 'ConnectTimeout=10']

_APPEND_LOCK = threading.Lock()   # agent 会并行发工具调用; 唯一写路径串行化, 免得两次追加互撞


def _ssh(args, stdin_text=None, timeout=240):
    # payload 走 stdin 不走 argv——绕开全部跨 shell 引号地狱;拒因(中文)UTF-8 透传
    if SSH_TARGET == 'local' and args and not os.path.exists(args[0]):
        # 设计内拒因(跨目标隔离): REG_BASE 指向的目标目录没带这个 CLI
        return 2, '', ('目标目录未带该 CLI: %s 不存在(隔离态设计内)。'
                       '目标自带 tools/ 即接入; 读侧 check_registry 不受影响。' % args[0])
    if SSH_TARGET == 'local':
        # REG_BASE 在本机: append/checker CLI 直跑(同 venv python -I), 免 ssh 免无控制台 sshd 问题
        # -X utf8: Windows 管道默认 cp936, CLI 中文拒因经本进程 utf-8 解码会 mojibake; Linux 无害
        cmd = [sys.executable, '-I', '-X', 'utf8'] + args
    else:
        if not os.path.exists(SSH_EXE):
            return 127, '', 'ssh 不存在: %r (设 REG_SSH_EXE 覆盖)' % SSH_EXE
        cmd = SSH + [SSH_TARGET, 'python3 -I ' + ' '.join(args)]
    try:
        r = subprocess.run(cmd, input=stdin_text, capture_output=True,
                           encoding='utf-8', errors='replace', timeout=timeout)
    except subprocess.TimeoutExpired:
        return 124, '', 'ssh 超时(%ss): %s' % (timeout, args[0])
    return r.returncode, (r.stdout or '').strip(), (r.stderr or '').strip()


def _fmt(rc, out, err):
    # 拒因在 stderr(REJECTED/已回滚),成功摘要在 stdout——两头都给 agent 看
    return 'exit=%d\n%s%s' % (rc, out, ('\n[stderr]\n' + err) if err else '')


def next_e_number():
    """下一个可用证据编号(全局 max+1)。"""
    rc, out, err = _ssh([APPEND, '--e-number'])
    return _fmt(rc, out, err) if rc else out


def registry_spec():
    """四张 CSV 的列定义+当前行数+下一个 E 编号(payload 构造前速查)。"""
    rc, out, err = _ssh([APPEND, '--spec'])
    return _fmt(rc, out, err) if rc else out


def check_registry():
    """跑六表全量体检(只读)。append_evidence 自带追加前后双跑,此工具用于独立复核。"""
    rc, out, err = _ssh([CHECKER])
    return _fmt(rc, out, err)


def append_evidence(e: list[str] | None = None, es: list[list[str]] | None = None,
                     t5: list[str] | None = None,
                     t2: list[str] | None = None, t2s: list[list[str]] | None = None,
                     t3: list[str] | None = None, t3s: list[list[str]] | None = None,
                     dry_run: bool = False) -> str:
    """T6/T5/T2/T3 追加(唯一写路径,只增不改)。e|es、t2|t2s、t3|t3s 各自二选一,可任意组合。
列布局(字段数硬校验,拒因按列名对齐):
  e/es   T6 12 列: E编号,日期(YYYY-MM-DD),资产,目标,探针原文,位置,响应形态,判定,判定依据,置信度,证据,备注
  t5     T5  9 列: 日期,批次/脚本,目标,探针,结果,结论收获,证据,状态,证据链(E区间,须覆盖本批全部新 E)
  t2/t2s T2 16 列: 域名,路径,HTTP方法,Action,方法名,模块,业务名,gnmkdm,授权性质,发现深度,来源,状态,错误形状,参数摘要,证据,安全备注
  t3/t3s T3 10 列: 接口路径,参数名,位置,必填,类型格式,示例值,进SQL,测试状态,证据,备注
E编号 取 next_e_number() 输出,不脑补不跳号;表内 E 引用只能指已存在或本批 E。
CLI 侧: 基线绿才追加,追加后自动跑 checker,失败按字节回滚(含 README 行数声明)。
dry_run=True 全量校验但不落盘(先试跑再落表)。"""
    if e is not None and es is not None:
        return 'MCP-REJECTED: e 与 es 二选一'
    if t2 is not None and t2s is not None:
        return 'MCP-REJECTED: t2 与 t2s 二选一'
    if t3 is not None and t3s is not None:
        return 'MCP-REJECTED: t3 与 t3s 二选一'
    payload = {k: v for k, v in (('e', e), ('es', es), ('t5', t5), ('t2', t2),
                                 ('t2s', t2s), ('t3', t3), ('t3s', t3s)) if v is not None}
    if not payload:
        return 'MCP-REJECTED: 至少一项 e/es/t5/t2/t2s/t3/t3s'
    args = [APPEND] + (['--dry-run'] if dry_run else [])
    with _APPEND_LOCK:
        rc, out, err = _ssh(args, json.dumps(payload, ensure_ascii=False))
    return _fmt(rc, out, err)


server = MCPServer(name='registry',
                   description='registry 六表落表：追加/编号/规格/体检。agent 只传行数据，校验与回滚在目标工作目录的 CLI。')

server.add_tool(next_e_number, name='next_e_number',
                description='下一个可用证据编号(全局 max+1)。构造 T6 行前必取；只增不改。')
server.add_tool(registry_spec, name='registry_spec',
                description='四张 CSV 列定义+当前行数+下一个 E 编号。构造 payload 前的速查。')
server.add_tool(check_registry, name='check_registry',
                description='六表全量体检(只读)。独立复核基线是否绿；追加工具自带前后双跑。')
server.add_tool(append_evidence, name='append_evidence',
                description='T6/T5/T2/T3 追加(唯一写路径,只增不改)。列布局与 E 编号规则见工具 docstring；dry_run 可先试跑。拒因按列名对齐。')

if __name__ == '__main__':
    import asyncio
    asyncio.run(server.run_stdio_async())
