BUILD_DIR ?= build

CC_HOOK  := gcc
LD_HOOK  := ld
OBJCOPY  := objcopy
CLANG    := clang
LLD_LINK := lld-link
PYTHON   := python3

HOOK_CFLAGS := -ffreestanding -fno-stack-protector -fno-asynchronous-unwind-tables \
	-fpie -fvisibility=hidden -mno-red-zone -mno-sse -mno-sse2 -mno-mmx -mno-80387 \
	-Os -Wall -Wextra -Isrc

EFI_CFLAGS := -target x86_64-unknown-windows -ffreestanding -fno-stack-protector \
	-mno-stack-arg-probe -fno-builtin -mno-red-zone -mno-sse -mno-sse2 \
	-mno-mmx -mno-80387 -Os -Wall -Wextra -Isrc

HOOK_BINS := \
	$(BUILD_DIR)/gset_hooks.bin \
	$(BUILD_DIR)/csmvideo_hooks.bin \
	$(BUILD_DIR)/amitse_hooks.bin \
	$(BUILD_DIR)/csmcore_hooks.bin \
	$(BUILD_DIR)/coredxe_hooks.bin

BMPS := \
	$(BUILD_DIR)/logo_e_center.bmp \
	$(BUILD_DIR)/logo_e_badge.bmp

.PHONY: all hooks timer bmps clean

all: hooks timer bmps

hooks: $(HOOK_BINS)

timer: $(BUILD_DIR)/T5600PostTimerDxe.efi

bmps: $(BMPS)

$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

define BUILD_HOOK_RULE
$(BUILD_DIR)/$(1)_hooks.o: src/$(1)_hooks.c src/t5600_shared.h | $(BUILD_DIR)
	$(CC_HOOK) $(HOOK_CFLAGS) -c $$< -o $$@

$(BUILD_DIR)/$(1)_tramp.o: src/$(2).S | $(BUILD_DIR)
	$(CC_HOOK) -c $$< -o $$@

$(BUILD_DIR)/$(1)_hooks.elf: $(BUILD_DIR)/$(1)_tramp.o $(BUILD_DIR)/$(1)_hooks.o src/$(1)_cust.ld
	$(LD_HOOK) -T src/$(1)_cust.ld -nostdlib -o $$@ $(BUILD_DIR)/$(1)_tramp.o $(BUILD_DIR)/$(1)_hooks.o

$(BUILD_DIR)/$(1)_hooks.bin: $(BUILD_DIR)/$(1)_hooks.elf $(BUILD_DIR)/$(1)_hooks.o $(BUILD_DIR)/$(1)_tramp.o
	$(OBJCOPY) -O binary -j .cust $$< $(BUILD_DIR)/$(1)_hooks.raw
	$(PYTHON) -c 'import pathlib, re, subprocess; \
		raw = pathlib.Path("$(BUILD_DIR)/$(1)_hooks.raw").read_bytes(); \
		pad = (-len(raw)) & 0x1F; \
		pathlib.Path("$$@").write_bytes(raw + b"\x00" * pad); \
		rel = subprocess.check_output(["readelf", "-r", "$(BUILD_DIR)/$(1)_hooks.o"], text=True); \
		assert not re.search(r"GOT|R_X86_64_32|R_X86_64_64", rel), rel; \
		dis = subprocess.check_output(["objdump", "-d", "-M", "intel", "$$<"], text=True); \
		assert not re.search(r"xmm|ymm|\bmm[0-7]\b|fld|fstp|memset|memcpy|__chkstk", dis), dis; \
		print(f"OK $(1): raw={len(raw)} B, padded={len(raw)+pad} B")'
endef

$(eval $(call BUILD_HOOK_RULE,gset,gset_trampolines))
$(eval $(call BUILD_HOOK_RULE,csmvideo,csmvideo_trampoline))
$(eval $(call BUILD_HOOK_RULE,amitse,amitse_trampoline))
$(eval $(call BUILD_HOOK_RULE,csmcore,csmcore_trampoline))
$(eval $(call BUILD_HOOK_RULE,coredxe,coredxe_trampoline))

$(BUILD_DIR)/t5600_post_timer.obj: src/t5600_post_timer.c src/t5600_shared.h | $(BUILD_DIR)
	$(CLANG) $(EFI_CFLAGS) -c $< -o $@

$(BUILD_DIR)/T5600PostTimerDxe.efi: $(BUILD_DIR)/t5600_post_timer.obj
	$(LLD_LINK) /subsystem:efi_boot_service_driver /entry:EfiMain /nodefaultlib /dll \
		/base:0x10000000 /align:0x1000 /out:$@ $<
	$(PYTHON) -c 'import re, subprocess; \
		dis = subprocess.check_output(["objdump", "-d", "$@"], text=True); \
		assert not re.search(r"xmm|ymm|\bmm[0-7]\b|fld|fstp|memset|memcpy|__chkstk", dis)'

$(BMPS): assets/logo_e_center.png assets/logo_e_badge.png scripts/prepare_bmps.py | $(BUILD_DIR)
	$(PYTHON) scripts/prepare_bmps.py --assets-dir assets --out-dir $(BUILD_DIR)

clean:
	rm -rf $(BUILD_DIR) out
