# SPDX-License-Identifier: MIT
# The build of a tile app, the same for every app. Its own Makefile is:
#
#   KIT ?= kit
#   include $(KIT)/app.mk
#
# make            the package folder, build/pkg
# make test       tests/run.py: the program in the simulator and the page in the PC's Qt; ONLY="a9 page" for some; pictures in build/test
# make run        by hand in the simulator
# make dist       dist/: the package as a zip
# make shots      tests/shots.py, if the app has one: pictures for its README
#
# What an app is made of: app.conf, qml/, icons/, LICENSE, THIRD-PARTY.md, and if it needs a program of its own host/*.c, host/*.cpp and
# host/page.def (host/tile.h). With a Cargo.toml its Rust library is linked in too; the crate rust/ of the kit (`sensus`) has what such an app needs.
# Before the include an app may set: OWN_OBJ (objects with rules of their own), OWN_CFLAGS (for host/*.c), CRT := start (it brings its own memcpy
# and memset), LOG_NAME (the folder of its logs, if it is not the name without spaces), TEST_WITH (more for uv: --with pillow).
KIT     ?= kit
IHU_SDK := $(KIT)/OpenIHU/sdk
APP     := build/unused
conf     = $(shell sed -n 's/^$(1) *= *\([^;]*[^; ]\).*/\1/p' app.conf)
NAME    := $(call conf,ApplicationName)
PROGRAM := $(basename $(call conf,ViewProcess))
VERSION := $(call conf,VersionName)
PACKAGE := $(call conf,PackageID)
LOG_NAME ?= $(subst $(subst ,, ),,$(NAME))
EXE     := build/$(PROGRAM).exe
QT      := build/lib
PKG     := build/pkg
include $(IHU_SDK)/sdk.mk
.DEFAULT_GOAL := pkg
# our code with four nops wherever the unit's system can hand over to it: a fault in its kernel (tools/ihu-cc.py)
SAFE    := python3 $(KIT)/tools/ihu-cc.py
CC      := $(SAFE) clang
CXX     := $(SAFE) clang++
# a program that fails a check must not lie there as if it were good
.DELETE_ON_ERROR:
# The IHU 3.0 has a Cortex-A9: no divide instruction, no fused multiply-add. A program for the 3.2's A15 crashes there.
IHU_CFLAGS := $(subst cortex-a15,cortex-a9,$(subst vfpv4-d16,vfpv3-d16,$(IHU_CFLAGS)))
ifneq ($(wildcard Cargo.toml),)
RUST_LIB := target/armv7-ihu-ce7/release/$(PROGRAM).lib
RUST    := build/$(PROGRAM)-rust.lib
CRT     ?= start
# with the crate `sensus` in Cargo.toml: its app.rs has the moments, and with KIT= it is taken from there too, not from the pinned kit
ifneq ($(shell grep -s '^sensus *=' Cargo.toml),)
MOMENTS := $(KIT)/rust/app.rs
CARGO_KIT := $(if $(filter-out $(abspath kit),$(abspath $(KIT))),--config 'paths=["$(abspath $(KIT))/rust"]')
endif
endif
# crt0 is OpenIHU's start with its memcpy and memset; start is ours without them, for an app whose Rust or C brings faster ones
CRT     ?= crt0
OWN_SRC := $(sort $(wildcard host/*.c host/*.cpp))
OBJ     := $(addprefix build/,tile.o log.o crash.o rt64.o $(CRT).o ihulib.o entry.o) $(patsubst host/%,build/own/%.o,$(OWN_SRC)) $(OWN_OBJ)
# host/car.h: a library, so that a program has only what it calls of it
CAR     := build/car.lib
IDENTITY := -DAPP_NAME='L"$(NAME)"' -DLOG_NAME='L"$(LOG_NAME)"' -DEXE_NAME='"$(PROGRAM).exe"' -DVERSION='L"$(VERSION)"'
CXX_FLAGS := -std=c++17 -fno-exceptions -fno-rtti -fno-threadsafe-statics
# the kit's page parts, then the app's own: a file of the same name is the app's
QML     := $(wildcard $(KIT)/qml/*.qml) $(shell find qml -type f 2>/dev/null)

pkg: $(EXE) $(QML) $(wildcard icons/*.png) app.conf LICENSE THIRD-PARTY.md
	rm -rf $(PKG) && mkdir -p $(PKG)/qml
	cp $(KIT)/qml/*.qml $(PKG)/qml/
	cp -r qml $(PKG)/
	cp $(EXE) icons/*.png LICENSE THIRD-PARTY.md $(PKG)/
	python3 $(KIT)/tools/ihu-manifest.py app.conf $(PKG)
build/slots.inc: $(wildcard host/page.def Cargo.toml) $(OWN_SRC) $(wildcard src/*.rs) $(MOMENTS) $(KIT)/tools/ihu-slots.py | build
	python3 $(KIT)/tools/ihu-slots.py host/page.def $@ $(OWN_SRC) $(wildcard src/*.rs) $(MOMENTS)
build/tile.o: $(KIT)/host/tile.cpp build/slots.inc $(wildcard $(KIT)/host/*.h) app.conf Makefile $(KIT)/app.mk $(KIT)/tools/ihu-cc.py | build
	$(CXX) $(IHU_CFLAGS) $(IDENTITY) -I$(KIT)/host -Ibuild $(CXX_FLAGS) -c $< -o $@
build/own/%.c.o: host/%.c $(wildcard host/*.h $(KIT)/host/*.h) app.conf Makefile $(KIT)/app.mk $(KIT)/tools/ihu-cc.py | build
	$(CC) $(IHU_CFLAGS) $(IDENTITY) -I$(KIT)/host $(OWN_CFLAGS) -c $< -o $@
build/own/%.cpp.o: host/%.cpp $(wildcard host/*.h $(KIT)/host/*.h) app.conf Makefile $(KIT)/app.mk $(KIT)/tools/ihu-cc.py | build
	$(CXX) $(IHU_CFLAGS) $(IDENTITY) -I$(KIT)/host $(CXX_FLAGS) $(OWN_CFLAGS) -c $< -o $@
build/%.o: $(KIT)/host/%.c $(KIT)/host/log.h Makefile $(KIT)/app.mk $(KIT)/tools/ihu-cc.py | build
	$(CC) $(IHU_CFLAGS) -c $< -o $@
build/car/%.o: $(KIT)/host/car/%.c $(wildcard $(KIT)/host/*.h) Makefile $(KIT)/app.mk $(KIT)/tools/ihu-cc.py
	@mkdir -p $(@D)
	$(CC) $(IHU_CFLAGS) -c $< -o $@
$(CAR): $(patsubst $(KIT)/host/%.c,build/%.o,$(wildcard $(KIT)/host/car/*.c))
	rm -f $@ && llvm-ar rcs $@ $^
build/%.o: $(IHU_SDK)/crt/%.c Makefile $(KIT)/tools/ihu-cc.py | build
	$(CC) $(IHU_CFLAGS) -c $< -o $@
build/entry.o: $(IHU_SDK)/crt/entry.s | build
	$(CC) --target=thumbv7-pc-windows-msvc -c $< -o $@
build: ; mkdir -p build/own
$(IHU_SDK)/lib/coredll.lib: $(IHU_SDK)/tools/ihu-genimports.py $(IHU_SDK)/tools/ihu-cxximports.py
	$(MAKE) -C $(IHU_SDK) libs
$(QT)/libihu_qt.a: $(KIT)/host/qt.imports $(IHU_SDK)/tools/ihu-cxximports.py | build
	python3 $(IHU_SDK)/tools/ihu-cxximports.py $< --lib $(QT) --tmp build/imports
ifdef RUST
$(RUST): $(RUST_LIB) $(KIT)/tools/ihu-cc.py | build
	$(SAFE) --rust $< $@
$(RUST_LIB): $(KIT)/rust/rustflags.py $(wildcard src/*.rs $(KIT)/rust/*.rs $(KIT)/rust/Cargo.toml) Cargo.toml Cargo.lock $(wildcard armv7-ihu-ce7.json .cargo/config.toml)
	CARGO_ENCODED_RUSTFLAGS="$$(python3 $(KIT)/rust/rustflags.py)" cargo build --release $(CARGO_KIT)
endif
$(EXE): $(OBJ) $(RUST) $(CAR) $(QT)/libihu_qt.a $(IHU_SDK)/lib/coredll.lib
	$(LD) /machine:arm /filealign:0x1000 /subsystem:windows /entry:ihu_arm_entry /nodefaultlib /base:0x10000 /Brepro /map:build/$(PROGRAM).map \
	  /merge:.rdata=.data /out:$@ $(OBJ) $(RUST) $(CAR) $(QT)/libihu_qt.a $(QT)/Qt5Core.lib $(QT)/Qt5Gui.lib $(QT)/Qt5Quick.lib \
	  $(IHU_SDK)/lib/libihu_coredll.a $(IHU_SDK)/lib/coredll.lib
	python3 $(IHU_SDK)/tools/ihu-cefix.py $@
	python3 $(IHU_SDK)/tools/ihu-check.py $@
	python3 $(KIT)/tools/ihu-a9-check.py $@
	$(SAFE) --check $@
run: pkg
	$(KIT)/sim/ihu-tile-sim.py $(EXE:build/%=$(PKG)/%) --id $(PACKAGE)
test: pkg
	KIT=$(abspath $(KIT)) uv run --no-project --python 3.13 --with PySide6-Essentials $(TEST_WITH) tests/run.py $(PKG) build/test $(ONLY)
shots: pkg
	KIT=$(abspath $(KIT)) uv run --no-project --python 3.13 --with PySide6-Essentials $(TEST_WITH) tests/shots.py $(PKG) build/shots
dist: pkg
	mkdir -p dist && rm -f dist/$(PROGRAM)-$(VERSION).zip
	cd $(PKG) && zip -qrX $(CURDIR)/dist/$(PROGRAM)-$(VERSION).zip . && ls -l $(CURDIR)/dist
# the landing page, as GitHub Pages serves it: from app.conf, site/page.json and the pictures it names
site:
	$(KIT)/tools/ihu-site.py . build/site
.PHONY: pkg run test shots dist site
