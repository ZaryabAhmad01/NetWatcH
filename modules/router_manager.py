"""Router control.

NetWatch only changes a router through that router's documented management API.
To support another brand: subclass RouterAdapter, list what it can do in
`capabilities`, implement those methods, and add the class to ADAPTERS.
"""
from dataclasses import dataclass, field

import requests
import urllib3

from modules.device_scanner import normalize_mac

BLOCK_TAG = "netwatch-block:"


class RouterError(Exception):
    """A problem that can be shown to the user as-is."""


@dataclass
class WifiInterface:
    id: str
    name: str
    ssid: str
    enabled: bool
    is_virtual: bool                  # virtual APs are typically guest networks
    family: str                       # "wifi" or "wireless" (MikroTik packages)
    security_profile: str = ""
    shared_with: list = field(default_factory=list)  # others using the same password


class RouterAdapter:
    """Base class. Every method a router can't do raises a clear error."""
    label = "No router integration"
    capabilities: set = set()         # "wifi" and/or "block"

    def __init__(self, host="", username="", password="", https=True, verify=False):
        self.host, self.username, self.password = host, username, password
        self.https, self.verify = https, verify

    def _unsupported(self):
        raise RouterError(f"{self.label} does not support this action.")

    def test_connection(self): self._unsupported()
    def list_wifi(self): self._unsupported()
    def set_ssid(self, interface, ssid): self._unsupported()
    def set_password(self, interface, password): self._unsupported()
    def set_enabled(self, interface, enabled): self._unsupported()
    def list_blocked(self): self._unsupported()
    def block(self, mac): self._unsupported()
    def unblock(self, mac): self._unsupported()


def validate_ssid(ssid):
    if not 1 <= len(ssid.encode()) <= 32:
        raise RouterError("The WiFi name must be 1 to 32 characters (bytes).")


def validate_wifi_password(password):
    if not 8 <= len(password) <= 63 or not all(32 <= ord(c) <= 126 for c in password):
        raise RouterError("The WiFi password must be 8-63 characters "
                          "(English letters, numbers and symbols).")


