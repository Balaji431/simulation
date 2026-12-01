FROM frolvlad/alpine-gcc AS builder

WORKDIR /build
COPY Makefile ./
COPY src ./src
RUN gcc -Wall -Wextra -pthread -O2 -g -Isrc -static src/server.c -o server -pthread

FROM python:3.12-alpine

WORKDIR /app
COPY --from=builder /build/server ./server
COPY client_simulator.py dashboard.py web_dashboard.py test_dashboard_integration.py test_stress_concurrency.py README.md INSTRUCTIONS.md ./

EXPOSE 9000 9001

CMD ["python3", "web_dashboard.py", "--port", "9000", "--web-port", "9001", "--auto-start"]
