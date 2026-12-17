# Contributing

Fork, branch from main, and keep changes focused. Use Python 3.11+ and run
`python3 -m unittest -v`, `node --check app.js` and (for adapters)
`python3 probe.py`. Include both language labels and a regression test.
Use invented fixtures only in tests. Never include personal configuration,
raw provider archives, or unredacted logs. Explain the source's rate and
redistribution terms before proposing an adapter. Submit a pull request
with observed behaviour, expected behaviour and verification steps.

Security issues should be reported privately to the maintainer. Never post
working credentials. Revoke any exposed token immediately.
