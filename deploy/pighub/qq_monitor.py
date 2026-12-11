"""Read-only QQ exit monitor. No login, restart, message send or file deletion."""
import json
import os
import subprocess
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(os.getenv('QQ_MONITOR_DIR', '/opt/qq-monitor/records'))
CONFIG = Path(os.getenv('QQ_ONEBOT_CONFIG', '/opt/napcat/config/onebot11.json'))
DIAGNOSTICS = Path(os.getenv('QQ_DIAGNOSTICS_PATH', '/opt/napcat/config/exit-diagnostics.jsonl'))
STATUS_URL = os.getenv('QQ_ONEBOT_STATUS_URL', 'http://127.0.0.1:3000/get_status')
CONTAINER_NAME = os.getenv('QQ_CONTAINER_NAME', 'napcat').strip() or 'napcat'
ONEBOT_TOKEN = os.getenv('QQ_BOT_TOKEN', '').strip()
LOCK = threading.Lock()
TZ = timezone(timedelta(hours=8))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, f"Redirect blocked: {msg}", headers, fp)


_OPENER = urllib.request.build_opener(_NoRedirect)


def write(event, **fields):
    now = datetime.now(TZ)
    row = dict(time=now.isoformat(), event=event, **fields)
    with LOCK:
        ROOT.mkdir(parents=True, exist_ok=True)
        with (ROOT / (now.strftime('%Y-%m-%d') + '.jsonl')).open('a', encoding='utf-8') as out:
            out.write(json.dumps(row, ensure_ascii=False) + '\n')


def snapshot():
    run = subprocess.run(['docker', 'inspect', CONTAINER_NAME], capture_output=True, text=True, timeout=10)
    run.check_returncode()
    obj = json.loads(run.stdout)[0]
    state = obj['State']
    return dict(container=obj['Id'], status=state['Status'], started=state['StartedAt'],
                finished=state['FinishedAt'], exit_code=state['ExitCode'],
                oom=state['OOMKilled'], restart_count=obj['RestartCount'], pid=state['Pid'])


def _resolve_token() -> str:
    if ONEBOT_TOKEN:
        return ONEBOT_TOKEN
    config = json.loads(CONFIG.read_text())
    server = next(s for s in config['network']['httpServers']
                  if s.get('enable') and str(s.get('port')) == '3000')
    return str(server.get('token', ''))


def probe():
    headers = {'Content-Type': 'application/json'}
    token = _resolve_token()
    if token:
        headers['Authorization'] = 'Bearer ' + token
    req = urllib.request.Request(STATUS_URL, data=b'{}', headers=headers)
    with _OPENER.open(req, timeout=5) as response:
        result = json.load(response)
    data = result.get('data') or {}
    return dict(online=data.get('online'), good=data.get('good'), retcode=result.get('retcode'))


def docker_event(raw):
    """Whitelist metadata, never log full Docker attributes or credentials."""
    attrs = raw.get('Actor', {}).get('Attributes', {})
    return dict(action=raw.get('Action', raw.get('status')), docker_time=raw.get('timeNano'),
                container=raw.get('Actor', {}).get('ID'), exit_code=attrs.get('exitCode'),
                signal=attrs.get('signal'))


def watch_events():
    while True:
        try:
            # A short replay window covers reconnect gaps; event timestamps expose duplicates.
            args = ['docker', 'events', '--since', str(int(time.time()) - 60),
                    '--filter', f'container={CONTAINER_NAME}', '--format', '{{json .}}']
            with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as child:
                write('event_stream_connected')
                for line in child.stdout:
                    try:
                        row = docker_event(json.loads(line))
                    except ValueError:
                        continue
                    if row['action'] in {'die', 'start', 'stop', 'restart', 'kill', 'oom', 'destroy', 'create'}:
                        write('docker_event', **row)
                child.wait()
        except Exception as exc:
            write('event_stream_error', error=type(exc).__name__)
        time.sleep(5)


def main():
    write('monitor_started')
    event_thread = threading.Thread(target=watch_events, daemon=True)
    event_thread.start()
    previous = None
    heartbeat = 0
    offset = 0
    while True:
        row = {}
        try:
            row['container'] = snapshot()
        except Exception as exc:
            row['container_error'] = type(exc).__name__
        try:
            row['qq'] = probe()
        except Exception as exc:
            row['qq'] = {'online': None, 'error': type(exc).__name__}
        now = time.monotonic()
        if row != previous or now - heartbeat >= 300:
            write('state_changed' if row != previous else 'heartbeat', **row)
            heartbeat = now
            previous = row
        try:
            # Read only new diagnostic bytes, bounded even if the producer grows unexpectedly.
            size = DIAGNOSTICS.stat().st_size
            if size < offset:
                offset = 0
            with DIAGNOSTICS.open('rb') as source:
                source.seek(max(offset, size - 65536))
                lines = source.read(65536).splitlines(keepends=True)
                offset = source.tell()
            for line in lines:
                if not line.endswith(b'\n'):
                    if len(line) < 65536:
                        offset -= len(line)
                    continue
                try:
                    item = json.loads(line)
                    allowed = {k: item[k] for k in ['time', 'event', 'code', 'pid', 'uptime', 'rss', 'stack'] if k in item}
                    write('qq_exit_diagnostic', diagnostic=allowed)
                except (ValueError, UnicodeError):
                    pass
            main.last_diag_error = None
        except OSError as exc:
            err_name = type(exc).__name__
            if err_name != getattr(main, 'last_diag_error', None):
                write('diagnostic_read_error', error=err_name)
                main.last_diag_error = err_name
        try:
            ROOT.mkdir(parents=True, exist_ok=True)
            status_path = ROOT / 'status.json'
            tmp_path = ROOT / f'.status.{os.getpid()}.tmp'
            tmp_path.write_text(
                json.dumps(dict(checked_at=datetime.now(TZ).isoformat(),
                                event_thread_alive=event_thread.is_alive(), **row),
                           ensure_ascii=False, indent=2),
                encoding='utf-8',
            )
            tmp_path.replace(status_path)
        except OSError as exc:
            write('status_write_error', error=type(exc).__name__)
        time.sleep(30)


if __name__ == '__main__':
    main()
