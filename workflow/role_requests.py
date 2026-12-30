"""
workflow/role_requests.py — a person with no role asks for one (ADR-0044,
amended 2026-12-30).

Once the roles are in force (``workflow.roles``), a person who holds none sees
and changes nothing.  The first time such a person is stopped, a REQUEST is
recorded here and a message is sent to the addresses an administrator has
stated: the person's name, and that a role is asked for.  The request is
answered by giving the person a role on the Admin page; it is then no longer
waiting (derived: a request whose person holds no role).

Kept in ``_roles.json`` beside the roles: ``request_to`` (the addresses) and
``requests`` (by person id: when it was asked, and whether the message went).

Sending needs a mail server, stated to the server process, never in a file of
the repository:

    BMDX_SMTP_HOST       the mail server (without it nothing is sent)
    BMDX_SMTP_PORT       default 25
    BMDX_SMTP_STARTTLS   1 to upgrade the connection before sending
    BMDX_SMTP_USER, BMDX_SMTP_PASSWORD   when the server asks for a login
    BMDX_MAIL_FROM       the sender's address

A message that cannot be sent never stops the request: it is recorded, said
plainly to the person, and listed on the Admin page.  The message holds no
study data.
"""

from __future__ import annotations

import logging
import os
import re
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from common.clock import now_iso
from workflow import people, roles
from workflow.people import PeopleError

logger = logging.getLogger(__name__)

#: A request is not sent again sooner than this after the last one.
AGAIN_AFTER = timedelta(hours=1)
_ADDRESS = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")


def addresses() -> list[str]:
    """Where a request for a role is sent."""
    listed = roles._read().get("request_to")
    return [a for a in listed if isinstance(a, str)] if isinstance(listed, list) else []


def set_addresses(given: list[str]) -> list[str]:
    clean = []
    for a in given or []:
        a = str(a).strip()
        if not a:
            continue
        if not _ADDRESS.match(a):
            raise PeopleError("address_invalid", f"{a} is not an email address.")
        if a.lower() not in [c.lower() for c in clean]:
            clean.append(a)
    blob = roles._read()
    roles._write(roles.roles(), roles.held(), request_to=clean, requests=blob.get("requests"))
    return clean


def mail_is_set_up() -> bool:
    return bool(os.environ.get("BMDX_SMTP_HOST"))


def requests() -> dict[str, dict]:
    found = roles._read().get("requests")
    return {str(k): v for k, v in found.items() if isinstance(v, dict)} if isinstance(found, dict) else {}


def waiting() -> dict[str, dict]:
    """The requests still waiting: of the people who hold no role."""
    holds = roles.held()
    return {who: r for who, r in requests().items() if not holds.get(who)}


def _send(to: list[str], subject: str, body: str) -> None:
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = os.environ.get("BMDX_MAIL_FROM") or "potency-reports@localhost"
    message["To"] = ", ".join(to)
    message.set_content(body)
    host, port = os.environ["BMDX_SMTP_HOST"], int(os.environ.get("BMDX_SMTP_PORT") or 25)
    with smtplib.SMTP(host, port, timeout=20) as server:
        if os.environ.get("BMDX_SMTP_STARTTLS") == "1":
            server.starttls()
        if os.environ.get("BMDX_SMTP_USER"):
            server.login(os.environ["BMDX_SMTP_USER"], os.environ.get("BMDX_SMTP_PASSWORD") or "")
        server.send_message(message)


def ask(person: dict, admin_page: str = "") -> dict:
    """Record that ``person`` asks for a role and send the message.  Asked
    again within ``AGAIN_AFTER`` of the last time, nothing new is sent and the
    earlier request is returned."""
    if roles.roles_of(person["id"]):
        raise PeopleError("role_already_held", f"{person['name']} already holds a role.")
    earlier = requests().get(person["id"])
    if earlier:
        try:
            recent = datetime.now(timezone.utc) - datetime.fromisoformat(
                str(earlier.get("at")).replace("Z", "+00:00")) < AGAIN_AFTER
        except ValueError:
            recent = False
        if recent:
            return earlier
    to = addresses()
    request = {"at": now_iso(), "name": person["name"], "to": to, "mailed": False, "why_not": None}
    if not to:
        request["why_not"] = "no address is stated on the Admin page"
    elif not mail_is_set_up():
        request["why_not"] = "this server has no mail server stated"
    else:
        try:
            _send(to, f"A role is asked for: {person['name']}",
                  f"{person['name']} picked their name in the potency reports application "
                  f"and holds no role, so nothing can be seen or changed under that name.\n\n"
                  f"A role is given on the Admin page, in the row of {person['name']}"
                  + (f":\n{admin_page}\n" if admin_page else ".\n")
                  + f"\nAsked {request['at'][:16].replace('T', ' ')} UTC. The name is picked from a list and is not proven.\n")
            request["mailed"] = True
        except Exception as error:  # noqa: BLE001 — the request stands whatever the mail does
            logger.warning("role request of %s: the message was not sent: %s", person["name"], error)
            request["why_not"] = "the mail server did not take the message"
    blob = roles._read()
    roles._write(roles.roles(), roles.held(), request_to=blob.get("request_to"),
                 requests={**requests(), person["id"]: request})
    return request
