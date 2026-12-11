# Vendored upstream code

`vendor/tradingagents/` is an **unmodified copy** of the `tradingagents` package from
https://github.com/TauricResearch/TradingAgents (version 0.7.1, from the clone you uploaded).

* Do not edit files in here. Change behaviour through `settings.py`, `profiles.py` or
  the config built in `service.py::_build_config`.
* To upgrade: replace the `tradingagents/` folder with the new release, bump the
  versions in `backend/requirements.txt` to match the new `pyproject.toml`, run the tests.
* The `cli/`, `tests/` and `main.py` of the upstream repo are intentionally not copied.
* LICENSE: the zip you uploaded contained no LICENSE file. Check the license on the
  upstream GitHub repo before redistributing or using this commercially.