class MikroTikAdapter(RouterAdapter):
    """MikroTik RouterOS v7 REST API (www-ssl or www service must be enabled)."""
    label = "MikroTik (RouterOS v7)"
    capabilities = {"wifi", "block"}

    def _call(self, method, path, body=None):
        scheme = "https" if self.https else "http"
        if not self.verify:  # routers normally use self-signed certificates
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        try:
            response = requests.request(
                method, f"{scheme}://{self.host}/rest{path}", json=body,
                auth=(self.username, self.password), verify=self.verify, timeout=10,
                allow_redirects=False)
        except requests.exceptions.SSLError as error:
            raise RouterError("Secure connection failed. Check that www-ssl is enabled with a certificate, "
                              "and untick 'Verify certificate' if it is self-signed.") from error
        except requests.RequestException as error:
            raise RouterError(f"No answer from the router at {self.host}. Check the address and "
                              "that www-ssl is enabled. If you just changed WiFi settings while "
                              "connected by WiFi, reconnect and refresh.") from error
        if response.status_code == 401:
            raise RouterError("The router rejected the username or password.")
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail") or response.json().get("message")
            except (ValueError, AttributeError):
                detail = response.reason
            raise RouterError(f"Router error {response.status_code}: {detail}")
        if response.status_code >= 300:
            raise RouterError("The router redirected the request. Check the HTTPS setting.")
        if not response.content:
            return None
        try:
            return response.json()
        except ValueError as error:
            raise RouterError("That address did not answer like a RouterOS REST API.") from error

    def test_connection(self):
        info = self._call("GET", "/system/resource")
        return f"{info.get('board-name', 'MikroTik')} · RouterOS {info.get('version', '?')}"

    # ----- WiFi -----
    def _menu(self):
        """RouterOS has two WiFi packages; find the one this router uses."""
        for family in ("wifi", "wireless"):
            try:
                items = self._call("GET", f"/interface/{family}")
            except RouterError as error:
                if not str(error).startswith(("Router error 400", "Router error 404")):
                    raise
                continue
            if items:
                return family, items
        raise RouterError("No WiFi interfaces were found on this router.")

    def list_wifi(self):
        family, items = self._menu()
        result = []
        for item in items:
            ssid_key = "configuration.ssid" if family == "wifi" else "ssid"
            result.append(WifiInterface(
                id=item[".id"], name=item.get("name", item[".id"]),
                ssid=item.get(ssid_key, ""), enabled=item.get("disabled") != "true",
                is_virtual=bool(item.get("master-interface")), family=family,
                security_profile=item.get("security-profile", "")))
        if family == "wireless":
            for one in result:
                one.shared_with = [o.name for o in result
                                   if o.id != one.id and o.security_profile == one.security_profile]
        return result

    def set_ssid(self, interface, ssid):
        validate_ssid(ssid)
        key = "configuration.ssid" if interface.family == "wifi" else "ssid"
        self._call("PATCH", f"/interface/{interface.family}/{interface.id}", {key: ssid})

    def set_password(self, interface, password):
        validate_wifi_password(password)
        if interface.family == "wifi":
            self._call("PATCH", f"/interface/wifi/{interface.id}",
                       {"security.passphrase": password})
            return
        profiles = self._call("GET", "/interface/wireless/security-profiles")
        profile = next((p for p in profiles if p.get("name") == interface.security_profile), None)
        if profile is None:
            raise RouterError("The security profile for this interface was not found.")
        if profile.get("mode") != "dynamic-keys":
            raise RouterError("This network has no WPA password mode. Set up WPA2 on the "
                              "router first (WinBox > Wireless > Security Profiles).")
        body = {"wpa2-pre-shared-key": password}
        if "wpa-psk" in profile.get("authentication-types", "").split(","):
            body["wpa-pre-shared-key"] = password
        self._call("PATCH", f"/interface/wireless/security-profiles/{profile['.id']}", body)

    def set_enabled(self, interface, enabled):
        self._call("PATCH", f"/interface/{interface.family}/{interface.id}",
                   {"disabled": "false" if enabled else "true"})

    # ----- Blocking (firewall rule that stops the device reaching the internet) -----
    def _rules(self, ip_version):
        return self._call("GET", f"/{ip_version}/firewall/filter") or []

    def list_blocked(self):
        return {r["comment"][len(BLOCK_TAG):] for r in self._rules("ip")
                if r.get("comment", "").startswith(BLOCK_TAG) and r.get("disabled") != "true"}

    def _add_block(self, ip_version, mac):
        rules = self._rules(ip_version)
        if any(r.get("comment") == BLOCK_TAG + mac and r.get("disabled") != "true" for r in rules):
            return
        body = {"chain": "forward", "action": "drop", "src-mac-address": mac,
                "comment": BLOCK_TAG + mac}
        first = next((r for r in rules if r.get("dynamic") != "true"), None)
        if first:  # put the rule above any "accept" rules
            body["place-before"] = first[".id"]
        self._call("PUT", f"/{ip_version}/firewall/filter", body)

    def block(self, mac):
        """Return a warning string (may be empty)."""
        mac = normalize_mac(mac)
        if not mac:
            raise RouterError("This device has no usable MAC address.")
        self._add_block("ip", mac)
        try:
            self._add_block("ipv6", mac)
        except RouterError as error:
            return f"IPv4 is blocked, but the IPv6 rule could not be added ({error})."
        return ""

    def unblock(self, mac):
        mac = normalize_mac(mac)
        warning = ""
        for version in ("ip", "ipv6"):
            try:
                for rule in self._rules(version):
                    if rule.get("comment") == BLOCK_TAG + mac:
                        self._call("DELETE", f"/{version}/firewall/filter/{rule['.id']}")
            except RouterError as error:
                if version == "ip":
                    raise
                warning = f"IPv4 is unblocked, but the IPv6 rules could not be checked ({error})."
        return warning


ADAPTERS = {
    "none": RouterAdapter,
    "mikrotik": MikroTikAdapter,
    # "openwrt": OpenWrtAdapter,   # add your own adapters here
}
