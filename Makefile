.PHONY: install data dbt test lint run eval demo status app docker clean
export PYTHONPATH := src
PYTHON ?= python

install:
	$(PYTHON) -m pip install -r requirements-dev.txt

data:
	$(PYTHON) data/generate_synthetic_data.py

dbt:
	cd dbt_project && dbt build --profiles-dir .

test:
	$(PYTHON) -m pytest -q

lint:
	$(PYTHON) -m ruff check src app tests data

run:
	$(PYTHON) -m inventory_agent run

eval:
	$(PYTHON) -m inventory_agent eval

demo:
	$(PYTHON) -m inventory_agent demo

status:
	$(PYTHON) -m inventory_agent status

app:
	streamlit run app/streamlit_app.py

docker:
	docker build -t ecom-inventory-agent .
	docker run --rm -p 8501:8501 ecom-inventory-agent

clean:
	rm -rf warehouse.duckdb reports dbt_project/target dbt_project/logs .pytest_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
