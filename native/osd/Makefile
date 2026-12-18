CC ?= gcc
WAYLAND_SCANNER ?= wayland-scanner
PKG_CONFIG ?= pkg-config

PKGS := wayland-client cairo pangocairo
CFLAGS += -O2 -Wall -Wextra -std=gnu11 $(shell $(PKG_CONFIG) --cflags $(PKGS))
LDFLAGS += $(shell $(PKG_CONFIG) --libs $(PKGS)) -lm

BUILD_DIR := build
OUT_BIN := vane-osd

GEN_HEADERS := $(BUILD_DIR)/xdg-shell-client-protocol.h \
               $(BUILD_DIR)/wlr-layer-shell-unstable-v1-client-protocol.h
GEN_SOURCES := $(BUILD_DIR)/xdg-shell-protocol.c \
               $(BUILD_DIR)/wlr-layer-shell-unstable-v1-protocol.c

all: $(OUT_BIN)

$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

$(BUILD_DIR)/xdg-shell-client-protocol.h: protocols/xdg-shell.xml | $(BUILD_DIR)
	$(WAYLAND_SCANNER) client-header $< $@

$(BUILD_DIR)/xdg-shell-protocol.c: protocols/xdg-shell.xml | $(BUILD_DIR)
	$(WAYLAND_SCANNER) private-code $< $@

$(BUILD_DIR)/wlr-layer-shell-unstable-v1-client-protocol.h: protocols/wlr-layer-shell-unstable-v1.xml | $(BUILD_DIR)
	$(WAYLAND_SCANNER) client-header $< $@

$(BUILD_DIR)/wlr-layer-shell-unstable-v1-protocol.c: protocols/wlr-layer-shell-unstable-v1.xml | $(BUILD_DIR)
	$(WAYLAND_SCANNER) private-code $< $@

$(OUT_BIN): vane_osd.c $(GEN_HEADERS) $(GEN_SOURCES)
	$(CC) $(CFLAGS) -I$(BUILD_DIR) -o $@ vane_osd.c $(GEN_SOURCES) $(LDFLAGS)

clean:
	rm -rf $(BUILD_DIR) $(OUT_BIN)

.PHONY: all clean
