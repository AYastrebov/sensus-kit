# make          the package folder, build/pkg
# make test     the program in the simulator and the QML in the PC's Qt, pictures in build/test
# make test ONLY="page logic"   only these two
# make shots    build/shots: pictures for the README
# make dist     dist/: the package as a zip
ROOT    := ../..
IHU_SDK := $(ROOT)/OpenIHU/sdk
SHARED  := ../slint-showcase/host
APP     := build/unused
EXE     := build/files.exe
RUST    := target/armv7-ihu-ce7/release/files.lib
QT      := build/lib
PKG     := build/pkg
VERSION := $(shell sed -n 's/^VersionName *= *\([^ ;]*\).*/\1/p' app.conf)
include $(IHU_SDK)/sdk.mk
.DEFAULT_GOAL := pkg
# a program that fails a check must not lie there as if it were good
.DELETE_ON_ERROR:
# for the Cortex-A9 of the IHU 3.0 as well, see ../slint-showcase/Makefile
IHU_CFLAGS := $(subst cortex-a15,cortex-a9,$(subst vfpv4-d16,vfpv3-d16,$(IHU_CFLAGS)))
OBJ     := $(addprefix build/,host.o log.o crash.o rt64.o start.o ihulib.o entry.o)

pkg: $(EXE) $(wildcard qml/*.qml qml/pics/* icons/*.png) app.conf LICENSE THIRD-PARTY.md
	rm -rf $(PKG) && mkdir -p $(PKG)
	cp -r qml $(PKG)/
	cp $(EXE) icons/*.png LICENSE THIRD-PARTY.md $(PKG)/
	python3 $(ROOT)/tools/ihu-manifest.py app.conf $(PKG)
build/host.o: host/host.cpp $(SHARED)/qt51.h $(SHARED)/guard.h $(SHARED)/log.h app.conf Makefile | build
	clang++ $(IHU_CFLAGS) -DVERSION='L"$(VERSION)"' -I$(SHARED) -std=c++17 -fno-exceptions -fno-rtti -fno-threadsafe-statics -c $< -o $@
build/%.o: $(SHARED)/%.c $(SHARED)/log.h Makefile | build
	$(CC) $(IHU_CFLAGS) -c $< -o $@
build/%.o: $(IHU_SDK)/crt/%.c Makefile | build
	$(CC) $(IHU_CFLAGS) -c $< -o $@
build/entry.o: $(IHU_SDK)/crt/entry.s | build
	$(CC) --target=thumbv7-pc-windows-msvc -c $< -o $@
build: ; mkdir -p build
$(QT)/libihu_qt.a: $(SHARED)/qt.imports | build
	python3 $(IHU_SDK)/tools/ihu-cxximports.py $< --lib $(QT) --tmp build/imports
$(RUST): rustflags.py $(wildcard src/*.rs) ../slint-showcase/src/unit.rs Cargo.toml Cargo.lock armv7-ihu-ce7.json .cargo/config.toml
	CARGO_ENCODED_RUSTFLAGS="$$(python3 rustflags.py)" cargo build --release
$(EXE): $(OBJ) $(RUST) $(QT)/libihu_qt.a
	$(LD) /machine:arm /filealign:0x1000 /subsystem:windows /entry:ihu_arm_entry /nodefaultlib /base:0x10000 /Brepro /map:build/files.map \
	  /merge:.rdata=.data /out:$@ $(OBJ) $(RUST) $(QT)/libihu_qt.a $(QT)/Qt5Core.lib $(QT)/Qt5Gui.lib $(QT)/Qt5Quick.lib \
	  $(IHU_SDK)/lib/libihu_coredll.a $(IHU_SDK)/lib/coredll.lib
	python3 $(IHU_SDK)/tools/ihu-cefix.py $@
	python3 $(IHU_SDK)/tools/ihu-check.py $@
	python3 $(ROOT)/tools/ihu-a9-check.py $@
test: pkg
	uv run --no-project --python 3.13 --with PySide6-Essentials tests/run.py $(PKG) build/test $(ONLY)
# pictures for the README: copy them to images/ at the root
shots: pkg
	uv run --no-project --python 3.13 --with PySide6-Essentials tests/shots.py $(PKG) build/shots
dist: pkg
	mkdir -p dist && rm -f dist/files-$(VERSION).zip
	cd $(PKG) && zip -qrX $(CURDIR)/dist/files-$(VERSION).zip . && ls -l $(CURDIR)/dist
.PHONY: pkg test shots dist
