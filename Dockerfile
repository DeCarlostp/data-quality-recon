FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# Dependencies first, so code changes do not reinstall them.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY app ./app
COPY data/sample ./data/sample
COPY .streamlit ./.streamlit
RUN uv sync --frozen --no-dev --no-editable

RUN useradd --create-home appuser
USER appuser

ENV PATH="/app/.venv/bin:$PATH" PORT=8080
EXPOSE 8080
# Shell form so $PORT (set by Cloud Run) is expanded; exec so stop signals reach Streamlit.
CMD exec streamlit run app/streamlit_app.py --server.port="$PORT" --server.address=0.0.0.0
