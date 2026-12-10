PYTHON ?= python3
LOBSTER := .artifacts/AAPL_2012-06-21_34200000_57600000
TRACE := results/trading-engine-latency.csv.gz

.PHONY: test demo panel-demo data study figure

test:
	$(PYTHON) -m unittest discover -s tests

demo:
	$(PYTHON) -m quantforge --messages examples/demo_message.csv \
	  --orderbook examples/demo_orderbook.csv --latency examples/demo_latency.csv \
	  --source "Synthetic book fixture" --latency-source "Synthetic test delays" \
	  --interval 0.1 --horizon 0.05 --seed 1

panel-demo:
	$(PYTHON) -m quantforge.panel --releases examples/firm_releases.csv \
	  --decisions examples/firm_decisions.csv

data:
	$(PYTHON) scripts/fetch_sample.py

study:
	$(PYTHON) -m quantforge --messages $(LOBSTER)_message_5.csv \
	  --orderbook $(LOBSTER)_orderbook_5.csv --latency $(TRACE) \
	  --source "LOBSTER AAPL, 2012-06-21, depth 5" \
	  --latency-source "Trading Engine f09fe1bfd5, Ubuntu 26.04 arm64 VM, synthetic exchange traffic, 2% injected packet loss"

figure:
	$(PYTHON) scripts/plot_study.py
