# BLG 337E Project 1 - reliable data transfer over UDP
CC      ?= gcc
CFLAGS  ?= -std=c11 -O2 -Wall -Wextra -Werror -pedantic
UNAME   := $(shell uname -s)
ifeq ($(UNAME),Darwin)
  CFLAGS += -D_DARWIN_C_SOURCE        # macOS dev machines only; the target is Linux
else
  CFLAGS += -D_POSIX_C_SOURCE=200809L -D_DEFAULT_SOURCE
endif
LDLIBS  = -lm

COMMON  = src/common/proto.c src/common/util.c
HDRS    = src/common/proto.h src/common/util.h
BIN     = bin

all: $(BIN)/sender $(BIN)/receiver $(BIN)/emulator

$(BIN)/%: src/%.c $(COMMON) $(HDRS) | $(BIN)
	$(CC) $(CFLAGS) -o $@ $< $(COMMON) $(LDLIBS)

$(BIN)/unit_tests: tests/unit_tests.c $(COMMON) $(HDRS) | $(BIN)
	$(CC) $(CFLAGS) -Isrc -o $@ $< $(COMMON) $(LDLIBS)

$(BIN):
	mkdir -p $(BIN)

data/testfile.bin: scripts/gen_testfile.py
	python3 scripts/gen_testfile.py $@

test: all $(BIN)/unit_tests data/testfile.bin
	./$(BIN)/unit_tests
	./tests/integration.sh

clean:
	rm -rf $(BIN)

.PHONY: all test clean
