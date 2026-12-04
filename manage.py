"""Run Tally without Docker. Needs `pip install -r requirements.txt` and a .env file.

    python manage.py initdb            create the database with its schema and sample data
    python manage.py initdb --reset    delete it first and start again
    python manage.py run               start all four services (ports 8001-8004)
    python manage.py test              run every test suite
"""

import argparse
import os
import secrets
import subprocess
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg import sql
from sqlalchemy.engine import URL, make_url

ROOT = Path(__file__).resolve().parent
SERVICES = {"auth": 8001, "inventory": 8002, "transactions": 8003, "analytics": 8004}


def admin_url() -> URL:
    url = os.environ.get("ADMIN_DATABASE_URL")
    if not url:
        sys.exit("ADMIN_DATABASE_URL is not set. Copy .env.example to .env first.")
    return make_url(url)


def connect(url: URL) -> psycopg.Connection:
    return psycopg.connect(url.render_as_string(hide_password=False), autocommit=True)


def service_env(service: str) -> dict[str, str]:
    """Each service uses its own database login, created by db/local/dev_logins.sql."""
    default = admin_url().set(username=f"tally_{service}", password="tally")
    url = os.environ.get(f"{service.upper()}_DATABASE_URL") or default.render_as_string(hide_password=False)
    return {**os.environ, "DATABASE_URL": url}


def initdb(reset: bool) -> None:
    url = admin_url()
    name = sql.Identifier(url.database)
    with connect(url.set(database="postgres")) as conn:
        if reset:
            conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", [url.database]).fetchone():
            conn.execute(sql.SQL("CREATE DATABASE {}").format(name))

    with connect(url) as conn:
        if conn.execute("SELECT to_regnamespace('accounts')").fetchone()[0]:
            sys.exit("The database is already set up. Use --reset to delete it and start again.")
        scripts = ["ddl.sql", "local/seed.sql"]
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 'tally_auth'").fetchone():
            scripts.insert(1, "local/dev_logins.sql")
        for script in scripts:
            conn.execute((ROOT / "db" / script).read_text())
    print(f"Database '{url.database}' is ready.")


def run() -> None:
    # All services must share one signing key. A generated one lasts until they stop.
    if not os.environ.get("JWT_SECRET"):
        os.environ["JWT_SECRET"] = secrets.token_urlsafe(48)
    processes = [
        subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)],
            cwd=ROOT / "services" / service,
            env=service_env(service),
        )
        for service, port in SERVICES.items()
    ]
    for service, port in SERVICES.items():
        print(f"{service:<13} http://localhost:{port}/docs", flush=True)
    try:
        for process in processes:
            process.wait()
    except KeyboardInterrupt:
        pass
    finally:
        for process in processes:
            process.terminate()


def test() -> None:
    admin = admin_url().render_as_string(hide_password=False)
    failed = []
    for name, folder in [("shared", "shared"), *((s, f"services/{s}") for s in SERVICES)]:
        print(f"== {name}", flush=True)
        env = {**service_env(name if name in SERVICES else "auth"), "TEST_ADMIN_DATABASE_URL": admin}
        if subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT / folder, env=env).returncode:
            failed.append(name)
    sys.exit(f"Failed: {', '.join(failed)}" if failed else 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("initdb").add_argument("--reset", action="store_true")
    commands.add_parser("run")
    commands.add_parser("test")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    if args.command == "initdb":
        initdb(args.reset)
    elif args.command == "run":
        run()
    else:
        test()
