"""One detached ConPTY owner per workspace terminal. IPC stays in the local data directory."""
import os
from pathlib import Path
import sqlite3
import sys
import time


def run(database, session):
    from winpty import PTY
    from winpty.enums import Backend

    db = sqlite3.connect(database, timeout=10)
    cwd, = db.execute("SELECT cwd FROM sessions WHERE id=?", (session,)).fetchone()
    last_heartbeat = 0
    last_trim = 0
    try:
        shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        pty = PTY(100, 30, backend=Backend.ConPTY)
        pty.spawn(str(shell), cmdline=" -NoLogo -NoProfile", cwd=cwd)
        while pty.isalive():
            output = pty.read(blocking=False)
            now = time.time()
            with db:
                if output:
                    db.execute("INSERT INTO output(session,data) VALUES(?,?)", (session, output))
                if now-last_heartbeat >= 1:
                    updated = db.execute("UPDATE sessions SET heartbeat=?,state='running' WHERE id=? AND state IN ('starting','running')", (now, session))
                    if not updated.rowcount:
                        db.execute("DELETE FROM output WHERE session=?", (session,))
                        return
                    last_heartbeat = now
                events = db.execute("SELECT seq,kind,data FROM inbox WHERE session=? ORDER BY seq LIMIT 64", (session,)).fetchall()
                if events:
                    db.execute("DELETE FROM inbox WHERE session=? AND seq<=?", (session,events[-1][0]))
                if output and now-last_trim > 10:
                    db.execute("DELETE FROM output WHERE session=? AND seq < (SELECT seq FROM output WHERE session=? ORDER BY seq DESC LIMIT 1 OFFSET 4095)", (session,session))
                    last_trim = now
            for _,kind,data in events:
                if kind == 'close':
                    return
                if kind == 'resize':
                    cols,rows = map(int,data.split(','))
                    pty.set_size(cols, rows)
                else:
                    pty.write(data)
            if not output:
                time.sleep(.035)
    except Exception as exc:
        with db:
            db.execute("INSERT INTO output(session,data) VALUES(?,?)", (session, str(exc)))
    finally:
        with db:
            db.execute("UPDATE sessions SET state='ended', heartbeat=? WHERE id=?", (time.time(),session))
            db.execute("DELETE FROM inbox WHERE session=?", (session,))
        db.close()


if __name__ == '__main__':
    run(sys.argv[1], int(sys.argv[2]))
