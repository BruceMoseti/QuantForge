PYTHON ?= python3

.PHONY: test demo panel-demo data data-all study study-all figure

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

data-all:
	$(PYTHON) scripts/fetch_sample.py --all

study:
	$(PYTHON) -m scripts.replay_samples

study-all:
	$(PYTHON) -m scripts.replay_samples --all

figure:
	$(PYTHON) -m scripts.plot_study
