.PHONY: dev test lint secret-scan

dev:
	powershell -ExecutionPolicy Bypass -File scripts/dev.ps1

test:
	backend\.venv\Scripts\python.exe -m pytest backend/tests
	cd frontend && npm.cmd test
	backend\.venv\Scripts\python.exe scripts/check_secrets.py

lint:
	backend\.venv\Scripts\ruff.exe check backend
	backend\.venv\Scripts\mypy.exe backend/pitchtrial
	cd frontend && npm.cmd run lint

secret-scan:
	backend\.venv\Scripts\python.exe scripts/check_secrets.py
