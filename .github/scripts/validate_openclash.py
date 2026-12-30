#!/usr/bin/env python3
"""Validate the OpenClash [YAML] overwrite module without downloading rule sets."""

from __future__ import annotations

import argparse
import ipaddress
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("PyYAML is required: pip install PyYAML")

TERMINALS = {"DIRECT", "REJECT"}
RULE_OPTIONS = {"no-resolve", "resolve"}
LOGICAL_RULE_TYPES = {"AND", "OR", "NOT"}
REQUIRED_TOP_LEVEL_KEYS = ("geodata-mode", "dns", "rule-providers", "proxy-groups", "rules")
GROUP_TYPES = {"select", "url-test", "fallback", "load-balance", "smart"}
PROVIDER_BEHAVIORS = {"classical", "domain", "ipcidr"}
PROVIDER_FORMATS = {"text", "yaml", "mrs"}
EXPECTED_GROUP_COUNT = 35
FORBIDDEN_TEXT_PATTERNS = (
    (re.compile(r"tailscale", re.IGNORECASE), "Tailscale reference"),
    (re.compile(r"\bts\.net\b", re.IGNORECASE), "ts.net reference"),
    (re.compile(r"\$\{args\.[^}]+\}"), "Stash argument placeholder"),
)


def extract_yaml_body(text: str) -> str:
    """Verify the leading [YAML] header and return the YAML content after it."""
    lines = text.splitlines()
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped != "[YAML]":
            raise ValueError(f"Expected '[YAML]' header before configuration content, got {stripped!r}")
        return "\n".join(lines[idx + 1 :])
    raise ValueError("Missing '[YAML]' header")


def split_top_level(rule: str) -> list[str]:
    """Split a rule on commas that are not nested inside parentheses."""
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    for char in rule:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
            continue
        current.append(char)
    parts.append("".join(current).strip())
    return parts


def parse_rule_text(raw: str, index: int) -> list[str]:
    """Parse one rule string into normalized parts."""
    parts = split_top_level(raw)
    rule_type = parts[0].upper()
    if rule_type == "USER-AGENT":
        raise ValueError(f"rules[{index}] uses unsupported Mihomo rule type USER-AGENT: {raw!r}")
    if rule_type == "MATCH":
        if len(parts) < 2 or not parts[1]:
            raise ValueError(f"rules[{index}] has no MATCH target")
        return [parts[0], parts[1]]
    if rule_type in LOGICAL_RULE_TYPES:
        if len(parts) != 3 or not parts[1].startswith("(") or not parts[1].endswith(")"):
            raise ValueError(f"rules[{index}] has malformed logical rule: {raw!r}")
        if "GEOIP,LAN" in parts[1].upper():
            raise ValueError(f"rules[{index}] uses GEOIP,LAN instead of GEOIP,private: {raw!r}")
        return [parts[0], parts[1], parts[2]]
    options = [part for part in parts[3:] if part in RULE_OPTIONS]
    if len(options) != len(parts[3:]):
        raise ValueError(f"rules[{index}] has unknown options: {raw!r}")
    if len(parts) < 3:
        raise ValueError(f"rules[{index}] is too short: {raw!r}")
    if rule_type == "GEOIP" and parts[1].upper() == "LAN":
        raise ValueError(f"rules[{index}] uses GEOIP,LAN instead of GEOIP,private: {raw!r}")
    return [*parts[:3], *options]


def parse_rules(config: dict) -> list[list[str]]:
    rules: list[list[str]] = []
    for index, raw in enumerate(config["rules"], start=1):
        if not isinstance(raw, str):
            raise ValueError(f"rules[{index}] must be a string")
        rules.append(parse_rule_text(raw, index))
    return rules


