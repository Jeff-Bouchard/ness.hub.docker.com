# src/weave/Makefile
# Build LBRTYnet Weave — Mesh Kernel with Safety Protocol

WEAVE_VERSION = 0.7.2

CC = gcc
CFLAGS = -std=gnu99 -Wall -Wextra -O2 -DHAVE_NANOMSG
LDFLAGS = -ldl -lpthread -lnanomsg -lm

OBJS = weave_main.o weave_log.o weave_utils.o weave_bus.o \
       weave_peer.o weave_routing.o weave_emergency.o \
       weave_trust.o weave_blade.o weave_circle.o \
       weave_ui.o weave_daemon.o weave_thread.o

TARGET = weave

all: $(TARGET)

$(TARGET): $(OBJS)
	$(CC) -o $@ $^ $(LDFLAGS)
	@echo "Built: $(TARGET) v$(WEAVE_VERSION)"

%.o: %.c weave.h
	$(CC) $(CFLAGS) -c $< -o $@

clean:
	rm -f $(OBJS) $(TARGET)

install: $(TARGET)
	install -m 755 $(TARGET) /usr/local/bin/
	@echo "Installed: /usr/local/bin/$(TARGET)"

uninstall:
	rm -f /usr/local/bin/$(TARGET)

test: $(TARGET)
	./$(TARGET) -v status

help:
	@echo "LBRTYnet Weave Makefile"
	@echo "  make        - build weave"
	@echo "  make clean  - remove build artifacts"
	@echo "  make install - install to /usr/local/bin"
	@echo "  make test   - run quick test"

.PHONY: all clean install uninstall test help
