"""The compose files and Caddy's configuration, read as text: what the first real start of the stacks showed
(2026-12-22). No container is started here."""

import ipaddress
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
STACKS = ("compose.yaml", "compose.demo.yaml")


def text(name: str) -> str:
    """A file with every ${VAR:-default} replaced by its default."""
    return re.sub(r"\$\{\w+:-([^}]*)\}", r"\1", (ROOT / name).read_text())


def compose(name: str) -> dict:
    return yaml.safe_load(text(name))


def networks(name: str) -> dict[str, dict]:
    return {n: (v or {})["ipam"]["config"][0] for n, v in compose(name)["networks"].items() if (v or {}).get("ipam")}


@pytest.mark.parametrize("name", STACKS)
def test_nobody_takes_caddys_fixed_address(name):
    """The app starts first; with addresses from the whole network Docker gave it .2, and Caddy could not start."""
    edge = networks(name)["edge"]
    caddy = ipaddress.ip_address(compose(name)["services"]["caddy"]["networks"]["edge"]["ipv4_address"])
    automatic = ipaddress.ip_network(edge["ip_range"])
    gateway = ipaddress.ip_address(edge["gateway"])  # named: else Docker takes it from the automatic addresses
    assert automatic.subnet_of(ipaddress.ip_network(edge["subnet"]))
    assert caddy in ipaddress.ip_network(edge["subnet"]) and caddy not in automatic
    assert gateway not in automatic and gateway != caddy
    # the app believes forwarded addresses from Caddy only
    assert compose(name)["services"]["app"]["environment"]["FORWARDED_ALLOW_IPS"] == str(caddy)


def test_the_networks_do_not_collide():
    """The club's stack with its mail server and a demo run on one machine."""
    nets = [ipaddress.ip_network(cfg["subnet"])
            for name in (*STACKS, "compose.mail.yaml", "compose.docs.yaml", "compose.vpn.yaml")
            for cfg in networks(name).values()]
    assert len(nets) == 5
    assert not any(a.overlaps(b) for i, a in enumerate(nets) for b in nets[i + 1:])
    for key, file, net in (("VH_MAIL_NET", "compose.mail.yaml", "mail"), ("VH_DOCS_NET", "compose.docs.yaml", "docs"),
                           ("VH_VPN_NET", "compose.vpn.yaml", "vpn")):
        assert f"{key}={str(networks(file)[net]['subnet']).removesuffix('.0/24')}" in \
            (ROOT / ".env.example").read_text()


def test_the_optional_networks_never_reach_the_administration():
    """The mail server's and Docs' networks, whichever of the files is named last in COMPOSE_FILE."""
    lines = {compose(f)["services"]["app"]["environment"]["VH_UNTRUSTED_NETS"]
             for f in ("compose.mail.yaml", "compose.docs.yaml")}
    assert lines == {",".join(networks(f)[n]["subnet"] for f, n in (("compose.mail.yaml", "mail"),
                                                                    ("compose.docs.yaml", "docs")))}
    docs = compose("compose.docs.yaml")
    assert docs["networks"]["docs"]["internal"] is True and list(docs["services"]) == ["app"]  # never Caddy


def test_caddy_reaches_the_app_through_the_edge_network_only():
    """With the mail server the app is on two networks with Caddy. Over the second one Caddy would not come from its
    fixed address: every visitor would look like Caddy, and the administration would be refused."""
    for name in STACKS:
        assert compose(name)["services"]["app"]["networks"]["edge"]["aliases"] == ["app-edge"]
    assert not (compose("compose.mail.yaml")["services"]["app"]["networks"].get("mail") or {}).get("aliases")
    for file in (ROOT / "caddy").iterdir():
        targets = re.findall(r"reverse_proxy (\S+)", file.read_text())
        assert targets and set(targets) <= {"app-edge:8000", "mail:8080"}, file.name


