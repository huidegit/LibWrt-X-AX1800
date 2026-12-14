#!/usr/bin/env python3
"""Validate and render the AX1800 first-boot defaults."""

import argparse
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess


SOURCE = Path('ax1800/config/defaults.json')
WIFI_GENERATOR = Path('package/network/config/wifi-scripts/files/lib/wifi/mac80211.uc')
SERVICES = {'usteer', 'tailscale', 'openclash', 'honk', 'samba', 'upnp', 'sqm'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_defaults():
    defaults = json.loads(SOURCE.read_text(encoding='utf-8'))
    require(isinstance(defaults, dict), 'default settings must be a JSON object')

    for key, environment in (
            ('hostname', 'AX1800_HOSTNAME'),
            ('lan_ip', 'AX1800_LAN_IP'),
            ('wifi.ssid_prefix', 'AX1800_WIFI_SSID_PREFIX')):
        value = os.environ.get(environment, '').strip()
        if value:
            target = defaults
            parts = key.split('.')
            for part in parts[:-1]:
                target = target[part]
            target[parts[-1]] = value

    return defaults


def validate(defaults):
    require(re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?', defaults['hostname']) is not None,
            'hostname must contain 1 to 63 letters, digits, or interior hyphens')

    require(isinstance(defaults['lan_ip'], str), 'LAN address must be a string')
    address = ipaddress.IPv4Address(defaults['lan_ip'])
    network = ipaddress.IPv4Network(f'{address}/24', strict=False)
    private = ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')
    require(any(address in ipaddress.IPv4Network(block) for block in private)
            and address not in (network.network_address, network.broadcast_address),
            'LAN address must be a usable RFC 1918 IPv4 address in a /24 network')
    require(defaults['wan_protocol'] in ('dhcp', 'none'), 'WAN protocol must be dhcp or none')
    require(defaults['ipv6_enabled'] in ('0', '1'), 'IPv6 setting must be 0 or 1')
    require(defaults['https_redirect'] in ('0', '1'), 'HTTPS redirect setting must be 0 or 1')
    require(re.fullmatch(r'[1-9][0-9]*(m|h|d)', defaults['dhcp_lease_time']) is not None,
            'DHCP lease time must use minutes, hours, or days')
    for key, low, high in (('dns_cache_size', 512, 65536), ('zram_size_mb', 128, 384),
                           ('log_size_kib', 64, 1024)):
        require(type(defaults[key]) is int and low <= defaults[key] <= high,
                f'{key} must be an integer between {low} and {high}')
    require(defaults['zram_comp_algo'] in ('lzo', 'zstd'), 'ZRAM algorithm must be lzo or zstd')

    wifi = defaults['wifi']
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,23}', wifi['ssid_prefix']) is not None,
            'SSID prefix must contain 1 to 24 ASCII letters, digits, underscores, or hyphens')
    require(re.fullmatch(r'[A-Z]{2}', wifi['country']) is not None, 'Wi-Fi country must be a two-letter code')
    require(wifi['band_2g']['htmode'] == 'HE20', '2.4 GHz must use HE20')
    require(wifi['band_5g']['htmode'] == 'HE80', '5 GHz must use HE80')
    for band, allowed in (('band_2g', (1, 6, 11)), ('band_5g', (36, 40, 44, 48, 149, 153, 157, 161))):
        channels = wifi[band]['channels']
        require(isinstance(channels, list) and channels and
                all(type(c) is int and c in allowed for c in channels) and len(set(channels)) == len(channels),
                f'{band} requires distinct channel numbers from {allowed}')
    require(wifi['encryption'] in ('sae-mixed', 'psk2'), 'Wi-Fi security mode is unsupported')
    for option in ('ieee80211k', 'bss_transition', 'ieee80211r'):
        require(wifi[option] in ('0', '1'), f'Wi-Fi option {option} is invalid')
    require(wifi['pmf'] in ('0', '1', '2') and not (wifi['encryption'] == 'sae-mixed' and wifi['pmf'] == '0'),
            'invalid PMF setting for this Wi-Fi security mode')
    services = defaults['services']
    require(isinstance(services, dict) and set(services) == {f'{name}_enabled' for name in SERVICES}
            and all(value in ('0', '1') for value in services.values()), 'invalid service settings')
    require(services['openclash_enabled'] != '1' or services['honk_enabled'] != '1',
            'OpenClash and honk cannot both start at boot')


def root_password():
    password = os.environ.pop('ROOT_PASSWORD', '')
    require(password.strip() and '\n' not in password and '\r' not in password,
            'ROOT_PASSWORD must be set to a non-empty single line')
    require(len(password.encode()) <= 255, 'ROOT_PASSWORD exceeds 255 UTF-8 bytes')
    return password


def install(defaults, overlay):
    # Only the AX1800 overlay overrides LibWrt's initially open, enabled AP.
    generator = WIFI_GENERATOR.read_text(encoding='utf-8')
    enabled = "set ${si}.disabled='0'"
    require(generator.count(enabled) == 1, 'unexpected mac80211.uc AP template')
    disabled = "set ${si}.disabled='${(defaults?.encryption || encryption) == \"none\" ? 1 : 0}'"
    generator = generator.replace(enabled, disabled)
    init = overlay / 'etc/uci-defaults/99-ax1800'
    source = init.read_text(encoding='utf-8')
    require(source.count('__ROOT_HASH__') == 1, 'missing or duplicate root hash placeholder')
    password = root_password()
    digest = subprocess.check_output(['openssl', 'passwd', '-6', '-stdin'],
                                     input=(password + '\n').encode()).decode('ascii').strip()
    require(re.fullmatch(r'\$6\$[./0-9A-Za-z]{1,16}\$[./0-9A-Za-z]{86}', digest),
            'openssl did not produce a SHA-512 crypt hash')
    init.write_text(source.replace('__ROOT_HASH__', digest), encoding='utf-8')
    for path, content in [('etc/ax1800/defaults.json', json.dumps(defaults, indent=2) + '\n'),
                          ('lib/wifi/mac80211.uc', generator)]:
        target = overlay / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true', help='validate public defaults only')
    mode.add_argument('--preflight', action='store_true', help='also check ROOT_PASSWORD before downloading feeds')
    mode.add_argument('--install', type=Path, metavar='OVERLAY', help='render defaults in the copied rootfs overlay')
    args = parser.parse_args()

    defaults = load_defaults()
    validate(defaults)
    if args.preflight:
        root_password()
    if args.install:
        install(defaults, args.install)
    print('[+] AX1800 defaults are valid')


if __name__ == '__main__':
    try:
        main()
    except (KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f'[x] invalid AX1800 defaults: {exc}') from exc
