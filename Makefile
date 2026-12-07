PYTHON ?= python3
.PHONY: init build up down test benchmark report
init:
	$(PYTHON) scripts/lab.py init
build:
	$(PYTHON) scripts/lab.py build
up:
	$(PYTHON) scripts/lab.py up
down:
	$(PYTHON) scripts/lab.py down
test:
	$(PYTHON) scripts/lab.py test
benchmark:
	$(PYTHON) scripts/lab.py benchmark
report:
	$(PYTHON) scripts/report.py
