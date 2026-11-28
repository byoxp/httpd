CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -pedantic -D_POSIX_C_SOURCE=200809L -pthread
LDFLAGS ?= -pthread

TARGET := build/byohttp
SRCS := src/main.c

.PHONY: all build test clean

all: build

build: $(TARGET)

$(TARGET): $(SRCS)
	@mkdir -p build
	$(CC) $(CFLAGS) $(SRCS) -o $(TARGET) $(LDFLAGS)

test:
	@python3 tests/grade.py

clean:
	rm -rf build result.json