def check_dns(config: dict) -> list[str]:
    """Validate the dns section required for Mihomo/OpenClash."""
    errors: list[str] = []
    dns = config.get("dns")
    if not isinstance(dns, dict):
        return ["dns must be a mapping"]

    if "follow-rule" in dns:
        errors.append("dns.follow-rule is Stash-only; use dns.respect-rules for Mihomo")
    if dns.get("enable") is not True:
        errors.append("dns.enable must be true")
    if dns.get("enhanced-mode") != "fake-ip":
        errors.append("dns.enhanced-mode must be 'fake-ip'")
    if dns.get("respect-rules") is not True:
        errors.append("dns.respect-rules must be true")

    for key in ("nameserver", "proxy-server-nameserver"):
        servers = dns.get(key)
        if not isinstance(servers, list) or not servers:
            errors.append(f"dns.{key} must be a non-empty list")
        elif not all(isinstance(server, str) and server for server in servers):
            errors.append(f"dns.{key} entries must be non-empty strings")

    for key in ("nameserver-policy", "fallback-filter"):
        if not isinstance(dns.get(key), dict) or not dns.get(key):
            errors.append(f"dns.{key} must be a non-empty mapping")

    for key in ("fake-ip-filter", "fallback"):
        if key in dns and not isinstance(dns[key], list):
            errors.append(f"dns.{key} must be a list")

    fake_ip_range = dns.get("fake-ip-range")
    if fake_ip_range is None:
        errors.append("dns.fake-ip-range is required")
    else:
        try:
            ipaddress.ip_network(str(fake_ip_range), strict=False)
        except ValueError:
            errors.append(f"dns.fake-ip-range is not a valid CIDR: {fake_ip_range!r}")

    return errors


def check_structure(config: dict) -> list[str]:
    errors: list[str] = []

    for key in REQUIRED_TOP_LEVEL_KEYS:
        if key not in config:
            errors.append(f"missing top-level key: {key}")
    if errors:
        return errors

    if config.get("geodata-mode") is not True:
        errors.append("geodata-mode must be true")

    for key in ("dns", "rule-providers", "proxy-groups", "rules"):
        section = config[key]
        if not isinstance(section, (dict, list)) or not section:
            errors.append(f"{key} must be a non-empty mapping/list")

    for provider_name, provider in config["rule-providers"].items():
        if not isinstance(provider, dict):
            errors.append(f"rule-providers.{provider_name} must be a mapping")
            continue
        for key in ("type", "behavior", "format", "url", "path", "interval"):
            if key not in provider:
                errors.append(f"rule-providers.{provider_name} missing {key}")
        if provider.get("type") != "http":
            errors.append(f"rule-providers.{provider_name} type must be 'http'")
        behavior = provider.get("behavior")
        if behavior is not None and behavior not in PROVIDER_BEHAVIORS:
            errors.append(f"rule-providers.{provider_name} has unknown behavior: {behavior}")
        fmt = provider.get("format")
        if fmt is not None and fmt not in PROVIDER_FORMATS:
            errors.append(f"rule-providers.{provider_name} has unknown format: {fmt}")

    groups = config["proxy-groups"]
    if len(groups) != EXPECTED_GROUP_COUNT:
        errors.append(f"expected {EXPECTED_GROUP_COUNT} proxy groups, found {len(groups)}")

    seen: set[str] = set()
    for index, group in enumerate(groups):
        if not isinstance(group, dict):
            errors.append(f"proxy-groups[{index}] must be a mapping")
            continue
        name = group.get("name")
        if not name or not isinstance(name, str):
            errors.append(f"proxy-groups[{index}] has no valid name")
        elif name in seen:
            errors.append(f"duplicate proxy group name: {name}")
        else:
            seen.add(name)
        group_type = group.get("type")
        if group_type not in GROUP_TYPES:
            errors.append(f"proxy group {name!r} has unsupported type: {group_type!r}")
        if group_type == "smart":
            if group.get("include-all") is not True:
                errors.append(f"smart proxy group {name!r} must set include-all: true")
            for int_field in ("interval", "timeout", "max-failed-times"):
                if int_field in group:
                    value = group[int_field]
                    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                        errors.append(f"smart proxy group {name!r} has invalid {int_field}: {value!r}")
            if "lazy" in group and not isinstance(group["lazy"], bool):
                errors.append(f"smart proxy group {name!r} has non-boolean lazy: {group['lazy']!r}")
        members = group.get("proxies") or []
        if not isinstance(members, list):
            errors.append(f"proxy group {name!r} has a non-list proxies field")
        if name == "DNS出口":
            for forbidden in ("DIRECT", "手动选择"):
                if forbidden in members:
                    errors.append(f"proxy group 'DNS出口' must not contain {forbidden!r}")

    return errors


