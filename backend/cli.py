"""Commands: `flask amana prepare`, `create-verifier` and `seed-demo`."""

import os

import click
from flask import current_app
from flask.cli import AppGroup
from werkzeug.security import generate_password_hash

from .extensions import db
from .models import User, utcnow

amana = AppGroup("amana", help="Amana administration.")


@amana.command("prepare")
def prepare():
    """Create the tables, and the demo data on an empty demo site. Safe to repeat."""
    password = os.environ.get("DEMO_PASSWORD")
    if current_app.config["DEMO_MODE"] and password and not db.session.query(User).count():
        from .seed import seed

        seed(password)
        click.echo("Fictional demo data added.")
    click.echo("Database ready.")


@amana.command("create-verifier")
@click.option("--email", prompt=True)
@click.option("--name", prompt=True)
@click.password_option()
def create_verifier(email, name, password):
    """Create a verifier. There is deliberately no public way to become one."""
    if len(password) < 10:
        raise click.ClickException("The password needs at least 10 characters.")
    db.session.add(
        User(
            email=email.lower(),
            display_name=name,
            role="verifier",
            password_hash=generate_password_hash(password),
            approved_at=utcnow(),
        )
    )
    db.session.commit()
    click.echo("Verifier created.")


@amana.command("seed-demo")
@click.option("--password", envvar="DEMO_PASSWORD", required=True, help="Password of every demo account.")
def seed_demo(password):
    """Fill an empty database with fictional campaigns."""
    from .seed import seed

    if db.session.query(User).count():
        raise click.ClickException("The database is not empty.")
    seed(password)
    click.echo("Fictional demo data added.")
