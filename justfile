# Run the collector server (foreground)
serve *ARGS:
    uv run otlp-collector serve {{ARGS}}

# Install as a systemd user service
install-service:
    cp systemd/otlp-collector.service ~/.config/systemd/user/otlp-collector.service
    systemctl --user daemon-reload
    systemctl --user enable otlp-collector.service
    systemctl --user start otlp-collector.service
    @echo "Service installed and started."

# Restart the running service
restart:
    systemctl --user restart otlp-collector.service

# Show service logs
logs:
    journalctl --user -u otlp-collector.service -f

# Show service status
status:
    systemctl --user status otlp-collector.service --no-pager

# Run tests
test *ARGS:
    uv run pytest {{ARGS}}

# Type-check
typecheck:
    uv run mypy -p otlp_collector

# Lint
lint:
    uv run ruff check .

# Format
fmt:
    uv run ruff format .
    uv run ruff check --fix .

# Run all checks
check: lint typecheck test
