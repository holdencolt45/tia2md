# Agent checklist

- On Windows, build the exporter with `.\exporter\build.ps1` (or `dotnet build -c Release` from `exporter/`).
- Never pass `-p:UseOpennessStub=true` on Windows. It is a Linux/macOS compile check only. Its output goes to `exporter/bin/stub/`.
- Run the Python tests with `python -m unittest discover tests` (or `python -m unittest discover -s tests`).
- Never touch live or original TIA projects. Work on copies only.
- Keep the converter Python standard-library only, with no network modules.
- Keep scripts and source ASCII-only.
- Never commit real project data, exports, `bin/`, `obj/`, or DLLs.