def test_every_container_is_hardened():
    for name in (*STACKS, "compose.mail.yaml", "compose.vpn.yaml"):
        for service, cfg in compose(name)["services"].items():
            if "image" not in cfg:
                continue  # additions to a service of compose.yaml
            assert cfg["cap_drop"] == ["ALL"], (name, service)
            assert cfg["read_only"] is True and cfg["tmpfs"], (name, service)
            assert "no-new-privileges:true" in cfg["security_opt"], (name, service)
            # the VPN's container makes a tunnel in its own network and runs its name server as "nobody"
            allowed = {"NET_ADMIN", "SETUID", "SETGID"} if service == "vpn" else {"NET_BIND_SERVICE"}
            assert set(cfg.get("cap_add", [])) <= allowed, (name, service)
            if service != "caddy":
                assert cfg["mem_limit"], (name, service)
    # Stalwart's program file carries this capability: without it the container does not start
    assert compose("compose.mail.yaml")["services"]["mail"]["cap_add"] == ["NET_BIND_SERVICE"]


def test_the_vpn_reaches_caddy_only():
    """Its container shares a network with Caddy (at the fixed address its rules name) and none with the app; the app
    writes who may connect, the container cannot change it. Both images make the shared folder alike."""
    vpn = compose("compose.vpn.yaml")
    service = vpn["services"]["vpn"]
    assert list(service["networks"]) == ["vpn"] and "networks" not in vpn["services"]["app"]
    caddy = vpn["services"]["caddy"]["networks"]["vpn"]["ipv4_address"]
    assert service["environment"]["VH_VPN_CADDY"] == caddy
    net = networks("compose.vpn.yaml")["vpn"]
    assert ipaddress.ip_address(caddy) not in ipaddress.ip_network(net["ip_range"])
    assert "vpn-config:/vpn/config:ro" in service["volumes"]
    assert "vpn-state:/vpn/state:ro" in vpn["services"]["app"]["volumes"]
    assert [p.rsplit("/", 1)[1] for p in service["ports"]] == ["udp"]
    for name, owner in (("Dockerfile", "vereinsheim:0"), ("vpn/Dockerfile", "10001:0")):
        assert f"chown {owner} /vpn/config && chmod 2750 /vpn/config" in (ROOT / name).read_text(), name
    assert "--uid 10001" in (ROOT / "Dockerfile").read_text()


def test_the_vpns_name_server_keeps_no_log():
    """Walk through the whole app (Fable, 2026-12-22): every name a phone asks for passes it while the VPN is on, and
    the guide says it keeps no log. CoreDNS' "errors" wrote the name of each failed question into the log."""
    text = (ROOT / "vpn/run.sh").read_text()
    corefile = text[text.index("cat > /run/Corefile"):text.index("\nDNS\n")]
    plugins = {line.split()[0] for line in corefile.splitlines()[1:] if line.startswith("  ") and line[2] not in " }"}
    assert plugins == {"bind", "template", "cache", "forward"}
    for doc in ("docs/ops/vpn.md", "docs/de/ops/vpn.md"):
        assert any(word in (ROOT / doc).read_text() for word in ("keeps no log", "kein Protokoll")), doc


def test_the_demos_caddy_does_not_get_the_key():
    """Both containers read `.env.demo`, which holds the key of the data."""
    assert compose("compose.demo.yaml")["services"]["caddy"]["environment"]["VH_DATA_KEY"] == ""


def test_the_recovery_administrator_goes_without_editing_a_file():
    """Without VH_MAIL_ADMIN_PASSWORD the variable is empty: Stalwart then has no recovery administrator."""
    value = compose("compose.mail.yaml")["services"]["mail"]["environment"]["STALWART_RECOVERY_ADMIN"]
    assert value == "${VH_MAIL_ADMIN_PASSWORD:+admin:${VH_MAIL_ADMIN_PASSWORD}}"
    for file in ("docs/guide.md", "docs/de/guide.md", "frontend/src/locales/en.json", "frontend/src/locales/de.json"):
        assert "STALWART_RECOVERY_ADMIN" not in (ROOT / file).read_text(), file


