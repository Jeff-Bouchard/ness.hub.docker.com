# src/blades/peerd/Makefile

CFLAGS = -std=gnu99 -Wall -Wextra -O2 -fPIC -DHAVE_NANOMSG
LDFLAGS = -shared -lnanomsg

TARGET = peerd.blade

all: $(TARGET)

$(TARGET): peerd.c
	$(CC) $(CFLAGS) $(LDFLAGS) -o $@ $<

clean:
	rm -f $(TARGET)

install: $(TARGET)
	install -d /opt/lbrty/blades
	install -m 755 $(TARGET) /opt/lbrty/blades/

.PHONY: all clean install