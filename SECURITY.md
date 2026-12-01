# Security policy

## Supported versions

Only the latest release of Glacia receives security fixes.

## Reporting a vulnerability

Please **do not open a public issue** for an undisclosed vulnerability.
Use GitHub's private vulnerability reporting:

https://github.com/MarcosFerrandiz/Glacia/security/advisories/new

Include the affected version, a description, and reproduction steps if
possible. We will acknowledge the report and coordinate a fix and disclosure.

## Scope and threat model

Glacia is a desktop application that runs with the privileges of the logged-in
user. It does not expose a network service, does not collect telemetry and does
not run as root. The following are considered out of scope:

- Attacks that require code execution as the same user (the session D-Bus and
  GSettings are shared by design).
- Vulnerabilities in dependencies shipped by the distribution (GTK, GJS,
  cairo, Xlib) without a Glacia-specific trigger.
- Denial of service caused by a local process spamming the session D-Bus.

Reports about the GNOME Shell extension, the D-Bus tray, input regions,
installer scripts or the packaging are in scope.
