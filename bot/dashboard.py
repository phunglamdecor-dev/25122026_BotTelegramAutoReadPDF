import os
import re
from datetime import datetime
from flask import Flask, render_template_string, jsonify, request

from bot.logger import LOG_FILE, LOG_DIR
from bot import config

app = Flask(__name__)

LOG_PATTERN = re.compile(
    r"^(?P<time>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) \| "
    r"(?P<level>\w+) \| (?P<name>[\w.]+) \| (?P<msg>.*)$"
)

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Telegram PDF Bot - Giam sat</title>
<style>
    * { box-sizing: border-box; }
    body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; margin: 0; padding: 0; background: #f5f7fa; color: #333; }
    .header { background: #2c3e50; color: #fff; padding: 16px 24px; display: flex; justify-content: space-between; align-items: center; }
    .header h1 { margin: 0; font-size: 20px; }
    .status { display: flex; gap: 12px; align-items: center; }
    .badge { padding: 4px 10px; border-radius: 12px; font-size: 12px; font-weight: bold; }
    .badge.online { background: #27ae60; color: #fff; }
    .badge.offline { background: #e74c3c; color: #fff; }
    .container { padding: 24px; max-width: 1200px; margin: 0 auto; }
    .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; margin-bottom: 24px; }
    .stat-card { background: #fff; border: 1px solid #e1e4e8; border-radius: 8px; padding: 16px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
    .stat-card .value { font-size: 28px; font-weight: bold; color: #2c3e50; }
    .stat-card .label { font-size: 13px; color: #6b7280; margin-top: 4px; }
    .log-section { background: #fff; border: 1px solid #e1e4e8; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); overflow: hidden; }
    .log-header { background: #f8f9fa; padding: 12px 20px; border-bottom: 1px solid #e1e4e8; display: flex; justify-content: space-between; align-items: center; }
    .log-header h2 { margin: 0; font-size: 16px; font-weight: 600; color: #2c3e50; }
    .controls { display: flex; gap: 8px; }
    .btn { padding: 6px 12px; font-size: 12px; border: 1px solid #d1d5db; background: #fff; border-radius: 4px; cursor: pointer; }
    .btn:hover { background: #f3f4f6; }
    .btn.primary { background: #2c3e50; color: #fff; border-color: #2c3e50; }
    .btn.primary:hover { background: #34495e; }
    table { width: 100%; border-collapse: collapse; font-size: 13px; }
    th { background: #f1f3f5; text-align: left; padding: 10px 20px; font-weight: 600; color: #4b5563; border-bottom: 1px solid #e1e4e8; white-space: nowrap; }
    td { padding: 10px 20px; border-bottom: 1px solid #f1f3f5; vertical-align: top; }
    tr:hover { background: #f9fafb; }
    .time { font-family: monospace; color: #6b7280; white-space: nowrap; }
    .level { font-weight: bold; text-transform: uppercase; font-size: 11px; padding: 2px 6px; border-radius: 4px; color: #fff; }
    .level.INFO { background: #3b82f6; }
    .level.WARNING { background: #f59e0b; }
    .level.ERROR { background: #ef4444; }
    .level.DEBUG { background: #6b7280; }
    .message { white-space: pre-wrap; word-break: break-word; }
    .empty { text-align: center; padding: 40px; color: #6b7280; }
    .refresh-info { font-size: 12px; color: #6b7280; margin-top: 8px; }
    @media (max-width: 768px) { .container { padding: 12px; } td, th { padding: 8px 12px; } }
</style>
</head>
<body>
<div class="header">
    <h1>🤖 Telegram PDF Bot - Giam sat hoat dong</h1>
    <div class="status">
        <span class="badge online">● ONLINE</span>
        <span id="serverTime"></span>
    </div>
</div>
<div class="container">
    <div class="stats">
        <div class="stat-card">
            <div class="value" id="statTotal">{{ stats.total }}</div>
            <div class="label">Tong tin nhan PDF da nhan</div>
        </div>
        <div class="stat-card">
            <div class="value" id="statSuccess">{{ stats.success }}</div>
            <div class="label">Tom tat thanh cong</div>
        </div>
        <div class="stat-card">
            <div class="value" id="statError">{{ stats.error }}</div>
            <div class="label">Loi xu ly</div>
        </div>
        <div class="stat-card">
            <div class="value" id="statScan">{{ stats.scan }}</div>
            <div class="label">PDF khong co text layer</div>
        </div>
    </div>

    <div class="log-section">
        <div class="log-header">
            <h2>Lich su hoat dong (log)</h2>
            <div class="controls">
                <button class="btn primary" onclick="refreshLogs()">Lam moi</button>
                <button class="btn" onclick="clearFilter()">Loc tat ca</button>
                <select id="levelFilter" onchange="filterLogs()" style="padding:6px 10px; font-size:12px; border:1px solid #d1d5db; border-radius:4px; background:#fff;">
                    <option value="">Tat ca muc do</option>
                    <option value="INFO">INFO</option>
                    <option value="WARNING">WARNING</option>
                    <option value="ERROR">ERROR</option>
                    <option value="DEBUG">DEBUG</option>
                </select>
            </div>
        </div>
        <div class="refresh-info">Tu dong cap nhat moi 5 giay | Log file: <code>{{ log_file }}</code></div>
        <table id="logTable">
            <thead>
                <tr>
                    <th style="width:160px;">Thoi gian</th>
                    <th style="width:90px;">Muc do</th>
                    <th style="width:180px;">Bo phan</th>
                    <th>Thong diep</th>
                </tr>
            </thead>
            <tbody id="logBody">
                {% for entry in logs %}
                <tr class="log-row" data-level="{{ entry.level }}">
                    <td class="time">{{ entry.time }}</td>
                    <td><span class="level {{ entry.level }}">{{ entry.level }}</span></td>
                    <td>{{ entry.name }}</td>
                    <td class="message">{{ entry.msg }}</td>
                </tr>
                {% endfor %}
            </tbody>
        </table>
    </div>
</div>
<script>
    function formatLevelClass(level) { return level.toLowerCase(); }
    async function refreshLogs() {
        const res = await fetch('/api/logs?level=' + document.getElementById('levelFilter').value);
        const data = await res.json();
        const tbody = document.getElementById('logBody');
        tbody.innerHTML = '';
        if (data.logs.length === 0) {
            tbody.innerHTML = '<tr><td colspan="4" class="empty">Khong co nhat ki hoat dong</td></tr>';
            return;
        }
        data.logs.forEach(entry => {
            const tr = document.createElement('tr');
            tr.className = 'log-row';
            tr.setAttribute('data-level', entry.level);
            tr.innerHTML = '<td class="time">' + escapeHtml(entry.time) + '</td>' +
                '<td><span class="level ' + entry.level + '">' + escapeHtml(entry.level) + '</span></td>' +
                '<td>' + escapeHtml(entry.name) + '</td>' +
                '<td class="message">' + escapeHtml(entry.msg) + '</td>';
            tbody.appendChild(tr);
        });
        document.getElementById('statTotal').textContent = data.stats.total;
        document.getElementById('statSuccess').textContent = data.stats.success;
        document.getElementById('statError').textContent = data.stats.error;
        document.getElementById('statScan').textContent = data.stats.scan;
    }
    function filterLogs() { refreshLogs(); }
    function clearFilter() { document.getElementById('levelFilter').value = ''; refreshLogs(); }
    function escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }
    setInterval(refreshLogs, 5000);
    setInterval(() => {
        const now = new Date();
        document.getElementById('serverTime').textContent = now.toLocaleString('vi-VN');
    }, 1000);
    refreshLogs();
</script>
</body>
</html>
"""


def _parse_log_file(limit: int = 200, level_filter: str = ""):
    """Doc file log va tra ve danh sach cac dong da giai ma."""
    entries = []
    stats = {"total": 0, "success": 0, "error": 0, "scan": 0}

    if not os.path.exists(LOG_FILE):
        return entries, stats

    try:
        with open(LOG_FILE, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except OSError:
        return entries, stats

    # Lay cac dong cuoi cung
    for line in reversed(lines):
        line = line.strip()
        if not line:
            continue
        m = LOG_PATTERN.match(line)
        if not m:
            continue
        level = m.group("level")
        msg = m.group("msg")

        if level_filter and level != level_filter:
            continue

        stats["total"] += 1
        if "TOM TAT" in msg and "thanh_cong" in msg:
            stats["success"] += 1
        if "LOI" in msg or level == "ERROR":
            stats["error"] += 1
        if "TRICH XUAT TEXT RONG" in msg or "PDF khong co text layer" in msg:
            stats["scan"] += 1

        entries.append({
            "time": m.group("time"),
            "level": level,
            "name": m.group("name"),
            "msg": msg,
        })

        if len(entries) >= limit:
            break

    entries.reverse()
    return entries, stats


@app.route("/")
def index():
    level_filter = request.args.get("level", "")
    logs, stats = _parse_log_file(limit=300, level_filter=level_filter)
    return render_template_string(
        HTML_TEMPLATE,
        logs=logs,
        stats=stats,
        log_file=LOG_FILE,
    )


@app.route("/api/logs")
def api_logs():
    level_filter = request.args.get("level", "")
    logs, stats = _parse_log_file(limit=300, level_filter=level_filter)
    return jsonify({"logs": logs, "stats": stats})


def run_dashboard(host: str = "127.0.0.1", port: int = 5000, debug: bool = False):
    """Chay dashboard giao dien web de giam sat bot."""
    os.makedirs(LOG_DIR, exist_ok=True)
    app.run(host=host, port=port, debug=debug)


if __name__ == "__main__":
    run_dashboard()
