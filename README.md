# SagaAstro

Local-first astronomical observation and meteor-candidate analysis software.

## M0: configuration foundation (draft)
Python 3.11+; configuration and CLI use only the standard library.
On Windows, Python's standard installer normally includes Tkinter.

```sh
python -m sagaastro
python -m sagaastro --db ./observations.sqlite3
python -m unittest discover -s tests -v
```

The GUI provides a preliminary eight-section setup and editable profiles. Unknown
values are left blank. A profile can be saved without a known camera or site.
The program does not yet acquire live frames or identify astronomical objects.
Do not interpret readiness labels as a verified calibration or observation.

Configuration is saved locally using SQLite transactions and append-only revisions.
No external API calls, camera permissions, or automatic deletion are performed.
See DEVELOPMENT_PLAN.md, REQUIREMENTS.md, ARCHITECTURE.md and STATUS.md.

Hardware and scientific validation: NOT_RUN / NOT_ESTABLISHED.
