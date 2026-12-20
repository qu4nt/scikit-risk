# Security Policy

## Supported versions

scikit-risk is currently in pre-alpha. Security fixes are applied to the latest
`main` branch and the latest published release line.

| Version | Supported |
| --- | --- |
| 0.1.x (latest release / `main`) | Yes |
| Older releases | No |

## Reporting a vulnerability

Please **do not open a public issue** for security vulnerabilities.

Report vulnerabilities privately through either channel:

- GitHub private vulnerability reporting: https://github.com/qu4nt/scikit-risk/security/advisories/new
- Email: [team@qu4nt.com](mailto:team@qu4nt.com) with the subject
  `scikit-risk security`.

Please include as much detail as possible:

- Affected version/commit and environment (OS, Python, uv/pip install method).
- A description of the vulnerability and its impact.
- Steps or a minimal proof-of-concept to reproduce it.
- Any suggested mitigation or fix.
- Whether you would like public acknowledgement.

## What to expect

- We aim to acknowledge reports within 3 business days.
- We will investigate, keep you informed of progress and coordinate a
  disclosure timeline with you before publishing details.
- We do not currently offer a paid bug bounty; we are happy to credit
  reporters who wish to be acknowledged.

## Scope

In scope are vulnerabilities in the scikit-risk codebase and its official
packaging, including unsafe handling of model files, expressions, data imports,
generated reports/bundles, CLI and UI inputs, and dependency-related issues
where scikit-risk's usage introduces risk. General questions about third-party
dependencies without a scikit-risk-specific impact should be reported upstream.

Thank you for helping keep scikit-risk and its users safe.
