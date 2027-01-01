# SPDX-License-Identifier: GPL-2.0-only
include $(TOPDIR)/rules.mk

PKG_NAME:=xr30-diagnostics
PKG_RELEASE:=2
PKG_LICENSE:=GPL-2.0-only
PKG_FILE_DEPENDS:=$(TOPDIR)/tests/xr30/check-upgrade.sh $(TOPDIR)/tests/xr30/check-management-https.sh

include $(INCLUDE_DIR)/package.mk

define Package/xr30-diagnostics
  SECTION:=utils
  CATEGORY:=Utilities
  TITLE:=XR30 upgrade and management diagnostics
  DEPENDS:=@TARGET_mediatek_filogic
  PKGARCH:=all
endef

define Build/Compile
endef

define Package/xr30-diagnostics/install
	$(INSTALL_DIR) $(1)/usr/libexec $(1)/usr/sbin
	$(INSTALL_BIN) ./files/check-usb $(1)/usr/sbin/xr30-check-usb
	$(INSTALL_BIN) ./files/restore-event $(1)/usr/libexec/xr30-restore-event
	$(INSTALL_BIN) ./files/restore-report $(1)/usr/sbin/xr30-restore-report
	$(INSTALL_BIN) $(TOPDIR)/tests/xr30/check-upgrade.sh $(1)/usr/sbin/xr30-check-upgrade
	$(INSTALL_BIN) $(TOPDIR)/tests/xr30/check-management-https.sh $(1)/usr/sbin/xr30-check-management
endef

$(eval $(call BuildPackage,xr30-diagnostics))
