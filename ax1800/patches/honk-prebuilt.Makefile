#
# OpenWrt package: honk (prebuilt aarch64-unknown-linux-musl-full binary)
# Source repo: https://github.com/daeuniverse/honk
# Packaging files (files/honk.init, files/honk.config, files/honk.uci-defaults,
# files/config.dae) come from https://github.com/daeuniverse/openwrt-packages.
#
# Replaces the source-build Makefile so OpenWrt buildroot does not need Rust
# nightly + bpf-linker toolchains while keeping the exact official procd service,
# UCI config, conffiles, upgrade hooks, and LuCI integration (luci-app-honk).

PKG_DIR:=$(patsubst %/,%,$(dir $(abspath $(lastword $(MAKEFILE_LIST)))))

include $(TOPDIR)/rules.mk

PKG_NAME:=honk
PKG_VERSION:=0.1.0_beta7
PKG_RELEASE:=1

HONK_GIT_TAG:=v0.1.0-beta.7

PKG_SOURCE:=honk-core-$(HONK_GIT_TAG)-aarch64-unknown-linux-musl-full.tar.gz
PKG_SOURCE_URL:=https://github.com/daeuniverse/honk/releases/download/$(HONK_GIT_TAG)/
PKG_HASH:=27f7ec240766f0147f309dcd46393bb8a20c7661140523a202574d89309e398d

PKG_LICENSE:=GPL-3.0-only
PKG_BUILD_DIR:=$(BUILD_DIR)/$(PKG_NAME)-$(PKG_VERSION)

include $(INCLUDE_DIR)/package.mk

define Package/honk
  SECTION:=net
  CATEGORY:=Network
  SUBMENU:=Web Servers/Proxies
  TITLE:=eBPF transparent proxy engine (honk-core) with embedded UI
  URL:=https://github.com/daeuniverse/honk
  DEPENDS:=@aarch64 +kmod-veth +kmod-sched-core +kmod-sched-bpf \
           +kmod-nft-core +kmod-nft-queue +kmod-nfnetlink-queue \
           +kmod-nf-conntrack +vmlinux-btf +v2ray-geoip +v2ray-geosite
endef

define Package/honk/description
 honk is an eBPF transparent proxy engine. honk-core embeds its eBPF object and
 needs kernel BTF for CO-RE relocations, which vmlinux-btf provides. This
 prebuilt static musl full binary enables the Clash API, the native API and
 the embedded doona dashboard (native-ui).
endef

define Build/Prepare
	mkdir -p $(PKG_BUILD_DIR)
	$(TAR) -xzf $(DL_DIR)/$(PKG_SOURCE) -C $(PKG_BUILD_DIR)
	bin="$$(find $(PKG_BUILD_DIR) -maxdepth 2 -type f -name honk-core | head -n 1)"; \
		[ -n "$$bin" ] || { echo "honk: honk-core binary not found in $(PKG_SOURCE)" >&2; exit 1; }; \
		[ "$$bin" = "$(PKG_BUILD_DIR)/honk-core" ] || mv "$$bin" "$(PKG_BUILD_DIR)/honk-core"
endef

define Build/Configure
endef

define Build/Compile
endef

define Package/honk/conffiles
/etc/config/honk
/etc/honk/config.dae
endef

define Package/honk/preinst
#!/bin/sh
[ -z "$${IPKG_INSTROOT}" ] || exit 0
enabled="$$(uci -q get honk.config.enabled)"
[ -z "$$enabled" ] || echo "$$enabled" > /tmp/honk-autostart
exit 0
endef

define Package/honk/postinst
#!/bin/sh
[ -z "$${IPKG_INSTROOT}" ] || exit 0
case "$$(uci -q get honk.config.enabled)" in
1|on|true|yes|enabled) /etc/init.d/honk restart ;;
esac
exit 0
endef

define Package/honk/install
	$(INSTALL_DIR) $(1)/usr/bin
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/honk-core $(1)/usr/bin/honk-core
	$(INSTALL_DIR) $(1)/etc/init.d
	$(INSTALL_BIN) $(PKG_DIR)/files/honk.init $(1)/etc/init.d/honk
	$(INSTALL_DIR) $(1)/etc/config
	$(INSTALL_CONF) $(PKG_DIR)/files/honk.config $(1)/etc/config/honk
	$(INSTALL_DIR) $(1)/etc/uci-defaults
	$(INSTALL_BIN) $(PKG_DIR)/files/honk.uci-defaults $(1)/etc/uci-defaults/90-honk-autostart
	$(INSTALL_DIR) $(1)/etc/honk
	$(INSTALL_CONF) $(PKG_DIR)/files/config.dae $(1)/etc/honk/config.dae
	$(INSTALL_DIR) $(1)/lib/upgrade/keep.d
	printf '%s\n' '/etc/honk/data/' > $(1)/lib/upgrade/keep.d/honk
	$(INSTALL_DIR) $(1)/usr/share/honk
	$(LN) ../v2ray/geoip.dat $(1)/usr/share/honk/geoip.dat
	$(LN) ../v2ray/geosite.dat $(1)/usr/share/honk/geosite.dat
endef

$(eval $(call BuildPackage,honk))
