# Security Policy

This policy covers the Falcon web framework
([falconry/falcon](https://github.com/falconry/falcon) on GitHub,
[`falcon`](https://pypi.org/project/falcon/) on PyPI).

## Supported Versions

Security fixes are released for the current minor series of Falcon.
The latest release of the previous major series may also receive security
fixes for a limited time. See
[Security Maintenance](https://falcon.readthedocs.io/en/stable/community/releases.html#stable-release-security)
for the terms, and the
[release status table](https://falcon.readthedocs.io/en/stable/community/releases.html#stable-release-status)
for what is currently maintained.

## Reporting a Vulnerability

**Please do not report security vulnerabilities through public issues,
discussions or pull requests.**
Instead, use GitHub's private vulnerability reporting:
[Report a vulnerability](https://github.com/falconry/falcon/security/advisories/new).

Please include:

- the affected Falcon version(s), and whether the issue affects WSGI, ASGI,
  or both;
- a minimal app and the request(s) that reproduce the issue;
- the impact you see, and a suggested CVSS 3.1 vector if you have one.

You are welcome to suggest a fix in the report, or in a temporary private fork
we can create for the advisory, but please do not open a public pull request.

If you used an LLM to find or describe the issue, please say so, and verify
your reproduction against the latest Falcon release yourself. Reports that
show signs of unverified LLM output may be closed without detailed review.

We aim to acknowledge reports within a week. If you have not heard back,
please follow up in the same advisory.

## What Happens Next

- We confirm the issue, agree on its severity with you, and prepare a fix
  privately.
- For accepted advisories, we request a CVE ID through GitHub, so please do
  not request one elsewhere.
- We publish the advisory together with the fixed release, and credit you
  unless you prefer otherwise.
- If we decide to handle your report as a public bug instead (see below), we
  tell you before anything becomes public, and credit you there too.

## Severity Guidance

Falcon is a relatively small project with limited resources and funding, so we
cannot run every low-severity issue through the advisory process.
We score reports with CVSS 3.1, assuming reasonable use of documented features,
and describe any narrower exposure in the advisory text.
Issues with a base score below 4.0 (Low) are usually handled as public bugs,
but we decide case by case.

The following are normally not considered security issues:

- Untrusted input in app configuration: route templates, converter arguments,
  sinks, middleware, resources, etc. are set by the app developer.
- Request bodies have no size limit by default. An easier way to enforce one
  is tracked in [#2689](https://github.com/falconry/falcon/issues/2689).
- Responder code that uses request data unsafely, for example, joining a path
  parameter to a filesystem path.
- Issues in the WSGI/ASGI server or reverse proxy (header parsing, timeouts,
  request smuggling, etc.), unless Falcon's own handling is part of the
  problem.
- Explicitly documented behavior, including documented security warnings.
  If you consider a documentation-only solution unreasonable, open a public
  issue or discussion.
- Issues already fixed in the latest release, or affecting only EOL versions.

That being said, if you are unsure, please err on the side of caution and
report privately first.