def check_references(config: dict, rules: list[list[str]]) -> list[str]:
    errors: list[str] = []
    groups = {group["name"] for group in config["proxy-groups"] if isinstance(group, dict) and group.get("name")}
    known_targets = groups | TERMINALS

    for group in config["proxy-groups"]:
        name = group.get("name", "<unknown>")
        for member in group.get("proxies") or []:
            if member not in known_targets:
                errors.append(f"proxy group {name!r} references unknown proxy/group: {member!r}")

    rule_providers = set(config["rule-providers"])
    for index, rule in enumerate(rules, start=1):
        kind, argument, target = (rule + [""])[:3]
        if kind.upper() == "MATCH":
            target = argument
        if target not in known_targets:
            errors.append(f"rules[{index}] references unknown target: {target!r}")
        if kind.upper() == "RULE-SET" and argument not in rule_providers:
            errors.append(f"rules[{index}] references unknown rule provider: {argument!r}")

    return errors


def check_order(rules: list[list[str]]) -> list[str]:
    errors: list[str] = []

    def first_index(predicate) -> int | None:
        for index, rule in enumerate(rules):
            if predicate(rule):
                return index
        return None

    dns_rules = [
        i
        for i, rule in enumerate(rules)
        if rule[0].upper() == "AND"
        and any(
            ip in rule[1]
            for ip in ("223.5.5.5", "223.6.6.6", "1.12.12.12", "120.53.53.53", "1.1.1.1", "1.0.0.1", "8.8.8.8", "8.8.4.4", "9.9.9.9")
        )
    ]
    apns_provider = first_index(lambda r: r[0].upper() == "RULE-SET" and r[1] == "rp-APNs")
    cn_direct = first_index(lambda r: r[0].upper() == "GEOIP" and r[1].upper() == "CN")
    geosite_cn = first_index(lambda r: r[0].upper() == "GEOSITE" and r[1] == "cn")
    first_app_rule = first_index(lambda r: r[0].upper() == "GEOSITE" and r[1] == "telegram")
    steam_cdn = first_index(lambda r: r[0].upper() == "RULE-SET" and r[1] == "rp-SteamCDN")
    steam = first_index(lambda r: r[0].upper() == "GEOSITE" and r[1] == "steam")

    if not dns_rules:
        errors.append("missing DNS DoH/DoT routing rules")

    for label, before, after in (
        ("APNs rule provider before GEOIP,CN", apns_provider, cn_direct),
        ("GEOSITE,cn before app rules", geosite_cn, first_app_rule),
        ("Steam CDN rule before GEOSITE,steam", steam_cdn, steam),
    ):
        if before is None:
            errors.append(f"missing prerequisite rule for: {label}")
        elif after is None:
            errors.append(f"missing target rule for: {label}")
        elif before > after:
            errors.append(f"rule order violated: {label}")

    if not rules or rules[-1][0].upper() != "MATCH":
        errors.append("rules must end with MATCH fallback")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", nargs="?", default="OpenClash-main.yaml", type=Path)
    parser.add_argument("--no-network", action="store_true", help="reserved for offline use; network is never used")
    args = parser.parse_args()

    text = args.config.read_text(encoding="utf-8")
    errors: list[str] = []

    for pattern, label in FORBIDDEN_TEXT_PATTERNS:
        if pattern.search(text):
            errors.append(f"forbidden {label} found in {args.config}")

    try:
        yaml_body = extract_yaml_body(text)
    except ValueError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    try:
        config = yaml.safe_load(yaml_body)
    except yaml.YAMLError as exc:
        print(f"FAIL: invalid YAML: {exc}", file=sys.stderr)
        return 1
    if not isinstance(config, dict):
        print("FAIL: top-level YAML value must be a mapping", file=sys.stderr)
        return 1

    errors.extend(check_structure(config))
    errors.extend(check_dns(config))

    rules: list[list[str]] = []
    if "rules" in config and isinstance(config["rules"], list):
        try:
            rules = parse_rules(config)
        except ValueError as exc:
            errors.append(str(exc))
        else:
            if not errors:
                errors.extend(check_references(config, rules))
                errors.extend(check_order(rules))

    if errors:
        for error in errors:
            print(f"FAIL: {error}", file=sys.stderr)
        return 1

    print(
        f"OK: {len(config['proxy-groups'])} groups, {len(rules)} rules, "
        f"{len(config['rule-providers'])} rule providers"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
