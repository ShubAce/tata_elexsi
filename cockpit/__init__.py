"""LabelTwin Cockpit - Streamlit UI on top of the real LabelTwin engine (synthetic demo data).

* :mod:`cockpit.ui`    colour tokens, global CSS and small HTML components
* :mod:`cockpit.data`  cached, state-aware loaders over ``out/`` (portfolio, ledger, graph, evaluation)
* :mod:`cockpit.jobs`  long engine jobs (reset, change implementation) run in a child process
* :mod:`cockpit.views` renderers shared by several pages (verification report, ledger table)

Every number on screen is read from engine output or computed live by the engine; nothing is
hard-coded in the UI.
"""
