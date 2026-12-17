# SPDX-License-Identifier: GPL-2.0-only
# Experimental CI include after BuildImage in the MediaTek image Makefile.
# A shared package set can also share its SquashFS. Refuse a second profile.
ifneq ($(ROOTFS/squashfs/cmcc_xr30),)
  ifneq ($(strip $(foreach dev,$(TARGET_DEVICES),$(if $(ROOTFS_ID/$(dev)),$(dev)))),cmcc_xr30)
    $(error The late xHCI experiment requires a per-device XR30-only build)
  endif
  # Keep the normal modules.d entry, staged rootfs and recovery initramfs.
  $(ROOTFS/squashfs/cmcc_xr30): SQUASHFSOPT += -e etc/modules-boot.d/54-usb-xhci-mtk
endif
