.PHONY: build-cpp build-ui doctor test test-py test-js serve demo benchmark

build-cpp:
	python cpp_core/build_native.py

build-ui:
	npm --prefix frontend run build

doctor:
	python -m quantumvista doctor

test: test-py test-js

test-py:
	python -m pytest --ignore=tests/test_cloud_v3_fastapi.py -q

test-js:
	node tests/test_js_engine.mjs

serve:
	python -m quantumvista serve --host 127.0.0.1 --port 8765

demo:
	python -m quantumvista demo

benchmark:
	python benchmarks/run_qv4_benchmarks.py
