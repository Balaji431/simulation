FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libc6-dev make \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY Makefile ./
COPY src ./src
COPY client_simulator.py dashboard.py web_dashboard.py test_dashboard_integration.py test_stress_concurrency.py README.md INSTRUCTIONS.md ./

RUN make clean && make

EXPOSE 9000 9001

CMD ["python3", "web_dashboard.py", "--port", "9000", "--web-port", "9001", "--auto-start"]