def test_the_demo_has_no_way_out():
    demo = compose("compose.demo.yaml")
    assert demo["networks"]["edge"]["internal"] is True
    assert list(demo["services"]["app"]["networks"]) == ["edge"] and "ports" not in demo["services"]["app"]


def test_caddy_offers_only_what_is_published():
    """No UDP port is published, so HTTP/3 must not be announced (Alt-Svc)."""
    for name, file in (("compose.yaml", "Caddyfile"), ("compose.demo.yaml", "Caddyfile.demo")):
        assert not any("udp" in p for p in compose(name)["services"]["caddy"]["ports"])
        assert "\n\tservers {\n\t\tprotocols h1 h2\n\t}\n" in (ROOT / "caddy" / file).read_text()


@pytest.mark.parametrize("name", ["start.bat", "deploy.bat", "compose.yaml", "README.md", *(
    f"docs/{lang}{doc}" for lang in ("", "de/")
    for doc in ("ops/updates.md", "ops/installation.md", "ops/mail.md", "ops/demo.md", "guide.md"))])
def test_an_update_makes_new_containers(name):
    """`up -d` alone leaves Caddy running when only its Caddyfile changed; and when the network changed, it connects
    the old Caddy container without its fixed address, so the app no longer knows the visitors' addresses."""
    content = (ROOT / name).read_text()
    assert "restart caddy" not in content
    if name.endswith((".bat", "updates.md")):  # every start there is an update
        starts = re.findall(r"docker compose[^`&\n]* up -d[^`&\n]*", content)
        assert starts and all("--force-recreate" in x for x in starts), starts
    else:  # wherever images are fetched, and in the demo's paragraph on updates
        starts = re.findall(r"docker compose pull && docker compose up -d[^`\n]*", content)
        assert all("--force-recreate" in x for x in starts), starts
        assert "up -d --build --force-recreate" in content if "demo" in name else starts or "README" in name


@pytest.mark.parametrize("lang", ["en", "de"])
def test_the_picture_of_the_containers_shows_what_the_compose_files_say(lang):
    """docs/assets/diagrams (README, docs/ops/containers.md): every container, network, volume and open port."""
    svg = (ROOT / f"docs/assets/diagrams/docker-{lang}.svg").read_text()
    shown = " ".join(re.findall(r"<text[^>]*>([^<]*)</text>", svg))
    page = (ROOT / "docs" / ("" if lang == "en" else lang) / "ops/containers.md").read_text()
    ports = set()
    for file in ("compose.yaml", "compose.vpn.yaml", "compose.mail.yaml", "compose.docs.yaml"):
        stack = compose(file)
        assert file in shown and (file == "compose.yaml" or f"`{file}`" in page), file
        for name in {*stack["services"], *stack["networks"], *stack.get("volumes", {})}:
            assert re.search(rf"(?<![\w-]){name}(?![\w-])", shown) and f"`{name}`" in page, name
        for service in stack["services"].values():
            for port in service.get("ports", []):
                proto = "/udp" if port.endswith("/udp") else ""
                ports.add(port.removesuffix("/udp").split(":")[-2] + proto)
    drawn = " ".join(re.findall(r'font-weight="bold" fill="#ffffff">([\d· /udp]+)</text>', svg))
    assert set(re.findall(r"\d+(?:/udp)?", drawn)) == ports


def test_both_pictures_of_the_containers_have_the_same_shapes():
    shapes = [re.sub(r">[^<]*</(text|title|desc)>", "", (ROOT / f"docs/assets/diagrams/docker-{lang}.svg").read_text())
              .replace(f'lang="{lang}"', "") for lang in ("en", "de")]
    assert shapes[0] == shapes[1]
