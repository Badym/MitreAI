"""Mały, ręcznie zbudowany plik STIX do testów parsera.

Zawiera po kilka obiektów każdego rodzaju oraz przypadki brzegowe: technikę wycofaną
z następcą, technikę wycofaną bez następcy i relację oznaczoną jako deprecated.
"""

from typing import Any

MODIFIED = "2026-01-02T03:04:05.000Z"


def _obj(stix_type: str, name: str, external_id: str | None, **extra: Any) -> dict[str, Any]:
    obj: dict[str, Any] = {
        "type": stix_type,
        "id": f"{stix_type}--{name.lower().replace(' ', '-')}",
        "name": name,
        "modified": MODIFIED,
    }
    if external_id:
        obj["external_references"] = [
            {
                "source_name": "mitre-attack",
                "external_id": external_id,
                "url": f"https://attack.mitre.org/x/{external_id}",
            },
            {"source_name": "Some Paper", "description": "not an ATT&CK id"},
        ]
    obj.update(extra)
    return obj


def _rel(kind: str, source: dict, target: dict, description: str = "", **extra: Any) -> dict:
    return {
        "type": "relationship",
        "id": f"relationship--{source['id']}-{kind}-{target['id']}",
        "relationship_type": kind,
        "source_ref": source["id"],
        "target_ref": target["id"],
        "description": description,
        **extra,
    }


def build_bundle() -> dict[str, Any]:
    execution = _obj(
        "x-mitre-tactic",
        "Execution",
        "TA0104",
        x_mitre_shortname="execution",
        description="The adversary is trying to run code.",
    )
    impair = _obj(
        "x-mitre-tactic",
        "Impair Process Control",
        "TA0106",
        x_mitre_shortname="impair-process-control",
        description="Impair the process.",
    )
    matrix = _obj(
        "x-mitre-matrix",
        "ATT&CK for ICS",
        "ics-attack",
        tactic_refs=[execution["id"], impair["id"]],
    )
    collection = _obj("x-mitre-collection", "ICS ATT&CK", None, x_mitre_version="99.0")

    def phases(*names: str) -> list[dict]:
        return [{"kill_chain_name": "mitre-ics-attack", "phase_name": n} for n in names]

    download = _obj(
        "attack-pattern",
        "Program Download",
        "T0843",
        description=(
            "Adversaries may [download](https://attack.mitre.org/techniques/T0843) a program."
            " (Citation: Vendor Manual)\n\n\n   Second   paragraph."
        ),
        kill_chain_phases=phases("execution", "impair-process-control"),
        x_mitre_platforms=["Embedded"],
        x_mitre_is_subtechnique=False,
    )
    online_edit = _obj(
        "attack-pattern",
        "Online Edit",
        "T0843.001",
        description="Online edit.",
        kill_chain_phases=phases("execution"),
        x_mitre_is_subtechnique=True,
    )
    spoof = _obj(
        "attack-pattern",
        "Spoof Reporting Message",
        "T0856",
        description="Old technique.",
        kill_chain_phases=phases("impair-process-control"),
        revoked=True,
    )
    reporting = _obj(
        "attack-pattern",
        "Reporting Message",
        "T1692.002",
        description="Spoof reporting messages.",
        kill_chain_phases=phases("impair-process-control"),
        x_mitre_is_subtechnique=True,
    )
    retired = _obj(
        "attack-pattern",
        "Data Destruction Old",
        "T0809",
        description="Gone.",
        kill_chain_phases=phases("impair-process-control"),
        x_mitre_deprecated=True,
    )
    plc = _obj(
        "x-mitre-asset",
        "Programmable Logic Controller (PLC)",
        "A0003",
        description="A PLC controls a process.",
        x_mitre_sectors=["General"],
        x_mitre_platforms=["Embedded"],
        x_mitre_related_assets=[{"name": "Controller", "description": "Generic (Citation: X)"}],
    )
    hmi = _obj("x-mitre-asset", "Human-Machine Interface (HMI)", "A0002", description="An HMI.")
    auth = _obj(
        "course-of-action",
        "Authorization Enforcement",
        "M0800",
        description="Restrict who can do what.",
        labels=["IEC 62443-3-3:2013 - SR 2.1"],
    )
    group = _obj(
        "intrusion-set",
        "Sandworm Team",
        "G0034",
        description="A group.",
        aliases=["Sandworm Team", "ELECTRUM"],
    )
    malware = _obj("malware", "Industroyer", "S0604", x_mitre_aliases=["CRASHOVERRIDE"])
    campaign = _obj("campaign", "Ukraine 2015", "C0028", description="An incident.")
    detection = _obj("x-mitre-detection-strategy", "Detect Program Download", "DET0001")

    return {
        "type": "bundle",
        "id": "bundle--test",
        "objects": [
            collection,
            matrix,
            execution,
            impair,
            download,
            online_edit,
            spoof,
            reporting,
            retired,
            plc,
            hmi,
            auth,
            group,
            malware,
            campaign,
            detection,
            _rel("subtechnique-of", online_edit, download),
            _rel("subtechnique-of", reporting, download, x_mitre_deprecated=True),
            _rel("targets", download, plc),
            _rel("targets", download, hmi),
            _rel("targets", reporting, hmi),
            _rel("targets", retired, plc),
            _rel("mitigates", auth, download, "Only engineers may download programs."),
            _rel("mitigates", auth, reporting, "Ignored: deprecated.", x_mitre_deprecated=True),
            _rel("detects", detection, download),
            _rel("uses", group, download, "[Sandworm Team](https://x) pushed logic. (Citation: A)"),
            _rel("uses", malware, reporting, "Industroyer spoofed messages."),
            _rel("uses", campaign, download, "During the incident a program was downloaded."),
            _rel("uses", group, malware),
            _rel("revoked-by", spoof, reporting),
        ],
    }
