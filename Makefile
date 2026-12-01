CC ?= gcc
CFLAGS ?= -Wall -Wextra -pthread -O2 -g -Isrc
LDFLAGS ?= -pthread

TARGET = server
SRCS = src/server.c
OBJS = $(SRCS:.c=.o)

.PHONY: all clean run help

all: $(TARGET)

$(TARGET): $(OBJS)
	$(CC) $(OBJS) -o $(TARGET) $(LDFLAGS)

src/%.o: src/%.c src/server.h
	$(CC) $(CFLAGS) -c $< -o $@

run: $(TARGET)
	./$(TARGET)

clean:
	rm -f $(TARGET) src/*.o server_events.log

help:
	@echo "Available targets:"
	@echo "  all     - Build the multithreaded server binary ($(TARGET))"
	@echo "  clean   - Remove build artifacts and event logs"
	@echo "  run     - Build and run the server on default port 8080"
	@echo "  help    - Show this help message"
