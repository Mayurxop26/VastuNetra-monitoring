"""Custom Flask CLI commands."""
import os

import click
from marshmallow import ValidationError

from .extensions import db
from .models import User
from .models.user import ROLE_ADMIN
from .schemas.auth import UserCreateSchema
from .services.auth_service import create_user, normalize_email


def register_cli(app):
    @app.cli.command("seed-admin")
    @click.option("--name", default=None, help="Admin name (default: ADMIN_NAME from .env)")
    @click.option("--email", default=None, help="Admin email (default: ADMIN_EMAIL from .env)")
    @click.option("--password", default=None, help="Admin password (default: ADMIN_PASSWORD from .env)")
    def seed_admin(name, email, password):
        """Create the first Admin user. Safe to run more than once."""
        name = name or os.getenv("ADMIN_NAME", "System Admin")
        email = email or os.getenv("ADMIN_EMAIL")
        password = password or os.getenv("ADMIN_PASSWORD")
        if not email or not password:
            raise click.ClickException("Set ADMIN_EMAIL and ADMIN_PASSWORD in .env or pass --email/--password.")

        existing = User.query.filter_by(email=normalize_email(email)).first()
        if existing:
            click.echo(f"User {existing.email} already exists (role: {existing.role}). Nothing to do.")
            return

        try:
            data = UserCreateSchema().load({"name": name, "email": email, "password": password, "role": ROLE_ADMIN})
        except ValidationError as err:
            raise click.ClickException(f"Invalid admin details: {err.messages}")

        user = create_user(data["name"], data["email"], data["password"], ROLE_ADMIN)
        click.echo(f"Admin user created: {user.email}")

    @app.cli.command("ai-worker")
    @click.option("--once", is_flag=True, help="Process all queued jobs, then exit.")
    @click.option("--poll", default=3.0, show_default=True, help="Seconds between queue checks.")
    def ai_worker(once, poll):
        """Run the AI analysis worker (loads the models once, processes queued jobs)."""
        import time

        from .services import analysis_service

        requeued = analysis_service.requeue_running()
        if requeued:
            click.echo(f"Re-queued {requeued} job(s) left running by a previous worker.")
        click.echo("Loading AI models (first run downloads them)...")
        started = time.perf_counter()
        from .services import authenticity_service

        try:
            pipeline = analysis_service.pipeline_factory()()
            checker = authenticity_service.checker_factory()()
        except Exception as exc:  # noqa: BLE001
            raise click.ClickException(f"Could not load the AI pipeline: {type(exc).__name__}: {exc}")
        if getattr(checker, "detector_error", None):
            click.echo(f"WARNING: AI-image detector not available ({checker.detector_error}). Its signal will be "
                       "reported as an error and verdicts lean to 'Inconclusive'.")
        click.echo(f"Models ready in {time.perf_counter() - started:.1f}s. Waiting for jobs (Ctrl+C to stop).")

        from .services import notification_service

        delay_every = max(1, app.config.get("DELAY_CHECK_INTERVAL_MINUTES", 60)) * 60
        next_delay_check = 0.0
        while True:
            if not once and time.monotonic() >= next_delay_check:
                # Module 6: stage-delay notifications, checked once an hour while the worker runs
                try:
                    out = notification_service.check_delays()
                    if out["notifications_created"]:
                        click.echo(f"Delay check: {out['delayed']} delayed stage(s), "
                                   f"{out['notifications_created']} notification(s) sent.")
                except Exception as exc:  # noqa: BLE001 - never stop the worker for this
                    db.session.rollback()
                    click.echo(f"Delay check failed: {type(exc).__name__}: {exc}")
                next_delay_check = time.monotonic() + delay_every
            job = analysis_service.process_next(pipeline, checker)
            if job is not None:
                if job.kind == "authenticity":
                    msg = f"Job {job.id} (authenticity, image {job.image_id}): {job.status}"
                    if job.authenticity_report is not None:
                        r = job.authenticity_report
                        msg += f" - verdict={r.verdict} score={r.score:.2f} review={r.review_status}"
                else:
                    msg = f"Job {job.id} (comparison {job.comparison_id}): {job.status}"
                    if job.result is not None:
                        msg += (f" - stage={job.result.detected_stage} confidence={job.result.confidence:.2f}"
                                f" review={job.result.needs_manual_review}")
                if job.status == "failed":
                    msg += f" - {job.error}"
                click.echo(msg)
                continue
            if once:
                click.echo("Queue empty.")
                return
            db.session.remove()
            time.sleep(poll)

    @app.cli.command("check-delays")
    def check_delays():
        """Send notifications for stages that started late or are overdue (safe to run repeatedly)."""
        from .services import notification_service

        out = notification_service.check_delays()
        click.echo(f"{out['date']}: checked {out['checked']} planned stage(s), {out['delayed']} delayed, "
                   f"{out['notifications_created']} new notification(s).")

    @app.cli.command("seed-demo")
    @click.option("--photos", default=None, help="Folder with the demo photos (default: <project>/demo_photos)")
    def seed_demo(photos):
        """Create the demo users, project and photo pairs (run once on an empty database)."""
        from pathlib import Path

        from .errors import APIError
        from .services.demo_seed import seed_demo as run_seed

        password = os.getenv("DEMO_PASSWORD")
        if not password or len(password) < 8:
            raise click.ClickException("Set DEMO_PASSWORD (8+ characters, letters and a digit) in .env first.")
        folder = Path(photos) if photos else Path(app.root_path).parents[1] / "demo_photos"
        try:
            summary = run_seed(folder, password)
        except APIError as err:
            raise click.ClickException(err.message)
        click.echo(f"Demo project created (id {summary['project_id']}).")
        click.echo("Note: the demo photos have no GPS, so they were loaded with the GPS rule off for the seed only. "
                   "Live uploads still need GPS - take the live photo with your phone camera's location on.")
        click.echo("Demo logins (password = DEMO_PASSWORD): " + ", ".join(summary["users"]))
        for u in summary["uploads"]:
            click.echo(f"  {u['area']}: comparison {u['comparison_id']} queued")
            for w in u["warnings"]:
                click.echo(f"    warning: {w}")
        f = summary["finance"]
        click.echo(f"  Finance: budget split, 4 demo vendors, {f['approved']} approved / {f['pending']} pending / "
                   f"{f['rejected']} rejected expenses")
        click.echo("Next: run `flask ai-worker --once` to analyse the photos (about 1 minute).")
        click.echo(f"Photo for the live upload step: {summary['live_photo']}")

    @app.cli.command("create-tables")
    def create_tables():
        """Create tables directly (quick local SQLite use only; prefer `flask db upgrade`)."""
        db.create_all()
        click.echo("Tables created.")
