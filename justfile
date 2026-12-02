[private]
serve *ARGS:
    uv run otlp-collector serve {{ARGS}}

[private]
install-service:
    cp systemd/otlp-collector.service ~/.config/systemd/user/otlp-collector.service
    systemctl --user daemon-reload
    systemctl --user enable otlp-collector.service
    systemctl --user start otlp-collector.service
    @echo "Service installed and started."

[private]
restart:
    systemctl --user restart otlp-collector.service

[private]
logs:
    journalctl --user -u otlp-collector.service -f

[private]
status:
    systemctl --user status otlp-collector.service --no-pager

[private]
test *ARGS:
    uv run pytest {{ARGS}}

[private]
typecheck:
    uv run mypy -p otlp_collector

[private]
lint:
    uv run ruff check .

[private]
fmt:
    uv run ruff format .
    uv run ruff check --fix .

[private]
check: lint typecheck test

[private]
test-ci: check

[doc("Run one test file or an exact case in that file.")]
test-file file case="":
    @ai-test-focus --runner pytest --file {{quote(file)}} {{if case == "" { "" } else { "--case " + quote(case) }}}

[private]
test-commit:
    @ai-review-ci local-check --scope staged

[private]
test-push:
    @ai-review-ci local-check --scope push
